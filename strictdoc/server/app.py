import asyncio
import logging
import os
import sys
import threading
import time
from typing import Any, Awaitable, Callable, Generator, Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import Response

from strictdoc import __version__
from strictdoc.core.project_config import ProjectConfig
from strictdoc.export.html.html_templates import JinjaEnvironment
from strictdoc.features.dependencies.dependency_file import (
    get_dependencies_path,
)
from strictdoc.features.dependencies.edition_updates import (
    refresh_web_dependencies,
)
from strictdoc.features.dependencies.locations import get_project_root_folder
from strictdoc.features.projects.app import create_projects_app
from strictdoc.features.projects.directory import directory_from_environment
from strictdoc.features.projects.members_router import create_members_router
from strictdoc.features.projects.registry import load_registry
from strictdoc.features.projects.store import ProjectStore
from strictdoc.features.roles.audit import AuditLog, AuditMiddleware
from strictdoc.features.roles.enforcement import RoleMiddleware
from strictdoc.features.roles.middleware import PrincipalMiddleware
from strictdoc.features.roles.route_roles import check_routes_classified
from strictdoc.features.roles.router import create_roles_router
from strictdoc.features.svg.headers import SvgHeadersMiddleware
from strictdoc.helpers.coverage import register_code_coverage_hook
from strictdoc.helpers.deprecation_engine import DEPRECATION_ENGINE
from strictdoc.helpers.pickle import pickle_load
from strictdoc.server.config import SDocServerEnvVariable
from strictdoc.server.helpers.hierarchical_rw_lock_manager import (
    HierarchicalRWLockManager,
)
from strictdoc.server.project_context import ProjectContext
from strictdoc.server.routers.main_router import create_main_router
from strictdoc.server.routers.other_router import create_other_router

# Define O_TEMPORARY for Windows only
if sys.platform == "win32":
    O_TEMPORARY = os.O_TEMPORARY  # pragma: no cover
else:
    O_TEMPORARY = 0


LOGGER = logging.getLogger("uvicorn.error")


def start_dependency_refresh(
    project_config: ProjectConfig,
    context: ProjectContext,
    lock_manager: HierarchicalRWLockManager,
) -> Optional[threading.Thread]:
    """
    When the web server starts, fetch the editions that the project follows
    and look for new ones, in the background: the project opens at once and is
    read again when the cache changed. Nothing runs without a file of the
    dependencies, and the desktop application does it in its own update. A
    failure is logged and changes nothing.
    """
    project_root = get_project_root_folder(project_config)
    if (
        project_root is None
        or project_config.auth_mode == "desktop"
        or not os.path.lexists(get_dependencies_path(project_root))
    ):
        return None

    def refresh() -> None:
        try:
            result = refresh_web_dependencies(
                project_root,
                os.path.abspath(project_config.output_dir),
                project_config.git,
            )
            if result.has_changed:
                error = context.rebuild_index(lock_manager)
                if error is not None:
                    LOGGER.warning(
                        "The project cannot be built with its dependencies: %s",
                        error,
                    )
        except Exception:
            LOGGER.exception(
                "The dependencies of the project were not updated."
            )

    thread = threading.Thread(
        target=refresh, name="dependencies-refresh", daemon=True
    )
    thread.start()
    return thread


def print_welcome_message(project_config: ProjectConfig) -> None:
    strictdoc_version = f"StrictDoc Web Server v{__version__}"

    host = (
        project_config.server_host
        if project_config.server_host.startswith("http")
        else f"http://{project_config.server_host}"
    )

    url = f"{host}:{project_config.server_port}"

    width = 72
    border = "=" * width

    lines = [
        f" {strictdoc_version.center(width - 2)} ",
        "",
        f" Server URL: {url}",
        "",
        " Documentation: https://strictdoc.readthedocs.io/",
        "",
        " Subscribe to the StrictDoc mailing list for news about features,",
        " breaking changes, and other updates:",
        " https://groups.io/g/strictdoc",
        "",
        " Share feedback or report issues:",
        " https://github.com/strictdoc-project/strictdoc/issues",
    ]

    banner = (
        "\n\n"
        f"+{border}+\n"
        + "\n".join(f"|{line.ljust(width)}|" for line in lines)
        + f"\n+{border}+\n"
    )

    LOGGER.info(banner)


def create_app(*, project_config: ProjectConfig) -> FastAPI:
    def lifespan(app_: FastAPI) -> Generator[None, None, None]:
        DEPRECATION_ENGINE.print_all_messages()
        print_welcome_message(project_config)
        app_.state.event_loop = asyncio.get_event_loop()
        document_watcher = getattr(app_.state, "document_watcher", None)
        if document_watcher is not None:
            document_watcher.start()
        start_dependency_refresh(
            project_config, app_.state.project_context, lock_manager
        )
        yield
        if document_watcher is not None:
            document_watcher.stop()

    # Behind a login proxy the generated documentation of the routes is off:
    # it lists every route to whoever opens it.
    documentation_urls = (
        {"docs_url": None, "redoc_url": None, "openapi_url": None}
        if project_config.auth_mode == "proxy"
        else {}
    )
    app = FastAPI(lifespan=lifespan, **documentation_urls)  # type: ignore[arg-type]

    def project_env() -> JinjaEnvironment:
        """The templates of the project (its context is set below)."""
        project_context: ProjectContext = app.state.project_context
        return project_context.env()

    origins = [
        "http://localhost",
        "http://localhost:8081",
        "http://localhost:3000",
    ]

    # Uncomment this to enable performance measurements.
    @app.middleware("http")
    async def add_process_time_header(  # pylint: disable=unused-variable
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        start_time = time.time()
        response: Response = await call_next(request)
        time_passed = round(time.time() - start_time, 3)

        request_path = request.url.path
        if len(request.url.query) > 0:
            request_path += f"?{request.url.query}"

        print(  # noqa: T201
            f"PERF:     {request.method} {request_path} {time_passed}s"
        )
        return response

    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Who is acting is decided before any route runs (outermost), then the
    # role that the route needs is checked.
    app.add_middleware(
        RoleMiddleware,
        auth_mode=project_config.auth_mode,
        project_config=project_config,
        env=project_env,
    )
    audit_log = (
        AuditLog(
            os.path.join(
                project_config.audit_dir or project_config.output_dir,
                "audit.jsonl",
            )
        )
        if project_config.auth_mode == "proxy"
        else None
    )
    app.add_middleware(AuditMiddleware, audit_log=audit_log)
    app.add_middleware(
        PrincipalMiddleware,
        auth_mode=project_config.auth_mode,
        trusted_proxies=project_config.trusted_proxies,
        roles=project_config.roles,
        group_role=project_config.group_role,
    )

    # Outermost: every SVG file the application serves gets the safe headers.
    app.add_middleware(SvgHeadersMiddleware)

    lock_manager = HierarchicalRWLockManager()

    if project_config.members_admin is not None:
        app.include_router(
            create_members_router(
                project_config.members_admin,
                project_config.project_title,
                assets_url="/" + project_config.dir_for_sdoc_assets,
            )
        )

    app.include_router(
        create_other_router(
            project_config=project_config,
            lock_manager=lock_manager,
        )
    )
    context = ProjectContext.create(project_config)
    # The portal of a server with several projects reads it.
    app.state.project_context = context
    app.include_router(
        create_roles_router(
            project_config=project_config,
            env=context.env,
            audit_log=audit_log,
        )
    )
    app.include_router(
        create_main_router(
            project_config=project_config,
            app=app,
            lock_manager=lock_manager,
            context=context,
        )
    )

    # A route that has no role stops the server, so that none is forgotten.
    check_routes_classified(app.router.routes)

    return app


def strictdoc_production_app() -> FastAPI:
    register_code_coverage_hook()

    # This is a work-around to allow opening a file created with
    # NamedTemporaryFile on Windows.
    # See https://stackoverflow.com/a/15235559
    def temp_opener(name: str, flag: int, mode: int = 0o777) -> int:
        flag |= O_TEMPORARY
        return os.open(name, flag, mode)

    path_to_tmp_config = os.environ[SDocServerEnvVariable.PATH_TO_CONFIG]
    with open(path_to_tmp_config, "rb", opener=temp_opener) as tmp_config_file:
        tmp_config_bytes = tmp_config_file.read()

    project_config = pickle_load(tmp_config_bytes)
    assert isinstance(project_config, ProjectConfig), project_config

    return create_app(
        project_config=project_config,
    )


def strictdoc_projects_app() -> Any:
    """The application of a server with several projects."""
    register_code_coverage_hook()
    data_root = os.environ.get(SDocServerEnvVariable.DATA_ROOT)
    projects_file = os.environ[SDocServerEnvVariable.PROJECTS_FILE]
    return create_projects_app(
        create_app=create_app,
        specs=load_registry(projects_file, data_root),
        root_host=os.environ[SDocServerEnvVariable.ROOT_HOST],
        output_root=os.environ[SDocServerEnvVariable.OUTPUT_ROOT],
        audit_root=os.environ.get("STRICTDOC_AUDIT_DIR"),
        data_root=data_root,
        # The projects that administrators create, next to the registry.
        store=ProjectStore(
            os.path.join(
                os.path.dirname(os.path.abspath(projects_file)), "projects.json"
            )
        ),
        directory=directory_from_environment(),
    )
