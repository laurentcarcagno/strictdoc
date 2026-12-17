"""
Where a dependency comes from and where its copy is kept.

The address of the upstream repository is built from the address of the
server in the settings, never from the file of the dependencies: the file
holds a project path and nothing else. The folders of the cache are named by
a hash, so that no text of the file reaches the disk as a name. Nothing here
creates a folder or opens a connection.
"""

import hashlib
import os
import re
import stat
from typing import List, Optional
from urllib.parse import urlsplit

from strictdoc.core.project_config import ProjectConfig
from strictdoc.features.dependencies.dependency_file import (
    Dependency,
    DependencyError,
    check_project,
    get_shown_value,
)
from strictdoc.helpers.file_system import file_open_read_bytes

CACHE_FOLDER_NAME = "dependencies"
MIRRORS_FOLDER_NAME = "mirrors"
EDITIONS_FOLDER_NAME = "editions"
HOOKS_FOLDER_NAME = "hooks"
# The file of an edition folder that names the commit of the tree to read.
CURRENT_FILE_NAME = "CURRENT"
# The name of the cache of a project inside its output folder.
CACHE_ROOT_NAME = "_cache"
COMMIT_PATTERN = re.compile(r"^[0-9a-f]{40,64}$")
MAXIMUM_CURRENT_BYTES = 64
HASH_LENGTH = 24
ALLOWED_SCHEMES = ("https", "http")
# Host and port, with the brackets of an IPv6 address: no user name, no
# space, no backslash.
NETLOC_PATTERN = re.compile(r"^[A-Za-z0-9._:\[\]-]+$")
URL_SEGMENT_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


def get_project_root_folder(project_config: ProjectConfig) -> Optional[str]:
    """
    The folder of the project, where the file of the dependencies is: the
    same as the one that the index reads. None without an input path.
    """
    if (
        project_config.input_paths is None
        or len(project_config.input_paths) == 0
    ):
        return None
    root = os.path.abspath(project_config.input_paths[0])
    return os.path.dirname(root) if os.path.isfile(root) else root


def get_upstream_url(
    server_url: str, projects_root: str, project: str, *, number: int = 1
) -> str:
    """
    The address of the repository of a project of the configured server.

    The form is <server>/<root>/<project>.git. Raises DependencyError. The
    error of a server address does not repeat it: it can hold a password. The
    number is the rank of the dependency in the messages.
    """
    try:
        parts = urlsplit(server_url)
        hostname = parts.hostname
        parts.port  # noqa: B018 (raises ValueError for a bad port)
    except ValueError:
        raise DependencyError("server_url") from None
    if (
        parts.scheme not in ALLOWED_SCHEMES
        or hostname is None
        or "@" in parts.netloc
        or parts.username is not None
        or parts.password is not None
        or len(parts.query) > 0
        or len(parts.fragment) > 0
        or "?" in server_url
        or "#" in server_url
        or NETLOC_PATTERN.fullmatch(parts.netloc) is None
    ):
        raise DependencyError("server_url")
    base_segments = _get_segments(parts.path)
    if base_segments is None:
        raise DependencyError("server_url")
    root_segments = _get_segments(projects_root)
    if root_segments is None:
        raise DependencyError(
            "projects_root", {"root": get_shown_value(projects_root)}
        )
    project_error = check_project(project, number)
    if project_error is not None:
        raise project_error
    path = "/".join(base_segments + root_segments + [project])
    return f"{parts.scheme}://{parts.netloc}/{path}.git"


def get_mirror_path(cache_root: str, project: str) -> str:
    """
    The folder of the mirror of a project, named by a hash of its path.
    """
    return os.path.join(
        cache_root,
        CACHE_FOLDER_NAME,
        MIRRORS_FOLDER_NAME,
        _get_hash(project.casefold()) + ".git",
    )


def get_edition_path(cache_root: str, dependency: Dependency) -> str:
    """
    The folder of one edition of a document, named by a hash.
    """
    return os.path.join(
        cache_root,
        CACHE_FOLDER_NAME,
        EDITIONS_FOLDER_NAME,
        _get_hash(
            f"{dependency.project.casefold()}\n{dependency.document}\n"
            f"{dependency.edition}"
        ),
    )


def get_dependency_cache_root(output_dir: str) -> str:
    """
    The cache folder of a project, in its output folder.

    The cache of the documents is in the same folder.
    """
    return os.path.join(output_dir, CACHE_ROOT_NAME)


def get_hooks_path(cache_root: str) -> str:
    """
    The empty folder that Git reads its hooks from in the mirrors.

    Nothing of an upstream repository can run from there.
    """
    return os.path.join(cache_root, CACHE_FOLDER_NAME, HOOKS_FOLDER_NAME)


def find_edition_folder(
    cache_root: str, dependency: Dependency
) -> Optional[str]:
    """
    The folder of the last complete tree of a dependency, or None.

    This is the one function that the reading of the dependencies calls: it
    writes nothing and never opens a connection. The name of the commit is
    read from the file CURRENT, which holds nothing but a full commit name;
    the folder of that name must exist and must not be a link. Whatever is
    wrong in the files gives None, never an exception.
    """
    edition_path = get_edition_path(cache_root, dependency)
    current_path = os.path.join(edition_path, CURRENT_FILE_NAME)
    try:
        if os.path.islink(edition_path):
            return None
        current_stat = os.lstat(current_path)
        if not stat.S_ISREG(current_stat.st_mode):
            return None
        with file_open_read_bytes(current_path) as file_:
            content = file_.read(MAXIMUM_CURRENT_BYTES + 1)
        if len(content) > MAXIMUM_CURRENT_BYTES:
            return None
        commit = content.decode("ascii").strip()
        if COMMIT_PATTERN.fullmatch(commit) is None:
            return None
        tree_path = os.path.join(edition_path, commit)
        if os.path.islink(tree_path) or not os.path.isdir(tree_path):
            return None
    except (OSError, UnicodeDecodeError):
        return None
    return tree_path


def _get_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:HASH_LENGTH]


def _get_segments(path: str) -> Optional[List[str]]:
    """
    The names of a path without its slashes at the ends, or None.
    """
    cleaned = path.strip("/")
    if len(cleaned) == 0:
        return []
    segments = cleaned.split("/")
    if any(
        URL_SEGMENT_PATTERN.fullmatch(segment_) is None for segment_ in segments
    ):
        return None
    return segments
