"""
What an update of a project of the desktop application brought, kept in the
profile of the user.

When an update changes the files of the project (a fast-forward, a merge that
needs no question, a merge that the user resolved), the application keeps the
state of the project just before it: the commit that the project was at, and
the date of the update. The comparison page of the application then shows the
user what the updates brought (the value "previous", see
project_comparison.py).

The kept state is the one before the first update that the user has not looked
at yet. A new update does not replace it while it waits: two updates in a row
show both in one comparison. When the comparison of that state is shown, the
record is marked as looked at: the page opens again the same way until the
next update, which then keeps a new state. A state that the project no longer
holds (the folder was cleared and cloned again) is replaced by the next
update as well. The changes that the user committed in the meantime are in the
comparison too: they are part of what changed since the kept state.

The record is a file of the cache folder of the project, one for each folder
of the computer: "last_update.json" in get_project_cache_dir(folder). The
synchronization knows the folder and the comparison page knows the root of the
same repository, so both find the same record. Changing the folder of a
project moves nothing, and forgetting a project erases nothing: the record
comes back when the project is opened again from that folder.

A record that cannot be read is the same as no record. A record that cannot be
written does not stop the update: it is logged, and the update goes on.
"""

import json
import logging
import os
import re
import tempfile
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional

from strictdoc.features.desktop.paths import get_project_cache_dir
from strictdoc.helpers.file_system import file_open_read_utf8

logger = logging.getLogger(__name__)

LAST_UPDATE_FILE_NAME = "last_update.json"
LAST_UPDATE_SCHEMA = 1

_COMMIT_PATTERN = re.compile(r"[0-9a-f]{40,64}")

_DATE_TEXT_FORMAT = "%Y-%m-%d %H:%M"

# One reader or writer of the record at a time: the update runs in a thread of
# the server, and the comparison page marks the record in another one.
_record_lock = threading.Lock()


@dataclass(frozen=True)
class LastUpdate:
    """
    The state of the project that an update left behind: the commit, the date
    of that update (ISO 8601 with the offset), and whether the user has looked
    at the comparison of this state.
    """

    commit: str
    date: str
    viewed: bool = False

    def get_date_text(self) -> str:
        """The date of the update, in the time of the computer."""
        return (
            datetime.fromisoformat(self.date)
            .astimezone()
            .strftime(_DATE_TEXT_FORMAT)
        )


def get_last_update_path(folder: str) -> Path:
    return get_project_cache_dir(folder) / LAST_UPDATE_FILE_NAME


def remember_update(
    folder: str,
    commit: str,
    *,
    is_in_history: Optional[Callable[[str], bool]] = None,
    now: Optional[datetime] = None,
) -> None:
    """
    Keep the commit that the project was at before an update, unless a state
    that the user has not looked at yet is kept already: that one stays, so
    that the comparison shows all the updates since. A state that was looked
    at, or that the project does not hold any more (is_in_history says so, and
    None means it holds it), is replaced. A commit that is not a full name is
    refused and logged. A failure of the write is logged, never raised.
    """
    if _COMMIT_PATTERN.fullmatch(commit) is None:
        logger.warning("An update was not kept: the commit is not a name.")
        return
    with _record_lock:
        current = read_last_update(folder)
        if (
            current is not None
            and not current.viewed
            and (is_in_history is None or is_in_history(current.commit))
        ):
            return
        moment = now if now is not None else datetime.now().astimezone()
        _write_last_update(
            folder,
            LastUpdate(commit, moment.isoformat(timespec="seconds")),
        )


def mark_viewed(
    folder: str,
    commit: str,
    *,
    is_head_unchanged: Optional[Callable[[], bool]] = None,
) -> None:
    """
    Tell that the comparison of the kept state was shown: the record stays
    as it is, so that the page opens again the same way, and the next update
    keeps a new state. Nothing happens when there is no record, or when the
    record holds another commit (an update replaced it while the page was
    built). is_head_unchanged tells that no update came in since the page took
    its files; it is asked while the record is locked, and when it says no
    (or fails), nothing is marked: the page did not show that update.
    """
    with _record_lock:
        current = read_last_update(folder)
        if current is None or current.viewed or current.commit != commit:
            return
        if is_head_unchanged is not None:
            try:
                if not is_head_unchanged():
                    return
            except Exception:
                logger.exception("The state was not marked as looked at.")
                return
        _write_last_update(
            folder, LastUpdate(current.commit, current.date, True)
        )


def read_last_update(folder: str) -> Optional[LastUpdate]:
    """
    The record of the folder, or None when there is none or when it cannot be
    read (a missing file, a text that is not JSON, a field that is not what it
    must be). It never raises.
    """
    path = get_last_update_path(folder)
    try:
        with file_open_read_utf8(str(path)) as file_:
            content = json.load(file_)
    except (OSError, ValueError, RecursionError):
        return None
    return _read_record(content)


def _read_record(content: Any) -> Optional[LastUpdate]:
    if not isinstance(content, dict):
        return None
    if content.get("schema") != LAST_UPDATE_SCHEMA:
        return None
    commit = content.get("commit")
    date = content.get("date")
    viewed = content.get("viewed")
    if not isinstance(commit, str) or _COMMIT_PATTERN.fullmatch(commit) is None:
        return None
    if not isinstance(date, str) or not isinstance(viewed, bool):
        return None
    try:
        datetime.fromisoformat(date)
    except ValueError:
        return None
    return LastUpdate(commit, date, viewed)


def _write_last_update(folder: str, record: LastUpdate) -> None:
    """Write the record atomically, as the settings are. Never raises."""
    path = get_last_update_path(folder)
    content = json.dumps(
        {
            "schema": LAST_UPDATE_SCHEMA,
            "commit": record.commit,
            "date": record.date,
            "viewed": record.viewed,
        },
        indent=2,
    )
    temporary_name: Optional[str] = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        file_descriptor, temporary_name = tempfile.mkstemp(
            dir=path.parent, prefix=path.name + ".", suffix=".tmp"
        )
        with os.fdopen(file_descriptor, "w", encoding="utf-8") as file_:
            file_.write(content + "\n")
            file_.flush()
            os.fsync(file_.fileno())
        os.replace(temporary_name, path)
    except OSError as error:
        logger.warning("The state before an update was not kept: %s", error)
        if temporary_name is not None and os.path.exists(temporary_name):
            try:
                os.unlink(temporary_name)
            except OSError:
                pass
