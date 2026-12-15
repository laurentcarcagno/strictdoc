"""
The comparison of the published versions, in the desktop application.

The page compares two versions that the team published, or a published
version and the current state of the project, which holds the changes that are
not sent yet. The user picks them in two lists. Without a choice, the page
compares the last version with the current state and shows the result at once.
The pages of the web server ("/diff" and "/diff_result") take Git revisions;
these ones take only the names of the versions (and the current state), and any
other value gets a message in the words of the user, without the value.

The lists offer the editions of each document of the project (DOC/A1, in a
group named after the document, the latest first), then the old versions of
the project (A1), which are only read: nothing in the application continues
them. An edition marks the whole project, like an old version, so the page
always compares two states of the project with the same analysis. Two editions
of two different documents are refused with a message: an edition is compared
with another edition of the same document, with an old version, with the
state before the updates and with the current state. Without any edition, the
lists have no group and stay what they were.

A version is read by the commit of the tag that has exactly its name (the
edition or the old version): a branch or another reference with a similar name
is never read, no name goes to Git, and the page creates, moves and deletes no
reference.

The value "previous" is accepted on the left: it is the state of the project
before the updates that the user has not looked at yet (last_update.py), and
the page offers it in the list when that state is kept and still in the
history of the project. The user finds it by the button "Compare versions" and
by the link "See what changed" of the window "Update the project". The commit
comes from the file of the profile and never from the request: it is in no
page and no message, and no other value reads it. Without a kept state, or
when the project no longer holds it, the page says so in a notice. The
comparison also shows the changes that the user committed since that state.
When its result is shown against the current state, the state is marked as
looked at: the page opens again the same way, and the next update keeps a new
state. An update that comes in while the page is built is not in that page, so
nothing is marked then, and the next comparison shows it.

The files of a version are written in the cache folder of the project, in a
folder named after the commit of the version (see
DesktopGitService.write_version_tree), and read by the analysis of the web
server, with a copy of the configuration of the project for each side. The
current state is a copy of the folder of the project, made in a temporary
folder while the gate of the project is held, so that a save never cuts a file
that the copy reads. The analysis reads the copy, after the gate is given back.
The name "HEAD+" of the web server is accepted on the right as the current
state, and never written in a page.
"""

import html
import logging
import os
import shutil
import tempfile
from copy import deepcopy
from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path
from typing import List, Optional, Sequence, Set, Tuple

from fastapi import APIRouter
from starlette.concurrency import run_in_threadpool
from starlette.responses import HTMLResponse, PlainTextResponse, Response

from strictdoc.core.project_config import ProjectConfig
from strictdoc.features.desktop.git_access import (
    DesktopGitService,
    GitAccess,
    get_business_subject,
)
from strictdoc.features.desktop.last_update import (
    LastUpdate,
    mark_viewed,
    read_last_update,
)
from strictdoc.features.desktop.paths import get_project_cache_dir
from strictdoc.features.desktop.project_gate import get_project_gate
from strictdoc.features.diff_and_changelog.change_generator import (
    ChangeGenerator,
)
from strictdoc.features.diff_and_changelog.diff_screen_results_view_object import (
    DiffScreenResultsViewObject,
)
from strictdoc.features.diff_and_changelog.diff_screen_view_object import (
    DiffScreenViewObject,
)
from strictdoc.features.document_versions.service import (
    DocumentEdition,
    read_document_editions,
)
from strictdoc.features.git_config.git_service import GitServiceError, TagInfo
from strictdoc.features.git_config.setup import find_project_root
from strictdoc.features.git_config.versioning import split_document_tag
from strictdoc.features.i18n.i18n import gettext
from strictdoc.server.project_context import ProjectContext

logger = logging.getLogger(__name__)

# The value of the current state in a form and in an address.
CURRENT_STATE = "current"

# The value of the state before the updates, on the left of a form and in an
# address.
PREVIOUS_STATE = "previous"

# The name that the web server gives to the current state. The application
# accepts it on the right, and never shows it.
WEB_SERVER_CURRENT_STATE = "HEAD+"

HTTP_UNPROCESSABLE_ENTITY = 422
HTTP_SERVICE_UNAVAILABLE = 503

COMPARISON_FOLDER_NAME = "comparison"

TABS = ("diff", "changelog")

_FRAME_ID = "diff_result"

_COPY_FOLDER_PREFIX = "strictdoc-comparison-"


class PreviousState(Enum):
    """What the application can offer for the value "previous"."""

    # No update is kept on this computer for the project.
    NOT_RETAINED = "not_retained"
    # An update is kept, and the project no longer holds its state.
    GONE = "gone"
    # The state before the updates is kept and in the history of the project.
    AVAILABLE = "available"


@dataclass(frozen=True)
class ComparisonChoice:
    """
    One entry of a list of the form: its value and the text of the user, and
    the group that the entry is shown in ("" for no group).
    """

    value: str
    label: str
    group: str = ""


@dataclass(frozen=True)
class DocumentChoices:
    """
    The editions of a document that the project holds, the latest first.
    """

    uid: str
    title: str
    editions: List[DocumentEdition]


@dataclass(frozen=True)
class ComparisonVersions:
    """
    The versions that the page offers: the editions of the documents (only
    the documents that have one, in the order of the project), and the old
    versions of the project, the latest first.
    """

    documents: List[DocumentChoices]
    project_versions: List[TagInfo]

    def get_names(self) -> List[str]:
        """
        The names of the versions: the editions document by document, then the
        old versions. The first one is the version of the default choice.
        """
        return [
            *[
                edition_.tag
                for document_ in self.documents
                for edition_ in document_.editions
            ],
            *[version_.name for version_ in self.project_versions],
        ]


@dataclass(frozen=True)
class ComparisonSelection:
    """
    What a request asks for, checked against the published versions. The
    values are "" when there is nothing to compare: with an error message,
    or with a notice (no version is published yet). A selection that is
    unavailable has an error message too, but the fault is not the one of the
    user: the versions of the project cannot be read.
    """

    left_revision: str
    right_revision: str
    error_message: Optional[str] = None
    notice: Optional[str] = None
    is_unavailable: bool = False

    def has_results(self) -> bool:
        return (
            self.error_message is None
            and self.notice is None
            and self.left_revision != ""
            and self.right_revision != ""
        )

    def get_status_code(self) -> int:
        if self.is_unavailable:
            return HTTP_SERVICE_UNAVAILABLE
        if self.error_message is not None:
            return HTTP_UNPROCESSABLE_ENTITY
        return 200


class ComparisonScreenViewObject(DiffScreenViewObject):
    """
    The page of the comparison with the lists of the form. The shared view
    object has the two text fields of the web server only.
    """

    def __init__(
        self,
        *,
        project_config: ProjectConfig,
        selection: ComparisonSelection,
        tab: str,
        left_choices: List[ComparisonChoice],
        right_choices: List[ComparisonChoice],
    ) -> None:
        super().__init__(
            project_config=project_config,
            results=selection.has_results(),
            left_revision=selection.left_revision,
            right_revision=selection.right_revision,
            error_message=selection.error_message,
            tab=tab,
        )
        self.notice: Optional[str] = selection.notice
        self.left_choices: List[ComparisonChoice] = left_choices
        self.right_choices: List[ComparisonChoice] = right_choices


class ComparisonError(Exception):
    """A comparison that cannot be made, with the text for the user."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message: str = message


def select_versions(
    left_revision: Optional[str],
    right_revision: Optional[str],
    version_names: Optional[List[str]],
    previous_state: PreviousState = PreviousState.NOT_RETAINED,
) -> ComparisonSelection:
    """
    Check the values of an address against the names of the published
    versions, the latest first, or None when they cannot be read. With no
    value, the latest version is on the left and the current state on the
    right. The current state is only accepted on the right. Without a version,
    a request with no left side gets the notice that none is published. The
    error message never holds the value.

    The value "previous" is accepted on the left only, and only when the
    state before the updates is available: then a right side with no value
    is the current state. When that state is not kept, or no longer in the
    history, the answer is a notice. "previous" on the right is refused like
    any value that is not a version.

    The names are the editions of the documents (DOC/A1) and the old versions
    (A1). Two editions of two different documents are refused with a message.
    """
    if version_names is None:
        return ComparisonSelection(
            "",
            "",
            error_message=gettext(
                "The versions of the project cannot be read."
            ),
            is_unavailable=True,
        )
    left = left_revision if left_revision is not None else ""
    right = right_revision if right_revision is not None else ""
    if right == WEB_SERVER_CURRENT_STATE:
        right = CURRENT_STATE
    if right == PREVIOUS_STATE:
        return ComparisonSelection(
            left if left in version_names else "",
            "",
            error_message=_get_choice_error_text(),
        )
    if left == PREVIOUS_STATE:
        return _select_previous(right, version_names, previous_state)
    if left == "" and len(version_names) == 0:
        return ComparisonSelection(
            "",
            "",
            notice=gettext(
                "No version has been published yet. Publish a version, "
                "then compare it with the current state."
            ),
        )
    if left == "" and right == "":
        return ComparisonSelection(version_names[0], CURRENT_STATE)
    is_left_valid = left in version_names
    is_right_valid = right == CURRENT_STATE or right in version_names
    if is_left_valid and is_right_valid:
        if _are_editions_of_two_documents(left, right):
            return ComparisonSelection(
                left,
                right,
                error_message=gettext(
                    "Choose two versions of the same document."
                ),
            )
        return ComparisonSelection(left, right)
    return ComparisonSelection(
        left if is_left_valid else "",
        right if is_right_valid else "",
        error_message=_get_choice_error_text(),
    )


def create_comparison_routes(
    project_config: ProjectConfig,
    context: ProjectContext,
    git_access: GitAccess,
) -> APIRouter:
    """
    The routes "/diff" and "/diff_result" of a project of the application, with
    the paths and the parameters of the web server. The pages are rendered
    with the templates of the project (the words of the application), and the
    versions are the ones of the project folder.
    """
    router = APIRouter()
    input_path = (
        project_config.input_paths[0]
        if project_config.input_paths is not None
        else None
    )
    root = find_project_root(input_path) if input_path is not None else None
    service = DesktopGitService(root, git_access) if root is not None else None

    @router.get("/diff")
    def get_comparison(
        left_revision: Optional[str] = None,
        right_revision: Optional[str] = None,
        tab: Optional[str] = None,
    ) -> Response:
        if tab is not None and tab not in TABS:
            return PlainTextResponse(
                _get_unknown_tab_text(), status_code=HTTP_UNPROCESSABLE_ENTITY
            )
        versions = _read_versions(service, input_path, _get_documents(context))
        previous_state, previous = _read_previous(service, input_path)
        selection = select_versions(
            left_revision,
            right_revision,
            _get_version_names(versions),
            previous_state,
        )
        left_choices, right_choices = _get_choices(versions, previous)
        view_object = ComparisonScreenViewObject(
            project_config=project_config,
            selection=selection,
            tab=tab if tab is not None else TABS[0],
            left_choices=left_choices,
            right_choices=right_choices,
        )
        output = view_object.render_screen(context.env())
        return HTMLResponse(
            content=output, status_code=selection.get_status_code()
        )

    @router.get("/diff_result")
    async def get_comparison_result(
        left_revision: Optional[str] = None,
        right_revision: Optional[str] = None,
        tab: Optional[str] = None,
    ) -> Response:
        if tab is not None and tab not in TABS:
            return _create_frame(
                _get_unknown_tab_text(), HTTP_UNPROCESSABLE_ENTITY
            )
        documents = await run_in_threadpool(_get_documents, context)
        versions = await run_in_threadpool(
            _read_versions, service, input_path, documents
        )
        previous_state, previous = await run_in_threadpool(
            _read_previous, service, input_path
        )
        selection = select_versions(
            left_revision,
            right_revision,
            _get_version_names(versions),
            previous_state,
        )
        if selection.error_message is not None:
            return _create_frame(
                selection.error_message, selection.get_status_code()
            )
        if not selection.has_results() or service is None:
            # The page tells that no version is published.
            return _create_frame(None, 200)
        try:
            output, copied_head = await _compare(
                project_config,
                context,
                service,
                selection,
                tab if tab is not None else TABS[0],
                previous,
            )
        except ComparisonError as error:
            return _create_frame(error.message, HTTP_UNPROCESSABLE_ENTITY)
        if (
            previous is not None
            and selection.left_revision == PREVIOUS_STATE
            and selection.right_revision == CURRENT_STATE
        ):
            await run_in_threadpool(
                _mark_viewed, service, input_path, previous, copied_head
            )
        return HTMLResponse(content=output)

    return router


def _read_versions(
    service: Optional[DesktopGitService],
    input_path: Optional[str],
    documents: Sequence[Tuple[str, str]],
) -> Optional[ComparisonVersions]:
    """
    The versions of the project that the page offers: the editions of the
    documents (the UID and the title of each one is given), and the old
    versions, or None when they cannot be read (the folder is not in a
    repository, or the repository does not answer). The subjects are in words
    of work.
    """
    if service is None or input_path is None:
        return None
    try:
        project_versions = service.version_tags_of(input_path)
        editions_by_uid = read_document_editions(
            service, input_path, [uid_ for (uid_, _) in documents]
        )
    except (GitServiceError, OSError) as error:
        logger.warning("The versions of the project cannot be read: %s", error)
        return None
    document_choices: List[DocumentChoices] = []
    seen_uids: Set[str] = set()
    for uid_, title_ in documents:
        editions = editions_by_uid.get(uid_, [])
        if uid_ in seen_uids or len(editions) == 0:
            continue
        seen_uids.add(uid_)
        document_choices.append(
            DocumentChoices(
                uid=uid_,
                title=title_,
                editions=[
                    replace(
                        edition_,
                        subject=get_business_subject(edition_.subject),
                    )
                    for edition_ in editions
                ],
            )
        )
    return ComparisonVersions(
        documents=document_choices, project_versions=project_versions
    )


def _get_documents(context: ProjectContext) -> List[Tuple[str, str]]:
    """
    The UID and the title of the documents of the project that have a UID, in
    the order of the project. A document that another one includes is left
    out: it is part of the document that includes it.
    """
    traceability_index = context.export_action.traceability_index
    documents: List[Tuple[str, str]] = []
    for document_ in traceability_index.document_tree.document_list:
        uid = document_.reserved_uid
        if document_.document_is_included() or uid is None or len(uid) == 0:
            continue
        documents.append((uid, document_.title))
    return documents


def _read_previous(
    service: Optional[DesktopGitService], input_path: Optional[str]
) -> Tuple[PreviousState, Optional[LastUpdate]]:
    """
    The state before the updates, as the file of the profile keeps it, and
    whether the project still holds it. The record is given only when the
    state is available.
    """
    if service is None or input_path is None:
        return PreviousState.NOT_RETAINED, None
    record = read_last_update(service.project_root)
    if record is None:
        return PreviousState.NOT_RETAINED, None
    try:
        is_in_history = service.is_in_history(input_path, record.commit)
    except (GitServiceError, OSError) as error:
        logger.warning(
            "The kept state of the project cannot be read: %s", error
        )
        return PreviousState.GONE, None
    if not is_in_history:
        logger.info("The state before the updates is not in the history.")
        return PreviousState.GONE, None
    return PreviousState.AVAILABLE, record


def _select_previous(
    right: str,
    version_names: List[str],
    previous_state: PreviousState,
) -> ComparisonSelection:
    """The selection of a request whose left side is "previous"."""
    if previous_state is PreviousState.NOT_RETAINED:
        return ComparisonSelection(
            "",
            "",
            notice=gettext(
                "No update of the project is recorded on this computer "
                "yet. Come back after the next update to see what it "
                "brought."
            ),
        )
    if previous_state is PreviousState.GONE:
        return ComparisonSelection(
            "",
            "",
            notice=gettext(
                "The project as you last saw it is no longer on this "
                "computer. Come back after the next update."
            ),
        )
    side = right if right != "" else CURRENT_STATE
    if side == CURRENT_STATE or side in version_names:
        return ComparisonSelection(PREVIOUS_STATE, side)
    return ComparisonSelection(
        PREVIOUS_STATE, "", error_message=_get_choice_error_text()
    )


def _get_choice_error_text() -> str:
    return gettext(
        "Choose published versions of the project: a version on the "
        "left, and a version or the current state on the right."
    )


def _get_version_names(
    versions: Optional[ComparisonVersions],
) -> Optional[List[str]]:
    if versions is None:
        return None
    return versions.get_names()


def _are_editions_of_two_documents(left: str, right: str) -> bool:
    """
    Both names are editions, and the editions are not of one document.
    """
    left_parts = split_document_tag(left)
    right_parts = split_document_tag(right)
    return (
        left_parts is not None
        and right_parts is not None
        and left_parts[0] != right_parts[0]
    )


def _get_choices(
    versions: Optional[ComparisonVersions], previous: Optional[LastUpdate]
) -> Tuple[List[ComparisonChoice], List[ComparisonChoice]]:
    """
    The lists of the form. On the left, the state before the updates (when it
    is available), then the editions and the old versions; on the right, the
    current state in place of the state before the updates. The editions are
    in a group for each document. The old versions are in a group too, but
    only when a document has an edition: without edition, no entry has a
    group.
    """
    documents = versions.documents if versions is not None else []
    project_versions = versions.project_versions if versions is not None else []
    old_group = (
        gettext("Versions of the project (old)") if len(documents) > 0 else ""
    )
    versions_choices = [
        *[
            ComparisonChoice(
                edition_.tag,
                _get_edition_label(edition_),
                group=f"{document_.title} ({document_.uid})",
            )
            for document_ in documents
            for edition_ in document_.editions
        ],
        *[
            ComparisonChoice(
                tag_.name, _get_version_label(tag_), group=old_group
            )
            for tag_ in project_versions
        ],
    ]
    left_choices = (
        [
            ComparisonChoice(PREVIOUS_STATE, _get_previous_text(previous)),
            *versions_choices,
        ]
        if previous is not None
        else versions_choices
    )
    right_choices = [
        ComparisonChoice(CURRENT_STATE, _get_current_state_text()),
        *versions_choices,
    ]
    return left_choices, right_choices


async def _compare(
    project_config: ProjectConfig,
    context: ProjectContext,
    service: DesktopGitService,
    selection: ComparisonSelection,
    tab: str,
    previous: Optional[LastUpdate],
) -> Tuple[str, Optional[str]]:
    """
    The frame of the result: the two sides, the analysis, then the template of
    the tab, and the commit that the project was at when the current state was
    copied (None when the right side is a version, or when Git cannot say). A
    failure of Git or of the analysis ends as a ComparisonError.

    The gate of the project is held to copy the current state, and never while
    the analysis runs. The side of a version never takes it: the trees of the
    versions are not the files of the project.
    """
    assert project_config.input_paths is not None
    project_folder = project_config.input_paths[0]
    is_current_state = selection.right_revision == CURRENT_STATE
    lhs_folder, rhs_version_folder = await run_in_threadpool(
        _write_version_trees,
        service,
        project_folder,
        selection.left_revision,
        None if is_current_state else selection.right_revision,
        previous,
    )
    copy_folder: Optional[str] = None
    copied_head: Optional[str] = None
    try:
        if is_current_state:
            copy_folder = tempfile.mkdtemp(prefix=_COPY_FOLDER_PREFIX)
            rhs_folder, copied_head = await _copy_current_state(
                service, project_folder, copy_folder
            )
        else:
            assert rhs_version_folder is not None
            rhs_folder = rhs_version_folder
        output: str = await run_in_threadpool(
            _render_comparison,
            project_config,
            context,
            selection,
            lhs_folder,
            rhs_folder,
            tab,
            previous,
        )
        return output, copied_head
    finally:
        if copy_folder is not None:
            shutil.rmtree(copy_folder, ignore_errors=True)


async def _copy_current_state(
    service: DesktopGitService, project_folder: str, copy_folder: str
) -> Tuple[str, Optional[str]]:
    """
    Copy the folder of the project in the temporary folder, and give the
    folder of the copy with the commit that the project is at while the gate
    is held. The gate of the project is taken by a wait that looks at it, so
    that no thread of the server waits for a save to end.
    """
    # The copy has the name of the folder of the project: the analysis names
    # the documents with it.
    name = os.path.basename(os.path.normpath(project_folder))
    destination = os.path.join(copy_folder, name if name != "" else "project")
    gate = get_project_gate(service.project_root)
    await gate.acquire_by_polling()
    try:
        await run_in_threadpool(_copy_folder, project_folder, destination)
        head = await run_in_threadpool(
            _read_head_or_none, service, project_folder
        )
    finally:
        gate.release()
    return destination, head


def _read_head_or_none(
    service: DesktopGitService, project_folder: str
) -> Optional[str]:
    """The commit that the project is at, None when Git cannot say."""
    try:
        return service.read_head(project_folder)
    except Exception as error:  # noqa: BLE001
        # Whatever Git or the disk say, the comparison goes on without it.
        logger.warning("The commit of the project cannot be read: %s", error)
        return None


def _mark_viewed(
    service: DesktopGitService,
    input_path: Optional[str],
    previous: LastUpdate,
    copied_head: Optional[str],
) -> None:
    """
    Mark the kept state as looked at, only when no update came in while the
    page was built: the commit of the project is the one of the copy that the
    page shows. An update that came in is shown by the next comparison.
    """

    def is_head_unchanged() -> bool:
        if copied_head is None or input_path is None:
            return False
        return _read_head_or_none(service, input_path) == copied_head

    mark_viewed(
        service.project_root,
        previous.commit,
        is_head_unchanged=is_head_unchanged,
    )


def _copy_folder(source: str, destination: str) -> None:
    try:
        shutil.copytree(
            source,
            destination,
            symlinks=True,
            ignore=shutil.ignore_patterns(".git"),
            ignore_dangling_symlinks=True,
        )
    except OSError:
        logger.exception("The files of the project cannot be copied.")
        raise ComparisonError(
            gettext("The files of the current state cannot be read.")
        ) from None


def _render_comparison(
    project_config: ProjectConfig,
    context: ProjectContext,
    selection: ComparisonSelection,
    lhs_folder: str,
    rhs_folder: str,
    tab: str,
    previous: Optional[LastUpdate],
) -> str:
    """The analysis of the two folders, then the template of the tab."""
    is_current_state = selection.right_revision == CURRENT_STATE
    lhs_project_config = deepcopy(project_config)
    lhs_project_config.input_paths = [lhs_folder]
    rhs_project_config = deepcopy(project_config)
    rhs_project_config.input_paths = [rhs_folder]
    try:
        change_container = ChangeGenerator.generate(
            lhs_project_config=lhs_project_config,
            rhs_project_config=rhs_project_config,
        )
        assert change_container.traceability_index_lhs.document_tree is not None
        assert change_container.traceability_index_rhs.document_tree is not None
        view_object = DiffScreenResultsViewObject(
            project_config=project_config,
            change_container=change_container,
            document_tree_lhs=change_container.traceability_index_lhs.document_tree,
            document_tree_rhs=change_container.traceability_index_rhs.document_tree,
            documents_iterator_lhs=change_container.documents_iterator_lhs,
            documents_iterator_rhs=change_container.documents_iterator_rhs,
            left_revision=(
                _get_previous_text(previous)
                if previous is not None
                and selection.left_revision == PREVIOUS_STATE
                else _get_version_text(selection.left_revision)
            ),
            right_revision=(
                _get_current_state_text()
                if is_current_state
                else _get_version_text(selection.right_revision)
            ),
            lhs_stats=change_container.lhs_stats,
            rhs_stats=change_container.rhs_stats,
            change_stats=change_container.change_stats,
            traceability_index_lhs=change_container.traceability_index_lhs,
            traceability_index_rhs=change_container.traceability_index_rhs,
            tab=tab,
        )
        template = context.env().get_template(
            f"features/diff_and_changelog/frame_{tab}_result.jinja"
        )
        return str(template.render(view_object=view_object))
    except (Exception, SystemExit):
        # The cause is for the log: the user reads a text of work.
        logger.exception("The comparison of the versions failed.")
        raise ComparisonError(
            gettext(
                "The comparison could not be made: a document of one of the "
                "two sides cannot be read."
            )
        ) from None


def _write_version_trees(
    service: DesktopGitService,
    project_folder: str,
    left_version: str,
    right_version: Optional[str],
    previous: Optional[LastUpdate],
) -> Tuple[str, Optional[str]]:
    """
    The folders of the projects of the versions, after the trees that no
    version needs any more are removed (the tree of the state before the
    updates stays). The right side is None for the current state. The left
    side is the state before the updates when it is "previous".
    """
    cache_folder = (
        get_project_cache_dir(project_folder) / COMPARISON_FOLDER_NAME
    )
    try:
        service.remove_stale_version_trees(
            project_folder,
            cache_folder,
            kept_commits=(previous.commit,) if previous is not None else (),
        )
    except (GitServiceError, OSError) as error:
        # A cache that stays larger does not stop a comparison.
        logger.warning("The old versions cannot be removed: %s", error)
    if left_version == PREVIOUS_STATE:
        lhs_folder = _write_previous_tree(
            service, project_folder, cache_folder, previous
        )
    else:
        lhs_folder = _write_version_tree(
            service, project_folder, cache_folder, left_version
        )
    rhs_folder = (
        _write_version_tree(
            service, project_folder, cache_folder, right_version
        )
        if right_version is not None
        else None
    )
    return lhs_folder, rhs_folder


def _write_version_tree(
    service: DesktopGitService,
    project_folder: str,
    cache_folder: Path,
    version: str,
) -> str:
    try:
        return service.write_version_tree(project_folder, version, cache_folder)
    except GitServiceError as error:
        logger.warning("The files of a version cannot be read: %s", error)
        raise ComparisonError(
            gettext("%(version)s: its files cannot be read.")
            % {"version": _get_version_text(version)}
        ) from None


def _write_previous_tree(
    service: DesktopGitService,
    project_folder: str,
    cache_folder: Path,
    previous: Optional[LastUpdate],
) -> str:
    """The folder of the state before the updates, without its commit."""
    try:
        if previous is None:
            raise GitServiceError("read failed: no state is kept.")
        return service.write_commit_tree(
            project_folder, previous.commit, cache_folder
        )
    except GitServiceError as error:
        logger.warning("The files of the kept state cannot be read: %s", error)
        raise ComparisonError(
            gettext("The project as you last saw it cannot be read.")
        ) from None


def _create_frame(message: Optional[str], status_code: int) -> Response:
    """The frame of the result: empty, or with a text of the user."""
    text = (
        f'<div class="sdoc-form-error" data-testid="diff-screen-error">'
        f"{html.escape(message)}</div>"
        if message is not None
        else ""
    )
    return HTMLResponse(
        content=f'<turbo-frame id="{_FRAME_ID}">{text}</turbo-frame>',
        status_code=status_code,
    )


def _get_version_label(tag: TagInfo) -> str:
    """The text of a version in a list: its name, its date and its subject."""
    label = f"{_get_version_text(tag.name)} ({tag.date})"
    if tag.subject != "":
        label += f" - {tag.subject}"
    return label


def _get_edition_label(edition: DocumentEdition) -> str:
    """
    The text of an edition in a list: its name, its date and its subject.
    """
    label = f"{_get_version_text(edition.edition)} ({edition.date})"
    if edition.subject != "":
        label += f" - {edition.subject}"
    return label


def _get_version_text(version: str) -> str:
    """
    The name of a version in words of the user: "Version A1 of DOC" for an
    edition (DOC/A1), "Version A1" for an old version.
    """
    parts = split_document_tag(version)
    if parts is not None:
        return gettext("Version %(version)s of %(document)s") % {
            "version": parts[1].name,
            "document": parts[0],
        }
    return gettext("Version %(version)s") % {"version": version}


def _get_previous_text(record: LastUpdate) -> str:
    # The date is the one of the first update that the user has not looked at.
    return gettext("Since you last looked (%(date)s)") % {
        "date": record.get_date_text()
    }


def _get_current_state_text() -> str:
    return gettext("Current state")


def _get_unknown_tab_text() -> str:
    return gettext("This tab does not exist.")
