"""
The new editions that the upstream projects offer to the dependencies.

When an upstream project publishes a new major edition of a followed
document, the application notes it in a small file of the cache of the
dependencies, never in the project. The banner and the move to the next
edition read this file; the search that writes it is in edition_updates.py.

The file is a cache and not a source of truth: it is read like any file that
a program besides this one may have touched. A file that is absent, a link,
too large, not JSON or of an unknown version holds nothing. An entry counts
only when it names a dependency of the project exactly (alias, project,
document and followed edition) and a major edition above the followed one.
This module imports nothing of Git, of the desktop or of the core.
"""

import json
import os
import stat
import tempfile
from dataclasses import dataclass, replace
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from strictdoc.features.dependencies.dependency_file import (
    MAXIMUM_FILE_BYTES,
    Dependency,
    check_alias,
    check_document,
    check_edition,
    check_project,
)
from strictdoc.features.dependencies.locations import CACHE_FOLDER_NAME
from strictdoc.features.git_config.versioning import (
    InvalidVersionTag,
    parse_version_tag,
)
from strictdoc.helpers.file_system import file_open_read_bytes

EDITION_UPDATES_FILE_NAME = "edition_updates.json"
UPDATE_STATE_VERSION = 1
_ENTRY_KEYS = ("alias", "project", "document", "edition", "next")
_TOP_LEVEL_KEYS = ("version", "updates")


@dataclass(frozen=True)
class EditionUpdate:
    """
    A new edition that an upstream project offers to a dependency.
    """

    # The entry of the project, that follows the edition before the move.
    dependency: Dependency
    next_edition: str

    @property
    def candidate(self) -> Dependency:
        """
        The entry of the project once it follows the new edition.
        """
        return replace(self.dependency, edition=self.next_edition)


def get_edition_updates_path(cache_root: str) -> str:
    return os.path.join(
        cache_root, CACHE_FOLDER_NAME, EDITION_UPDATES_FILE_NAME
    )


def is_newer_major(current: str, edition: str) -> bool:
    """
    True when the edition is a major one (no draft number) that is strictly
    above the followed edition. A name that is not an edition gives False.
    """
    if (
        check_edition(current, 1) is not None
        or check_edition(edition, 1) is not None
    ):
        return False
    try:
        followed = parse_version_tag(current)
        offered = parse_version_tag(edition)
    except InvalidVersionTag:
        return False
    return offered.number is None and offered.sort_key > followed.sort_key


def find_next_major(current: str, editions: Iterable[str]) -> Optional[str]:
    """
    The highest major edition above the followed one, or None.

    A draft never counts: following B, the editions B1 and C1 say nothing and
    C does. A name that is not an edition is ignored.
    """
    best: Optional[str] = None
    best_key: Optional[Tuple[int, str, int]] = None
    for edition_ in editions:
        if not is_newer_major(current, edition_):
            continue
        key = parse_version_tag(edition_).sort_key
        if best_key is None or key > best_key:
            best = edition_
            best_key = key
    return best


def read_edition_updates(
    cache_root: str, dependencies: Sequence[Dependency]
) -> Tuple[EditionUpdate, ...]:
    """
    The new editions that are noted for the dependencies, in their order.

    Never raises and never opens a connection.
    """
    entries = _read_entries(get_edition_updates_path(cache_root))
    updates: List[EditionUpdate] = []
    for dependency_ in dependencies:
        for entry_ in entries:
            if (
                entry_["alias"] == dependency_.alias
                and entry_["project"] == dependency_.project
                and entry_["document"] == dependency_.document
                and entry_["edition"] == dependency_.edition
                and is_newer_major(dependency_.edition, entry_["next"])
            ):
                updates.append(EditionUpdate(dependency_, entry_["next"]))
                break
    return tuple(updates)


def write_edition_updates(
    cache_root: str, updates: Sequence[EditionUpdate]
) -> None:
    """
    Replace the file, all at once, or remove it when there is no update.

    One line per entry, sorted by alias. The caller holds the lock of the
    cache.
    """
    path = get_edition_updates_path(cache_root)
    if len(updates) == 0:
        try:
            os.unlink(path)
        except FileNotFoundError:
            pass
        return
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    lines = [
        "    "
        + json.dumps(
            {
                "alias": update_.dependency.alias,
                "project": update_.dependency.project,
                "document": update_.dependency.document,
                "edition": update_.dependency.edition,
                "next": update_.next_edition,
            }
        )
        for update_ in sorted(
            updates, key=lambda update_: update_.dependency.alias
        )
    ]
    text = (
        '{\n  "version": '
        + str(UPDATE_STATE_VERSION)
        + ',\n  "updates": [\n'
        + ",\n".join(lines)
        + "\n  ]\n}\n"
    )
    file_descriptor, temporary = tempfile.mkstemp(
        dir=directory, prefix=".edition_updates", suffix=".tmp"
    )
    try:
        with os.fdopen(
            file_descriptor, "w", encoding="utf-8", newline="\n"
        ) as file_:
            file_.write(text)
        os.replace(temporary, path)
    except BaseException:
        if os.path.exists(temporary):
            os.unlink(temporary)
        raise


def _read_entries(path: str) -> List[Dict[str, str]]:
    """
    The entries of the file that are well formed, or an empty list.
    """
    try:
        file_stat = os.lstat(path)
        if (
            not stat.S_ISREG(file_stat.st_mode)
            or file_stat.st_size > MAXIMUM_FILE_BYTES
        ):
            return []
        with file_open_read_bytes(path) as file_:
            content = file_.read(MAXIMUM_FILE_BYTES + 1)
        if len(content) > MAXIMUM_FILE_BYTES:
            return []
        data: Any = json.loads(content.decode("utf-8"))
    except (OSError, ValueError, RecursionError):
        # ValueError covers the errors of JSON and of the decoding.
        return []
    if (
        not isinstance(data, dict)
        or set(data) != set(_TOP_LEVEL_KEYS)
        or type(data["version"]) is not int
        or data["version"] != UPDATE_STATE_VERSION
        or not isinstance(data["updates"], list)
    ):
        return []
    entries: List[Dict[str, str]] = []
    for entry_ in data["updates"]:
        if _is_valid_entry(entry_):
            entries.append(entry_)
    return entries


def _is_valid_entry(entry: Any) -> bool:
    if (
        not isinstance(entry, dict)
        or set(entry) != set(_ENTRY_KEYS)
        or not all(isinstance(value_, str) for value_ in entry.values())
    ):
        return False
    return (
        check_alias(entry["alias"], 1) is None
        and check_project(entry["project"], 1) is None
        and check_document(entry["document"], 1) is None
        and check_edition(entry["edition"], 1) is None
        and check_edition(entry["next"], 1) is None
    )
