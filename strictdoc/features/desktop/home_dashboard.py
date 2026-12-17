"""
The summary of the projects on the home screen of the desktop application.

For every project whose folder the application keeps, open or closed, one row
tells: the changes that are not sent, the choice between two versions that
waits, the latest edition, the new editions of the dependencies and the open
comments. Nothing is started and nothing reaches the network: the summary is
read on the disk and in memory.

Where each value comes from:

- The changes that are not sent: the state of the queue of the sending, which
  reads every folder of the settings at the launch and after each commit.
- The choice that waits: the marker of an unfinished merge in the folder of
  Git, a simple stat.
- The latest edition: the tags of the clone, the ones of the last update.
- The new editions of the dependencies: the file of the dependencies of the
  clone, then the file of the new editions that the application keeps in the
  cache of the project, filtered like the banner of the project does.
- The open comments: the text of the .sdoc and .md files, cut in blocks
  without the parser of the documents.

A value that is absent or cannot be read is unknown, for that project only: a
folder that is gone gives a row without values, a failed reading leaves the
other values alone. The summary never raises.

The comments of a file are read again only when the date or the size of the
file changed, the latest edition only when the tags changed. The caches keep
the folders of the last reading and no other. One reading at a time: a second
one waits and finds the caches filled.
"""

import logging
import os
import stat
import threading
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Tuple, TypeVar

from git import GitError

from strictdoc.features.dependencies.dependency_file import load_dependencies
from strictdoc.features.dependencies.locations import (
    find_edition_folder,
    get_dependency_cache_root,
)
from strictdoc.features.dependencies.update_state import (
    EditionUpdate,
    read_edition_updates,
)
from strictdoc.features.desktop.git_access import (
    DesktopGitService,
    GitAccess,
)
from strictdoc.features.desktop.paths import get_project_output_dir
from strictdoc.features.desktop.project_status import (
    ProjectStatus,
    get_state_text,
)
from strictdoc.features.document_versions.service import (
    read_document_editions,
    read_version_commits,
)
from strictdoc.features.git_config.git_service import GitServiceError
from strictdoc.features.git_config.versioning import (
    latest_valid_tag,
    split_document_tag,
)
from strictdoc.features.git_sync.blocks import (
    split_blocks,
    split_comments,
    split_markdown_blocks,
)
from strictdoc.helpers.file_system import file_open_read_bytes

logger = logging.getLogger(__name__)

# The most documents that the count of the comments reads in one project, and
# the largest file that it reads. Past them, the count is incomplete.
MAXIMUM_DOCUMENT_FILES = 2000
MAXIMUM_DOCUMENT_BYTES = 16 * 1024 * 1024

# How long a reading waits for the one that runs, in seconds. Past it, the
# values of the projects are unknown: the summary never waits without end.
LOCK_TIMEOUT_SECONDS = 5.0

_GIT_FOLDER_NAME = ".git"
_DOCUMENT_SUFFIXES = (".sdoc", ".md")
_MARKDOWN_SUFFIX = ".md"
_IGNORED_FOLDER_NAMES = ("__pycache__",)

_T = TypeVar("_T")
# The date and the size of a file.
_FileStamp = Tuple[int, int]
# The state of the tags of a clone: the packed references, then each loose tag
# with its path, date and size.
_TagState = Tuple[Optional[_FileStamp], Tuple[Tuple[str, int, int], ...]]


@dataclass(frozen=True)
class DashboardProject:
    identifier: str
    title: str
    folder: str
    is_open: bool


@dataclass(frozen=True)
class LatestEdition:
    # The edition of a document (DOC/B) or an old project tag (A).
    name: str
    # The day of the edition, "" for an old project tag.
    date: str
    is_project_version: bool
    # The latest edition of each other document, sorted.
    others: Tuple[str, ...]


@dataclass(frozen=True)
class OpenComments:
    count: int
    # False when a file could not be read or the limits were reached.
    is_complete: bool


@dataclass(frozen=True)
class DependencyNews:
    updates: Tuple[EditionUpdate, ...]
    # The errors of an invalid file of the dependencies, in the language of the
    # application.
    errors: Tuple[str, ...]


@dataclass(frozen=True)
class DashboardRow:
    project: DashboardProject
    is_folder_present: bool
    unsent_count: int
    unsent_text: str
    # None when the choice cannot be read.
    is_choice_waiting: Optional[bool]
    latest_edition: Optional[LatestEdition]
    # False when the tags cannot be read: the edition is unknown.
    is_edition_known: bool
    # None when the dependencies cannot be read.
    dependencies: Optional[DependencyNews]
    # None when the comments cannot be read.
    open_comments: Optional[OpenComments]
    # False when the state of the queue cannot be read.
    is_unsent_known: bool = True


def count_open_comments_in_text(
    text: str, *, is_markdown: bool
) -> Optional[int]:
    """
    The comments of a document text that are not resolved, or None when a block
    has an identifier of comment twice (it cannot be cut). A comment that has no
    header (the old format) is not counted.
    """
    blocks = split_markdown_blocks(text) if is_markdown else split_blocks(text)
    total = 0
    for block_ in blocks:
        parts = split_comments(block_, markdown=is_markdown)
        if parts is None:
            return None
        for part_ in parts.comments:
            if not part_.comment.is_resolved:
                total += 1
    return total


def read_unsent(status: ProjectStatus) -> Tuple[int, str]:
    """
    The number of the changes that are not sent and the text of the state. A
    state that needs no attention is none: an idle queue with a number is a
    sending that goes on or is done.
    """
    if not status.is_attention_needed:
        return (0, "")
    return (status.count, get_state_text(status.state))


def read_choice(service: DesktopGitService, folder: str) -> Optional[bool]:
    """
    True when a merge or another operation waits to be finished in the folder,
    None when the folder cannot be read.
    """
    try:
        return service.is_operation_in_progress(_get_git_path(folder))
    except (GitServiceError, GitError, OSError):
        return None


def read_latest_edition(
    service: DesktopGitService, folder: str
) -> Optional[LatestEdition]:
    """
    The latest edition among the documents of the clone, by date and then by
    name. Without an edition of a document, the old project tag, else None.
    Raises GitServiceError when the tags cannot be read.
    """
    git_path = _get_git_path(folder)
    names = list(read_version_commits(service, git_path))
    prefixes = set()
    for name_ in names:
        parts = split_document_tag(name_)
        if parts is not None:
            prefixes.add(parts[0])
    if len(prefixes) > 0:
        editions_by_prefix = read_document_editions(
            service, git_path, sorted(prefixes)
        )
        latest = {
            prefix_: editions_[0]
            for prefix_, editions_ in editions_by_prefix.items()
            if len(editions_) > 0
        }
        if len(latest) > 0:
            best_prefix = max(
                latest,
                key=lambda prefix_: (latest[prefix_].date, latest[prefix_].tag),
            )
            others = tuple(
                sorted(
                    edition_.tag
                    for prefix_, edition_ in latest.items()
                    if prefix_ != best_prefix
                )
            )
            best = latest[best_prefix]
            return LatestEdition(best.tag, best.date, False, others)
    project_tag = latest_valid_tag(names)
    if project_tag != "":
        return LatestEdition(project_tag, "", True, ())
    return None


def read_dependency_news(folder: str) -> DependencyNews:
    """
    The new editions of the dependencies of a project, or the errors of its
    file when the file is invalid (nothing else is read then). An edition
    whose tree is not in the cache is left out, like the banner does.
    """
    load = load_dependencies(folder)
    if load.exists and not load.is_valid:
        return DependencyNews(
            (), tuple(error_.message for error_ in load.errors)
        )
    dependencies = load.dependencies.dependencies
    if len(dependencies) == 0:
        return DependencyNews((), ())
    cache_root = get_dependency_cache_root(
        str(get_project_output_dir(os.path.abspath(folder)))
    )
    updates = tuple(
        update_
        for update_ in read_edition_updates(cache_root, dependencies)
        if find_edition_folder(cache_root, update_.candidate) is not None
    )
    return DependencyNews(updates, ())


@dataclass(frozen=True)
class _CommentEntry:
    stamp: _FileStamp
    count: int
    is_complete: bool


@dataclass(frozen=True)
class _EditionReading:
    edition: Optional[LatestEdition]


class DashboardReader:
    """
    Reads the summary of a list of projects. It keeps what it read so that a
    file or a list of tags that did not change is not read again.
    """

    def __init__(
        self,
        *,
        git_access: GitAccess,
        get_send_status: Callable[[str], ProjectStatus],
    ) -> None:
        self._git_access: GitAccess = git_access
        self._get_send_status: Callable[[str], ProjectStatus] = get_send_status
        self._lock: threading.Lock = threading.Lock()
        # The comments of the files of each folder, by path.
        self._comment_cache: Dict[str, Dict[str, _CommentEntry]] = {}
        # The state of the tags of each folder and the edition read for it.
        self._edition_cache: Dict[
            str, Tuple[_TagState, Optional[LatestEdition]]
        ] = {}

    def read(self, projects: Sequence[DashboardProject]) -> List[DashboardRow]:
        """
        The rows of the projects, by title and then by identifier. When the
        reading that runs does not end within LOCK_TIMEOUT_SECONDS, the values
        are unknown.
        """
        if self._lock.acquire(timeout=LOCK_TIMEOUT_SECONDS):
            try:
                rows = [self._read_row(project_) for project_ in projects]
                wanted = {project_.folder for project_ in projects}
                for folder_ in list(self._comment_cache):
                    if folder_ not in wanted:
                        del self._comment_cache[folder_]
                for folder_ in list(self._edition_cache):
                    if folder_ not in wanted:
                        del self._edition_cache[folder_]
            finally:
                self._lock.release()
        else:
            rows = [_create_unknown_row(project_) for project_ in projects]
        rows.sort(
            key=lambda row_: (
                row_.project.title.casefold(),
                row_.project.identifier,
            )
        )
        return rows

    def _read_row(self, project: DashboardProject) -> DashboardRow:
        folder = project.folder
        if not os.path.isdir(folder):
            return DashboardRow(
                project=project,
                is_folder_present=False,
                unsent_count=0,
                unsent_text="",
                is_choice_waiting=None,
                latest_edition=None,
                is_edition_known=False,
                dependencies=None,
                open_comments=None,
            )
        service = DesktopGitService(folder, self._git_access)
        unsent = self._try(
            project, lambda: read_unsent(self._get_send_status(folder))
        )
        choice = self._try(project, lambda: read_choice(service, folder))
        edition = self._try(
            project, lambda: self._read_edition(service, folder)
        )
        dependencies = self._try(project, lambda: read_dependency_news(folder))
        comments = self._try(project, lambda: self._read_comments(folder))
        return DashboardRow(
            project=project,
            is_folder_present=True,
            unsent_count=unsent[0] if unsent is not None else 0,
            unsent_text=unsent[1] if unsent is not None else "",
            is_choice_waiting=choice,
            latest_edition=edition.edition if edition is not None else None,
            is_edition_known=edition is not None,
            dependencies=dependencies,
            open_comments=comments,
            is_unsent_known=unsent is not None,
        )

    @staticmethod
    def _try(
        project: DashboardProject, reading: Callable[[], _T]
    ) -> Optional[_T]:
        """
        The result of a reading, or None when it fails: the other readings of
        the project go on. The text of the error is not logged, it may name
        files.
        """
        try:
            return reading()
        except Exception as error_:  # noqa: BLE001
            logger.warning(
                "The summary of the project %s could not read a value: %s",
                project.identifier,
                type(error_).__name__,
            )
            return None

    def _read_edition(
        self, service: DesktopGitService, folder: str
    ) -> _EditionReading:
        state = _read_tag_state(folder)
        cached = self._edition_cache.get(folder)
        if state is not None and cached is not None and cached[0] == state:
            return _EditionReading(cached[1])
        edition = read_latest_edition(service, folder)
        # The tags that moved during the reading are not kept for next time.
        if state is not None and _read_tag_state(folder) == state:
            self._edition_cache[folder] = (state, edition)
        else:
            self._edition_cache.pop(folder, None)
        return _EditionReading(edition)

    def _read_comments(self, folder: str) -> OpenComments:
        previous = self._comment_cache.get(folder, {})
        kept: Dict[str, _CommentEntry] = {}
        total = 0
        is_complete = True
        file_count = 0
        is_walk_failed = False
        is_capped = False

        def on_error(error: OSError) -> None:
            nonlocal is_walk_failed
            del error
            is_walk_failed = True

        for root_, directory_names_, file_names_ in os.walk(
            folder, onerror=on_error, followlinks=False
        ):
            directory_names_[:] = sorted(
                name_
                for name_ in directory_names_
                if not name_.startswith(".")
                and name_ not in _IGNORED_FOLDER_NAMES
            )
            for name_ in sorted(file_names_):
                if not name_.endswith(_DOCUMENT_SUFFIXES):
                    continue
                path = os.path.join(root_, name_)
                try:
                    before = os.lstat(path)
                except OSError:
                    is_complete = False
                    continue
                if not stat.S_ISREG(before.st_mode):
                    # A link or another kind of file is not a document.
                    continue
                if file_count >= MAXIMUM_DOCUMENT_FILES:
                    is_capped = True
                    is_complete = False
                    directory_names_.clear()
                    break
                file_count += 1
                stamp = (before.st_mtime_ns, before.st_size)
                entry = previous.get(path)
                if entry is None or entry.stamp != stamp:
                    count, is_file_complete = _count_file(path, before.st_size)
                    entry = _CommentEntry(stamp, count, is_file_complete)
                    if _read_file_stamp(path) == stamp:
                        kept[path] = entry
                else:
                    kept[path] = entry
                total += entry.count
                is_complete = is_complete and entry.is_complete
            if is_capped:
                break
        self._comment_cache[folder] = kept
        return OpenComments(total, is_complete and not is_walk_failed)


def _get_git_path(folder: str) -> str:
    """
    The folder of Git of a project folder, a path inside the folder that the
    reads of Git start from. GitService.repository_root searches up from the
    parent of a folder that is gone, never finds it and never ends. Raises
    GitServiceError when the folder of Git does not exist.
    """
    git_path = os.path.join(folder, _GIT_FOLDER_NAME)
    if not os.path.exists(git_path):
        raise GitServiceError(f"{folder} is not a clone.")
    return git_path


def _create_unknown_row(project: DashboardProject) -> DashboardRow:
    return DashboardRow(
        project=project,
        is_folder_present=True,
        unsent_count=0,
        unsent_text="",
        is_choice_waiting=None,
        latest_edition=None,
        is_edition_known=False,
        dependencies=None,
        open_comments=None,
        is_unsent_known=False,
    )


def _count_file(path: str, size: int) -> Tuple[int, bool]:
    """
    The open comments of a file and whether the count is complete. A file that
    is too large, cannot be read or is not UTF-8 gives no comment and an
    incomplete count.
    """
    if size > MAXIMUM_DOCUMENT_BYTES:
        return (0, False)
    try:
        with file_open_read_bytes(path) as file_:
            content = file_.read(MAXIMUM_DOCUMENT_BYTES + 1)
        if len(content) > MAXIMUM_DOCUMENT_BYTES:
            return (0, False)
        text = content.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return (0, False)
    count = count_open_comments_in_text(
        text, is_markdown=path.endswith(_MARKDOWN_SUFFIX)
    )
    if count is None:
        return (0, False)
    return (count, True)


def _read_file_stamp(path: str) -> Optional[_FileStamp]:
    try:
        result = os.lstat(path)
    except OSError:
        return None
    return (result.st_mtime_ns, result.st_size)


def _read_tag_state(folder: str) -> Optional[_TagState]:
    """
    What tells that the tags of a clone changed: the stat of the file of the
    packed references and the list of the loose tags with their stat. None
    when there is no folder of Git to look at (nothing is kept then).
    """
    git_folder = os.path.join(folder, ".git")
    if os.path.islink(git_folder) or not os.path.isdir(git_folder):
        return None
    packed = _read_file_stamp(os.path.join(git_folder, "packed-refs"))
    tags_folder = os.path.join(git_folder, "refs", "tags")
    tags: List[Tuple[str, int, int]] = []
    try:
        for root_, _, file_names_ in os.walk(tags_folder):
            for name_ in file_names_:
                path = os.path.join(root_, name_)
                result = os.lstat(path)
                tags.append(
                    (
                        os.path.relpath(path, tags_folder),
                        result.st_mtime_ns,
                        result.st_size,
                    )
                )
    except OSError:
        return None
    return (packed, tuple(sorted(tags)))
