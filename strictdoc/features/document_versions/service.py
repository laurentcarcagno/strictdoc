"""
The versions of a document, the items of a document as they were at a
version tag, and the difference between two versions: the items that were
added, removed or changed.

A version tag has one of two forms (see features/git_config/versioning.py):
<UID of the document>/<edition> (DOC/A1), the editions of one document, and
the old project tag <edition> (A1), read only. A document lists its own
editions first, then the old project tags.

The tags are read by their exact names: the editions of several documents at
once (read_document_editions), the commit of each version tag
(read_version_commits) and the commit of one tag (commit_of_tag). A branch or
another reference with a similar name is never read in place of a tag, and no
name goes to Git.
"""

from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Optional, Sequence

from git import (
    GitCommandError,
    InvalidGitRepositoryError,
    NoSuchPathError,
    Repo,
)

from strictdoc.backend.markdown.reader import SDMarkdownReader
from strictdoc.backend.sdoc.models.node import SDocNode
from strictdoc.backend.sdoc.reader import SDReader
from strictdoc.core.document_iterator import SDocDocumentIterator
from strictdoc.features.git_config.git_service import (
    GitService,
    GitServiceError,
    TagInfo,
)
from strictdoc.features.git_config.versioning import (
    InvalidDocumentPrefix,
    document_prefix,
    edition_of,
    is_project_tag,
    sorted_version_tags,
    split_document_tag,
)


@dataclass(frozen=True)
class ItemSnapshot:
    key: str
    title: str
    fields: Dict[str, str]


@dataclass
class FieldChange:
    name: str
    before: str
    after: str


@dataclass
class ItemChange:
    key: str
    title: str
    changes: List[FieldChange] = field(default_factory=list)


@dataclass
class VersionComparison:
    added: List[ItemSnapshot]
    removed: List[ItemSnapshot]
    changed: List[ItemChange]
    unchanged: int


@dataclass(frozen=True)
class DocumentEdition:
    tag: str
    edition: str
    date: str
    subject: str


@dataclass(frozen=True)
class DocumentVersions:
    # The editions of the document, the latest first.
    editions: List[DocumentEdition]
    # The old project tags, the latest first.
    project_versions: List[TagInfo]


def read_document_versions(
    service: GitService, path: str, document_uid: Optional[str]
) -> DocumentVersions:
    """
    The editions of a document and the old project tags of its repository.
    A document without UID, or with a UID that cannot be a tag prefix, has no
    edition.
    """
    project_versions = service.version_tags_of(path)
    editions_by_prefix = read_document_editions(service, path, [document_uid])
    editions = next(iter(editions_by_prefix.values()), [])
    return DocumentVersions(
        editions=editions, project_versions=project_versions
    )


def read_document_editions(
    service: GitService, path: str, document_uids: Sequence[Optional[str]]
) -> Dict[str, List[DocumentEdition]]:
    """
    The editions of several documents of a repository, read in one pass over
    its tags. The keys are the tag prefixes of the documents (their UIDs), in
    the order of the UIDs and without doubles; a UID that is missing or cannot
    be a prefix is left out. The editions of a prefix come the latest first,
    and the list is empty when the prefix has none.
    """
    prefixes: List[str] = []
    for uid_ in document_uids:
        try:
            prefix = document_prefix(uid_)
        except InvalidDocumentPrefix:
            continue
        if prefix not in prefixes:
            prefixes.append(prefix)
    editions: Dict[str, List[DocumentEdition]] = {
        prefix_: [] for prefix_ in prefixes
    }
    if len(prefixes) == 0:
        return editions
    with _open_repository(service, path) as repo:
        by_name = {tag_.name: tag_ for tag_ in repo.tags}
        for prefix_ in prefixes:
            for name_ in sorted_version_tags(
                by_name.keys(), reverse=True, prefix=prefix_
            ):
                try:
                    commit = by_name[name_].commit
                except ValueError:
                    continue
                editions[prefix_].append(
                    DocumentEdition(
                        tag=name_,
                        edition=edition_of(name_),
                        date=commit.committed_datetime.date().isoformat(),
                        subject=str(commit.summary),
                    )
                )
    return editions


def read_version_commits(service: GitService, path: str) -> Dict[str, str]:
    """
    The hexsha of the commit that each version tag of the repository marks
    (the commit of an annotated tag), by the name of the tag: an edition of
    a document (DOC/A1) or an old project tag (A1). A tag with no commit is
    left out.
    """
    commits: Dict[str, str] = {}
    with _open_repository(service, path) as repo:
        for tag_ in repo.tags:
            name = tag_.name
            if not is_project_tag(name) and split_document_tag(name) is None:
                continue
            try:
                commits[name] = str(tag_.commit.hexsha)
            except ValueError:
                continue
    return commits


def commit_of_tag(service: GitService, path: str, tag: str) -> Optional[str]:
    """
    The hexsha of the commit that a tag of the repository marks (the commit
    of an annotated tag), or None if no tag has exactly this name. A branch or
    another reference with a similar name is not a tag.
    """
    with _open_repository(service, path) as repo:
        for tag_ in repo.tags:
            if tag_.name == tag:
                try:
                    return str(tag_.commit.hexsha)
                except ValueError:
                    return None
    return None


def read_snapshots(
    text: str, markdown: bool = False
) -> Dict[str, ItemSnapshot]:
    """
    The items of a document text by key (the UID, else the MID), in the order
    of the document. An item with neither is not followed. The text is
    parsed on its own, so a document that includes another one shows the
    included items as they are in the working tree of the includer only if
    the parser can read them: the caller shows the error when it cannot.
    """
    document = (
        SDMarkdownReader().read(text, file_path=None)
        if markdown
        else SDReader.read(text)
    )
    snapshots: Dict[str, ItemSnapshot] = {}
    iterator = SDocDocumentIterator(document)
    for node_, _ in iterator.all_content(print_fragments=False):
        if not isinstance(node_, SDocNode):
            continue
        key = node_.reserved_uid
        if key is None and node_.reserved_mid is not None:
            key = node_.reserved_mid.get_string_value()
        if key is None or len(key) == 0:
            continue
        fields: Dict[str, str] = {}
        for field_ in node_.enumerate_fields():
            previous = fields.get(field_.field_name)
            value = field_.get_text_value()
            fields[field_.field_name] = (
                value if previous is None else previous + "\n" + value
            )
        snapshots[key] = ItemSnapshot(
            key=key, title=node_.reserved_title or "", fields=fields
        )
    return snapshots


def compare_snapshots(
    before: Dict[str, ItemSnapshot], after: Dict[str, ItemSnapshot]
) -> VersionComparison:
    added = [item_ for key_, item_ in after.items() if key_ not in before]
    removed = [item_ for key_, item_ in before.items() if key_ not in after]
    changed: List[ItemChange] = []
    unchanged = 0
    for key_, old_ in before.items():
        new_ = after.get(key_)
        if new_ is None:
            continue
        change = ItemChange(key=key_, title=new_.title)
        for name_ in list(old_.fields) + [
            name_ for name_ in new_.fields if name_ not in old_.fields
        ]:
            old_value = old_.fields.get(name_, "")
            new_value = new_.fields.get(name_, "")
            if old_value != new_value:
                change.changes.append(FieldChange(name_, old_value, new_value))
        if len(change.changes) > 0:
            changed.append(change)
        else:
            unchanged += 1
    return VersionComparison(
        added=added, removed=removed, changed=changed, unchanged=unchanged
    )


@contextmanager
def _open_repository(service: GitService, path: str) -> Iterator[Repo]:
    """
    The repository that holds the path, closed at the end. A repository that
    cannot be read ends as a GitServiceError.
    """
    try:
        repo = service.open_repository(path)
        try:
            yield repo
        finally:
            repo.close()
    except (
        InvalidGitRepositoryError,
        NoSuchPathError,
        GitCommandError,
    ) as error:
        raise GitServiceError(str(error)) from error
