"""
The page and the actions of the configuration management.

The repositories that an action works on are chosen by their path in the list
that the server builds, never by a path from the browser. A version is the
edition of one document, tagged <UID>/<edition> (versioning.py) in the
repository that holds the document. The pending changes are saved first, then
the tag is created, and pushed when the option push_on_tag is on. The old tags
of a whole repository (A1, A) can still be read, but none is created any more:
POST /actions/git/tag answers 410.

Who publishes: the table of the roles lets an author in, then the route
decides for the document. A publisher and an administrator publish every
document, an author only a document whose OWNERS names him. A reader and a
reviewer are stopped by the table.
"""

import os
from dataclasses import dataclass
from typing import List, Optional, Tuple

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette.responses import Response

from strictdoc.backend.sdoc.models.document import SDocDocument
from strictdoc.export.html.generators.view_objects.app_screen_view_object import (
    render_app_screen,
)
from strictdoc.features.git_config.config import GitConfig
from strictdoc.features.git_config.document_version import (
    PublicationPlan,
    find_publishable_document,
    get_choose_document_refusal,
    get_document_prefix,
    get_not_allowed_refusal,
    plan_document,
)
from strictdoc.features.git_config.git_service import (
    Author,
    GitService,
    GitServiceError,
)
from strictdoc.features.git_config.gitlab_service import (
    GitLabService,
    GitLabServiceError,
)
from strictdoc.features.git_config.setup import ensure_remote_repository
from strictdoc.features.git_config.versioning import (
    NoMajorVersionToTag,
    next_intermediate_tag,
    next_major_tag,
)
from strictdoc.features.i18n.i18n import gettext
from strictdoc.features.roles.role_service import can_publish_document
from strictdoc.features.roles.roles import ROLE_ADMINISTRATOR
from strictdoc.features.roles.router import get_principal
from strictdoc.server.project_context import ProjectContext

HTTP_BAD_REQUEST = 400
HTTP_FORBIDDEN = 403
HTTP_GONE = 410
HTTP_PRECONDITION_FAILED = 412
HTTP_SEE_OTHER = 303


@dataclass(frozen=True)
class VersionPreparation:
    """What a publication knows about a document before it creates a tag."""

    root: str = ""
    prefix: str = ""
    plan: PublicationPlan = PublicationPlan()
    # "" when the document can be published by this user.
    refusal: str = ""
    status_code: int = 200


def get_repository_tag_gone_message() -> str:
    return gettext(
        "Versions of the whole repository are no longer created. A version is "
        "published for one document, under its identifier (for example "
        "DOC/A1): use Version document in the menu of the document. The "
        "existing versions stay readable."
    )


def create_git_routers(
    *, context: ProjectContext
) -> Tuple[APIRouter, APIRouter]:
    config = context.project_config

    def require_feature() -> None:
        if not config.is_activated_git() or context.git_committer is None:
            raise HTTPException(
                status_code=HTTP_PRECONDITION_FAILED,
                detail="Configuration management is not activated (project "
                "feature GIT and option git, inside a Git repository).",
            )

    read_router = APIRouter(dependencies=[Depends(require_feature)])
    write_router = APIRouter(dependencies=[Depends(require_feature)])

    def git_config() -> GitConfig:
        assert config.git is not None
        return config.git

    def service() -> GitService:
        assert context.git_committer is not None
        return context.git_committer.service

    def render(
        request: Request, message: str = "", status: int = 200
    ) -> Response:
        committer = context.git_committer
        assert committer is not None
        principal = get_principal(request)
        page = render_app_screen(
            jinja_environment=context.env(),
            project_config=context.project_config,
            title=gettext("Configuration management"),
            viewtype="git",
            content_template="features/git_config/status.jinja.html",
            repositories=service().describe_repositories(),
            pending=committer.pending_paths,
            warnings=committer.warnings,
            last_error=committer.last_error,
            message=message,
            can_administrate=principal.role in (None, ROLE_ADMINISTRATOR),
        )
        return HTMLResponse(content=page, status_code=status)

    def wants_stream(request: Request) -> bool:
        """A form of a modal (Turbo) asks for a stream, a plain form a page."""
        return "text/vnd.turbo-stream.html" in request.headers.get("accept", "")

    def overview(request: Request, message: str = "") -> Response:
        """The configuration management as a modal."""
        committer = context.git_committer
        assert committer is not None
        principal = get_principal(request)
        output = context.env().render_template_as_markup(
            "features/git_config/stream_overview.jinja.html",
            repositories=service().describe_repositories(),
            pending=committer.pending_paths,
            warnings=committer.warnings,
            last_error=committer.last_error,
            message=message,
            can_administrate=principal.role in (None, ROLE_ADMINISTRATOR),
        )
        return HTMLResponse(
            content=output,
            headers={"Content-Type": "text/vnd.turbo-stream.html"},
        )

    def answer(request: Request, message: str = "") -> Response:
        """After an action: the modal again, or the page that redirects."""
        if wants_stream(request):
            return overview(request, message)
        return render(request, message) if message else redirect()

    def repository_path(relative_path: str) -> str:
        known = [
            state.relative_path for state in service().describe_repositories()
        ]
        if relative_path not in known:
            raise HTTPException(
                status_code=HTTP_BAD_REQUEST, detail="Unknown repository."
            )
        return os.path.normpath(
            os.path.join(service().project_root, relative_path)
        )

    def author_of() -> Author:
        assert context.git_committer is not None
        return context.git_committer.author_provider()

    def redirect() -> Response:
        return RedirectResponse("/git", status_code=HTTP_SEE_OTHER)

    @read_router.get("/git", response_class=HTMLResponse)
    def git_page(request: Request) -> Response:
        return render(request)

    @read_router.get("/actions/git/overview", response_class=Response)
    def git_overview(request: Request) -> Response:
        return overview(request)

    @write_router.post("/actions/git/commit_pending")
    def commit_pending(request: Request) -> Response:
        assert context.git_committer is not None
        context.git_committer.flush()
        return answer(request)

    @write_router.post("/actions/git/tag")
    def create_tag(request: Request) -> Response:
        """The tag of a whole repository is gone: nothing is created."""
        del request
        raise HTTPException(
            status_code=HTTP_GONE, detail=get_repository_tag_gone_message()
        )

    def push_new_tag(path: str, name: str) -> str:
        """
        Pushes a tag that was just created, when the option says so. The tag
        exists whatever happens here, so a problem is a note, not an error.
        Returns the note ("" when pushed or when nothing is to be pushed).
        """
        if not git_config().push_on_tag:
            return ""
        if not service().has_remote(path):
            return gettext("not pushed: the repository has no remote.")
        problem = ensure_remote_repository(service(), path, git_config())
        if problem:
            return gettext("not pushed: %(reason)s") % {"reason": problem}
        try:
            service().push(path, tag=name)
        except GitServiceError as error:
            return gettext("not pushed: %(reason)s") % {"reason": str(error)}
        return ""

    def find_document(for_mid: str) -> SDocDocument:
        document = find_publishable_document(
            context.export_action.traceability_index, for_mid
        )
        if document is None:
            raise HTTPException(
                status_code=HTTP_BAD_REQUEST,
                detail=get_choose_document_refusal(),
            )
        return document

    def document_repository(document: SDocDocument) -> str:
        """The repository (absolute path) that holds a document."""
        not_in_repository = HTTPException(
            status_code=HTTP_BAD_REQUEST,
            detail=gettext("The document is not in a Git repository."),
        )
        meta = document.meta
        if meta is None:
            raise not_in_repository
        try:
            return service().repository_root(meta.input_doc_full_path)
        except GitServiceError as error:
            raise not_in_repository from error

    def may_publish(request: Request, document: SDocDocument) -> bool:
        principal = get_principal(request)
        return principal.role is None or can_publish_document(
            principal.role, principal.user, document
        )

    def version_form(
        document: SDocDocument,
        *,
        refusal: str = "",
        error: str = "",
        done: str = "",
        note: str = "",
        plan: Optional[PublicationPlan] = None,
        status_code: int = 200,
    ) -> Response:
        uid = document.reserved_uid
        shown = plan if plan is not None else PublicationPlan()
        output = context.env().render_template_as_markup(
            "features/git_config/stream_version_document.jinja.html",
            for_mid=document.reserved_mid.get_string_value(),
            document_title=document.title,
            document_uid=uid if uid is not None else "",
            latest=shown.latest,
            next_draft=shown.next_draft,
            next_major=shown.next_major,
            refusal=refusal,
            error=error,
            done=done,
            note=note,
        )
        return HTMLResponse(
            content=output,
            status_code=status_code,
            headers={"Content-Type": "text/vnd.turbo-stream.html"},
        )

    def prepare(request: Request, document: SDocDocument) -> VersionPreparation:
        """
        Who may publish the document, where, under which prefix and what the
        tags of its repository give. A refusal comes with its status code
        (403 for a POST, 200 for a GET so that the window shows it).
        """
        if not may_publish(request, document):
            return VersionPreparation(
                refusal=get_not_allowed_refusal(),
                status_code=(
                    HTTP_FORBIDDEN if request.method == "POST" else 200
                ),
            )
        root = document_repository(document)
        document_list: List[SDocDocument] = list(
            context.export_action.traceability_index.document_tree.document_list
        )
        prefix, refusal = get_document_prefix(document, document_list)
        if refusal != "":
            return VersionPreparation(root=root, refusal=refusal)
        tags = service().list_tags(root)
        plan = plan_document(tags, prefix)
        return VersionPreparation(
            root=root,
            prefix=prefix,
            plan=plan,
            refusal=plan.refusal,
        )

    @read_router.get("/actions/git/version_document", response_class=Response)
    def version_document_form(request: Request, for_mid: str = "") -> Response:
        document = find_document(for_mid)
        preparation = prepare(request, document)
        return version_form(
            document,
            refusal=preparation.refusal,
            plan=preparation.plan,
            status_code=preparation.status_code,
        )

    @write_router.post("/actions/git/version_document", response_class=Response)
    def version_document(
        request: Request,
        for_mid: str = Form(""),
        kind: str = Form("draft"),
    ) -> Response:
        """Tags a document: its next draft or its next major edition."""
        assert context.git_committer is not None
        document = find_document(for_mid)
        preparation = prepare(request, document)
        if preparation.refusal != "":
            return version_form(
                document,
                refusal=preparation.refusal,
                plan=preparation.plan,
                status_code=preparation.status_code,
            )
        if kind not in ("draft", "major"):
            return version_form(
                document,
                error=gettext("Unknown kind of version."),
                plan=preparation.plan,
            )
        root = preparation.root
        prefix = preparation.prefix
        author = author_of()
        try:
            context.git_committer.flush()
            tags = service().list_tags(root)
            try:
                if kind == "major":
                    name = next_major_tag(tags, prefix=prefix)
                else:
                    name = next_intermediate_tag(tags, prefix=prefix)
            except NoMajorVersionToTag as error:
                return version_form(
                    document, error=str(error), plan=preparation.plan
                )
            service().create_tag(root, name, author)
        except GitServiceError as error:
            return version_form(
                document,
                error=str(error),
                plan=plan_document(service().list_tags(root), prefix),
            )
        note = push_new_tag(root, name)
        return version_form(document, done=name, note=note)

    @write_router.post("/actions/git/push")
    def push(request: Request, repository: str = Form(...)) -> Response:
        path = repository_path(repository)
        problem = ensure_remote_repository(service(), path, git_config())
        if problem:
            if wants_stream(request):
                return overview(request, problem)
            return render(request, problem, HTTP_BAD_REQUEST)
        try:
            service().push_with_submodules(path)
        except GitServiceError as error:
            if wants_stream(request):
                return overview(request, str(error))
            return render(request, str(error), HTTP_BAD_REQUEST)
        return answer(request)

    @write_router.post("/actions/git/create_repository")
    def create_repository(
        request: Request,
        group_path: str = Form(...),
        name: str = Form(...),
    ) -> Response:
        try:
            url = GitLabService(git_config()).create_repository(
                group_path, name
            )
        except GitLabServiceError as error:
            return render(request, str(error), HTTP_BAD_REQUEST)
        return render(request, f"Created: {url}")

    @write_router.post("/actions/git/submodule_add")
    def submodule_add(
        request: Request,
        url: str = Form(...),
        path: str = Form(...),
    ) -> Response:
        try:
            service().submodule_add(
                service().project_root, url, path, author_of()
            )
        except GitServiceError as error:
            return render(request, str(error), HTTP_BAD_REQUEST)
        return redirect()

    @write_router.post("/actions/git/submodule_update")
    def submodule_update(request: Request) -> Response:
        try:
            service().submodule_update(service().project_root)
        except GitServiceError as error:
            return render(request, str(error), HTTP_BAD_REQUEST)
        return redirect()

    return read_router, write_router
