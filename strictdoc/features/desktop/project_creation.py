"""
The creation of a new project from the home screen of the desktop application.

Who creates. A platform administrator: a user who is signed in to the server
and to Keycloak, under one account, and whose Keycloak token lists exactly the
group /strictdoc/_platform/admins. Offline, or with the simulated catalog,
nobody creates. The check is made again at each step on the server side, not
only to hide the button (get_creation_refusal).

What is created, in this order. The skeleton of "strictdoc new" goes into a
folder that the administrator chooses, with the title that was typed. It
becomes the first local record on "main". The project is created on the server
under the root of the projects, with the folders that are missing under that
root. The first content is sent. The folder is kept in the settings, and the
catalog is read again, which lists the project. The application creates no
Keycloak group: the screen lists the five groups to create.

The token of the creation. The ordinary token of the session reads, and
"read_api" does not create a project. The creation asks one more permission,
of the scope "api", at the time the administrator confirms, through the same
OAuth application, the same loopback callback and PKCE. The token that comes
back lives in memory, in the thread of the creation and in one field of the
creator that revokes it at the end: no keeper, no setting, no cache, no job,
no message and no log holds it. It serves the calls of the creation only and
never goes to Git: the first sending uses the ordinary token, like any
sending. It must belong to the account of the session. It is revoked at the
end of the work, with or without success, and at the closing of the
application when the work still runs (ProjectCreator.close).

What a failure leaves. A step that fails before the project exists on the
server puts the local folder back as it was, and the message says that nothing
was created, with the folders of the server that were created and stay empty
(deleting them needs the Owner role). Once the project exists, nothing is
removed. A first sending that fails keeps the folder: the send queue sends the
content as soon as the server accepts it. A lost answer is settled by reading
the project again. When even that fails, the folder keeps its skeleton, with
no remote, and the message names it. There is no journal of the creation that
survives a restart of the application.
"""

import logging
import os
import re
import string
import threading
import uuid
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Dict, List, NoReturn, Optional, Tuple

from git import Repo
from git.exc import GitError
from gitlab.exceptions import GitlabError, GitlabGetError

from strictdoc.commands.new_command import NewCommand
from strictdoc.features.desktop.catalog_cache import CatalogCache
from strictdoc.features.desktop.commit_author import get_commit_author
from strictdoc.features.desktop.git_access import DesktopGitService, GitAccess
from strictdoc.features.desktop.gitlab_client import (
    create_gitlab_client,
    is_same_gitlab,
)
from strictdoc.features.desktop.oauth_gitlab import (
    GitLabTokens,
    GitLabUser,
    PendingSignIn,
    PendingSignIns,
    build_authorization_url,
    create_code_challenge,
    create_redirect_uri,
    exchange_code,
    fetch_user,
    is_sign_in_configured,
    revoke_token,
)
from strictdoc.features.desktop.oidc_keycloak import (
    get_token_groups,
    is_keycloak_used,
    is_same_keycloak,
    is_same_user,
)
from strictdoc.features.desktop.project_opener import ProjectOpener
from strictdoc.features.desktop.send_queue import (
    SendQueue,
    is_destination_allowed,
)
from strictdoc.features.desktop.settings import DesktopSettings, load_settings
from strictdoc.features.desktop.token_store import SignInStatus, TokenKeeper
from strictdoc.features.desktop.workspace import restore_folder
from strictdoc.features.git_config.config import GitConfig
from strictdoc.features.git_config.git_service import GitServiceError
from strictdoc.features.git_config.gitlab_service import (
    GROUP_PATH_PATTERN,
    GitLabService,
    GitLabServiceError,
)
from strictdoc.features.i18n.i18n import gettext
from strictdoc.features.roles.role_service import (
    GROUP_ROLES,
    GroupRoleService,
    get_project_groups,
)

logger = logging.getLogger(__name__)

# The permission that the creation asks, for this use only.
CREATION_SCOPES = "api"
MAXIMUM_PATH_SEGMENTS = 5
# The name of a folder or of a project: 1 to 64 letters, digits, "-" or "_",
# that starts and ends with a letter or a digit. It is stricter than the
# patterns of gitlab_service.py, which therefore accept it.
PATH_SEGMENT_PATTERN = re.compile(
    r"^[A-Za-z0-9](?:[A-Za-z0-9_-]{0,62}[A-Za-z0-9])?$"
)
MAXIMUM_TITLE_LENGTH = 120
DEFAULT_BRANCH = "main"
# The creations whose job the application remembers.
MAXIMUM_KEPT_JOBS = 16
# The seconds that the closing of the application waits for a creation.
CLOSE_WAIT_SECONDS = 5.0

_CONFIG_TITLE_LINE = 'project_title="Hello World",'
_REFUSED_RESPONSE_CODES = (400, 401, 403, 404, 409)
_TAKEN_RESPONSE_CODES = (400, 409)
_FORBIDDEN_RESPONSE_CODES = (401, 403)


class CreationError(Exception):
    """
    The creation stopped. The message is for the user and holds no secret.
    """


class CreationStep(str, Enum):
    CHECKING = "checking"
    PREPARING = "preparing"
    CREATING = "creating"
    SENDING = "sending"


class CreationState(str, Enum):
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


@dataclass(frozen=True)
class CreationRequest:
    """What the administrator confirmed. It holds no token."""

    path: str
    title: str
    folder: str
    username: str


@dataclass
class CreationJob:
    """The progress and the result of one creation. It holds no token."""

    job_id: str
    path: str
    title: str
    folder: str
    # The five Keycloak groups to create, in the order of the roles.
    groups: List[str]
    state: CreationState = CreationState.RUNNING
    step: CreationStep = CreationStep.CHECKING
    # The text of a creation that failed, for the user.
    message: str = ""
    # What else the user has to know: the folders left empty, the first
    # content that waits.
    notices: List[str] = field(default_factory=list)
    # The project exists on the server: nothing of it is ever removed.
    is_created: bool = False
    # The identifier of the project in the catalog, once the creation worked.
    identifier: str = ""
    is_sent: bool = False


def get_projects_root(settings: DesktopSettings) -> str:
    """The folder of the server that holds the projects, as written."""
    return settings.gitlab_projects_root.strip().strip("/")


def is_platform_administrator_signed_in(
    settings: DesktopSettings, keeper: TokenKeeper, keycloak: TokenKeeper
) -> bool:
    """
    True when the user is signed in to the server and to Keycloak, with the
    same account, and the Keycloak token lists exactly the group of the
    platform administrators: not another case, not a sub-group, not the
    readers of the platform, not the administrator of one project.
    """
    groups = _read_groups(settings, keeper, keycloak)
    return groups is not None and GroupRoleService().is_platform_administrator(
        groups
    )


def get_creation_refusal(
    settings: DesktopSettings, keeper: TokenKeeper, keycloak: TokenKeeper
) -> Optional[str]:
    """The text that says why the user cannot create a project, or None."""
    if not is_keycloak_used(settings):
        return gettext("Creating projects is not available with this catalog.")
    groups = _read_groups(settings, keeper, keycloak)
    if groups is None:
        return gettext(
            "Creating a project needs the connection to the server: sign "
            "in, or wait for the network."
        )
    if not GroupRoleService().is_platform_administrator(groups):
        return gettext(
            "Only the administrators of the platform create projects."
        )
    root = get_projects_root(settings)
    if GROUP_PATH_PATTERN.fullmatch(root) is None:
        return gettext(
            "The root of the projects in the settings is not valid: %(root)s."
        ) % {"root": root}
    return None


def check_project_path(path: str, root: str) -> Tuple[str, Optional[str]]:
    """
    The path of the project under the root, cleaned, and the text that
    refuses it, or None. The path has 1 to 5 names separated by "/", none of
    them the name of a group of the roles, and does not begin with the root.
    """
    cleaned = path.strip(string.whitespace + "/")
    if len(cleaned) == 0:
        return cleaned, gettext("Enter the path of the project.")
    segments = cleaned.split("/")
    if len(segments) > MAXIMUM_PATH_SEGMENTS or any(
        PATH_SEGMENT_PATTERN.fullmatch(segment_) is None
        for segment_ in segments
    ):
        return cleaned, gettext(
            "The path %(path)s is not valid: use 1 to 5 names separated by "
            '"/", each of 1 to 64 letters, digits, "-" or "_", starting and '
            "ending with a letter or a digit."
        ) % {"path": cleaned}
    for segment_ in segments:
        if segment_.casefold() in GROUP_ROLES:
            return cleaned, gettext(
                "The name %(name)s is kept for the groups of the roles: "
                "choose another name."
            ) % {"name": segment_}
    folded_root = root.casefold()
    folded_path = cleaned.casefold()
    if len(folded_root) > 0 and (
        folded_path == folded_root or folded_path.startswith(folded_root + "/")
    ):
        return cleaned, gettext("Type the path under %(root)s, without it.") % {
            "root": root
        }
    return cleaned, None


def check_project_title(title: str) -> Tuple[str, Optional[str]]:
    """The title with its spaces reduced, and the text that refuses it."""
    cleaned = " ".join(title.split())
    if (
        len(cleaned) == 0
        or len(cleaned) > MAXIMUM_TITLE_LENGTH
        or not cleaned.isprintable()
    ):
        return cleaned, gettext(
            "The title of a project has 1 to 120 characters, with no control "
            "character."
        )
    return cleaned, None


def check_new_folder(folder: str, settings: DesktopSettings) -> Optional[str]:
    """
    The text that refuses the folder, or None. The folder is accepted when it
    does not exist and its parent does, or when it is empty. It is refused
    when it holds a project of this computer, is inside one, or is where one
    stands.
    """
    full_path = os.path.abspath(os.path.expanduser(folder))
    for kept_folder_ in settings.project_folders.values():
        if _is_folder_of_other_project(full_path, kept_folder_):
            return gettext(
                "The folder %(folder)s holds a project of this computer, or "
                "is inside one."
            ) % {"folder": full_path}
    if os.path.lexists(full_path) and not os.path.isdir(full_path):
        return gettext("%(folder)s is a file, not a folder.") % {
            "folder": full_path
        }
    if os.path.isdir(full_path):
        try:
            is_empty = len(os.listdir(full_path)) == 0
        except OSError:
            is_empty = False
        if not is_empty:
            return gettext(
                "The folder %(folder)s is not empty. Choose a new folder or "
                "an empty one."
            ) % {"folder": full_path}
        return None
    parent = os.path.dirname(full_path)
    if not os.path.isdir(parent):
        return gettext("The parent folder %(folder)s does not exist.") % {
            "folder": parent
        }
    return None


def get_groups_to_create(path: str) -> List[str]:
    """
    The five Keycloak groups of the project, in the order of the roles, with
    the path as it was typed.
    """
    return list(get_project_groups(path).values())


def find_collision(client: Any, root: str, path: str) -> Optional[str]:
    """
    The text that says what already holds the path on the server, or None: a
    project at the path, a folder at the path, a project at a parent path (a
    project holds no folder). The server finds a path without the case, and so
    does this function. Raise CreationError when the server does not answer.
    """
    segments = path.split("/")
    full_path = f"{root}/{path}"
    if _exists(client.projects, full_path):
        return gettext("A project already has the path %(path)s.") % {
            "path": path
        }
    if _exists(client.groups, full_path):
        return gettext(
            "The path %(path)s is already a folder of projects on the server."
        ) % {"path": path}
    for depth_ in range(1, len(segments)):
        parent = "/".join(segments[:depth_])
        if _exists(client.projects, f"{root}/{parent}"):
            return gettext(
                "%(path)s is a project: a project cannot hold another project."
            ) % {"path": parent}
    return None


def write_project_skeleton(folder: str, title: str) -> List[str]:
    """
    Write the files of "strictdoc new" in the folder, with the title in the
    configuration, and return the absolute paths of the files. Raise OSError
    when the disk refuses, and ValueError when the skeleton has no title line.
    """
    directories, files = NewCommand._get_template_files(Path(folder))
    for directory_ in directories:
        directory_.mkdir(parents=True, exist_ok=True)
    written: List[str] = []
    for file_path_, text_ in files.items():
        file_path_.write_text(
            _set_title(text_, title)
            if file_path_.name == "strictdoc_config.py"
            else text_,
            encoding="utf-8",
        )
        written.append(str(file_path_))
    return written


class ProjectCreator:
    """
    The creations of projects: the permission that the administrator gives, and
    the work that one thread does with it, one creation at a time.
    """

    def __init__(
        self,
        *,
        settings_path: Optional[Path],
        keeper: TokenKeeper,
        keycloak: TokenKeeper,
        git_access: GitAccess,
        opener: ProjectOpener,
        send_queue: SendQueue,
        cache: CatalogCache,
        create_client: Callable[[str, str], Any] = create_gitlab_client,
        revoke: Callable[..., bool] = revoke_token,
    ) -> None:
        self._settings_path: Optional[Path] = settings_path
        self._keeper: TokenKeeper = keeper
        self._keycloak: TokenKeeper = keycloak
        self._git_access: GitAccess = git_access
        self._opener: ProjectOpener = opener
        self._send_queue: SendQueue = send_queue
        self._cache: CatalogCache = cache
        self._create_client: Callable[[str, str], Any] = create_client
        self._revoke: Callable[..., bool] = revoke
        self._pending_sign_ins: PendingSignIns = PendingSignIns()
        # The confirmed creations that wait for the permission, by state.
        self._requests: Dict[str, CreationRequest] = {}
        self._jobs: Dict[str, CreationJob] = {}
        self._is_busy: bool = False
        self._thread: Optional[threading.Thread] = None
        # The token of the creation that runs, in memory only, until the one
        # who comes first (the end of the work, or the closing) revokes it.
        self._live_tokens: Optional[Tuple[PendingSignIn, GitLabTokens]] = None
        self._lock: threading.Lock = threading.Lock()

    def prepare(self, request: CreationRequest, port: int) -> str:
        """
        Keep the confirmed creation and return the address of the page where
        the server asks the administrator for the permission of the creation.
        Raise CreationError when the settings do not allow the sign-in.
        """
        settings = load_settings(self._settings_path)
        if not is_sign_in_configured(settings):
            raise CreationError(
                gettext(
                    "The sign-in needs the address of the server and the "
                    "identifier of the OAuth application in the settings."
                )
            )
        pending = self._pending_sign_ins.create(
            gitlab_url=settings.gitlab_url.strip(),
            client_id=settings.oauth_client_id.strip(),
            redirect_uri=create_redirect_uri(port),
        )
        with self._lock:
            # The states that the pending sign-ins dropped go too.
            for state_ in list(self._requests):
                if not self._pending_sign_ins.is_valid_state(state_):
                    del self._requests[state_]
            self._requests[pending.state] = request
        return build_authorization_url(
            gitlab_url=pending.gitlab_url,
            client_id=pending.client_id,
            redirect_uri=pending.redirect_uri,
            state=pending.state,
            code_challenge=create_code_challenge(pending.code_verifier),
            scopes=CREATION_SCOPES,
        )

    def is_valid_state(self, state: str) -> bool:
        return self._pending_sign_ins.is_valid_state(state)

    def refuse(self, state: str) -> None:
        """The server called back with an error: the creation is over."""
        self._pending_sign_ins.take(state)
        with self._lock:
            self._requests.pop(state, None)

    def complete(self, state: str, code: str) -> CreationJob:
        """
        Exchange the code for the token of the creation, check that it is the
        token of the account of the session, and start the work in a thread.
        Raise CreationError and OAuthError: then nothing was created and the
        token, if there was one, is revoked.
        """
        pending = self._pending_sign_ins.take(state)
        with self._lock:
            request = self._requests.pop(state, None)
        if pending is None or request is None:
            raise CreationError(_get_unknown_creation_text())
        with self._lock:
            if self._is_busy:
                raise CreationError(_get_busy_text())
            self._is_busy = True
        try:
            return self._start(pending, request, code)
        except BaseException:
            with self._lock:
                self._is_busy = False
            raise

    def get_job(self, job_id: str) -> Optional[CreationJob]:
        with self._lock:
            return self._jobs.get(job_id)

    def is_running(self) -> bool:
        with self._lock:
            return self._is_busy

    def close(self) -> None:
        """
        The application closes: wait a little for the creation that runs, then
        revoke its token whatever happens. The thread of the work dies with
        the process and would not revoke it.
        """
        with self._lock:
            thread = self._thread
        if thread is not None:
            thread.join(CLOSE_WAIT_SECONDS)
            if thread.is_alive():
                self._log_unfinished_jobs()
        self._release_tokens()

    def _start(
        self, pending: PendingSignIn, request: CreationRequest, code: str
    ) -> CreationJob:
        tokens = exchange_code(pending, code)
        with self._lock:
            self._live_tokens = (pending, tokens)
        try:
            user = fetch_user(pending.gitlab_url, tokens.access_token)
            session = self._keeper.session
            if (
                session is None
                or not is_same_gitlab(
                    self._keeper.gitlab_url, pending.gitlab_url
                )
                or not _is_same_account(user, session.user)
                or request.username.casefold()
                != session.user.username.casefold()
            ):
                raise CreationError(
                    gettext(
                        "The permission was given by another account than "
                        "yours. Nothing was created."
                    )
                )
            job = CreationJob(
                job_id=uuid.uuid4().hex,
                path=request.path,
                title=request.title,
                folder=request.folder,
                groups=get_groups_to_create(request.path),
            )
            thread = threading.Thread(
                target=self._run,
                args=(job, request, pending, tokens, session.user),
                name="strictdoc-create-project",
                daemon=True,
            )
            # A thread that does not start leaves no job that runs forever.
            thread.start()
            with self._lock:
                self._thread = thread
                self._jobs[job.job_id] = job
                while len(self._jobs) > MAXIMUM_KEPT_JOBS:
                    del self._jobs[next(iter(self._jobs))]
        except BaseException:
            self._release_tokens()
            raise
        return job

    def _run(
        self,
        job: CreationJob,
        request: CreationRequest,
        pending: PendingSignIn,
        tokens: Optional[GitLabTokens],
        user: GitLabUser,
    ) -> None:
        """
        The work of the thread. The token is held by this function, by the
        calls that it makes and by `_live_tokens`, so that the closing of the
        application can revoke it. The work revokes it when it ends.
        """
        final_state = CreationState.FAILED
        try:
            self._create(job, request, pending, tokens, user)
            final_state = CreationState.DONE
        except CreationError as error:
            job.message = str(error)
        except Exception as error:  # noqa: BLE001
            # Only the step and the class: the text of an error of the server
            # or of requests can hold an address with a code.
            logger.warning(
                "project creation failed at %s: %s",
                job.step.value,
                type(error).__name__,
            )
            job.message = gettext(
                "The creation stopped on an unexpected error. Refresh the "
                "catalog to see whether the project exists. The folder "
                "%(folder)s keeps what was written."
            ) % {"folder": request.folder}
        finally:
            self._release_tokens()
            tokens = None
            job.state = final_state
            with self._lock:
                self._is_busy = False

    def _log_unfinished_jobs(self) -> None:
        """Say what the closing leaves behind: the folder and the step."""
        with self._lock:
            unfinished = [
                job_
                for job_ in self._jobs.values()
                if job_.state is CreationState.RUNNING
            ]
        for job_ in unfinished:
            logger.warning(
                "The application closed during a project creation at the "
                "step %s. The folder %s and the project on the server may "
                "be left incomplete.",
                job_.step.value,
                job_.folder,
            )

    def _release_tokens(self) -> None:
        """Revoke the token of the creation, once, and forget it."""
        with self._lock:
            live_tokens = self._live_tokens
            self._live_tokens = None
        if live_tokens is None:
            return
        pending, tokens = live_tokens
        for token_ in (tokens.access_token, tokens.refresh_token):
            if token_ is not None:
                self._revoke(
                    gitlab_url=pending.gitlab_url,
                    client_id=pending.client_id,
                    token=token_,
                )

    def _create(
        self,
        job: CreationJob,
        request: CreationRequest,
        pending: PendingSignIn,
        tokens: Optional[GitLabTokens],
        user: GitLabUser,
    ) -> None:
        if tokens is None:
            raise CreationError(_get_unknown_creation_text())
        settings = load_settings(self._settings_path)
        # The administrator is checked again, with a Keycloak token read now.
        refusal = get_creation_refusal(settings, self._keeper, self._keycloak)
        if refusal is not None:
            raise CreationError(refusal)
        root = get_projects_root(settings)
        segments = request.path.split("/")
        client = self._create_client(pending.gitlab_url, tokens.access_token)
        work = _Work(
            job=job,
            request=request,
            client=client,
            root=root,
            full_path=f"{root}/{request.path}",
            folder=os.path.abspath(request.folder),
            user=user,
        )

        job.step = CreationStep.CHECKING
        self._check_server(work, segments)

        job.step = CreationStep.PREPARING
        self._prepare_folder(work)

        job.step = CreationStep.CREATING
        project = self._create_on_server(work, pending, segments)
        identifier = str(project.id)
        url = str(project.http_url_to_repo)
        if not is_destination_allowed(url, self._keeper.gitlab_url):
            raise CreationError(
                gettext(
                    "The server gave the project an address on another "
                    "server: its first content is not sent."
                )
            )
        DesktopGitService(work.folder, self._git_access).add_remote(
            work.folder, url
        )

        job.step = CreationStep.SENDING
        job.is_sent = self._send_first_content(work.folder)
        job.identifier = identifier
        try:
            self._opener.remember_folder(identifier, work.folder)
        except OSError as error:
            raise CreationError(
                _get_unreadable_text(request.path, work.folder)
            ) from error
        self._cache.expire()
        if not job.is_sent:
            self._send_queue.notify(work.folder)
            self._send_queue.wake()

    def _check_server(self, work: "_Work", segments: List[str]) -> None:
        """
        Step 1: the root is read with the account, the folders that are
        missing under it are listed, and nothing holds the path.
        """
        self._check_root(work.client, work.root)
        work.missing_folders = self._list_missing_folders(
            work.client, work.root, segments[:-1]
        )
        collision = find_collision(work.client, work.root, work.request.path)
        if collision is not None:
            raise CreationError(collision)

    @staticmethod
    def _check_root(client: Any, root: str) -> None:
        """
        The root must be readable with the account, each of its folders: the
        creation makes every folder that it does not find, from the top down,
        and must never make one at or above the root.
        """
        segments = root.split("/")
        for depth_ in range(1, len(segments) + 1):
            try:
                client.groups.get("/".join(segments[:depth_]))
            except GitlabError as error:
                if error.response_code is None or error.response_code >= 500:
                    raise CreationError(_get_unreachable_text()) from error
                raise CreationError(
                    gettext(
                        "The root of the projects %(root)s cannot be read on "
                        "the server with your account."
                    )
                    % {"root": root}
                ) from error
            except OSError as error:
                raise CreationError(_get_unreachable_text()) from error

    @staticmethod
    def _list_missing_folders(
        client: Any, root: str, parents: List[str]
    ) -> List[str]:
        """The folders under the root that the creation has to make."""
        missing: List[str] = []
        for depth_ in range(1, len(parents) + 1):
            folder_path = f"{root}/" + "/".join(parents[:depth_])
            if len(missing) == 0 and _exists(client.groups, folder_path):
                continue
            missing.append(folder_path)
        return missing

    def _prepare_folder(self, work: "_Work") -> None:
        """
        Step 2: write the skeleton in the folder and record it. A failure puts
        the folder back as it was.
        """
        settings = load_settings(self._settings_path)
        refusal = check_new_folder(work.folder, settings)
        if refusal is not None:
            raise CreationError(refusal)
        work.was_folder_present = os.path.isdir(work.folder)
        session = self._keeper.session
        try:
            if session is None:
                raise _FolderRefusal(gettext("Nobody is signed in."))
            paths = write_project_skeleton(work.folder, work.request.title)
            repository = Repo.init(
                work.folder,
                initial_branch=DEFAULT_BRANCH,
                env=self._git_access.build_environment(is_network=False),
            )
            repository.close()
            is_committed = DesktopGitService(
                work.folder, self._git_access
            ).commit_paths(
                paths,
                f"Create the project {work.request.title}",
                get_commit_author(session.user, self._keeper.gitlab_url),
            )
            if not is_committed:
                raise _FolderRefusal(gettext("Nothing was recorded."))
        except (_FolderRefusal, OSError) as error:
            # The text of a refusal of ours or of the disk is for the user.
            restore_folder(work.folder, work.was_folder_present)
            raise CreationError(
                _get_clean_failure_text(work.folder)
                + " "
                + gettext("The folder could not be prepared (%(reason)s).")
                % {"reason": error}
            ) from error
        except (ValueError, GitError, GitServiceError) as error:
            # The text of an error of Git names the tool and its command: only
            # the step and the class go to the log.
            logger.warning(
                "project creation failed at %s: %s",
                CreationStep.PREPARING.value,
                type(error).__name__,
            )
            restore_folder(work.folder, work.was_folder_present)
            raise CreationError(_get_clean_failure_text(work.folder)) from error

    def _create_on_server(
        self, work: "_Work", pending: PendingSignIn, segments: List[str]
    ) -> Any:
        """
        Step 3 and 4: create the project, then read it back. It returns the
        project of the server.
        """
        service = GitLabService(
            GitConfig(gitlab_url=pending.gitlab_url), client=work.client
        )
        group_path = "/".join([work.root, *segments[:-1]])
        project: Any = None
        created_url = ""
        is_lost = False
        try:
            created_url = service.create_repository(group_path, segments[-1])
        except GitLabServiceError as error:
            is_lost, code = _classify_failure(error.__cause__)
            if not is_lost:
                self._refuse_cleanly(work, code)
        except OSError:
            is_lost = True
        if is_lost:
            project = self._settle_lost_answer(work)
        work.job.is_created = True
        if project is None:
            try:
                project = work.client.projects.get(work.full_path)
            except (GitlabError, OSError) as error:
                self._add_remote_if_allowed(work, created_url)
                raise CreationError(
                    _get_unreadable_text(work.request.path, work.folder)
                ) from error
        return project

    def _settle_lost_answer(self, work: "_Work") -> Any:
        """
        The server may have made the project although the answer was lost:
        read it. The project of the account is the result; an absent project,
        or one of somebody else, is a refusal; an unreadable answer is an
        unknown state, which keeps the folder. So is a project without a
        creator, or an account without a number: the project may be ours.
        """
        try:
            project = work.client.projects.get(work.full_path)
        except GitlabGetError as error:
            if error.response_code == 404:
                self._refuse_cleanly(work, None)
            self._raise_unknown_state(work, error)
        except (GitlabError, OSError) as error:
            self._raise_unknown_state(work, error)
        creator_id = getattr(project, "creator_id", None)
        if creator_id is None or work.user.user_id <= 0:
            # The server does not tell who made it, or the account is not
            # known: the project may be ours.
            self._raise_unknown_state(work, ValueError("creator unknown"))
        if creator_id == work.user.user_id:
            return project
        self._refuse_cleanly(work, 409)

    @staticmethod
    def _raise_unknown_state(work: "_Work", error: BaseException) -> NoReturn:
        raise CreationError(
            gettext(
                "The server did not answer while it created the project, "
                "which may exist: refresh the catalog. The folder "
                "%(folder)s keeps the first content and the application "
                "does not use it."
            )
            % {"folder": work.folder}
        ) from error

    def _refuse_cleanly(
        self, work: "_Work", response_code: Optional[int]
    ) -> NoReturn:
        """
        The project does not exist: put the folder back, name the folders of
        the server that were made and stay empty, and stop.
        """
        restore_folder(work.folder, work.was_folder_present)
        texts = [_get_clean_failure_text(work.folder)]
        if response_code in _TAKEN_RESPONSE_CODES:
            texts.append(
                gettext("A project already has the path %(path)s.")
                % {"path": work.request.path}
            )
        elif response_code in _FORBIDDEN_RESPONSE_CODES:
            texts.append(
                gettext(
                    "Your account may not create projects under %(root)s on "
                    "the server."
                )
                % {"root": work.root}
            )
        created = [
            folder_
            for folder_ in work.missing_folders
            if self._is_reachable_group(work.client, folder_)
        ]
        if len(created) > 0:
            work.job.notices.append(
                gettext(
                    "These folders were created on the server and stay "
                    "empty: %(folders)s."
                )
                % {"folders": ", ".join(created)}
            )
        raise CreationError(" ".join(texts))

    @staticmethod
    def _is_reachable_group(client: Any, folder_path: str) -> bool:
        try:
            client.groups.get(folder_path)
        except (GitlabError, OSError):
            return False
        return True

    def _add_remote_if_allowed(self, work: "_Work", url: str) -> None:
        """The project exists but cannot be read: keep its address."""
        if not is_destination_allowed(url, self._keeper.gitlab_url):
            return
        try:
            DesktopGitService(work.folder, self._git_access).add_remote(
                work.folder, url
            )
        except (OSError, GitError, GitServiceError):
            pass

    def _send_first_content(self, folder: str) -> bool:
        """
        Step 6: send the first content with the ordinary token of the session.
        False when it did not go: the send queue takes it from there.
        """
        try:
            DesktopGitService(folder, self._git_access).push(folder)
        except (OSError, GitError, GitServiceError):
            return False
        return True


@dataclass
class _Work:
    """What the steps of one creation share. It holds no token."""

    job: CreationJob
    request: CreationRequest
    client: Any
    root: str
    full_path: str
    folder: str
    user: GitLabUser
    was_folder_present: bool = False
    missing_folders: List[str] = field(default_factory=list)


class _FolderRefusal(Exception):
    """The folder cannot be prepared, for a reason that the user can read."""


def _read_groups(
    settings: DesktopSettings, keeper: TokenKeeper, keycloak: TokenKeeper
) -> Optional[Tuple[str, ...]]:
    """
    The groups of the Keycloak token, read now, when the user is signed in to
    the server and to Keycloak of the settings with one account. None
    otherwise.
    """
    if not is_keycloak_used(settings):
        return None
    session = keeper.session
    if (
        session is None
        or keeper.status is not SignInStatus.SIGNED_IN
        or not is_same_gitlab(keeper.gitlab_url, settings.gitlab_url)
    ):
        return None
    keycloak_session = keycloak.session
    if (
        keycloak_session is None
        or not is_same_keycloak(keycloak.gitlab_url, settings.keycloak_url)
        or not is_same_user(session.user, keycloak_session.user)
    ):
        return None
    token = keycloak.get_access_token()
    if token is None:
        return None
    return get_token_groups(token)


def _is_same_account(first_user: GitLabUser, second_user: GitLabUser) -> bool:
    if first_user.username.casefold() != second_user.username.casefold():
        return False
    return not (
        first_user.user_id > 0
        and second_user.user_id > 0
        and first_user.user_id != second_user.user_id
    )


def _is_folder_of_other_project(folder: str, kept_folder: str) -> bool:
    """True when the folders are one, or one holds the other."""
    first = os.path.normcase(os.path.realpath(folder))
    second = os.path.normcase(os.path.realpath(kept_folder))
    return (
        first == second
        or first.startswith(second + os.sep)
        or second.startswith(first + os.sep)
    )


def _exists(manager: Any, full_path: str) -> bool:
    """True when the server has the project or the folder at the path."""
    try:
        manager.get(full_path)
    except GitlabGetError as error:
        if error.response_code == 404:
            return False
        raise CreationError(_get_unreachable_text()) from error
    except (GitlabError, OSError) as error:
        raise CreationError(_get_unreachable_text()) from error
    return True


def _classify_failure(
    cause: Optional[BaseException],
) -> Tuple[bool, Optional[int]]:
    """
    Whether the answer of the server was lost (the project may exist), and
    the code of a refusal. A refusal comes with a code of 4xx, or with no
    cause at all (the service refused before any call).
    """
    if cause is None:
        return False, None
    if isinstance(cause, GitlabError):
        code = cause.response_code
        if code is None or code >= 500:
            return True, code
        return False, code
    return True, None


def _set_title(text: str, title: str) -> str:
    if _CONFIG_TITLE_LINE not in text:
        raise ValueError("The skeleton of a project has no title to set.")
    return text.replace(_CONFIG_TITLE_LINE, f"project_title={title!r},")


def _get_unknown_creation_text() -> str:
    return gettext("This creation has expired or is unknown. Start it again.")


def _get_busy_text() -> str:
    return gettext(
        "A project is being created: wait for the end, then try again."
    )


def _get_unreachable_text() -> str:
    return gettext("The server cannot be reached to check the path: try again.")


def _get_clean_failure_text(folder: str) -> str:
    return gettext(
        "The project cannot be created. Nothing was created on the server, "
        "and the folder %(folder)s is as it was before."
    ) % {"folder": folder}


def _get_unreadable_text(path: str, folder: str) -> str:
    return gettext(
        "The project %(path)s is created, but the application cannot read "
        "it back: refresh the catalog, then open it with the folder "
        "%(folder)s."
    ) % {"path": path, "folder": folder}
