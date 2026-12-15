"""
The project picker of the sidebar, in the pages of a project of the desktop
application.

The picker lists the other projects of this computer: the projects of the
catalog that the application keeps a folder for, open or closed, and whose
folder exists. A project that was never opened here needs a folder, which the
home screen asks for. A project that the catalog no longer lists is not
offered either: the home screen shows it apart. With no catalog to read, or
with no home screen, the list is empty and the picker stays hidden, as the
picker of the web server does.

Choosing a project leaves the one of the page as it is. Its server keeps
running, and the existing rule of the number of kept servers stops the one that
was used the longest ago when there are too many. The changes that wait to be
sent keep going out, since the queue reads every folder that the application
keeps. An update or a save that is running ends under the gate of its project.
The change is refused while an editor is open in the page, so that nothing
typed is lost.

Each project has its own server, port and session cookie. The page posts the
choice to its own server, which asks the home screen for the address of the
chosen project in the same process, and the page then goes to that address.
The home screen opens a closed project from its folder first, with the checks
of the opening from the home screen. The home server is never loaded in the
window.

The two routes are not routes of the project. A middleware answers them, outside
the gate and the table of the roles: a change of project takes no gate, saves
nothing and is open to every role, like the route of the status.
"""

import json
import threading
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

import anyio.to_thread
from starlette.applications import Starlette
from starlette.responses import JSONResponse

from strictdoc.core.project_config import ProjectConfig
from strictdoc.features.desktop.project_runtime import (
    ProjectRuntime,
    get_project_runtime,
)
from strictdoc.features.desktop.project_status import (
    MAXIMUM_SIGNAL_BYTES,
    ASGIApp,
    Receive,
    Scope,
    Send,
)
from strictdoc.features.git_config.setup import find_project_root
from strictdoc.features.i18n.i18n import gettext

PROJECTS_PATH = "/__desktop/projects"
SWITCH_PATH = "/__desktop/switch"
# The longest wait for a project that is opened to be chosen.
SWITCH_WAIT_SECONDS = 120.0
MAXIMUM_IDENTIFIER_LENGTH = 512
_NO_STORE = {"Cache-Control": "no-store"}


@dataclass(frozen=True)
class SwitchEntry:
    """A project of the picker."""

    identifier: str
    title: str
    # The path of the project in the catalog, shown as the hint of the option.
    path: str
    # True for the project of the page.
    is_current: bool


@dataclass(frozen=True)
class SwitchAnswer:
    """
    The address that shows the chosen project, or the reason why it cannot be
    shown. Exactly one of the two is set.
    """

    url: Optional[str] = None
    refusal: Optional[str] = None


@dataclass(frozen=True)
class ProjectSwitcher:
    """What the home screen gives to the servers of the projects."""

    # Receives the folder of the project of the page.
    list_projects: Callable[[str], List[SwitchEntry]]
    # Receives the identifier of the chosen project.
    switch: Callable[[str], SwitchAnswer]


_switcher_lock = threading.Lock()
_switcher: Optional[ProjectSwitcher] = None


def set_project_switcher(switcher: ProjectSwitcher) -> None:
    """
    The home screen registers its switcher for the life of its application.
    The servers of the projects read it at each request: without a home
    screen, there is none.
    """
    global _switcher  # noqa: PLW0603
    with _switcher_lock:
        _switcher = switcher


def clear_project_switcher(switcher: ProjectSwitcher) -> None:
    """Forget the switcher, but only when it is the one that was given."""
    global _switcher  # noqa: PLW0603
    with _switcher_lock:
        if _switcher is switcher:
            _switcher = None


def get_project_switcher() -> Optional[ProjectSwitcher]:
    with _switcher_lock:
        return _switcher


class ProjectSwitchMiddleware:
    """
    Answers "GET /__desktop/projects" with the projects of the picker, and
    "POST /__desktop/switch" with the address of the chosen project or the
    reason why it cannot be shown.
    """

    def __init__(
        self,
        app: ASGIApp,
        *,
        folder: Optional[str],
        runtime: Optional[ProjectRuntime],
    ) -> None:
        self.app = app
        self._folder = folder
        self._runtime = runtime

    async def __call__(
        self, scope: Scope, receive: Receive, send: Send
    ) -> None:
        if scope["type"] == "http":
            if scope["path"] == PROJECTS_PATH and scope["method"] == "GET":
                response = await self._answer_projects()
                await response(scope, receive, send)
                return
            if scope["path"] == SWITCH_PATH and scope["method"] == "POST":
                response = await self._answer_switch(receive)
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)

    async def _answer_projects(self) -> JSONResponse:
        switcher = get_project_switcher()
        entries: List[SwitchEntry] = []
        if switcher is not None and self._folder is not None:
            folder = self._folder
            entries = await anyio.to_thread.run_sync(
                switcher.list_projects, folder
            )
        return JSONResponse(
            [
                {
                    "identifier": entry_.identifier,
                    "title": entry_.title,
                    "path": entry_.path,
                    "current": entry_.is_current,
                }
                for entry_ in entries
            ],
            headers=_NO_STORE,
        )

    async def _answer_switch(self, receive: Receive) -> JSONResponse:
        body = b""
        while True:
            message = await receive()
            body += message.get("body", b"")
            if not message.get("more_body", False):
                break
            if len(body) > MAXIMUM_SIGNAL_BYTES:
                break
        identifier = _parse_identifier(body)
        if identifier is None:
            return JSONResponse(
                {"error": "bad request"}, status_code=400, headers=_NO_STORE
            )
        switcher = get_project_switcher()
        if switcher is None:
            return JSONResponse(
                {"error": "no switch"}, status_code=404, headers=_NO_STORE
            )
        if self._runtime is not None and self._runtime.leases.is_editing():
            return JSONResponse(
                {"refusal": _get_editor_open_text()},
                status_code=409,
                headers=_NO_STORE,
            )
        answer = await anyio.to_thread.run_sync(switcher.switch, identifier)
        if answer.url is not None:
            return JSONResponse({"url": answer.url}, headers=_NO_STORE)
        return JSONResponse(
            {"refusal": answer.refusal}, status_code=409, headers=_NO_STORE
        )


def give_project_switch(
    application: Starlette, project_config: ProjectConfig
) -> None:
    """
    Add the picker of the sidebar to the application of a project.

    It is called after the other give functions: the middleware is the
    outermost one of the application, and only the session middleware of the
    local server surrounds it. The gate of the project never sees the change,
    which takes no gate and records nothing, and the table of the roles does
    not list it (every role may change projects, as it may read the status).
    """
    folder: Optional[str] = None
    if project_config.input_paths is not None:
        folder = find_project_root(project_config.input_paths[0])
    runtime = get_project_runtime(folder) if folder is not None else None
    application.add_middleware(
        ProjectSwitchMiddleware, folder=folder, runtime=runtime
    )


def _parse_identifier(body: bytes) -> Optional[str]:
    if len(body) > MAXIMUM_SIGNAL_BYTES:
        return None
    try:
        content: Any = json.loads(body)
    except ValueError:
        return None
    if not isinstance(content, dict):
        return None
    values: Dict[str, Any] = content
    identifier = values.get("identifier")
    if not isinstance(identifier, str):
        return None
    if len(identifier) == 0 or len(identifier) > MAXIMUM_IDENTIFIER_LENGTH:
        return None
    return identifier


def _get_editor_open_text() -> str:
    return gettext("An editor is open in this project: save or close it first.")
