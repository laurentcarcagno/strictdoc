"""
The members page of a project, read-only: the groups of the project in the
login server (Keycloak) and the members of each. The groups give the roles;
they are managed in the login server. The page needs the administrator role
(strictdoc/features/roles/route_roles.py).

The roles: reader (reads every document), reviewer (reads, and comments on
every document), author (writes documents and names the reviewers of the
ones they create), publisher (also publishes), administrator (also manages
the project).
"""

from typing import List

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from strictdoc.features.i18n.i18n import gettext
from strictdoc.features.projects.directory import DirectoryError
from strictdoc.features.projects.manager import GroupMembers, ProjectMembers
from strictdoc.features.projects.portal import TEMPLATES, shell_context
from strictdoc.features.roles.role_service import get_platform_admins_group
from strictdoc.features.roles.roles import ROLE_ADMINISTRATOR


def create_members_router(
    members: ProjectMembers, title: str, assets_url: str = "/_static"
) -> APIRouter:
    router = APIRouter()

    @router.get("/members", response_class=HTMLResponse)
    def show(request: Request) -> HTMLResponse:
        groups: List[GroupMembers] = []
        if members.directory is None:
            directory_note = gettext(
                "The list of the members is not available on this server."
            )
        else:
            directory_note = ""
            try:
                groups = members.groups()
            except DirectoryError:
                directory_note = gettext(
                    "The login server does not answer: the members cannot "
                    "be shown."
                )
        if len(groups) == 0:
            groups = [
                GroupMembers(
                    role=role_,
                    path=path_,
                    members=[],
                    platform=path_ == get_platform_admins_group(),
                )
                for role_, path_ in members.group_paths()
            ]
        output = TEMPLATES.get_template("members.jinja.html").render(
            title=title,
            groups=groups,
            directory_note=directory_note,
            **shell_context(
                request, role=ROLE_ADMINISTRATOR, assets=assets_url
            ),
        )
        return HTMLResponse(output)

    return router
