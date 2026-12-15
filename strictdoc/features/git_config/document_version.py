"""
The version of a document that the page header shows: the edition of the
latest document tag (DOC/A1, DOC/A2, ... see versioning.py) of the git
repository that holds the document file, else the latest project tag (A1,
A2, A, B1...) of that repository.

The module also tells what publishing a version of a document would create
(PublicationPlan) and why a document cannot be published. The web
(git_config/router.py) and the desktop application
(desktop/project_publish.py) share these functions.
"""

import os
from dataclasses import dataclass
from typing import TYPE_CHECKING, List, Optional, Sequence, Tuple

from git import GitError, InvalidGitRepositoryError, NoSuchPathError, Repo

from strictdoc.backend.sdoc.models.document import SDocDocument
from strictdoc.features.git_config.versioning import (
    REASON_MISSING,
    InvalidDocumentPrefix,
    NoMajorVersionToTag,
    document_prefix,
    edition_of,
    latest_valid_tag,
    next_intermediate_tag,
    next_major_tag,
    prefix_conflict,
)
from strictdoc.features.i18n.i18n import gettext
from strictdoc.helpers.mid import MID

if TYPE_CHECKING:
    from strictdoc.core.traceability_index import TraceabilityIndex


@dataclass(frozen=True)
class LatestVersion:
    """
    The latest version of a document, and the commit that marks it.
    """

    # The full name of the tag: DOC/B1 for an edition, B1 for an old project
    # tag.
    tag: str
    # The edition, without the prefix: B1.
    edition: str
    is_document_edition: bool
    # The hexsha of the commit of the tag with exactly this name, None when
    # the tag has no commit or Git cannot read it.
    commit: Optional[str]


def find_latest_version(
    path: str, document_uid: Optional[str] = None
) -> Optional[LatestVersion]:
    """
    The latest version of the document in the file: its latest edition when
    the UID gives a valid prefix and the repository has an edition of it.
    Otherwise the latest project tag of the repository, or None when the file
    is in no repository or the repository has no such tag. A UID that cannot
    be a prefix reads the project tags, as does a call without UID. The tags
    are read by their exact names: a reference with a similar name never
    stands for a tag.
    """
    folder = os.path.dirname(os.path.abspath(path))
    try:
        repo = Repo(folder, search_parent_directories=True)
    except (InvalidGitRepositoryError, NoSuchPathError, OSError):
        return None
    try:
        tags_by_name = {tag_.name: tag_ for tag_ in repo.tags}
        tag_names: List[str] = list(tags_by_name)
        name = ""
        is_document_edition = False
        if document_uid is not None:
            prefix: Optional[str]
            try:
                prefix = document_prefix(document_uid)
            except InvalidDocumentPrefix:
                prefix = None
            if prefix is not None:
                name = latest_valid_tag(tag_names, prefix=prefix)
                is_document_edition = len(name) > 0
        if not is_document_edition:
            name = latest_valid_tag(tag_names)
        if len(name) == 0:
            return None
        commit: Optional[str] = None
        try:
            commit = str(tags_by_name[name].commit.hexsha)
        except (ValueError, GitError, OSError):
            # The tag marks no commit, or Git cannot read it. The header
            # still shows the version; the comparison reports the files.
            commit = None
    finally:
        repo.close()
    return LatestVersion(
        tag=name,
        edition=edition_of(name),
        is_document_edition=is_document_edition,
        commit=commit,
    )


def latest_version_of_file(
    path: str, document_uid: Optional[str] = None
) -> Optional[str]:
    """
    The version of the document in the file: the edition (B1, without the
    prefix) of its latest document tag, else the latest project tag, or None
    (see find_latest_version).
    """
    version = find_latest_version(path, document_uid)
    return version.edition if version is not None else None


@dataclass(frozen=True)
class PublicationPlan:
    """
    What can be published now for a document, or why nothing can. The names
    are editions (A1, A), without the identifier of the document.
    """

    # "" when a version can be published.
    refusal: str = ""
    latest: str = ""
    next_draft: str = ""
    # "" when there is no draft to freeze yet.
    next_major: str = ""


def find_publishable_document(
    traceability_index: "TraceabilityIndex", document_mid: str
) -> Optional[SDocDocument]:
    """The document that a publication aims at, or None."""
    if len(document_mid) == 0:
        return None
    try:
        node = traceability_index.get_node_by_mid_weak(MID(document_mid))
    except (KeyError, ValueError):
        return None
    if not isinstance(node, SDocDocument) or node.document_is_included():
        return None
    return node


def get_document_prefix(
    document: SDocDocument, documents: Sequence[SDocDocument]
) -> Tuple[str, str]:
    """
    The prefix of the names of a document (its UID) and "", or "" and the text
    that says why the document cannot be published: it has no UID, its UID
    cannot be in a name, or another document has the same one (the case does
    not count, as a disk may not keep it). It does not read the server.
    """
    uid = document.reserved_uid
    try:
        prefix = document_prefix(uid)
    except InvalidDocumentPrefix as error:
        if error.reason == REASON_MISSING:
            return "", get_missing_uid_refusal()
        return "", get_uid_characters_refusal(uid if uid is not None else "")
    for other_ in documents:
        other_uid = other_.reserved_uid
        if (
            other_ is not document
            and other_uid is not None
            and other_uid.casefold() == prefix.casefold()
        ):
            return "", get_duplicate_uid_refusal(prefix)
    return prefix, ""


def plan_document(tags: Sequence[str], prefix: str) -> PublicationPlan:
    """
    The editions of the document that the names of the server give: the latest
    one and the next ones, or the refusal when the identifier clashes with a
    name that the server has.
    """
    conflict = prefix_conflict(prefix, tags)
    if conflict is not None:
        return PublicationPlan(get_conflict_refusal(prefix, conflict))
    try:
        next_major = _get_edition(next_major_tag(tags, prefix=prefix))
    except NoMajorVersionToTag:
        next_major = ""
    return PublicationPlan(
        latest=_get_edition(latest_valid_tag(tags, prefix=prefix)),
        next_draft=_get_edition(next_intermediate_tag(tags, prefix=prefix)),
        next_major=next_major,
    )


def get_missing_uid_refusal() -> str:
    return gettext(
        "This document has no identifier (UID). An administrator gives it one "
        "in the options of the document; then publish it."
    )


def get_uid_characters_refusal(uid: str) -> str:
    return gettext(
        "The identifier %(uid)s cannot name a version: use only letters "
        "without accents, digits, dots, dashes and underscores, and begin "
        "with a letter or a digit."
    ) % {"uid": uid}


def get_duplicate_uid_refusal(uid: str) -> str:
    return gettext(
        "Another document of the project has the identifier %(uid)s. Give "
        "each document its own identifier, then publish."
    ) % {"uid": uid}


def get_conflict_refusal(uid: str, name: str) -> str:
    return gettext(
        "The identifier %(uid)s is too close to the existing version "
        "%(name)s. Change the identifier of the document, then publish."
    ) % {"uid": uid, "name": name}


def get_not_allowed_refusal() -> str:
    return gettext(
        "Only a publisher of the project, or an author that the document "
        "names as owner, publishes this document."
    )


def get_choose_document_refusal() -> str:
    return gettext("Choose the document to publish.")


def _get_edition(name: str) -> str:
    """The edition of a name of a version, "" for no name."""
    return edition_of(name) if name != "" else ""
