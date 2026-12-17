"""
The Git operations of the configuration management, on a local project.

A project is a repository whose documents may be submodules. A path is always
committed in the repository that owns it; a commit in a submodule is followed by
a commit of the new pointer in each parent up to the project root. Only the
given paths are committed, never the rest of the working tree. Nothing is ever
merged or forced: a push that is not a fast-forward is refused.
"""

import os
import re
import shutil
import urllib.parse
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

# GitPython refuses to be imported when the git program is missing, which
# would stop the whole server. With "quiet" only the use of Git fails.
os.environ.setdefault("GIT_PYTHON_REFRESH", "quiet")

from git import GitCommandError, Repo  # noqa: E402

from strictdoc.features.git_config.versioning import (
    latest_valid_tag,
    sorted_version_tags,
)

REMOTE = "origin"
SUBMODULE_MODE = "160000"
# A full name of a commit (SHA-1 or SHA-256), never an expression of a revision.
COMMIT_PATTERN = re.compile(r"^[0-9a-f]{40,64}$")
# A tree is written in a folder of this name first, then renamed: a folder that
# is named after a commit is a complete tree.
_PARTIAL_SUFFIX = ".partial"
# The temporary index that the files of a commit are read from.
_INDEX_SUFFIX = ".index"
DEFAULT_IDENTITY_NAME = "Laurent Carcagno"
DEFAULT_IDENTITY_EMAIL = "laurent.carcagno@hemeria-group.com"


class GitServiceError(Exception):
    pass


@dataclass(frozen=True)
class Author:
    name: str
    email: str

    @property
    def line(self) -> str:
        return f"{self.name} <{self.email}>"


@dataclass(frozen=True)
class RepositoryState:
    relative_path: str
    branch: str
    latest_tag: str
    dirty: bool


@dataclass(frozen=True)
class LineRevision:
    commit: str
    author: str
    date: str
    subject: str
    patch: str


@dataclass(frozen=True)
class TagInfo:
    name: str
    date: str
    subject: str


SCP_URL_PATTERN = re.compile(
    r"^[A-Za-z0-9_.-]+@[A-Za-z0-9_.-]+:[A-Za-z0-9_./-]+$"
)


class GitService:
    def __init__(
        self,
        project_root: str,
        allowed_url_schemes: Tuple[str, ...] = ("https", "ssh"),
        token_env: str = "",
        ca_bundle: str = "",
    ) -> None:
        self.project_root = os.path.realpath(project_root)
        self.allowed_url_schemes = allowed_url_schemes
        # The name of the environment variable that holds the token of the
        # remote (never the token itself) and the CA bundle of its server.
        self.token_env = token_env
        self.ca_bundle = ca_bundle

    # ---- Repositories

    def repository_root(self, path: str) -> str:
        """The innermost repository that contains the path."""
        real_path = os.path.realpath(path)
        if not self._is_inside(real_path, self.project_root):
            raise GitServiceError(f"{path} is outside of the project.")
        current = (
            real_path
            if os.path.isdir(real_path)
            else os.path.dirname(real_path)
        )
        # A folder that does not exist is walked up, and the walk stops at the
        # project or at the root of the disk, whichever comes first.
        while self._is_inside(current, self.project_root):
            if os.path.exists(os.path.join(current, ".git")):
                return current
            parent = os.path.dirname(current)
            if current in (self.project_root, parent):
                break
            current = parent
        raise GitServiceError(f"{path} is not in a Git repository.")

    @staticmethod
    def _is_inside(path: str, folder: str) -> bool:
        return path == folder or path.startswith(folder + os.sep)

    def _repo(self, root: str, author: Optional[Author] = None) -> Repo:
        repo = Repo(root)
        identity = author or Author(
            DEFAULT_IDENTITY_NAME, DEFAULT_IDENTITY_EMAIL
        )
        repo.git.update_environment(
            GIT_COMMITTER_NAME=identity.name,
            GIT_COMMITTER_EMAIL=identity.email,
            GIT_AUTHOR_NAME=identity.name,
            GIT_AUTHOR_EMAIL=identity.email,
            GIT_TERMINAL_PROMPT="0",
            **self._remote_environment(repo),
        )
        return repo

    def _remote_environment(self, repo: Repo) -> Dict[str, str]:
        """
        What git needs to reach the remote: the CA bundle, and the token for
        the host of the remote (an https URL), given through a credential
        helper that reads the environment variable when git runs it. The token
        is in no command line, no file and no URL.
        """
        found: Dict[str, str] = {}
        if self.ca_bundle:
            found["GIT_SSL_CAINFO"] = self.ca_bundle
        if self.token_env and os.environ.get(self.token_env):
            try:
                url = repo.remotes[REMOTE].url
            except (IndexError, AttributeError):
                return found
            parsed = urllib.parse.urlparse(url)
            if parsed.scheme == "https" and parsed.hostname:
                helper = (
                    "!f() { echo username=oauth2; "
                    f'echo "password=${self.token_env}"; }}; f'
                )
                found.update(
                    GIT_CONFIG_COUNT="1",
                    GIT_CONFIG_KEY_0=f"credential.https://{parsed.hostname}.helper",
                    GIT_CONFIG_VALUE_0=helper,
                )
        return found

    # ---- Commits

    def commit_paths(
        self, paths: Sequence[str], message: str, author: Author
    ) -> bool:
        """Commit the paths in their repositories. True if a commit was made."""
        by_repository: Dict[str, List[str]] = {}
        for path in paths:
            root = self.repository_root(path)
            by_repository.setdefault(root, []).append(os.path.realpath(path))

        committed = False
        for root, repository_paths in by_repository.items():
            if self._commit_in_repository(
                root, repository_paths, message, author
            ):
                committed = True
                self._commit_pointers(root, author)
        return committed

    def _commit_in_repository(
        self, root: str, paths: List[str], message: str, author: Author
    ) -> bool:
        repo = self._repo(root, author)
        relative = [os.path.relpath(path, root) for path in paths]
        try:
            repo.git.add("-A", "--", *relative)
            if repo.git.diff("--cached", "--name-only", "--", *relative) == "":
                return False
            repo.git.commit(
                "-m",
                message,
                "--author",
                author.line,
                "--only",
                "--",
                *relative,
            )
        except GitCommandError as error:
            raise GitServiceError(
                f"commit failed in {root}: {error}"
            ) from error
        return True

    def _commit_pointers(self, root: str, author: Author) -> None:
        """After a commit in a submodule, record it in each parent."""
        current = root
        while current != self.project_root:
            parent = self.repository_root(os.path.dirname(current))
            parent_repo = self._repo(parent, author)
            relative = os.path.relpath(current, parent)
            tracked = parent_repo.git.ls_files("-s", "--", relative)
            if not tracked.startswith(SUBMODULE_MODE):
                return
            parent_repo.git.add("--", relative)
            if (
                parent_repo.git.diff("--cached", "--name-only", "--", relative)
                == ""
            ):
                return
            sha = self._repo(current).git.rev_parse("--short", "HEAD")
            parent_repo.git.commit(
                "-m",
                f"chore(submodule): update {os.path.basename(current)} to {sha}",
                "--author",
                author.line,
                "--only",
                "--",
                relative,
            )
            current = parent

    def diff_of(self, path: str) -> str:
        """The unified diff (no context) of a path against HEAD."""
        root = self.repository_root(path)
        relative = os.path.relpath(os.path.realpath(path), root)
        repo = self._repo(root)
        try:
            return str(repo.git.diff("HEAD", "-U0", "--", relative))
        except GitCommandError:
            return ""

    def history_of_lines(
        self, path: str, first_line: int, last_line: int, limit: int = 20
    ) -> List[LineRevision]:
        """
        The commits that changed the lines of a file, the newest first, each
        with the patch of these lines (``git log -L``).
        """
        root = self.repository_root(path)
        relative = os.path.relpath(os.path.realpath(path), root)
        repo = self._repo(root)
        posix_relative = relative.replace(os.sep, "/")
        try:
            output = str(
                repo.git.log(
                    f"-L{first_line},{last_line}:{posix_relative}",
                    f"--max-count={limit}",
                    "--format=%x1e%h%x1f%an%x1f%aI%x1f%s",
                )
            )
        except GitCommandError:
            return []
        revisions: List[LineRevision] = []
        for record_ in output.split("\x1e"):
            if len(record_.strip()) == 0:
                continue
            header, _, patch = record_.partition("\n")
            fields = header.split("\x1f")
            if len(fields) != 4:
                continue
            revisions.append(
                LineRevision(
                    commit=fields[0],
                    author=fields[1],
                    date=fields[2],
                    subject=fields[3],
                    patch=patch.strip("\n"),
                )
            )
        return revisions

    # ---- Tags

    def version_tags_of(self, path: str) -> List[TagInfo]:
        """
        The version tags of the repository of a path, the latest first, each
        with the date and the subject of the commit that it marks.
        """
        repo = self._repo(self.repository_root(path))
        by_name = {tag_.name: tag_ for tag_ in repo.tags}
        infos: List[TagInfo] = []
        for name_ in sorted_version_tags(by_name.keys(), reverse=True):
            try:
                commit = by_name[name_].commit
            except ValueError:
                # The tag points to a tree or a blob: it marks no version.
                continue
            infos.append(
                TagInfo(
                    name=name_,
                    date=commit.committed_datetime.date().isoformat(),
                    subject=str(commit.summary),
                )
            )
        return infos

    def text_at_tag(self, path: str, tag: str) -> Optional[str]:
        """The text of a file at a tag, or None if the tag has no such file."""
        root = self.repository_root(path)
        relative = os.path.relpath(os.path.realpath(path), root)
        repo = self._repo(root)
        try:
            return str(
                repo.git.show(
                    f"{tag}:{relative.replace(os.sep, '/')}",
                    strip_newline_in_stdout=False,
                )
            )
        except GitCommandError:
            return None

    def write_files_at_commit(
        self, path: str, commit: str, cache_folder: Path
    ) -> str:
        """
        Write the files of the project as they were at a commit, in a folder
        of the cache folder that is named after the commit, and give the
        folder of the project in that tree (a project that is in a sub-folder
        of the repository is in the same sub-folder of the tree).

        The commit is a full name (40 to 64 hexadecimal digits): a name of a
        branch, "HEAD" or any expression of a revision is refused. Nothing
        goes through the network. The files come from a temporary index of
        Git: the index and the files of the project are not touched, the
        rules "export-ignore" and "export-subst" of the attributes do not
        apply, and a link is written as a link, whatever it points to.

        A folder that exists is a complete tree and is used as it is: a commit
        does not change. The files are written in another folder first, which
        is renamed at the end, so that a tree that was cut short is written
        again. Two calls on the same folder at the same time are the concern
        of the caller, which holds a lock.
        """
        if COMMIT_PATTERN.fullmatch(commit) is None:
            raise GitServiceError("read failed: the commit is not a name.")
        root = self.repository_root(path)
        relative = os.path.relpath(os.path.realpath(path), root)
        repo = self._repo(root)
        folder = cache_folder / commit
        project_folder = folder if relative == "." else folder / relative
        partial_folder = folder.with_name(folder.name + _PARTIAL_SUFFIX)
        index_path = folder.with_name(folder.name + _INDEX_SUFFIX)
        lock_path = index_path.with_name(index_path.name + ".lock")
        try:
            if folder.is_dir():
                return str(project_folder)
            try:
                shutil.rmtree(partial_folder, ignore_errors=True)
                index_path.unlink(missing_ok=True)
                # The lock of an extraction that was killed: the caller holds
                # a lock, so no other extraction works on this index.
                lock_path.unlink(missing_ok=True)
                partial_folder.mkdir(parents=True)
                with repo.git.custom_environment(
                    GIT_INDEX_FILE=str(index_path)
                ):
                    if relative == ".":
                        repo.git.read_tree(commit)
                    else:
                        prefix = relative.replace(os.sep, "/")
                        repo.git.read_tree(
                            f"--prefix={prefix}/", f"{commit}:{prefix}"
                        )
                    repo.git.checkout_index(
                        "-a", f"--prefix={partial_folder.as_posix()}/"
                    )
                partial_project = (
                    partial_folder
                    if relative == "."
                    else partial_folder / relative
                )
                if not partial_project.is_dir():
                    raise GitServiceError(
                        "read failed: the project has no file in this version."
                    )
                os.replace(partial_folder, folder)
            except (GitCommandError, OSError) as error:
                raise GitServiceError(f"read failed: {error}") from error
            finally:
                shutil.rmtree(partial_folder, ignore_errors=True)
                index_path.unlink(missing_ok=True)
                lock_path.unlink(missing_ok=True)
        finally:
            repo.close()
        return str(project_folder)

    def open_repository(self, path: str) -> Repo:
        """The repository of a path, with the Git environment of the service."""
        return self._repo(self.repository_root(path))

    def list_tags(self, path: str) -> List[str]:
        repo = self._repo(self.repository_root(path))
        return [tag.name for tag in repo.tags]

    def create_tag(
        self, path: str, name: str, author: Optional[Author] = None
    ) -> None:
        repo = self._repo(self.repository_root(path), author)
        if name in [tag.name for tag in repo.tags]:
            raise GitServiceError(f"The tag {name} already exists.")
        try:
            repo.git.tag("-a", name, "-m", f"Version {name}")
        except GitCommandError as error:
            raise GitServiceError(f"tag failed: {error}") from error

    # ---- Push

    def remote_url(self, path: str) -> str:
        """The URL of the remote of the repository ("" if it has none)."""
        repo = self._repo(self.repository_root(path))
        if REMOTE not in [remote.name for remote in repo.remotes]:
            return ""
        return str(repo.remotes[REMOTE].url)

    def add_remote(self, path: str, url: str) -> None:
        repo = self._repo(self.repository_root(path))
        repo.create_remote(REMOTE, url)

    def has_remote(self, path: str) -> bool:
        """The repository has the remote that a push goes to."""
        repo = self._repo(self.repository_root(path))
        return REMOTE in [remote.name for remote in repo.remotes]

    def push(self, path: str, tag: Optional[str] = None) -> None:
        """Fast-forward from the remote if needed, push the branch (and tag)."""
        root = self.repository_root(path)
        repo = self._repo(root)
        if repo.head.is_detached:
            raise GitServiceError(
                f"{root} has no branch checked out; check out a branch first."
            )
        branch = repo.active_branch.name
        try:
            repo.git.fetch(REMOTE, "--tags")
            remote_branch = f"{REMOTE}/{branch}"
            if remote_branch in [ref.name for ref in repo.remotes[0].refs]:
                behind, ahead = self._behind_ahead(repo, remote_branch)
                if behind > 0 and ahead > 0:
                    raise GitServiceError(
                        f"{branch} has diverged from {remote_branch} in {root}; "
                        "resolve it with Git."
                    )
                if behind > 0:
                    repo.git.merge("--ff-only", remote_branch)
            repo.git.push(REMOTE, branch)
            if tag is not None:
                self._push_tag(repo, tag)
        except GitCommandError as error:
            raise GitServiceError(f"push failed in {root}: {error}") from error

    @staticmethod
    def _behind_ahead(repo: Repo, remote_branch: str) -> "tuple[int, int]":
        counts = repo.git.rev_list(
            "--left-right", "--count", f"{remote_branch}...HEAD"
        )
        behind, ahead = counts.split()
        return int(behind), int(ahead)

    @staticmethod
    def _push_tag(repo: Repo, tag: str) -> None:
        if tag not in [tag_.name for tag_ in repo.tags]:
            raise GitServiceError(f"The tag {tag} does not exist.")
        # The full name: a short one could resolve to another reference,
        # such as refs/<name>, before refs/tags/<name>.
        local = repo.git.rev_parse(f"refs/tags/{tag}^{{}}")
        listing = str(
            repo.git.ls_remote(
                "--tags", REMOTE, f"refs/tags/{tag}^{{}}", f"refs/tags/{tag}"
            )
        )
        remote_shas = {line.split()[0] for line in listing.splitlines()}
        if len(remote_shas) > 0:
            if local in remote_shas:
                return
            raise GitServiceError(
                f"The tag {tag} already exists on the remote for another commit."
            )
        repo.git.push(REMOTE, f"refs/tags/{tag}")

    def push_with_submodules(self, path: str) -> None:
        """Push each submodule first, so no pointer refers to an unpublished commit."""
        root = self.repository_root(path)
        repo = self._repo(root)
        for submodule in repo.submodules:
            if os.path.isdir(submodule.abspath):
                self.push_with_submodules(str(submodule.abspath))
        self.push(root)

    # ---- Pull by merge

    def current_branch(self, path: str) -> str:
        repo = self._repo(self.repository_root(path))
        if repo.head.is_detached:
            raise GitServiceError("No branch is checked out.")
        return str(repo.active_branch.name)

    def fetch(self, path: str) -> None:
        repo = self._repo(self.repository_root(path))
        try:
            repo.git.fetch(REMOTE, "--tags")
        except GitCommandError as error:
            raise GitServiceError(f"fetch failed: {error}") from error

    def remote_branch_exists(self, path: str, branch: str) -> bool:
        repo = self._repo(self.repository_root(path))
        return f"{REMOTE}/{branch}" in [
            ref.name for ref in repo.remotes[REMOTE].refs
        ]

    def ahead_behind(self, path: str, branch: str) -> "tuple[int, int]":
        """(commits only on the server, commits only here)."""
        repo = self._repo(self.repository_root(path))
        return self._behind_ahead(repo, f"{REMOTE}/{branch}")

    def is_dirty(self, path: str) -> bool:
        repo = self._repo(self.repository_root(path))
        return bool(repo.is_dirty(untracked_files=True))

    def merge_in_progress(self, path: str) -> bool:
        repo = self._repo(self.repository_root(path))
        return os.path.exists(os.path.join(repo.git_dir, "MERGE_HEAD"))

    def fast_forward(self, path: str, branch: str) -> None:
        repo = self._repo(self.repository_root(path))
        try:
            repo.git.merge("--ff-only", f"{REMOTE}/{branch}")
        except GitCommandError as error:
            raise GitServiceError(f"merge failed: {error}") from error

    def start_merge(self, path: str, branch: str, author: Author) -> bool:
        """
        Merges the server branch into the working tree without committing.
        True when there is no conflict (the merge is ready to commit); False
        when Git stopped on conflicts (see unmerged_paths).
        """
        repo = self._repo(self.repository_root(path), author)
        try:
            repo.git.merge("--no-commit", "--no-ff", f"{REMOTE}/{branch}")
        except GitCommandError as error:
            if self.unmerged_paths(path):
                return False
            raise GitServiceError(f"merge failed: {error}") from error
        return True

    def unmerged_paths(self, path: str) -> List[str]:
        repo = self._repo(self.repository_root(path))
        # -z: names are not quoted or escaped and are split on NUL.
        listing = str(repo.git.diff("--name-only", "--diff-filter=U", "-z"))
        return [name_ for name_ in listing.split("\0") if name_]

    def stage_text(self, path: str, relative: str, stage: int) -> Optional[str]:
        """
        A version of an unmerged file: 1 the common ancestor, 2 ours (here),
        3 theirs (the server). None when that version has no such file.
        """
        repo = self._repo(self.repository_root(path))
        try:
            text: str = repo.git.show(
                f":{stage}:{relative}", strip_newline_in_stdout=False
            )
        except GitCommandError:
            return None
        return text

    def write_working_file(self, path: str, relative: str, text: str) -> None:
        """Writes a file of the working tree, without touching the index."""
        target = os.path.join(self.repository_root(path), relative)
        with open(target, "w", encoding="utf8", newline="") as file_:
            file_.write(text)

    def write_resolved(self, path: str, relative: str, text: str) -> None:
        """Writes the merged text of a file and marks the conflict resolved."""
        root = self.repository_root(path)
        target = os.path.join(root, relative)
        with open(target, "w", encoding="utf8", newline="") as file_:
            file_.write(text)
        repo = self._repo(root)
        try:
            repo.git.add("--", relative)
        except GitCommandError as error:
            raise GitServiceError(f"add failed: {error}") from error

    def commit_merge(self, path: str, message: str, author: Author) -> None:
        repo = self._repo(self.repository_root(path), author)
        try:
            repo.git.commit("-m", message, "--author", author.line)
        except GitCommandError as error:
            raise GitServiceError(f"merge commit failed: {error}") from error

    def abort_merge(self, path: str) -> None:
        repo = self._repo(self.repository_root(path))
        try:
            repo.git.merge("--abort")
        except GitCommandError as error:
            raise GitServiceError(f"abort failed: {error}") from error

    def push_tags(self, path: str) -> str:
        """Pushes the tags the server does not have; "" or what went wrong."""
        repo = self._repo(self.repository_root(path))
        try:
            repo.git.push(REMOTE, "--tags")
        except GitCommandError as error:
            return str(error)
        return ""

    # ---- Submodules

    def _check_submodule_arguments(self, url: str, path: str) -> None:
        if url.startswith("-"):
            raise GitServiceError("The URL of a submodule cannot start with -.")
        scheme = urllib.parse.urlparse(url).scheme
        is_scp_form = "ssh" in self.allowed_url_schemes and (
            SCP_URL_PATTERN.match(url) is not None
        )
        if scheme not in self.allowed_url_schemes and not is_scp_form:
            raise GitServiceError(
                f"The URL of a submodule uses one of {self.allowed_url_schemes}."
            )
        parts = path.split("/")
        if (
            path == ""
            or os.path.isabs(path)
            or any(
                part in ("", ".", "..") or part.startswith("-")
                for part in parts
            )
            or parts[0] == ".git"
            or ".git" in parts
        ):
            raise GitServiceError(f"Not a path for a submodule: {path!r}.")

    def submodule_add(
        self, path: str, url: str, relative_path: str, author: Author
    ) -> None:
        """Add the repository at url as a submodule and commit it."""
        self._check_submodule_arguments(url, relative_path)
        root = self.repository_root(path)
        repo = self._repo(root, author)
        try:
            repo.git.submodule("add", "--", url, relative_path)
            repo.git.commit(
                "-m",
                f"chore(submodule): add {relative_path}",
                "--author",
                author.line,
                "--only",
                "--",
                ".gitmodules",
                relative_path,
            )
        except GitCommandError as error:
            raise GitServiceError(f"submodule add failed: {error}") from error

    def submodule_update(self, path: str) -> None:
        """Initialise and update the submodules, recursively."""
        repo = self._repo(self.repository_root(path))
        try:
            repo.git.submodule("update", "--init", "--recursive")
        except GitCommandError as error:
            raise GitServiceError(
                f"submodule update failed: {error}"
            ) from error

    # ---- State

    def describe_repositories(self) -> List[RepositoryState]:
        """The project repository and its initialised submodules, recursively."""
        states: List[RepositoryState] = []
        self._describe(self.project_root, states)
        return states

    def _describe(self, root: str, states: List[RepositoryState]) -> None:
        repo = self._repo(root)
        tags = [tag.name for tag in repo.tags]
        latest = latest_valid_tag(tags)
        states.append(
            RepositoryState(
                relative_path=os.path.relpath(root, self.project_root),
                branch="" if repo.head.is_detached else repo.active_branch.name,
                latest_tag=latest,
                dirty=repo.is_dirty(untracked_files=True),
            )
        )
        for submodule in repo.submodules:
            if os.path.exists(os.path.join(submodule.abspath, ".git")):
                self._describe(os.path.realpath(submodule.abspath), states)
