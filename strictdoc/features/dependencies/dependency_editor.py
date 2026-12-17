"""
The changes that the screen of the dependencies makes: add a dependency,
remove one, follow another edition of one.

Every change is all or nothing. It validates the whole file of the
dependencies, writes it with save_dependencies, builds the traceability index
again, brings the reviewed state of the links (trace_baseline.json) up to date
and makes one commit of the two files. When a step fails, the files are put
back, the index is built again and nothing is committed. A file of the
dependencies that is not valid is never written (its entries would be lost).

Only list_editions and fetch_for open a connection, and they write in the
cache only. The changes themselves never do. The functions raise
SwitchRefusal, whose messages are ready to show. Nothing here imports Git or
the desktop.
"""

import logging
import os
import re
from dataclasses import dataclass, replace
from typing import Any, Callable, Iterator, List, Optional, Tuple

from strictdoc.backend.sdoc.models.document import SDocDocument
from strictdoc.backend.sdoc.models.inline_link import InlineLink
from strictdoc.backend.sdoc.models.node import SDocNode
from strictdoc.backend.sdoc.models.reference import (
    ChildReqReference,
    ParentReqReference,
)
from strictdoc.core.constants import GraphLinkType
from strictdoc.core.document_iterator import SDocDocumentIterator
from strictdoc.core.project_config import ProjectConfig
from strictdoc.features.dependencies.dependency_file import (
    Dependency,
    DependencyError,
    DependencyFile,
    DependencyFileError,
    DependencyLoad,
    check_alias,
    check_edition,
    get_dependencies_path,
    get_shown_value,
    load_dependencies,
    save_dependencies,
)
from strictdoc.features.dependencies.edition_fetch import (
    MAXIMUM_EDITION_BYTES,
    MAXIMUM_EDITION_FILES,
    EditionStatus,
    FailureReason,
    fetch_edition,
    list_remote_editions,
    remove_unused_cache,
)
from strictdoc.features.dependencies.edition_switch import (
    HTTP_CONFLICT,
    HTTP_INTERNAL_ERROR,
    HTTP_NOT_FOUND,
    SwitchRefusal,
    prepare_baseline,
    read_file_bytes,
    rebuild_after_restore,
    rebuild_or_restore,
    restore_files,
    unstage_files,
)
from strictdoc.features.dependencies.external_documents import (
    find_alias_collision,
)
from strictdoc.features.dependencies.locations import (
    find_edition_folder,
    get_dependency_cache_root,
    get_project_root_folder,
)
from strictdoc.features.dependencies.upstream_source import UpstreamSource
from strictdoc.features.git_config.committer import GitCommitter
from strictdoc.features.git_config.versioning import (
    InvalidVersionTag,
    parse_version_tag,
)
from strictdoc.features.hierarchy.suspect import (
    Baseline,
    BaselineError,
    baseline_path,
    suspect_fields,
    sync_new_links,
)
from strictdoc.features.i18n.i18n import gettext

logger = logging.getLogger(__name__)

HTTP_UNPROCESSABLE = 422
HTTP_BAD_GATEWAY = 502

DONE_ADDED = "added"
DONE_REMOVED = "removed"
DONE_EDITION = "edition"

KIND_PARENT = "Parent"
KIND_CHILD = "Child"
KIND_LINK = "LINK"

MAXIMUM_ALIAS_HEAD_LENGTH = 14
MAXIMUM_ALIAS_NUMBER = 99
_ALIAS_HEAD_SEPARATORS = re.compile(r"[-_.]")
_NOT_ALIAS_CHARACTER = re.compile(r"[^A-Z0-9]")
_BYTES_IN_MEGABYTE = 1024 * 1024


@dataclass(frozen=True)
class EditionChoice:
    edition: str
    is_draft: bool
    is_followed: bool


@dataclass(frozen=True)
class EditionList:
    """
    The editions that the upstream project has for a document.

    The message is empty when the list was read. A message with no choice says
    why there is nothing to choose from.
    """

    # From the highest edition to the lowest one.
    choices: Tuple[EditionChoice, ...]
    # The edition that the form selects at first, None when there is none.
    preferred: Optional[str]
    message: str


@dataclass(frozen=True)
class FetchOutcome:
    """
    What the fetch of an edition gave. The message is ready to show.
    """

    # The tree of the edition is on this computer.
    is_ready: bool
    # It is, but the server was not asked or did not answer.
    is_kept: bool
    message: str
    # The status of the answer: 200 when ready.
    status_code: int = 200


@dataclass(frozen=True)
class LocalReference:
    """
    A relation or a link of a document of the project to an ALIAS:UID.
    """

    node_uid: str
    target_uid: str
    # KIND_PARENT, KIND_CHILD or KIND_LINK.
    kind: str


def list_editions(
    source: UpstreamSource,
    project: str,
    document: str,
    alias: str,
    followed: Optional[str] = None,
) -> EditionList:
    """
    The editions of the document that the upstream project has, from the
    highest to the lowest one, with the one that is followed marked.

    It opens a connection and writes nothing in the file of the dependencies.
    The edition of the entry that carries the names is only a placeholder.
    """
    remote = list_remote_editions(
        source.backend,
        Dependency(alias, project, document, "A"),
        upstream_url=source.get_url(project),
        cache_root=source.cache_root,
    )
    values = {
        "project": get_shown_value(project),
        "uid": get_shown_value(document),
    }
    if remote.is_denied:
        return EditionList(
            (),
            None,
            gettext(
                "The project %(project)s cannot be found, or you have no "
                "access to it."
            )
            % values,
        )
    if remote.failure is not None:
        return EditionList((), None, _get_failure_text(remote.failure))
    tags: List[Tuple[Tuple[int, str, int], str, bool]] = []
    for edition_ in remote.editions:
        try:
            tag = parse_version_tag(edition_)
        except InvalidVersionTag:
            continue
        tags.append((tag.sort_key, edition_, tag.number is not None))
    tags.sort(reverse=True)
    choices = tuple(
        EditionChoice(
            edition=edition_,
            is_draft=is_draft_,
            is_followed=edition_ == followed,
        )
        for _, edition_, is_draft_ in tags
    )
    if len(choices) == 0:
        return EditionList(
            (),
            None,
            gettext(
                "The project %(project)s has no published edition of the "
                "document %(uid)s."
            )
            % values,
        )
    return EditionList(choices, _find_preferred(choices), "")


def propose_alias(document: str, is_taken: Callable[[str], bool]) -> str:
    """
    An alias for the document: the part of its UID before the first "-", "_" or
    ".", in capitals, kept to letters and digits and at most 14 characters.
    When it is taken, a number from 2 to 99 follows. The result is empty when
    nothing is free: the administrator then types one.
    """
    head = _ALIAS_HEAD_SEPARATORS.split(document, maxsplit=1)[0]
    base = _NOT_ALIAS_CHARACTER.sub("", head.upper())
    if len(base) == 0 or base[0].isdigit():
        base = "D" + base
    base = base[:MAXIMUM_ALIAS_HEAD_LENGTH]
    if not is_taken(base):
        return base
    for number_ in range(2, MAXIMUM_ALIAS_NUMBER + 1):
        candidate = f"{base}{number_}"
        if not is_taken(candidate):
            return candidate
    return ""


def check_file_is_valid(load: DependencyLoad) -> None:
    """
    Refuse (409, with the errors of the file) when the file exists and is not
    valid: it is never written then.
    """
    if load.exists and not load.is_valid:
        raise SwitchRefusal(
            HTTP_CONFLICT,
            [
                gettext(
                    "The file of the dependencies is invalid: correct it, or "
                    "finish the update that waits, before you change the "
                    "dependencies."
                ),
                *(error_.message for error_ in load.errors),
            ],
        )


def check_known_project(
    known_projects: Optional[Tuple[str, ...]], project: str
) -> None:
    """
    Refuse (422) a project that is not in the list that the user may choose
    from, the case apart. Nothing is checked when the path is typed (None).
    """
    if known_projects is not None and project.casefold() not in {
        project_.casefold() for project_ in known_projects
    }:
        raise SwitchRefusal(
            HTTP_UNPROCESSABLE, [gettext("Choose a project of the list.")]
        )


def check_edition_change(
    load: DependencyLoad, alias: str, edition: str, current: str
) -> Dependency:
    """
    The entry with the new edition, when the change is allowed. The edition
    that the user saw (current) must still be the one of the file. It reads
    nothing but the file that is given. Raises SwitchRefusal.
    """
    check_file_is_valid(load)
    dependency = load.dependencies.find(alias)
    if dependency is None:
        raise SwitchRefusal(HTTP_NOT_FOUND, [_get_unknown_text(alias)])
    if dependency.edition != current:
        raise SwitchRefusal(HTTP_CONFLICT, [_get_changed_meanwhile_text(alias)])
    if edition == dependency.edition:
        raise SwitchRefusal(
            HTTP_CONFLICT,
            [
                gettext(
                    "The dependency %(alias)s already follows the edition "
                    "%(edition)s."
                )
                % {
                    "alias": get_shown_value(alias),
                    "edition": get_shown_value(edition),
                }
            ],
        )
    edition_error = check_edition(
        edition, load.dependencies.aliases().index(alias) + 1
    )
    if edition_error is not None:
        raise SwitchRefusal(HTTP_UNPROCESSABLE, [edition_error.message])
    return replace(dependency, edition=edition)


def check_new_dependency(
    load: DependencyLoad,
    dependency: Dependency,
    *,
    own_project: Optional[str],
    known_projects: Optional[Tuple[str, ...]],
    traceability_index: Any,
) -> DependencyFile:
    """
    The file with one more dependency, when every rule allows it. It opens no
    connection. Raises SwitchRefusal: 409 for an alias or a document that is
    already there, 422 for any other value that is refused.
    """
    check_file_is_valid(load)
    check_known_project(known_projects, dependency.project)
    try:
        new_file = load.dependencies.with_dependency(
            dependency, own_project=own_project
        )
    except DependencyFileError as error:
        codes = {error_.code for error_ in error.errors}
        is_duplicate = (
            len(codes & {"duplicate_alias", "duplicate_document"}) > 0
        )
        raise SwitchRefusal(
            HTTP_CONFLICT if is_duplicate else HTTP_UNPROCESSABLE,
            [error_.message for error_ in error.errors],
        ) from error
    colliding_uid = find_alias_collision(traceability_index, dependency.alias)
    if colliding_uid is not None:
        raise SwitchRefusal(
            HTTP_UNPROCESSABLE,
            [
                gettext(
                    "A requirement of this project already has an "
                    "identifier that begins with %(alias)s: (%(uid)s). "
                    "Choose another alias."
                )
                % {
                    "alias": get_shown_value(dependency.alias),
                    "uid": get_shown_value(colliding_uid),
                }
            ],
        )
    return new_file


def check_document_is_not_followed(
    load: DependencyLoad, project: str, document: str
) -> None:
    """
    Refuse (409) a document that the file already follows, whatever alias the
    new entry will have: the check that needs no alias. It opens no connection.
    """
    for dependency_ in load.dependencies.dependencies:
        if (
            dependency_.project.casefold() == project.casefold()
            and dependency_.document == document
        ):
            raise SwitchRefusal(
                HTTP_CONFLICT,
                [
                    DependencyError(
                        "duplicate_document",
                        {
                            "number": "1",
                            "uid": get_shown_value(document),
                            "project": get_shown_value(project),
                            "alias": get_shown_value(dependency_.alias),
                        },
                    ).message
                ],
            )


def fetch_for(source: UpstreamSource, dependency: Dependency) -> FetchOutcome:
    """
    Bring the edition of the dependency into the cache, then read the tree
    again with find_edition_folder (never the folder that the result names).

    It opens a connection and writes in the cache only. When the server does
    not answer, the tree that is already on this computer is used.
    """
    result = fetch_edition(
        source.backend,
        dependency,
        upstream_url=source.get_url(dependency.project),
        cache_root=source.cache_root,
    )
    has_tree = find_edition_folder(source.cache_root, dependency) is not None
    values = {
        "project": get_shown_value(dependency.project),
        "uid": get_shown_value(dependency.document),
        "edition": get_shown_value(dependency.edition),
        "size": str(MAXIMUM_EDITION_BYTES // _BYTES_IN_MEGABYTE),
        "count": str(MAXIMUM_EDITION_FILES),
    }
    if result.status is EditionStatus.FETCHED and has_tree:
        return FetchOutcome(
            True,
            False,
            gettext("The edition %(edition)s of %(uid)s is on this computer.")
            % values,
        )
    if result.status is EditionStatus.KEPT and has_tree:
        return FetchOutcome(
            True,
            True,
            gettext(
                "The server of the projects could not be asked: the edition "
                "%(edition)s of %(uid)s already on this computer is used."
            )
            % values,
        )
    if result.status is EditionStatus.DENIED:
        return FetchOutcome(
            False,
            False,
            gettext(
                "The project %(project)s cannot be found, or you have no "
                "access to it."
            )
            % values,
            HTTP_NOT_FOUND,
        )
    if result.status is EditionStatus.MISSING_TAG:
        return FetchOutcome(
            False,
            False,
            gettext(
                "The project %(project)s has no edition %(edition)s of the "
                "document %(uid)s."
            )
            % values,
            HTTP_NOT_FOUND,
        )
    if result.status is EditionStatus.TOO_LARGE:
        return FetchOutcome(
            False,
            False,
            gettext(
                "The edition %(edition)s of %(uid)s is larger than %(size)s "
                "megabytes or %(count)s files."
            )
            % values,
            HTTP_UNPROCESSABLE,
        )
    is_local = result.reason in (None, FailureReason.LOCAL_ERROR)
    return FetchOutcome(
        False,
        False,
        _get_failure_text(result.reason),
        HTTP_INTERNAL_ERROR if is_local else HTTP_BAD_GATEWAY,
    )


def add_dependency(
    *,
    project_config: ProjectConfig,
    get_index: Callable[[], Any],
    rebuild: Callable[[], None],
    committer: Optional[GitCommitter],
    source: UpstreamSource,
    dependency: Dependency,
) -> Dependency:
    """
    Add the dependency to the file, with its tree that is already in the
    cache. It opens no connection. Raises SwitchRefusal.
    """
    project_root = _get_project_root(project_config)
    load = load_dependencies(project_root)
    new_file = check_new_dependency(
        load,
        dependency,
        own_project=source.own_project,
        known_projects=source.known_projects,
        traceability_index=get_index(),
    )
    if find_edition_folder(source.cache_root, dependency) is None:
        raise SwitchRefusal(
            HTTP_CONFLICT, [_get_no_longer_here_text(dependency)]
        )
    _write_change(
        project_config=project_config,
        get_index=get_index,
        rebuild=rebuild,
        committer=committer,
        project_root=project_root,
        new_file=new_file,
        message=f"feat(doc): depend on {dependency.tag} as {dependency.alias}",
        followed_alias=None,
    )
    return dependency


def remove_dependency(
    *,
    project_config: ProjectConfig,
    get_index: Callable[[], Any],
    rebuild: Callable[[], None],
    committer: Optional[GitCommitter],
    expected: Dependency,
) -> None:
    """
    Remove the dependency that the user saw. No document is changed.

    Raises SwitchRefusal: the entry is gone (404) or is no longer the one that
    the user saw (409), or a link in a text of the project names the alias
    (409): the project could no longer be opened without the dependency.
    """
    project_root = _get_project_root(project_config)
    load = load_dependencies(project_root)
    check_file_is_valid(load)
    current = load.dependencies.find(expected.alias)
    if current is None:
        raise SwitchRefusal(HTTP_NOT_FOUND, [_get_unknown_text(expected.alias)])
    if current != expected:
        raise SwitchRefusal(
            HTTP_CONFLICT, [_get_changed_meanwhile_text(expected.alias)]
        )
    references = find_local_references(get_index(), expected.alias)
    if any(reference_.kind == KIND_LINK for reference_ in references):
        raise SwitchRefusal(
            HTTP_CONFLICT, [get_link_refusal_text(expected.alias)]
        )
    _write_change(
        project_config=project_config,
        get_index=get_index,
        rebuild=rebuild,
        committer=committer,
        project_root=project_root,
        new_file=load.dependencies.without_dependency(expected.alias),
        message=f"feat(doc): drop the dependency {expected.alias}",
        followed_alias=None,
    )


def follow_edition(
    *,
    project_config: ProjectConfig,
    get_index: Callable[[], Any],
    rebuild: Callable[[], None],
    committer: Optional[GitCommitter],
    alias: str,
    edition: str,
    current: str,
) -> Dependency:
    """
    Make the dependency follow another edition, an earlier one included. The
    tree of the edition must be in the cache and the edition that the user saw
    (current) must still be the one of the file. The links that the dependency
    gives keep their reviewed state: the ones whose parent differs in the new
    edition become suspect. It opens no connection. Raises SwitchRefusal.
    """
    project_root = _get_project_root(project_config)
    load = load_dependencies(project_root)
    candidate = check_edition_change(load, alias, edition, current)
    cache_root = get_dependency_cache_root(
        os.path.abspath(project_config.output_dir)
    )
    if find_edition_folder(cache_root, candidate) is None:
        raise SwitchRefusal(
            HTTP_CONFLICT, [_get_no_longer_here_text(candidate)]
        )
    try:
        new_file = load.dependencies.set_edition(alias, edition)
    except DependencyFileError as error:
        raise SwitchRefusal(
            HTTP_CONFLICT, [error_.message for error_ in error.errors]
        ) from error
    _write_change(
        project_config=project_config,
        get_index=get_index,
        rebuild=rebuild,
        committer=committer,
        project_root=project_root,
        new_file=new_file,
        message=f"feat(doc): follow {candidate.tag} for {alias}",
        followed_alias=alias,
    )
    return candidate


def find_local_references(
    traceability_index: Any, alias: str
) -> Tuple[LocalReference, ...]:
    """
    What the documents of the project itself say about the alias: the Parent
    and Child relations and the [LINK: ...] links to ALIAS:UID, resolved or not.

    The documents of the dependencies are left out, and so is a target that a
    node or an anchor of the project itself answers (a UID of the project that
    begins with ALIAS: does not depend on the dependency).
    """
    prefix = alias + ":"
    references: List[LocalReference] = []
    for document_ in traceability_index.document_tree.document_list:
        if traceability_index.get_external_document(document_) is not None:
            continue
        for reference_ in _iterate_references(document_, prefix):
            if not _is_local_target(traceability_index, reference_.target_uid):
                references.append(reference_)
    return tuple(references)


def get_link_refusal_text(alias: str) -> str:
    """
    The text that says that links of the texts of the project name the alias.
    """
    return gettext(
        "Links in the text of this project point to %(alias)s. Remove them "
        "first: without the dependency, the project could no longer be "
        "opened."
    ) % {"alias": get_shown_value(alias)}


def clean_cache(source: UpstreamSource, project_root: str) -> None:
    """
    Remove from the cache what no dependency names any more. It opens no
    connection and never raises: a failure is logged, without what Git said.
    """
    try:
        remove_unused_cache(
            source.backend,
            project_root,
            source.cache_root,
            own_project=source.own_project,
        )
    except Exception as error:  # noqa: BLE001
        logger.warning(
            "The cache of the dependencies was not cleaned (%s).",
            type(error).__name__,
        )


def get_done_text(code: str, alias: str, edition: str) -> str:
    """
    The text that tells that a change was made, or "" for a code that is not
    known. The alias and the edition come from an address: they are shown only
    when they are valid.
    """
    if check_alias(alias, 1) is not None:
        return ""
    values = {"alias": alias, "edition": edition}
    if code == DONE_ADDED:
        return gettext("The dependency %(alias)s is added.") % values
    if code == DONE_REMOVED:
        return gettext("The dependency %(alias)s is removed.") % values
    if code == DONE_EDITION and check_edition(edition, 1) is None:
        return (
            gettext(
                "The dependency %(alias)s now follows the edition %(edition)s."
            )
            % values
        )
    return ""


def _find_preferred(choices: Tuple[EditionChoice, ...]) -> Optional[str]:
    """
    The highest major edition that is not followed, else the highest edition
    that is not followed.
    """
    selectable = [choice_ for choice_ in choices if not choice_.is_followed]
    for choice_ in selectable:
        if not choice_.is_draft:
            return choice_.edition
    return selectable[0].edition if len(selectable) > 0 else None


def _get_failure_text(reason: Optional[FailureReason]) -> str:
    if reason is FailureReason.UNREACHABLE:
        return gettext(
            "The server of the projects does not answer. Try again when the "
            "network is back."
        )
    if reason is FailureReason.NO_TOKEN:
        return gettext(
            "No access to the server of the projects is set up: sign in "
            "again, or ask the administrator of the server."
        )
    if reason is FailureReason.AUTHENTICATION:
        return gettext(
            "The server of the projects refused the access. Sign in again."
        )
    if reason is FailureReason.NO_SERVER:
        return gettext("No valid address of the server of the projects is set.")
    return gettext("The edition cannot be written on this computer.")


def _get_project_root(project_config: ProjectConfig) -> str:
    project_root = get_project_root_folder(project_config)
    if project_root is None:
        raise SwitchRefusal(
            HTTP_INTERNAL_ERROR,
            [gettext("The dependencies cannot be managed here.")],
        )
    return project_root


def _get_unknown_text(alias: str) -> str:
    return gettext("The project has no dependency %(alias)s.") % {
        "alias": get_shown_value(alias)
    }


def _get_changed_meanwhile_text(alias: str) -> str:
    return gettext(
        "The dependency %(alias)s was changed meanwhile. Reload the page."
    ) % {"alias": get_shown_value(alias)}


def _get_no_longer_here_text(dependency: Dependency) -> str:
    return gettext(
        "The edition %(edition)s of %(uid)s is no longer on this computer. "
        "Get it again."
    ) % {
        "edition": get_shown_value(dependency.edition),
        "uid": get_shown_value(dependency.document),
    }


def _iterate_references(
    document: SDocDocument, prefix: str
) -> Iterator[LocalReference]:
    """
    The relations and the links of a document whose target begins with the
    prefix, in the order of the nodes.
    """
    if document.config.custom_metadata is not None:
        for entry_ in document.config.custom_metadata.entries:
            for part_ in entry_.parts:
                if isinstance(part_, InlineLink) and part_.link.startswith(
                    prefix
                ):
                    yield LocalReference(
                        document.uid or document.title, part_.link, KIND_LINK
                    )
    for node_, _ in SDocDocumentIterator(document).all_content(
        print_fragments=False
    ):
        if not isinstance(node_, SDocNode):
            continue
        name = node_.reserved_uid
        if name is None:
            name = str(node_.get_display_title())
        for relation_ in node_.relations:
            if not isinstance(
                relation_, (ParentReqReference, ChildReqReference)
            ):
                continue
            if relation_.ref_uid.startswith(prefix):
                yield LocalReference(
                    name, relation_.ref_uid, relation_.ref_type
                )
        for field_ in node_.enumerate_fields():
            for part_ in field_.parts:
                if isinstance(part_, InlineLink) and part_.link.startswith(
                    prefix
                ):
                    yield LocalReference(name, part_.link, KIND_LINK)


def _is_local_target(traceability_index: Any, target_uid: str) -> bool:
    """
    A node or an anchor of a document of the project itself has this UID.
    """
    found = traceability_index.graph_database.get_link_value_weak(
        link_type=GraphLinkType.UID_TO_NODE, lhs_node=target_uid
    )
    if found is None:
        return False
    document = (
        found if isinstance(found, SDocDocument) else found.get_document()
    )
    return (
        document is not None
        and traceability_index.get_external_document(document) is None
    )


def _write_change(
    *,
    project_config: ProjectConfig,
    get_index: Callable[[], Any],
    rebuild: Callable[[], None],
    committer: Optional[GitCommitter],
    project_root: str,
    new_file: DependencyFile,
    message: str,
    followed_alias: Optional[str],
) -> None:
    """
    Write the file, build the index again, bring the reviewed state of the
    links up to date and make one commit of the two files.

    The router of the write routes does the same for the reviewed state after
    a route (baseline_sync); doing it here, before the commit, leaves the
    project clean after the request. followed_alias is the dependency whose
    edition changes: its links are recorded as they are now before the file
    changes. Raises SwitchRefusal; then nothing is changed.
    """
    marks_links = bool(project_config.suspect_links)
    baseline_file = baseline_path(project_config)
    if marks_links and os.path.isfile(baseline_file):
        try:
            Baseline.load(baseline_file)
        except BaselineError as error:
            raise SwitchRefusal(
                HTTP_CONFLICT,
                [
                    gettext(
                        "The reviewed state of the links cannot be read: "
                        "nothing is changed."
                    )
                ],
            ) from error
    dependencies_file = get_dependencies_path(project_root)
    files = [dependencies_file]
    if marks_links:
        files.append(baseline_file)
    before = {path_: read_file_bytes(path_) for path_ in files}
    baseline: Optional[Baseline] = None
    is_baseline_changed = False
    if followed_alias is not None:
        baseline, is_baseline_changed = prepare_baseline(
            project_config, get_index(), baseline_file, followed_alias
        )
    try:
        if baseline is not None and is_baseline_changed:
            baseline.save(baseline_file)
        save_dependencies(project_root, new_file)
    except Exception as error:  # noqa: BLE001
        # Whatever stopped the writing, the files are put back.
        restore_files(before)
        logger.warning("The dependencies were not changed: %s.", error)
        raise SwitchRefusal(
            HTTP_INTERNAL_ERROR,
            [gettext("The change cannot be saved: nothing is changed.")],
        ) from error
    rebuild_or_restore(rebuild, before)
    if marks_links and os.path.isfile(baseline_file):
        try:
            synchronized = Baseline.load(baseline_file)
            if sync_new_links(
                get_index(), synchronized, suspect_fields(project_config)
            ):
                synchronized.save(baseline_file)
        except Exception as error:  # noqa: BLE001
            restore_files(before)
            rebuild_after_restore(rebuild)
            logger.warning("The dependencies were not changed: %s.", error)
            raise SwitchRefusal(
                HTTP_INTERNAL_ERROR,
                [gettext("The change cannot be saved: nothing is changed.")],
            ) from error
    if committer is None:
        return
    changed_files = [
        path_
        for path_ in files
        if path_ == dependencies_file or read_file_bytes(path_) != before[path_]
    ]
    try:
        is_committed = committer.service.commit_paths(
            changed_files, message, committer.author_provider()
        )
    except Exception as error:  # noqa: BLE001
        restore_files(before)
        unstage_files(committer, changed_files)
        rebuild_after_restore(rebuild)
        logger.warning("The dependencies were not committed: %s.", error)
        raise SwitchRefusal(
            HTTP_INTERNAL_ERROR,
            [
                gettext(
                    "The change cannot be recorded in the history of the "
                    "project: nothing is changed."
                )
            ],
        ) from error
    if is_committed and committer.after_commit is not None:
        try:
            committer.after_commit()
        except Exception:
            logger.exception("git: the function after a commit failed.")
