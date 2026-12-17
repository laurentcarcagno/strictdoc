"""
The routes of the screen of the dependencies of a project.

- GET /dependencies: the dependencies, their state, and the form to add one.
- GET /dependencies/editions: the editions of a document of an upstream
  project (it opens a connection), to add a dependency or to follow another
  edition of one.
- POST /actions/dependencies/fetch: bring the edition that was chosen into
  the cache, then ask for the confirmation (a connection; it writes in the
  cache only).
- GET /dependencies/remove: what the removal of a dependency leaves behind.
- POST /actions/dependencies/add, /remove, /edition: the changes of the file
  of the dependencies (dependency_editor.py). They open no connection.

Only the administrator of the project reaches them (the file belongs to the
project). The table of the routes decides first; every route checks the role
again. The routes never take an address: a project is a path under the root of
the projects, and a refusal never shows what the server or Git said.

The role each route needs is in strictdoc/features/roles/route_roles.py.
"""

import os
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple
from urllib.parse import quote

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette.responses import Response

from strictdoc.core.project_config import ProjectConfig
from strictdoc.export.html.generators.view_objects.app_screen_view_object import (
    render_app_screen,
)
from strictdoc.features.dependencies.dependency_editor import (
    DONE_EDITION,
    HTTP_UNPROCESSABLE,
    KIND_LINK,
    LocalReference,
    add_dependency,
    check_document_is_not_followed,
    check_edition_change,
    check_file_is_valid,
    check_known_project,
    check_new_dependency,
    clean_cache,
    fetch_for,
    find_local_references,
    follow_edition,
    get_done_text,
    get_link_refusal_text,
    list_editions,
    propose_alias,
    remove_dependency,
)
from strictdoc.features.dependencies.dependency_file import (
    Dependency,
    DependencyLoad,
    check_alias,
    check_document,
    check_project,
    get_shown_value,
    load_dependencies,
)
from strictdoc.features.dependencies.edition_switch import (
    HTTP_INTERNAL_ERROR,
    HTTP_NOT_FOUND,
    SwitchRefusal,
)
from strictdoc.features.dependencies.external_documents import (
    find_alias_collision,
)
from strictdoc.features.dependencies.locations import get_project_root_folder
from strictdoc.features.dependencies.upstream_source import (
    UpstreamSource,
    get_upstream_source,
)
from strictdoc.features.git_config.committer import GitCommitter
from strictdoc.features.git_config.git_service import GitServiceError
from strictdoc.features.git_config.versioning import parse_version_tag
from strictdoc.features.i18n.i18n import gettext
from strictdoc.features.roles.roles import ROLE_ADMINISTRATOR, role_allows
from strictdoc.features.roles.router import get_principal

HTTP_FORBIDDEN = 403
MAXIMUM_FIELD_LENGTH = 200
MAXIMUM_SHOWN_REFERENCES = 50
MODE_ADD = "add"
MODE_EDITION = "edition"

TEMPLATE_PREFIX = "features/hierarchy/"


@dataclass(frozen=True)
class DependencyRow:
    """One line of the table of the dependencies."""

    alias: str
    project: str
    document: str
    edition: str
    is_loaded: bool
    # What stopped the dependency from loading, ready to show.
    problems: Tuple[str, ...]


@dataclass(frozen=True)
class ReferenceLine:
    """One relation or link that the removal page lists."""

    text: str
    # "Parent", "Child" or "LINK".
    kind: str


@dataclass(frozen=True)
class ReferenceLines:
    """The references of one group that the removal page shows."""

    lines: Tuple[ReferenceLine, ...]
    count: int
    # How many more there are than the lines shown.
    more: int


def create_dependency_routers(
    *,
    project_config: ProjectConfig,
    get_index: Callable[[], Any],
    env: Callable[[], Any],
    rebuild: Callable[[], None],
) -> Tuple[APIRouter, APIRouter]:
    read_router = APIRouter()
    write_router = APIRouter()

    def check_role(request: Request) -> None:
        # The table of the routes decides first; this is the second check.
        # No role: the local server runs without authentication.
        role = get_principal(request).role
        if role is not None and not role_allows(role, ROLE_ADMINISTRATOR):
            raise HTTPException(
                status_code=HTTP_FORBIDDEN,
                detail=gettext(
                    "Managing the dependencies needs the role of administrator."
                ),
            )

    def check_lengths(*values: str) -> None:
        if any(len(value_) > MAXIMUM_FIELD_LENGTH for value_ in values):
            raise HTTPException(
                status_code=HTTP_UNPROCESSABLE,
                detail=gettext("A value is too long."),
            )

    def get_committer(request: Request) -> Optional[GitCommitter]:
        committer: Optional[GitCommitter] = (
            request.app.state.project_context.git_committer
        )
        return committer

    def get_source(request: Request) -> UpstreamSource:
        source = get_upstream_source(
            request, project_config, get_committer(request)
        )
        if source is None:
            raise SwitchRefusal(
                HTTP_INTERNAL_ERROR,
                [gettext("The dependencies cannot be managed here.")],
            )
        return source

    def clean(source: UpstreamSource) -> None:
        project_root = get_project_root_folder(project_config)
        if project_root is not None:
            clean_cache(source, project_root)

    def render_page(
        template: str, status_code: int, **variables: object
    ) -> Response:
        output = render_app_screen(
            jinja_environment=env(),
            project_config=project_config,
            title=gettext("Dependencies"),
            viewtype="dependencies",
            content_template=TEMPLATE_PREFIX + template,
            **variables,
        )
        return HTMLResponse(content=output, status_code=status_code)

    def render_screen(
        request: Request,
        status_code: int = 200,
        *,
        done_text: str = "",
        messages: Sequence[str] = (),
        values: Optional[Dict[str, str]] = None,
    ) -> Response:
        """
        The screen of the dependencies, built from the files as they are now.
        A refusal that is only the invalid file shows the errors of the file
        once, as the file part of the screen.
        """
        committer = get_committer(request)
        project_root = get_project_root_folder(project_config)
        load: Optional[DependencyLoad] = (
            load_dependencies(project_root)
            if project_root is not None
            else None
        )
        is_file_invalid = load is not None and load.exists and not load.is_valid
        source = get_upstream_source(request, project_config, committer)
        is_merge_waiting = _is_merge_waiting(committer)
        shown_messages = [] if is_file_invalid else list(messages)
        if source is None and len(shown_messages) == 0:
            shown_messages = [
                gettext("The dependencies cannot be managed here.")
            ]
        return render_page(
            "dependencies.jinja.html",
            status_code,
            done_text=done_text,
            error_messages=shown_messages,
            file_errors=(
                [error_.message for error_ in load.errors]
                if load is not None and is_file_invalid
                else []
            ),
            is_file_invalid=is_file_invalid,
            is_merge_waiting=is_merge_waiting,
            rows=_build_rows(get_index(), load),
            can_add=(
                source is not None
                and not is_file_invalid
                and not is_merge_waiting
                and load is not None
            ),
            known_projects=source.known_projects
            if source is not None
            else None,
            values=values
            if values is not None
            else {"project": "", "document": "", "alias": ""},
        )

    def render_refusal(
        request: Request,
        refusal: SwitchRefusal,
        values: Optional[Dict[str, str]] = None,
    ) -> Response:
        return render_screen(
            request,
            refusal.status_code,
            messages=refusal.messages,
            values=values,
        )

    def load_valid_file() -> DependencyLoad:
        project_root = get_project_root_folder(project_config)
        if project_root is None:
            raise SwitchRefusal(
                HTTP_INTERNAL_ERROR,
                [gettext("The dependencies cannot be managed here.")],
            )
        load = load_dependencies(project_root)
        check_file_is_valid(load)
        return load

    def create_is_taken(load: DependencyLoad) -> Callable[[str], bool]:
        def is_taken(alias: str) -> bool:
            return (
                load.dependencies.find(alias) is not None
                or find_alias_collision(get_index(), alias) is not None
            )

        return is_taken

    @read_router.get("/dependencies", response_class=Response)
    def dependencies_screen(
        request: Request,
        done: str = "",
        alias: str = "",
        edition: str = "",
    ) -> Response:
        check_role(request)
        check_lengths(done, alias, edition)
        return render_screen(
            request, done_text=get_done_text(done, alias, edition)
        )

    @read_router.get("/dependencies/editions", response_class=Response)
    def editions(
        request: Request,
        project: str = "",
        document: str = "",
        alias: str = "",
    ) -> Response:
        check_role(request)
        check_lengths(project, document, alias)
        values = {"project": project, "document": document, "alias": alias}
        try:
            source = get_source(request)
            load = load_valid_file()
            if len(project) == 0 and len(document) == 0 and len(alias) > 0:
                return render_edition_change(source, load, alias)
            return render_edition_choice(source, load, values)
        except SwitchRefusal as refusal_:
            return render_refusal(request, refusal_, values)

    def render_edition_choice(
        source: UpstreamSource, load: DependencyLoad, values: Dict[str, str]
    ) -> Response:
        project = values["project"]
        document = values["document"]
        alias = values["alias"]
        errors = [
            error_.message
            for error_ in (
                check_project(project, 1, own_project=source.own_project),
                check_document(document, 1),
                check_alias(alias, 1) if len(alias) > 0 else None,
            )
            if error_ is not None
        ]
        if len(errors) > 0:
            raise SwitchRefusal(HTTP_UNPROCESSABLE, errors)
        check_known_project(source.known_projects, project)
        if len(alias) == 0:
            alias = propose_alias(document, create_is_taken(load))
        # The whole entry is checked before any connection is opened. With no
        # free alias, the user types it on the next screen: what does not
        # depend on it is checked now.
        if len(alias) > 0:
            check_new_dependency(
                load,
                Dependency(alias, project, document, "A"),
                own_project=source.own_project,
                known_projects=source.known_projects,
                traceability_index=get_index(),
            )
        else:
            check_document_is_not_followed(load, project, document)
        edition_list = list_editions(source, project, document, alias)
        return render_page(
            "dependency_editions.jinja.html",
            200,
            mode=MODE_ADD,
            project=project,
            document=document,
            alias=alias,
            current="",
            is_alias_fixed=False,
            edition_list=edition_list,
        )

    def render_edition_change(
        source: UpstreamSource, load: DependencyLoad, alias: str
    ) -> Response:
        dependency = load.dependencies.find(alias)
        if dependency is None:
            raise SwitchRefusal(HTTP_NOT_FOUND, [_get_unknown_text(alias)])
        edition_list = list_editions(
            source,
            dependency.project,
            dependency.document,
            dependency.alias,
            followed=dependency.edition,
        )
        return render_page(
            "dependency_editions.jinja.html",
            200,
            mode=MODE_EDITION,
            project=dependency.project,
            document=dependency.document,
            alias=dependency.alias,
            current=dependency.edition,
            is_alias_fixed=True,
            edition_list=edition_list,
        )

    @read_router.post("/actions/dependencies/fetch", response_class=Response)
    def fetch(
        request: Request,
        mode: str = Form(...),
        alias: str = Form(""),
        project: str = Form(""),
        document: str = Form(""),
        edition: str = Form(""),
        current: str = Form(""),
    ) -> Response:
        check_role(request)
        check_lengths(mode, alias, project, document, edition, current)
        values = {"project": project, "document": document, "alias": alias}
        try:
            source = get_source(request)
            load = load_valid_file()
            if mode == MODE_EDITION:
                candidate = check_edition_change(load, alias, edition, current)
                values = {"project": "", "document": "", "alias": ""}
            elif mode == MODE_ADD:
                candidate = Dependency(alias, project, document, edition)
                check_new_dependency(
                    load,
                    candidate,
                    own_project=source.own_project,
                    known_projects=source.known_projects,
                    traceability_index=get_index(),
                )
            else:
                raise SwitchRefusal(
                    HTTP_UNPROCESSABLE,
                    [gettext("The dependencies cannot be managed here.")],
                )
            outcome = fetch_for(source, candidate)
            if not outcome.is_ready:
                return render_screen(
                    request,
                    outcome.status_code,
                    messages=[outcome.message],
                    values=values,
                )
            return render_page(
                "dependency_confirm.jinja.html",
                200,
                mode=mode,
                outcome=outcome,
                dependency=candidate,
                current=current,
                is_earlier=(
                    mode == MODE_EDITION
                    and parse_version_tag(candidate.edition).sort_key
                    < parse_version_tag(current).sort_key
                ),
            )
        except SwitchRefusal as refusal_:
            return render_refusal(request, refusal_, values)

    @read_router.get("/dependencies/remove", response_class=Response)
    def remove_screen(request: Request, alias: str = "") -> Response:
        check_role(request)
        check_lengths(alias)
        try:
            get_source(request)
            load = load_valid_file()
            dependency = load.dependencies.find(alias)
            if dependency is None:
                raise SwitchRefusal(HTTP_NOT_FOUND, [_get_unknown_text(alias)])
        except SwitchRefusal as refusal_:
            return render_refusal(request, refusal_)
        references = find_local_references(get_index(), alias)
        relations = [
            reference_
            for reference_ in references
            if reference_.kind != KIND_LINK
        ]
        links = [
            reference_
            for reference_ in references
            if reference_.kind == KIND_LINK
        ]
        return render_page(
            "dependency_remove.jinja.html",
            200,
            dependency=dependency,
            relations=_build_lines(relations),
            links=_build_lines(links),
            link_refusal=get_link_refusal_text(alias),
        )

    @write_router.post("/actions/dependencies/add", response_class=Response)
    def add(
        request: Request,
        alias: str = Form(...),
        project: str = Form(...),
        document: str = Form(...),
        edition: str = Form(...),
    ) -> Response:
        check_role(request)
        check_lengths(alias, project, document, edition)
        values = {"project": project, "document": document, "alias": alias}
        try:
            source = get_source(request)
            dependency = add_dependency(
                project_config=project_config,
                get_index=get_index,
                rebuild=rebuild,
                committer=get_committer(request),
                source=source,
                dependency=Dependency(alias, project, document, edition),
            )
        except SwitchRefusal as refusal_:
            return render_refusal(request, refusal_, values)
        clean(source)
        return RedirectResponse(
            f"/dependencies?done=added&alias={_quote(dependency.alias)}",
            status_code=303,
        )

    @write_router.post("/actions/dependencies/remove", response_class=Response)
    def remove(
        request: Request,
        alias: str = Form(...),
        project: str = Form(...),
        document: str = Form(...),
        edition: str = Form(...),
    ) -> Response:
        check_role(request)
        check_lengths(alias, project, document, edition)
        try:
            source = get_source(request)
            remove_dependency(
                project_config=project_config,
                get_index=get_index,
                rebuild=rebuild,
                committer=get_committer(request),
                expected=Dependency(alias, project, document, edition),
            )
        except SwitchRefusal as refusal_:
            return render_refusal(request, refusal_)
        clean(source)
        return RedirectResponse(
            f"/dependencies?done=removed&alias={_quote(alias)}",
            status_code=303,
        )

    @write_router.post("/actions/dependencies/edition", response_class=Response)
    def edition_change(
        request: Request,
        alias: str = Form(...),
        edition: str = Form(...),
        current: str = Form(...),
    ) -> Response:
        check_role(request)
        check_lengths(alias, edition, current)
        try:
            source = get_source(request)
            dependency = follow_edition(
                project_config=project_config,
                get_index=get_index,
                rebuild=rebuild,
                committer=get_committer(request),
                alias=alias,
                edition=edition,
                current=current,
            )
        except SwitchRefusal as refusal_:
            return render_refusal(request, refusal_)
        clean(source)
        if project_config.suspect_links:
            return RedirectResponse("/suspect_links", status_code=303)
        return RedirectResponse(
            f"/dependencies?done={DONE_EDITION}&alias={_quote(alias)}"
            f"&edition={_quote(dependency.edition)}",
            status_code=303,
        )

    return read_router, write_router


def _quote(value: str) -> str:
    return quote(value, safe="")


def _get_unknown_text(alias: str) -> str:
    return gettext("The project has no dependency %(alias)s.") % {
        "alias": get_shown_value(alias)
    }


def _is_merge_waiting(committer: Optional[GitCommitter]) -> bool:
    if committer is None or not os.path.isdir(committer.service.project_root):
        return False
    try:
        return bool(
            committer.service.merge_in_progress(committer.service.project_root)
        )
    except (GitServiceError, OSError):
        return False


def _build_rows(
    traceability_index: Any, load: Optional[DependencyLoad]
) -> List[DependencyRow]:
    if load is None or not load.is_valid:
        return []
    state = traceability_index.dependency_state
    loaded = {
        external_.dependency.alias
        for external_ in state.external_documents.values()
    }
    return [
        DependencyRow(
            alias=dependency_.alias,
            project=dependency_.project,
            document=dependency_.document,
            edition=dependency_.edition,
            is_loaded=dependency_.alias in loaded,
            problems=tuple(
                problem_.message
                for problem_ in state.problems
                if problem_.alias == dependency_.alias
            ),
        )
        for dependency_ in load.dependencies.dependencies
    ]


def _build_lines(references: Sequence[LocalReference]) -> ReferenceLines:
    lines = tuple(
        ReferenceLine(
            f"{reference_.node_uid} → {reference_.target_uid} "
            f"({reference_.kind})",
            reference_.kind,
        )
        for reference_ in references[:MAXIMUM_SHOWN_REFERENCES]
    )
    return ReferenceLines(
        lines=lines,
        count=len(references),
        more=max(0, len(references) - MAXIMUM_SHOWN_REFERENCES),
    )
