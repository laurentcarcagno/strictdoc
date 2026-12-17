"""
The home screen of the desktop application: the catalog of the projects.

It is a small web application of its own, served by a LocalServer and
protected by the session middleware of that server. The window opens it when
the user starts the application without a project.

The catalog of GitLab is kept five minutes in the cache folder of the user.
When the server cannot be reached, the last known list is shown, and a project
that is already on the computer opens with the last known role.
"""

import logging
import os
import threading
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import (
    AbstractSet,
    Any,
    AsyncIterator,
    Callable,
    Dict,
    List,
    Mapping,
    Optional,
    Tuple,
    Union,
)
from urllib.parse import urlencode

from fastapi import FastAPI, Form, Request
from jinja2 import Environment, FileSystemLoader, select_autoescape
from starlette.responses import (
    HTMLResponse,
    JSONResponse,
    RedirectResponse,
    Response,
)
from starlette.staticfiles import StaticFiles

from strictdoc import __version__
from strictdoc.features.desktop import window
from strictdoc.features.desktop.ai_settings import (
    AiRuntime,
    AiServerForm,
    delete_ai_server,
    list_models,
    normalize_url,
    parse_ai_server_form,
    save_ai_server,
)
from strictdoc.features.desktop.application_language import (
    apply_application_language,
)
from strictdoc.features.desktop.catalog_cache import (
    CatalogCache,
    CatalogReading,
    list_catalog,
    read_catalog,
)
from strictdoc.features.desktop.commit_author import create_author_provider
from strictdoc.features.desktop.git_access import (
    GitAccess,
    create_git_access,
)
from strictdoc.features.desktop.gitlab_client import (
    create_catalog_client,
    is_same_gitlab,
)
from strictdoc.features.desktop.home_dashboard import (
    DashboardProject,
    DashboardReader,
)
from strictdoc.features.desktop.oauth_gitlab import (
    CALLBACK_PATH,
    GitLabSignIn,
    GitLabUser,
    OAuthError,
    is_sign_in_configured,
    parse_callback_query,
)
from strictdoc.features.desktop.oidc_keycloak import (
    KEYCLOAK_CALLBACK_PATH,
    SILENT_SIGN_IN_ERRORS,
    KeycloakSignIn,
    create_keycloak_keeper,
    is_keycloak_configured,
    is_keycloak_used,
)
from strictdoc.features.desktop.paths import get_data_dir
from strictdoc.features.desktop.project_closing import (
    close_project,
    read_folder_work,
)
from strictdoc.features.desktop.project_creation import (
    CreationError,
    CreationJob,
    CreationRequest,
    CreationState,
    ProjectCreator,
    check_new_folder,
    check_project_path,
    check_project_title,
    find_collision,
    get_creation_refusal,
    get_groups_to_create,
    get_projects_root,
)
from strictdoc.features.desktop.project_opener import (
    JobState,
    ProjectOpener,
)
from strictdoc.features.desktop.project_principals import ProjectPrincipals
from strictdoc.features.desktop.project_servers import (
    ProjectIdentity,
    ProjectServerFactory,
    ProjectServerManager,
)
from strictdoc.features.desktop.project_status import get_state_text
from strictdoc.features.desktop.project_switch import (
    SWITCH_WAIT_SECONDS,
    ProjectSwitcher,
    SwitchAnswer,
    SwitchEntry,
    clear_project_switcher,
    set_project_switcher,
)
from strictdoc.features.desktop.secret_store import (
    MemorySecretStore,
    SecretStore,
    SecretStoreError,
)
from strictdoc.features.desktop.send_queue import SendQueue, create_send_queue
from strictdoc.features.desktop.session_token import (
    PUBLIC_PATHS_STATE_NAME,
    START_PAGES,
    PublicPathChecker,
    with_start_page,
)
from strictdoc.features.desktop.settings import (
    AI_KIND_OPENAI,
    AI_KINDS,
    DesktopSettings,
    SettingsForm,
    get_ai_secret_name,
    load_settings,
    parse_settings_form,
    save_settings,
)
from strictdoc.features.desktop.token_store import SignInStatus, TokenKeeper
from strictdoc.features.desktop.workspace import (
    FolderStatus,
    check_existing_clone,
    check_folder,
)
from strictdoc.features.i18n import i18n
from strictdoc.features.i18n.i18n import gettext
from strictdoc.features.i18n.languages import DEFAULT_LANGUAGE, set_language
from strictdoc.features.project_catalog.catalog import (
    CatalogProject,
    DesktopIdentity,
)
from strictdoc.features.project_catalog.registry import GITLAB_PROVIDER_NAME

logger = logging.getLogger(__name__)

_DESKTOP_DIR = os.path.dirname(os.path.abspath(__file__))
ASSETS_DIR = os.path.join(_DESKTOP_DIR, "assets")
ASSETS_URL = "/assets"

# The audit log of the assistant, in the data of the application: one for the
# user, all the projects together.
AI_AUDIT_FOLDER_NAME = "ai_audit"

TEMPLATES = Environment(
    loader=FileSystemLoader(os.path.join(_DESKTOP_DIR, "templates")),
    autoescape=select_autoescape(["html"]),
)
i18n.install(TEMPLATES)

# Until the connection of the user exists, nobody is identified.
ANONYMOUS_IDENTITY = DesktopIdentity(username="", display_name="")

# The seconds between two looks at the job that opens a project of the picker.
SWITCH_POLL_SECONDS = 0.05


@dataclass
class CatalogFolder:
    """A folder of the tree of the catalog: sub-folders, then projects."""

    name: str
    folders: List["CatalogFolder"] = field(default_factory=list)
    projects: List[CatalogProject] = field(default_factory=list)


def set_language_from_environment() -> None:
    """
    Set the language of the interface like a project does: the environment
    variable STRICTDOC_LANGUAGE, or English. Raise ValueError for an unknown
    language.
    """
    set_language(os.environ.get("STRICTDOC_LANGUAGE") or DEFAULT_LANGUAGE)


def build_catalog_tree(projects: List[CatalogProject]) -> CatalogFolder:
    """
    Group the projects in folders by the segments of their display path: the
    project "Satellites/ISIS" is in the folder "Satellites". Folders and
    projects are sorted by name.
    """
    root = CatalogFolder(name="")
    for project_ in projects:
        folder = root
        segments = [
            segment_
            for segment_ in project_.display_path.split("/")
            if len(segment_) > 0
        ]
        for segment_ in segments[:-1]:
            folder = _get_or_add_folder(folder, segment_)
        folder.projects.append(project_)
    _sort_folder(root)
    return root


def create_home_app(
    *,
    settings_path: Optional[Path] = None,
    opener: Optional[ProjectOpener] = None,
    sign_in: Optional[GitLabSignIn] = None,
    keeper: Optional[TokenKeeper] = None,
    principals: Optional[ProjectPrincipals] = None,
    server_factory: Optional[ProjectServerFactory] = None,
    secret_store: Optional[SecretStore] = None,
    clear_cookies: Optional[Callable[[], bool]] = None,
    catalog_cache: Optional[CatalogCache] = None,
    keycloak_keeper: Optional[TokenKeeper] = None,
    keycloak_sign_in: Optional[KeycloakSignIn] = None,
) -> FastAPI:
    # The language of the user, for the home screen and for every project.
    apply_application_language(load_settings(settings_path))
    # The tokens of the user. Without a keeper, they stay in memory.
    token_keeper = (
        keeper
        if keeper is not None
        else TokenKeeper(MemorySecretStore(), use_timer=False)
    )
    # The Keycloak session, which gives the groups and so the roles.
    keycloak_token_keeper = (
        keycloak_keeper
        if keycloak_keeper is not None
        else create_keycloak_keeper(MemorySecretStore(), use_timer=False)
    )
    if principals is None:
        principals = ProjectPrincipals(token_keeper)
    cache = catalog_cache if catalog_cache is not None else CatalogCache()
    # The only credential that Git gets: the token of the signed-in user.
    git_access = create_git_access(token_keeper)
    # The commits that wait to be sent: read again at the launch, for every
    # folder of the settings, open or not.
    send_queue = create_send_queue(
        keeper=token_keeper,
        git_access=git_access,
        settings_path=settings_path,
        get_role=principals.get_role,
    )

    # The summary of the projects on the home screen: it reads the disk and the
    # memory, and starts nothing. The titles come from the last catalog that
    # the home screen showed; without one, the identifier is the title.
    dashboard_reader = DashboardReader(
        git_access=git_access, get_send_status=send_queue.get_status
    )
    dashboard_titles: Dict[str, str] = {}
    dashboard_titles_lock = threading.Lock()

    # The AI servers of the user: their keys are in the secret store, never in
    # the settings, and they give every project its assistant.
    ai_runtime = AiRuntime(
        settings_path=settings_path,
        secret_store=(
            secret_store if secret_store is not None else MemorySecretStore()
        ),
        audit_directory=get_data_dir() / AI_AUDIT_FOLDER_NAME,
        kb_keeper=keycloak_token_keeper,
    )

    def create_identity(identifier: str) -> ProjectIdentity:
        # The projects of a GitLab catalog belong to the signed-in user, with
        # the role that GitLab gives. The other catalogs have no user for the
        # roles. In both cases, the commits are signed by the signed-in user,
        # and are refused when nobody is signed in.
        if (
            load_settings(settings_path).catalog_provider
            == GITLAB_PROVIDER_NAME
        ):
            return replace(
                principals.create_identity(identifier),
                send_queue=send_queue,
                ai_runtime=ai_runtime,
            )
        return ProjectIdentity(
            principal_provider=None,
            author_provider=create_author_provider(token_keeper),
            git_access=git_access,
            send_queue=send_queue,
            ai_runtime=ai_runtime,
        )

    project_opener = (
        opener
        if opener is not None
        else ProjectOpener(
            manager=ProjectServerManager(
                server_factory=server_factory,
                settings_path=settings_path,
                identity_factory=create_identity,
                git_access=git_access,
            ),
            settings_path=settings_path,
            git_access=git_access,
        )
    )
    manager = project_opener.manager

    def on_session_changed() -> None:
        # Nobody signed in: the open projects receive nothing, and their
        # timers end. A user who signs in gets the update at once.
        if token_keeper.session is None:
            manager.pause_timers()
        else:
            manager.resume_timers()
        # The end of a session forgets the list of its user. A new session,
        # or a restored one, reads the catalog again; the file stays as the
        # fallback of an offline start.
        if token_keeper.session is None:
            cache.clear()
        else:
            cache.expire()

    token_keeper.add_session_listener(on_session_changed)
    # A new Keycloak session, or the end of one, changes the groups: the next
    # reading of the catalog asks the server. The file stays as the fallback.
    keycloak_token_keeper.add_session_listener(cache.expire)
    # The knowledge base follows the Keycloak session: a sign-in fills it for
    # the open projects, the end of the session empties it.
    keycloak_token_keeper.add_session_listener(ai_runtime.apply_without_failing)
    # The creation of a project: the platform administrators only.
    project_creator = ProjectCreator(
        settings_path=settings_path,
        keeper=token_keeper,
        keycloak=keycloak_token_keeper,
        git_access=git_access,
        opener=project_opener,
        send_queue=send_queue,
        cache=cache,
    )
    gitlab_sign_in = (
        sign_in
        if sign_in is not None
        else GitLabSignIn(session_listener=token_keeper.adopt_sign_in)
    )
    oidc_sign_in = (
        keycloak_sign_in
        if keycloak_sign_in is not None
        else KeycloakSignIn(
            session_listener=keycloak_token_keeper.adopt_sign_in
        )
    )

    def list_switch_projects(current_folder: str) -> List[SwitchEntry]:
        # The projects of the catalog that have a folder on this computer. The
        # roles are left alone: they are set when a project is chosen.
        settings = load_settings(settings_path)
        reading = read_catalog(
            settings,
            keeper=token_keeper,
            keycloak=keycloak_token_keeper,
            cache=cache,
            identity=_get_identity(token_keeper),
            is_cache_used=True,
        )
        if reading.error is not None or reading.is_sign_in_required:
            return []
        entries: List[SwitchEntry] = []
        for project_ in reading.projects:
            folder = settings.project_folders.get(project_.identifier)
            if folder is None or not os.path.isdir(folder):
                continue
            entries.append(
                SwitchEntry(
                    identifier=project_.identifier,
                    title=project_.title,
                    path=project_.display_path,
                    is_current=_is_same_folder(folder, current_folder),
                )
            )
        entries.sort(
            key=lambda entry_: (entry_.title.casefold(), entry_.identifier)
        )
        return entries

    def switch_to_project(identifier: str) -> SwitchAnswer:
        settings = load_settings(settings_path)
        project = _look_up_project(
            settings,
            identifier,
            keeper=token_keeper,
            keycloak=keycloak_token_keeper,
            principals=principals,
            manager=manager,
            cache=cache,
        )
        if isinstance(project, str):
            return SwitchAnswer(refusal=project)
        folder = settings.project_folders.get(identifier)
        if folder is None:
            return SwitchAnswer(refusal=_get_no_folder_text())
        if not os.path.isdir(folder):
            return SwitchAnswer(refusal=_get_folder_gone_text(folder))
        # The server of the project runs: its address, at once.
        open_url = manager.get_open_url(identifier, folder)
        if open_url is not None:
            return SwitchAnswer(url=open_url)
        if project_opener.is_job_running(identifier):
            return SwitchAnswer(refusal=_get_being_opened_text())
        check = check_folder(folder, project.clone_url)
        if check.status is FolderStatus.REFUSED:
            return SwitchAnswer(refusal=check.reason)
        if check.status is FolderStatus.EMPTY:
            return SwitchAnswer(refusal=_get_no_copy_text())
        job = project_opener.start_job(project, folder, is_clone_needed=False)
        deadline = time.monotonic() + SWITCH_WAIT_SECONDS
        while job.state is JobState.RUNNING and time.monotonic() < deadline:
            time.sleep(SWITCH_POLL_SECONDS)
            job = project_opener.get_job(job.job_id) or job
        if job.state is JobState.DONE:
            return SwitchAnswer(url=job.url)
        if job.state is JobState.FAILED:
            return SwitchAnswer(refusal=job.message)
        return SwitchAnswer(refusal=_get_still_opening_text())

    switcher = ProjectSwitcher(
        list_projects=list_switch_projects, switch=switch_to_project
    )

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        del application
        # The user who signed in at a previous launch is signed in again, with
        # no network call when the access token is still good.
        settings = load_settings(settings_path)
        if is_sign_in_configured(settings):
            token_keeper.restore(
                gitlab_url=settings.gitlab_url.strip(),
                client_id=settings.oauth_client_id.strip(),
            )
        if is_keycloak_configured(settings):
            keycloak_token_keeper.restore(
                gitlab_url=settings.keycloak_url.strip(),
                client_id=settings.keycloak_client_id.strip(),
            )
        # What waited at the last closing is sent now, project open or not.
        send_queue.start()
        set_project_switcher(switcher)
        yield
        clear_project_switcher(switcher)
        # A creation that still runs gives back its permission to the server.
        project_creator.close()
        # The closing does not wait for the network: what is not sent is in
        # the working copy, and the next launch reads it.
        send_queue.stop()
        token_keeper.close()
        keycloak_token_keeper.close()
        # The web servers of the projects belong to the home server: they end
        # with it.
        manager.stop_all()

    application = FastAPI(
        docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan
    )
    application.mount(
        ASSETS_URL, StaticFiles(directory=ASSETS_DIR), name="assets"
    )

    # The callbacks of GitLab and Keycloak come from another site: the browser
    # does not send the session cookie. The middleware lets them pass, only
    # with the state of a sign-in that this application started and that waits.
    public_paths: Dict[str, PublicPathChecker] = {
        CALLBACK_PATH: lambda query_: _is_callback_expected(
            lambda state_: (
                gitlab_sign_in.is_valid_state(state_)
                or project_creator.is_valid_state(state_)
            ),
            query_,
        ),
        KEYCLOAK_CALLBACK_PATH: lambda query_: _is_callback_expected(
            oidc_sign_in.is_valid_state, query_
        ),
    }
    setattr(application.state, PUBLIC_PATHS_STATE_NAME, public_paths)

    @application.get("/", response_class=HTMLResponse)
    def home() -> HTMLResponse:
        settings = load_settings(settings_path)
        identity = _get_identity(token_keeper)
        catalog_reading = read_catalog(
            settings,
            keeper=token_keeper,
            keycloak=keycloak_token_keeper,
            cache=cache,
            identity=identity,
            is_cache_used=True,
        )
        with dashboard_titles_lock:
            for project_ in catalog_reading.projects:
                dashboard_titles[project_.identifier] = project_.title
        return render_home(
            settings,
            running_identifiers=manager.get_open_identifiers(),
            identity=identity,
            user=_get_user(token_keeper),
            sign_in_status=token_keeper.status,
            is_sign_in_refused=(
                token_keeper.is_refused or keycloak_token_keeper.is_refused
            ),
            storage_error=(
                token_keeper.storage_error
                if token_keeper.storage_error is not None
                else keycloak_token_keeper.storage_error
            ),
            unsent_messages=_get_unsent_messages(settings, send_queue),
            catalog_reading=catalog_reading,
            can_create_project=(
                get_creation_refusal(
                    settings, token_keeper, keycloak_token_keeper
                )
                is None
            ),
            has_dashboard=len(settings.project_folders) > 0,
        )

    @application.get("/dashboard", response_class=HTMLResponse)
    def show_dashboard() -> HTMLResponse:
        """
        The summary of the projects whose folder the application keeps. The
        home page asks for it after it is shown. It does not read the catalog.
        """
        settings = load_settings(settings_path)
        open_identifiers = manager.get_open_identifiers()
        with dashboard_titles_lock:
            titles = dict(dashboard_titles)
        rows = dashboard_reader.read(
            [
                DashboardProject(
                    identifier_,
                    titles.get(identifier_, identifier_),
                    folder_,
                    identifier_ in open_identifiers,
                )
                for identifier_, folder_ in settings.project_folders.items()
            ]
        )
        return _render_page("home_dashboard.jinja.html", rows=rows)

    @application.post("/catalog/refresh")
    def refresh_catalog() -> Response:
        """The next reading of the catalog asks the server."""
        cache.expire()
        return RedirectResponse("/", status_code=303)

    def render_settings(
        form: SettingsForm,
        *,
        is_saved: bool = False,
        status_code: int = 200,
        ai_form: Optional[AiServerForm] = None,
    ) -> HTMLResponse:
        response = _render_page(
            "settings.jinja.html",
            form=form,
            is_saved=is_saved,
            user=_get_user(token_keeper),
            ai_section_template="ai_servers.jinja.html",
            ai=ai_runtime.get_overview(),
            ai_form=ai_form,
            ai_kinds=AI_KINDS,
            # Read from the code: no request goes out to ask for updates.
            version=__version__,
        )
        response.status_code = status_code
        return response

    @application.get("/settings", response_class=HTMLResponse)
    def show_settings(saved: bool = False) -> HTMLResponse:
        """The screen of the settings, from the home screen or the window."""
        settings = load_settings(settings_path)
        return render_settings(
            SettingsForm(
                language=settings.language,
                sync_interval_minutes=settings.sync_interval_minutes,
            ),
            is_saved=saved,
        )

    @application.post("/settings")
    def save_settings_form(
        language: str = Form(""), sync_interval_minutes: str = Form("")
    ) -> Response:
        """
        Save the settings, and apply them with no restart: the language of the
        home screen and of the open projects, and the time between two updates.
        An error writes nothing.
        """
        form = parse_settings_form(language, sync_interval_minutes)
        if len(form.errors) > 0:
            form.language = language
            return render_settings(form, status_code=422)
        settings = load_settings(settings_path)
        settings.language = form.language
        settings.sync_interval_minutes = form.sync_interval_minutes
        save_settings(settings, settings_path)
        apply_application_language(settings)
        manager.apply_settings()
        return RedirectResponse("/settings?saved=true", status_code=303)

    def render_settings_again(
        ai_form: AiServerForm, status_code: int
    ) -> HTMLResponse:
        settings = load_settings(settings_path)
        return render_settings(
            SettingsForm(
                language=settings.language,
                sync_interval_minutes=settings.sync_interval_minutes,
            ),
            status_code=status_code,
            ai_form=ai_form,
        )

    def apply_ai_settings() -> Response:
        """The AI servers changed: the open projects follow, with no restart."""
        ai_runtime.apply()
        manager.apply_settings()
        return RedirectResponse("/settings?saved=true#ai", status_code=303)

    @application.post("/settings/ai/save")
    def save_ai_form(
        server_id: str = Form(""),
        name: str = Form(""),
        kind: str = Form(AI_KIND_OPENAI),
        url: str = Form(""),
        model: str = Form(""),
        is_internal: str = Form(""),
        key: str = Form(""),
        clear_key: str = Form(""),
    ) -> Response:
        """
        Add a server or change one. A key that is typed is kept in the
        keyring; with none typed the saved key stays, unless the address
        changed or the user asked to remove it. An error writes nothing.
        """
        settings = load_settings(settings_path)
        if server_id != "" and not any(
            server_.server_id == server_id for server_ in settings.ai_servers
        ):
            server_id = ""
        form = parse_ai_server_form(
            server_id=server_id,
            name=name,
            kind=kind,
            url=url,
            model=model,
            is_internal=is_internal != "",
            key=key,
            clear_key=clear_key != "",
            other_names=[
                server_.name
                for server_ in settings.ai_servers
                if server_.server_id != server_id
            ],
        )
        if len(form.errors) > 0:
            return render_settings_again(form, 422)
        try:
            save_ai_server(settings, form, ai_runtime.secret_store)
        except SecretStoreError:
            form.errors["key"] = gettext(
                "The keyring of the system refused to keep the key."
            )
            return render_settings_again(form, 422)
        save_settings(settings, settings_path)
        return apply_ai_settings()

    @application.post("/settings/ai/delete")
    def delete_ai_form(server_id: str = Form("")) -> Response:
        """Remove a server and its key."""
        settings = load_settings(settings_path)
        try:
            is_deleted = delete_ai_server(
                settings, server_id, ai_runtime.secret_store
            )
        except SecretStoreError:
            return _render_page(
                "message.jinja.html",
                notice=gettext(
                    "The keyring of the system refused to remove the key."
                ),
            )
        if is_deleted:
            save_settings(settings, settings_path)
        return apply_ai_settings()

    @application.post("/settings/ai/models")
    def list_ai_models(
        server_id: str = Form(""),
        kind: str = Form(AI_KIND_OPENAI),
        url: str = Form(""),
        is_internal: str = Form(""),
        key: str = Form(""),
    ) -> Response:
        """
        The models that a server lists, for the choice of the model. With no
        key typed, the key that is saved is used, for the address that it was
        saved with only.
        """
        settings = load_settings(settings_path)
        key = key.strip()
        saved = next(
            (
                server_
                for server_ in settings.ai_servers
                if server_.server_id == server_id
            ),
            None,
        )
        if key == "" and saved is not None:
            if normalize_url(saved.url) == normalize_url(url):
                stored_key = ai_runtime.secret_store.get(
                    get_ai_secret_name(saved.server_id)
                )
                key = stored_key if stored_key is not None else ""
        listing = list_models(
            kind=kind, url=url, key=key, is_internal=is_internal != ""
        )
        return JSONResponse(
            {"models": listing.models, "message": listing.message},
            headers={"Cache-Control": "no-store"},
        )

    @application.post("/sign-in")
    def start_sign_in(request: Request) -> Response:
        port = request.url.port
        if port is None:
            return _render_page(
                "message.jinja.html",
                notice=gettext("The address of the home screen is not known."),
            )
        settings = load_settings(settings_path)
        try:
            if _is_keycloak_sign_in_next(settings, token_keeper):
                # GitLab is signed in: only Keycloak is asked.
                authorization_url = oidc_sign_in.start(
                    settings=settings, port=port, is_silent=True
                )
            else:
                authorization_url = gitlab_sign_in.start(
                    settings=settings, port=port
                )
        except OAuthError as exception_:
            return _render_page("message.jinja.html", notice=str(exception_))
        return RedirectResponse(authorization_url, status_code=303)

    @application.post("/sign-out")
    def sign_out(request: Request) -> Response:
        """
        End the session: GitLab revokes the tokens, then they are forgotten
        (the record of the keyring, the variable of Git), and so are the
        roles. The servers of the projects stop: they would keep the documents
        of the user on the screen. The window forgets its cookies, so that the
        next sign-in does not use the page of GitLab that the window kept.

        The cookies of the window include the session cookie of this server.
        The window gets it again with a new start path, which the server of
        this application gives, and nothing else changes for the user.
        """
        token_keeper.sign_out()
        keycloak_token_keeper.sign_out()
        principals.clear()
        manager.stop_servers()
        if _clear_cookies_of_window(clear_cookies):
            create_restart_path = getattr(
                request.app.state, "desktop_create_restart_path", None
            )
            if create_restart_path is not None:
                return RedirectResponse(create_restart_path(), status_code=303)
        return RedirectResponse("/", status_code=303)

    @application.get(CALLBACK_PATH)
    def finish_sign_in(request: Request) -> Response:
        parameters = parse_callback_query(
            {
                name_: request.query_params.getlist(name_)
                for name_ in request.query_params
            }
        )
        state = parameters.get("state", "")
        if project_creator.is_valid_state(state):
            return finish_creation_permission(parameters)
        if "error" in parameters:
            # The user refused, or GitLab could not sign the user in.
            gitlab_sign_in.refuse(state)
            return _render_page(
                "message.jinja.html",
                notice=gettext("The server refused the sign-in (%(reason)s).")
                % {"reason": parameters["error"][:80]},
            )
        try:
            gitlab_sign_in.complete(
                state=state, code=parameters.get("code", "")
            )
            settings = load_settings(settings_path)
            if is_keycloak_used(settings):
                # The sign-in goes on to Keycloak, with no page of its own
                # when the user has a session there.
                port = request.url.port
                if port is None:
                    return _render_page(
                        "message.jinja.html",
                        notice=gettext(
                            "The address of the home screen is not known."
                        ),
                    )
                return RedirectResponse(
                    oidc_sign_in.start(
                        settings=settings, port=port, is_silent=True
                    ),
                    status_code=303,
                )
        except OAuthError as exception_:
            return _render_page("message.jinja.html", notice=str(exception_))
        # The answer is the page that GitLab called back, from another site.
        # The page goes to the home screen: that navigation is of the same
        # site, so the browser sends the session cookie again.
        return _render_page("signed_in.jinja.html")

    @application.get(KEYCLOAK_CALLBACK_PATH)
    def finish_keycloak_sign_in(request: Request) -> Response:
        parameters = parse_callback_query(
            {
                name_: request.query_params.getlist(name_)
                for name_ in request.query_params
            }
        )
        state = parameters.get("state", "")
        if "error" in parameters:
            was_silent = oidc_sign_in.refuse(state)
            if was_silent and parameters["error"] in SILENT_SIGN_IN_ERRORS:
                # No session at Keycloak: its sign-in page comes, once. A
                # state that is not silent never comes back here.
                port = request.url.port
                if port is not None:
                    try:
                        return RedirectResponse(
                            oidc_sign_in.start(
                                settings=load_settings(settings_path),
                                port=port,
                                is_silent=False,
                            ),
                            status_code=303,
                        )
                    except OAuthError as exception_:
                        return _render_page(
                            "message.jinja.html", notice=str(exception_)
                        )
            return _render_page(
                "message.jinja.html",
                notice=gettext("The server refused the sign-in (%(reason)s).")
                % {"reason": parameters["error"][:80]},
            )
        try:
            oidc_sign_in.complete(
                state=state,
                code=parameters.get("code", ""),
                gitlab_user=_get_user(token_keeper),
            )
        except OAuthError as exception_:
            return _render_page("message.jinja.html", notice=str(exception_))
        return _render_page("signed_in.jinja.html")

    def refuse_creation() -> Optional[Response]:
        """The page that refuses the creation to a user who may not create."""
        refusal = get_creation_refusal(
            load_settings(settings_path), token_keeper, keycloak_token_keeper
        )
        if refusal is None:
            return None
        response = _render_page("message.jinja.html", notice=refusal)
        response.status_code = 403
        return response

    def render_creation_form(
        step: str,
        *,
        path: str = "",
        title: str = "",
        folder: str = "",
        notice: Optional[str] = None,
    ) -> HTMLResponse:
        root = get_projects_root(load_settings(settings_path))
        return _render_page(
            "create_project.jinja.html",
            step=step,
            root=root,
            path_value=path,
            title_value=title,
            folder_value=folder,
            notice=notice,
            groups=get_groups_to_create(path) if step == "confirm" else [],
            has_dialog=window.is_window_open(),
        )

    def validate_creation(
        path: str, title: str, folder: str
    ) -> _CreationValues:
        """
        The cleaned values of the form, with the text that refuses the first
        one that is not good. The order of the checks: the path, the title,
        the folder.
        """
        settings = load_settings(settings_path)
        values = _CreationValues(path=path, title=title, folder=folder.strip())
        values.path, values.refusal = check_project_path(
            path, get_projects_root(settings)
        )
        if values.refusal is None:
            values.title, values.refusal = check_project_title(title)
        if values.refusal is None:
            if len(values.folder) == 0:
                values.refusal = gettext("Enter the path of a folder.")
            else:
                values.folder = os.path.abspath(
                    os.path.expanduser(values.folder)
                )
                values.refusal = check_new_folder(values.folder, settings)
        return values

    @application.get("/projects/create", response_class=HTMLResponse)
    def show_creation_form(
        path: str = "", title: str = "", folder: str = ""
    ) -> Response:
        """The form of a new project, for a platform administrator."""
        refusal_page = refuse_creation()
        if refusal_page is not None:
            return refusal_page
        return render_creation_form(
            "form", path=path, title=title, folder=folder
        )

    @application.post("/projects/create/check")
    def check_creation(
        path: str = Form(""),
        title: str = Form(""),
        folder: str = Form(""),
        choose: str = Form(""),
    ) -> Response:
        """
        Check the path, the title, the folder and the server, and show what
        will be created with the groups to create in Keycloak. With the
        window, the button "Choose a folder" (choose=1) always opens the
        dialog again, whatever folder was chosen before.
        """
        refusal_page = refuse_creation()
        if refusal_page is not None:
            return refusal_page
        if window.is_window_open() and (
            choose == "1" or len(folder.strip()) == 0
        ):
            chosen = window.choose_folder(str(Path.home()))
            if chosen is None:
                # The user cancelled the dialog: the form stays as it was.
                return render_creation_form(
                    "form", path=path, title=title, folder=folder
                )
            folder = chosen
        values = validate_creation(path, title, folder)
        if values.refusal is not None:
            return render_creation_form(
                "form",
                path=values.path,
                title=values.title,
                folder=values.folder,
                notice=values.refusal,
            )
        path, title, folder = values.path, values.title, values.folder
        settings = load_settings(settings_path)
        client = create_catalog_client(settings, token_keeper)
        try:
            if client is None:
                raise CreationError(
                    gettext(
                        "The server cannot be reached to check the path: "
                        "try again."
                    )
                )
            collision = find_collision(
                client, get_projects_root(settings), path
            )
        except CreationError as error:
            collision = str(error)
        if collision is not None:
            return render_creation_form(
                "form",
                path=path,
                title=title,
                folder=folder,
                notice=collision,
            )
        return render_creation_form(
            "confirm", path=path, title=title, folder=folder
        )

    @application.post("/projects/create/confirm")
    def confirm_creation(
        request: Request,
        path: str = Form(""),
        title: str = Form(""),
        folder: str = Form(""),
    ) -> Response:
        """
        Ask the server for the permission of the creation. The values of the
        form are checked again: the hidden fields prove nothing.
        """
        refusal_page = refuse_creation()
        if refusal_page is not None:
            return refusal_page
        values = validate_creation(path, title, folder)
        if values.refusal is not None:
            return render_creation_form(
                "form",
                path=values.path,
                title=values.title,
                folder=values.folder,
                notice=values.refusal,
            )
        path, title, folder = values.path, values.title, values.folder
        if project_creator.is_running():
            return render_creation_form(
                "form",
                path=path,
                title=title,
                folder=folder,
                notice=gettext(
                    "A project is being created: wait for the end, then "
                    "try again."
                ),
            )
        port = request.url.port
        session = token_keeper.session
        if port is None or session is None:
            return _render_page(
                "message.jinja.html",
                notice=gettext("The address of the home screen is not known."),
            )
        try:
            authorization_url = project_creator.prepare(
                CreationRequest(
                    path=path,
                    title=title,
                    folder=folder,
                    username=session.user.username,
                ),
                port,
            )
        except CreationError as exception_:
            return _render_page("message.jinja.html", notice=str(exception_))
        return RedirectResponse(authorization_url, status_code=303)

    @application.get("/projects/create/jobs/{job_id}")
    def show_creation_job(job_id: str) -> Response:
        refusal_page = refuse_creation()
        if refusal_page is not None:
            return refusal_page
        creation_job = project_creator.get_job(job_id)
        if creation_job is None:
            return RedirectResponse("/", status_code=303)
        return _render_creation_job(creation_job)

    def finish_creation_permission(parameters: Dict[str, str]) -> Response:
        """
        The server called back for the permission of a creation: refuse it
        when the user may not create, else start the work.
        """
        state = parameters.get("state", "")
        if "error" in parameters:
            project_creator.refuse(state)
            if parameters["error"] == "invalid_scope":
                return _render_page(
                    "message.jinja.html",
                    notice=gettext(
                        "The server does not let the application create "
                        "projects: ask the administrator of the platform to "
                        "allow it."
                    ),
                )
            return _render_page(
                "message.jinja.html",
                notice=gettext(
                    "The server did not allow the creation (%(reason)s). "
                    "Nothing was created."
                )
                % {"reason": parameters["error"][:80]},
            )
        refusal_page = refuse_creation()
        if refusal_page is not None:
            project_creator.refuse(state)
            return refusal_page
        try:
            creation_job = project_creator.complete(
                state, parameters.get("code", "")
            )
        except (CreationError, OAuthError) as exception_:
            return _render_page("message.jinja.html", notice=str(exception_))
        return _render_page(
            "create_project_continue.jinja.html",
            target=f"/projects/create/jobs/{creation_job.job_id}",
        )

    @application.post("/projects/open")
    def open_project(
        identifier: str = Form(...), page: str = Form("")
    ) -> Response:
        settings = load_settings(settings_path)
        project = _find_project(
            settings,
            identifier,
            keeper=token_keeper,
            keycloak=keycloak_token_keeper,
            principals=principals,
            manager=manager,
            cache=cache,
        )
        if isinstance(project, HTMLResponse):
            return project
        folder = settings.project_folders.get(identifier)
        if folder is None:
            return _choose_folder(project_opener, project)
        if not os.path.isdir(folder):
            return _render_ask_folder(
                project,
                notice=gettext(
                    "The folder %(folder)s of this project no longer exists. "
                    "Choose a new folder."
                )
                % {"folder": folder},
            )
        # The server of the project runs: back to it, at once.
        # The page is one of the closed list, or the home of the project.
        start_page = page if page in START_PAGES else ""
        open_url = manager.get_open_url(identifier, folder)
        if open_url is not None:
            return RedirectResponse(
                with_start_page(open_url, start_page), status_code=303
            )
        return _use_folder(project_opener, project, folder, page=start_page)

    @application.post("/projects/folder")
    def choose_project_folder(
        identifier: str = Form(...), folder: str = Form("")
    ) -> Response:
        settings = load_settings(settings_path)
        project = _find_project(
            settings,
            identifier,
            keeper=token_keeper,
            keycloak=keycloak_token_keeper,
            principals=principals,
            manager=manager,
            cache=cache,
        )
        if isinstance(project, HTMLResponse):
            return project
        folder = folder.strip()
        if len(folder) == 0:
            if window.is_window_open():
                return _choose_folder(project_opener, project)
            return _render_ask_folder(
                project, notice=gettext("Enter the path of a folder.")
            )
        return _use_folder(
            project_opener, project, os.path.abspath(os.path.expanduser(folder))
        )

    @application.post("/projects/close")
    def close_open_project(identifier: str = Form(...)) -> Response:
        folder = load_settings(settings_path).project_folders.get(identifier)
        if project_opener.is_job_running(identifier):
            return _render_page(
                "message.jinja.html", notice=_get_being_opened_text()
            )
        refusal = close_project(manager, identifier, folder)
        if refusal is not None:
            return _render_page("message.jinja.html", notice=refusal)
        return RedirectResponse("/", status_code=303)

    @application.post("/projects/forget")
    def ask_forget_project(identifier: str = Form(...)) -> Response:
        # No reading of the catalog: the action works offline, and for a
        # project that the user cannot see any more.
        folder = load_settings(settings_path).project_folders.get(identifier)
        if folder is None:
            return _render_page(
                "message.jinja.html", notice=_get_no_folder_text()
            )
        return _render_page(
            "forget_project.jinja.html",
            identifier=identifier,
            folder=folder,
            work=read_folder_work(folder, git_access),
            is_open=identifier in manager.get_open_identifiers(),
        )

    @application.post("/projects/forget/confirm")
    def forget_project(
        identifier: str = Form(...), folder: str = Form(...)
    ) -> Response:
        kept_folder = load_settings(settings_path).project_folders.get(
            identifier
        )
        if kept_folder != folder:
            return _render_page(
                "message.jinja.html", notice=_get_folder_changed_text()
            )
        if project_opener.is_job_running(identifier):
            return _render_page(
                "message.jinja.html", notice=_get_being_opened_text()
            )
        refusal = close_project(manager, identifier, folder)
        if refusal is not None:
            return _render_page("message.jinja.html", notice=refusal)
        if not project_opener.forget_folder(identifier, folder):
            return _render_page(
                "message.jinja.html", notice=_get_folder_changed_text()
            )
        send_queue.forget_folder(folder)
        return RedirectResponse("/", status_code=303)

    @application.post("/projects/change-folder")
    def ask_change_folder(identifier: str = Form(...)) -> Response:
        settings = load_settings(settings_path)
        project = _find_project(
            settings,
            identifier,
            keeper=token_keeper,
            keycloak=keycloak_token_keeper,
            principals=principals,
            manager=manager,
            cache=cache,
        )
        if isinstance(project, HTMLResponse):
            return project
        current_folder = settings.project_folders.get(identifier)
        if current_folder is None:
            return _render_page(
                "message.jinja.html", notice=_get_no_folder_text()
            )
        return _render_change_folder(
            project, current_folder, manager, git_access
        )

    @application.post("/projects/change-folder/apply")
    def change_project_folder(
        identifier: str = Form(...), folder: str = Form("")
    ) -> Response:
        settings = load_settings(settings_path)
        project = _find_project(
            settings,
            identifier,
            keeper=token_keeper,
            keycloak=keycloak_token_keeper,
            principals=principals,
            manager=manager,
            cache=cache,
        )
        if isinstance(project, HTMLResponse):
            return project
        current_folder = settings.project_folders.get(identifier)
        if current_folder is None:
            return _render_page(
                "message.jinja.html", notice=_get_no_folder_text()
            )
        folder = folder.strip()
        if len(folder) == 0:
            if not window.is_window_open():
                return _render_change_folder(
                    project,
                    current_folder,
                    manager,
                    git_access,
                    notice=gettext("Enter the path of a folder."),
                )
            chosen = window.choose_folder(
                os.path.dirname(current_folder)
                if os.path.isdir(os.path.dirname(current_folder))
                else str(Path.home())
            )
            if chosen is None:
                # The user cancelled the dialog: back to the catalog.
                return RedirectResponse("/", status_code=303)
            new_folder = os.path.abspath(chosen)
        else:
            new_folder = os.path.abspath(os.path.expanduser(folder))

        def refuse(notice: str) -> Response:
            return _render_change_folder(
                project,
                current_folder,
                manager,
                git_access,
                notice=notice,
                folder_value=new_folder,
            )

        if _is_same_folder(new_folder, current_folder):
            return refuse(
                gettext("This folder is already the folder of the project.")
            )
        for (
            other_identifier_,
            other_folder_,
        ) in settings.project_folders.items():
            if other_identifier_ != identifier and _is_same_folder(
                new_folder, other_folder_
            ):
                return refuse(
                    gettext(
                        "This folder is already used by another project of "
                        "this computer."
                    )
                )
        check = check_existing_clone(new_folder, project.clone_url)
        if check.status is FolderStatus.REFUSED:
            return refuse(check.reason)
        if project_opener.is_job_running(identifier):
            return refuse(_get_being_opened_text())
        refusal = close_project(manager, identifier, current_folder)
        if refusal is not None:
            return refuse(refusal)
        job = project_opener.start_job(
            project, new_folder, is_clone_needed=False
        )
        send_queue.forget_folder(current_folder)
        send_queue.wake()
        return RedirectResponse(f"/jobs/{job.job_id}", status_code=303)

    @application.get("/jobs/{job_id}")
    def show_job(job_id: str, page: str = "") -> Response:
        job = project_opener.get_job(job_id)
        if job is None:
            return RedirectResponse("/", status_code=303)
        status_url = f"/jobs/{job.job_id}/status"
        if page in START_PAGES:
            status_url += "?" + urlencode({"page": page})
        return _render_page(
            "open_project.jinja.html",
            job=job,
            project_title=job.project_title,
            status_url=status_url,
        )

    @application.get("/jobs/{job_id}/status")
    def get_job_status(job_id: str, page: str = "") -> Response:
        job = project_opener.get_job(job_id)
        if job is None:
            return JSONResponse(
                {"state": JobState.FAILED.value}, status_code=404
            )
        return JSONResponse(
            {
                "state": job.state.value,
                "step": job.step.value,
                "message": job.message,
                "url": (
                    with_start_page(job.url, page) if job.url != "" else job.url
                ),
            },
            headers={"Cache-Control": "no-store"},
        )

    return application


def render_home(
    settings: DesktopSettings,
    running_identifiers: AbstractSet[str] = frozenset(),
    user: Optional[GitLabUser] = None,
    sign_in_status: SignInStatus = SignInStatus.SIGNED_OUT,
    is_sign_in_refused: bool = False,
    storage_error: Optional[str] = None,
    gitlab_client: Optional[Any] = None,
    identity: DesktopIdentity = ANONYMOUS_IDENTITY,
    unsent_messages: Optional[Mapping[str, str]] = None,
    catalog_reading: Optional[CatalogReading] = None,
    can_create_project: bool = False,
    has_dashboard: bool = False,
) -> HTMLResponse:
    """
    The home page. A catalog that fails is an error shown in the page. The
    projects whose server runs are marked. The user that signed in is named;
    without one, the page offers the sign-in when the settings allow it. A
    user whose access token has ended with no network is told that the
    application is offline.

    Every project whose folder the application keeps shows the folder and the
    actions on it: close (when it runs), change of folder, forget. The projects
    whose folder is kept but that the catalog that was read does not list (the
    rights were removed) are in a list of their own, with close and forget. The
    list is not shown when the catalog was not read.

    The catalog comes from catalog_reading when the caller read it (with the
    cache). Without a reading, the page reads the catalog itself with the
    GitLab client, with no cache. A list that is the last known one, because
    the server is out of reach, carries its date.

    The button that creates a project is shown when can_create_project is
    True: the caller says it for a platform administrator who is signed in.

    The summary of the projects of this computer has its place in the page
    when has_dashboard is True (the application keeps a folder). The page
    does not read it: a script asks for it after the page is shown.
    """
    if catalog_reading is None:
        # The catalog of GitLab lists what the user can see: it needs the user.
        if (
            settings.catalog_provider == GITLAB_PROVIDER_NAME
            and gitlab_client is None
        ):
            catalog_reading = CatalogReading([], is_sign_in_required=True)
        else:
            catalog_reading = list_catalog(settings, gitlab_client, identity)
    projects = catalog_reading.projects
    error = catalog_reading.error
    is_sign_in_required = catalog_reading.is_sign_in_required
    last_known_date: Optional[str] = None
    if catalog_reading.is_last_known and catalog_reading.saved_at is not None:
        last_known_date = time.strftime(
            "%Y-%m-%d %H:%M", time.localtime(catalog_reading.saved_at)
        )
    # The sign-in is for a user who is signed out, or whose sign-in is for
    # another GitLab than the one of the settings.
    is_sign_in_offered = _is_sign_in_complete(settings) and (
        user is None or is_sign_in_required
    )
    other_projects: List[Tuple[str, str]] = []
    if error is None and not is_sign_in_required:
        listed_identifiers = {project_.identifier for project_ in projects}
        other_projects = sorted(
            (identifier_, folder_)
            for identifier_, folder_ in settings.project_folders.items()
            if identifier_ not in listed_identifiers
        )
    output = TEMPLATES.get_template("home.jinja.html").render(
        assets=ASSETS_URL,
        # The first launch: no project has ever been opened.
        has_opened_project=len(settings.project_folders) > 0,
        error=error,
        is_sign_in_required=is_sign_in_required,
        project_count=len(projects),
        root=build_catalog_tree(projects),
        running_identifiers=running_identifiers,
        project_folders=dict(settings.project_folders),
        other_projects=other_projects,
        user=user,
        is_offline=sign_in_status is SignInStatus.OFFLINE,
        is_sign_in_refused=is_sign_in_refused and user is None,
        storage_error=storage_error,
        is_sign_in_offered=is_sign_in_offered,
        last_known_date=last_known_date,
        is_refresh_offered=not is_sign_in_required,
        unsent_messages=unsent_messages if unsent_messages is not None else {},
        can_create_project=can_create_project,
        has_dashboard=has_dashboard,
    )
    return HTMLResponse(output, headers={"Cache-Control": "no-store"})


@dataclass
class _CreationValues:
    """The values of the form of a new project, and what refuses them."""

    path: str
    title: str
    folder: str
    refusal: Optional[str] = None


def _clear_cookies_of_window(
    clear_cookies: Optional[Callable[[], bool]],
) -> bool:
    """
    Forget the cookies of the window. True when they were forgotten. A failure
    does not stop the sign-out: the tokens are gone already.
    """
    clear = (
        clear_cookies
        if clear_cookies is not None
        else window.clear_window_cookies
    )
    try:
        return clear()
    except Exception as exception_:  # noqa: BLE001
        logger.warning(
            "The cookies of the window were not cleared (%s).",
            type(exception_).__name__,
        )
        return False


def _get_unsent_messages(
    settings: DesktopSettings, send_queue: SendQueue
) -> Dict[str, str]:
    """The text of the projects that have changes that are not sent."""
    messages: Dict[str, str] = {}
    for identifier_, folder_ in settings.project_folders.items():
        status = send_queue.get_status(folder_)
        if status.is_attention_needed:
            messages[identifier_] = get_state_text(status.state)
    return messages


def _get_identity(token_keeper: TokenKeeper) -> DesktopIdentity:
    user = _get_user(token_keeper)
    if user is None:
        return ANONYMOUS_IDENTITY
    return DesktopIdentity(
        username=user.username, display_name=user.display_name
    )


def _get_user(token_keeper: TokenKeeper) -> Optional[GitLabUser]:
    session = token_keeper.session
    return session.user if session is not None else None


def _is_callback_expected(
    is_valid_state: Callable[[str], bool], query: Dict[str, List[str]]
) -> bool:
    states = query.get("state", [])
    return len(states) == 1 and is_valid_state(states[0])


def _find_project(
    settings: DesktopSettings,
    identifier: str,
    *,
    keeper: TokenKeeper,
    keycloak: TokenKeeper,
    principals: ProjectPrincipals,
    manager: ProjectServerManager,
    cache: CatalogCache,
) -> Union[CatalogProject, HTMLResponse]:
    """
    The project of the catalog, or the page that says it cannot be used.
    """
    project = _look_up_project(
        settings,
        identifier,
        keeper=keeper,
        keycloak=keycloak,
        principals=principals,
        manager=manager,
        cache=cache,
    )
    if isinstance(project, str):
        return _render_page("message.jinja.html", notice=project)
    return project


def _look_up_project(
    settings: DesktopSettings,
    identifier: str,
    *,
    keeper: TokenKeeper,
    keycloak: TokenKeeper,
    principals: ProjectPrincipals,
    manager: ProjectServerManager,
    cache: CatalogCache,
) -> Union[CatalogProject, str]:
    """
    The project of the catalog, or the text that says it cannot be used.

    The catalog is read at each opening, and the role that it gives goes to the
    server of the project. A project that the user cannot see any more (the
    rights were removed) is not opened, and its server, if it runs, stops.
    When the server cannot be reached, the last known role is used, and only
    for a project that is already on the computer.
    """
    reading = read_catalog(
        settings,
        keeper=keeper,
        keycloak=keycloak,
        cache=cache,
        identity=_get_identity(keeper),
        is_cache_used=False,
    )
    if reading.is_sign_in_required:
        return (
            gettext("Sign in to see your projects.")
            if _is_sign_in_complete(settings)
            else gettext(
                "The sign-in settings are incomplete: the address of the "
                "server and the OAuth application are needed."
            )
        )
    if reading.error is not None:
        return reading.error
    for project_ in reading.projects:
        if project_.identifier == identifier:
            if reading.is_last_known and not _is_on_computer(
                settings, identifier
            ):
                return gettext(
                    "The server cannot be reached: this project is not "
                    "on this computer yet. Open it when the network is "
                    "back."
                )
            principals.set_role(identifier, project_.role)
            return project_
    if reading.is_last_known:
        # Nothing is known of the rights: no server stops.
        return gettext("The project is not in the catalog.")
    principals.set_role(identifier, None)
    manager.stop_project(identifier)
    if identifier in settings.project_folders:
        return gettext("You no longer have access to this project.")
    return gettext("The project is not in the catalog.")


def _is_on_computer(settings: DesktopSettings, identifier: str) -> bool:
    """True when the project has a folder that exists: it was cloned."""
    folder = settings.project_folders.get(identifier)
    return folder is not None and os.path.isdir(folder)


def _choose_folder(opener: ProjectOpener, project: CatalogProject) -> Response:
    """The dialog of the window, or else the field of the screen."""
    if not window.is_window_open():
        return _render_ask_folder(project)
    chosen = window.choose_folder(str(Path.home()))
    if chosen is None:
        # The user cancelled the dialog: back to the catalog.
        return RedirectResponse("/", status_code=303)
    return _use_folder(opener, project, os.path.abspath(chosen))


def _use_folder(
    opener: ProjectOpener,
    project: CatalogProject,
    folder: str,
    page: str = "",
) -> Response:
    """
    Check the folder, then clone into it or use it, and open the project, at
    the page of START_PAGES that the key names (the home of the project when
    there is none).
    """
    check = check_folder(folder, project.clone_url)
    if check.status is FolderStatus.REFUSED:
        return _render_ask_folder(
            project, notice=check.reason, folder_value=folder
        )
    job = opener.start_job(
        project,
        folder,
        is_clone_needed=check.status is FolderStatus.EMPTY,
    )
    job_url = f"/jobs/{job.job_id}"
    if page in START_PAGES:
        job_url += "?" + urlencode({"page": page})
    return RedirectResponse(job_url, status_code=303)


def _render_ask_folder(
    project: CatalogProject,
    *,
    notice: Optional[str] = None,
    folder_value: str = "",
) -> HTMLResponse:
    return _render_page(
        "ask_folder.jinja.html",
        project=project,
        notice=notice,
        folder_value=folder_value,
        has_dialog=window.is_window_open(),
    )


def _get_no_folder_text() -> str:
    return gettext("This project has no folder on this computer.")


def _get_folder_gone_text(folder: str) -> str:
    return gettext(
        "The folder %(folder)s of this project no longer exists. Open the "
        "project from the home screen to choose another folder."
    ) % {"folder": folder}


def _get_still_opening_text() -> str:
    return gettext("The project is still opening. Choose it again in a moment.")


def _get_no_copy_text() -> str:
    return gettext(
        "The folder of this project no longer holds a copy of it. Open the "
        "project from the home screen."
    )


def _get_folder_changed_text() -> str:
    return gettext(
        "The folder of the project changed in the meantime: look at the "
        "catalog again."
    )


def _get_being_opened_text() -> str:
    return gettext(
        "The project is being opened: wait for the end, then try again."
    )


def _is_same_folder(first_folder: str, second_folder: str) -> bool:
    return os.path.normcase(os.path.realpath(first_folder)) == os.path.normcase(
        os.path.realpath(second_folder)
    )


def _render_change_folder(
    project: CatalogProject,
    current_folder: str,
    manager: ProjectServerManager,
    git_access: GitAccess,
    *,
    notice: Optional[str] = None,
    folder_value: str = "",
) -> HTMLResponse:
    return _render_page(
        "change_folder.jinja.html",
        project=project,
        current_folder=current_folder,
        work=read_folder_work(current_folder, git_access),
        is_open=project.identifier in manager.get_open_identifiers(),
        notice=notice,
        folder_value=folder_value,
        has_dialog=window.is_window_open(),
    )


def _render_creation_job(job: CreationJob) -> HTMLResponse:
    return _render_page(
        "create_project_job.jinja.html",
        job=job,
        is_running=job.state is CreationState.RUNNING,
        is_failed=job.state is CreationState.FAILED,
    )


def _render_page(template_name: str, **context: object) -> HTMLResponse:
    output = TEMPLATES.get_template(template_name).render(
        assets=ASSETS_URL, **context
    )
    return HTMLResponse(output, headers={"Cache-Control": "no-store"})


def _get_or_add_folder(parent: CatalogFolder, name: str) -> CatalogFolder:
    for folder_ in parent.folders:
        if folder_.name == name:
            return folder_
    folder = CatalogFolder(name=name)
    parent.folders.append(folder)
    return folder


def _sort_folder(folder: CatalogFolder) -> None:
    folder.folders.sort(key=lambda folder_: folder_.name.casefold())
    folder.projects.sort(key=lambda project_: project_.title.casefold())
    for sub_folder_ in folder.folders:
        _sort_folder(sub_folder_)


def _is_sign_in_complete(settings: DesktopSettings) -> bool:
    """
    True when the settings allow the whole sign-in: GitLab, and Keycloak too
    for the GitLab catalog.
    """
    return is_sign_in_configured(settings) and (
        settings.catalog_provider != GITLAB_PROVIDER_NAME
        or is_keycloak_configured(settings)
    )


def _is_keycloak_sign_in_next(
    settings: DesktopSettings, token_keeper: TokenKeeper
) -> bool:
    """
    True when the user is signed in to the GitLab of the settings: the sign-in
    then asks Keycloak only.
    """
    return (
        is_keycloak_used(settings)
        and token_keeper.session is not None
        and is_same_gitlab(token_keeper.gitlab_url, settings.gitlab_url)
        and token_keeper.status is SignInStatus.SIGNED_IN
    )
