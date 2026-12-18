"""
What the application does when the user closes a project, forgets it, or gives
it another folder, and what it reads to tell the user before.

Closing a project stops its web server and nothing else. The application
keeps the folder in its settings, so the sending queue goes on with the
changes that were not sent, and opening the project again asks for no folder.

Forgetting a project stops its server if it runs, and then the application
does not keep the folder any more: the sending queue does not read it. The
folder is not emptied or moved. The changes that were not sent and a choice
between two versions that waits stay in it, as Git keeps them, and they come
back when the user opens the project from that folder again.

Changing the folder of a project stops its server, forgets the old folder in
the sending queue and opens the project from the new folder. The old folder
stays as it is, in the same way.

Nothing is lost because nothing is deleted. Closing and the two other actions
are refused, with a message and without stopping anything, while an editor is
open in the project (its text would be lost) and while the gate of the project
stays taken (a save or an update is running).
"""

import logging
import os
from dataclasses import dataclass
from typing import Optional

from strictdoc.features.desktop.git_access import DesktopGitService, GitAccess
from strictdoc.features.desktop.project_gate import get_project_gate
from strictdoc.features.desktop.project_runtime import get_project_runtime
from strictdoc.features.desktop.project_servers import ProjectServerManager
from strictdoc.features.desktop.send_queue import GATE_TIMEOUT_SECONDS
from strictdoc.features.git_config.git_service import GitServiceError
from strictdoc.features.i18n.i18n import gettext

logger = logging.getLogger(__name__)

# The time that closing waits for a save or an update to end.
CLOSE_GATE_TIMEOUT_SECONDS = 10.0


@dataclass(frozen=True)
class FolderWork:
    """What a folder holds that the user must know before leaving it."""

    is_present: bool
    # The number of changes that the server does not have.
    unsent_count: int
    # A choice between the version of the user and the one of a colleague
    # waits in the folder.
    is_choice_waiting: bool
    # An editor is open in the project of the folder.
    is_editing: bool


def read_folder_work(folder: str, git_access: GitAccess) -> FolderWork:
    """
    Read the work of a folder. The page that asks to forget a project or to
    change its folder shows it, and the action checks again. A folder that is
    gone, a folder that is not a clone and a project that is busy give zero and
    false: the page can be shown anyway.
    """
    if not os.path.isdir(folder):
        return FolderWork(
            is_present=False,
            unsent_count=0,
            is_choice_waiting=False,
            is_editing=False,
        )
    is_editing = get_project_runtime(folder).leases.is_editing()
    unsent_count = 0
    is_choice_waiting = False
    gate = get_project_gate(folder)
    if gate.acquire(timeout=GATE_TIMEOUT_SECONDS):
        try:
            service = DesktopGitService(folder, git_access)
            unsent_commits = service.read_unsent_commits(folder)
            if unsent_commits is not None:
                unsent_count = unsent_commits.count
            is_choice_waiting = service.is_operation_in_progress(folder)
        except (GitServiceError, OSError):
            unsent_count = 0
            is_choice_waiting = False
        finally:
            gate.release()
    return FolderWork(
        is_present=True,
        unsent_count=unsent_count,
        is_choice_waiting=is_choice_waiting,
        is_editing=is_editing,
    )


def close_project(
    manager: ProjectServerManager,
    identifier: str,
    folder: Optional[str],
    *,
    gate_timeout_seconds: float = CLOSE_GATE_TIMEOUT_SECONDS,
) -> Optional[str]:
    """
    Stop the server of a project. It returns None when the project is closed,
    or when it did not run, and else the text that says why it stays open: an
    editor is open in it, or a save or an update does not end in time. Nothing
    is stopped in that case.

    The folder is None for a project that has none in the settings: no editor
    or gate is then to be found. The requests that are running, and the ones
    that wait for the gate, end before the server stops, within the delay of
    the stop. A request that is still there after that delay is cancelled.

    When the server is stopped, the function takes the gate once more and
    gives it back: a save that started in the window before the stop has then
    ended, with its commit, and the commit does not notify the sending queue
    after the caller forgot the folder. The same wait happens for a project
    that is already stopped (the application stopped its server to keep fewer
    servers): a save may still end its commit. If a save still holds the gate
    after the delay, the project stays closed and the function says so in the
    log.
    """
    if identifier not in manager.get_open_identifiers():
        if folder is not None:
            _wait_for_commits(identifier, folder, gate_timeout_seconds)
        return None
    if folder is None:
        manager.stop_project(identifier)
        return None
    if get_project_runtime(folder).leases.is_editing():
        return _get_editor_open_text()
    gate = get_project_gate(folder)
    if not gate.acquire(timeout=gate_timeout_seconds):
        return gettext(
            "The project is saving or updating: try again in a moment."
        )
    try:
        # The wait for the gate can be long: an editor may have opened in
        # the meantime. The gate is held for this check only: the stop
        # waits for the requests that run, and a request that waits for the
        # gate would wait until uvicorn gives up if the stop held it
        # (uvicorn then cancels the request without an answer). A save that
        # starts after the check ends before the server stops, with its
        # commit, when it takes less than the delay of the stop.
        if get_project_runtime(folder).leases.is_editing():
            return _get_editor_open_text()
    finally:
        gate.release()
    manager.stop_project(identifier)
    # The server is stopped: no write starts. Wait for the commit of a save
    # that started in the window, so that it ends before the caller forgets
    # the folder.
    _wait_for_commits(identifier, folder, gate_timeout_seconds)
    return None


def _wait_for_commits(
    identifier: str, folder: str, gate_timeout_seconds: float
) -> None:
    gate = get_project_gate(folder)
    if gate.acquire(timeout=gate_timeout_seconds):
        gate.release()
    else:
        logger.warning(
            "The project %s is closed, but a save still holds the gate of "
            "%s after %s seconds.",
            identifier,
            folder,
            gate_timeout_seconds,
        )


def _get_editor_open_text() -> str:
    return gettext("An editor is open in this project: save or close it first.")
