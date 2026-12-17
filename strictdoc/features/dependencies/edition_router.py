"""
The routes of the new editions of the dependencies.

- GET /dependencies/banner: the banner (a fragment of HTML, empty when there is
  nothing to say). Every role reads it. It never opens a connection.
- POST /actions/dependencies/next_edition: the move to the edition that the
  upstream project offers (edition_switch.py). A publisher or an
  administrator of the project.

The screen that adds, removes and moves the dependencies is in
dependency_router.py; its routes are included here.

The new editions are looked for when the project opens and when it is
synchronized (edition_updates.py). None of the routes of this file does it:
the synchronization is the route of git_sync/router.py.

The role each route needs is in strictdoc/features/roles/route_roles.py.
"""

from typing import Any, Callable, Sequence, Tuple

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette.responses import Response

from strictdoc.core.project_config import ProjectConfig
from strictdoc.export.html.generators.view_objects.app_screen_view_object import (
    render_app_screen,
)
from strictdoc.features.dependencies.dependency_router import (
    create_dependency_routers,
)
from strictdoc.features.dependencies.edition_banner import (
    build_edition_banner,
)
from strictdoc.features.dependencies.edition_switch import (
    SwitchRefusal,
    switch_edition,
)
from strictdoc.features.i18n.i18n import gettext
from strictdoc.features.roles.roles import ROLE_PUBLISHER, role_allows
from strictdoc.features.roles.router import get_principal

HTTP_FORBIDDEN = 403


def create_edition_routers(
    *,
    project_config: ProjectConfig,
    get_index: Callable[[], Any],
    env: Callable[[], Any],
    rebuild: Callable[[], None],
) -> Tuple[APIRouter, APIRouter]:
    read_router = APIRouter()
    write_router = APIRouter()
    # The screen of the dependencies: the same locks and guards as the routes
    # below.
    dependency_read_router, dependency_write_router = create_dependency_routers(
        project_config=project_config,
        get_index=get_index,
        env=env,
        rebuild=rebuild,
    )
    read_router.include_router(dependency_read_router)
    write_router.include_router(dependency_write_router)

    def check_role(request: Request) -> None:
        # The table of the routes decides first; this is the second check.
        role = get_principal(request).role
        if role is not None and not role_allows(role, ROLE_PUBLISHER):
            raise HTTPException(
                status_code=HTTP_FORBIDDEN,
                detail=gettext(
                    "Moving to a new edition needs the role of publisher or "
                    "administrator."
                ),
            )

    def render_result(messages: Sequence[str], status_code: int) -> Response:
        output = render_app_screen(
            jinja_environment=env(),
            project_config=project_config,
            title=gettext("Dependencies"),
            viewtype="dependencies",
            content_template="features/hierarchy/edition_result.jinja.html",
            messages=list(messages),
        )
        return HTMLResponse(content=output, status_code=status_code)

    @read_router.get("/dependencies/banner", response_class=Response)
    def banner(request: Request) -> Response:
        role = get_principal(request).role
        edition_banner = build_edition_banner(get_index(), project_config, role)
        if not edition_banner.is_shown:
            return HTMLResponse(content="", status_code=200)
        output = env().render_template_as_markup(
            "features/hierarchy/edition_banner.jinja.html",
            banner=edition_banner,
        )
        return HTMLResponse(content=output, status_code=200)

    @write_router.post(
        "/actions/dependencies/next_edition", response_class=Response
    )
    def next_edition(
        request: Request, alias: str = Form(...), edition: str = Form(...)
    ) -> Response:
        check_role(request)
        context = request.app.state.project_context
        try:
            switch_edition(
                project_config=project_config,
                traceability_index=get_index(),
                committer=context.git_committer,
                rebuild=rebuild,
                alias=alias,
                edition=edition,
            )
        except SwitchRefusal as refusal_:
            return render_result(refusal_.messages, refusal_.status_code)
        return RedirectResponse(
            "/suspect_links" if project_config.suspect_links else "/",
            status_code=303,
        )

    return read_router, write_router
