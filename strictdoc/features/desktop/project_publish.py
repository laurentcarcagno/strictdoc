"""
The publication of a version of a document, in the desktop application.

A version is the edition of one document: a draft (A1, A2, ...) or a major
edition (A, then B). It is marked by a name made of the identifier (UID) of the
document and the edition, DOC/A1 then DOC/A (git_config/versioning.py). The
versions of the whole project that the server may have (A1, A) are never
continued: the application only reads them.

A version is published only when the project is as the server has it, so that
the version means the same to everybody:

- the user is online (the version names of the server are read first, so that
  the next edition is the next one of the server too);
- no merge waits for a choice;
- no change waits to be sent, and the server has nothing that the project
  lacks (the commit that the version marks is already on the server);
- the files are saved, and the index is the one of the files.

A publisher and an administrator of the project publish every document. An
author publishes a document only when its OWNERS metadata names him (see
permissions.can_publish_document). A reader and a reviewer never publish. The
window lists the documents that the user publishes, and a request for another
one is refused (403) before anything is created. A document without an
identifier, with an identifier that a name cannot hold, with the identifier of
another document, or with one that clashes with an existing name, is refused
with the reason.

Each refusal has a text for the user. The version is created on the computer
under the exclusion of the project, then sent alone (the name, with the
credential of GitAccess, without force) outside of it. Offline, nothing is
created: the version needs the server, so it never waits in the queue of the
changes to send. If the version cannot be sent, or if the server has a version
of that name already (a colleague published the same edition of the document
at the same time), the version of the computer is removed and the user is told:
no version stays on the computer without being on the server. If that removal
fails, it is logged, and the next try proposes the following edition. Two
documents, or two editions of one document, published at the same time do not
get in each other's way.
"""

import logging
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from fastapi import APIRouter, Form, Request
from starlette.responses import HTMLResponse, Response

from strictdoc.backend.sdoc.models.document import SDocDocument
from strictdoc.features.desktop.git_access import DesktopGitService, GitAccess
from strictdoc.features.desktop.permissions import can_publish_document
from strictdoc.features.desktop.project_gate import ProjectGate
from strictdoc.features.desktop.project_runtime import ProjectRuntime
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
    GitServiceError,
)
from strictdoc.features.git_config.versioning import (
    NoMajorVersionToTag,
    edition_of,
    next_intermediate_tag,
    next_major_tag,
)
from strictdoc.features.i18n.i18n import gettext
from strictdoc.features.roles.router import get_principal
from strictdoc.server.project_context import ProjectContext

logger = logging.getLogger(__name__)

PUBLISH_PATH = "/actions/git/version_document"
KIND_DRAFT = "draft"
KIND_MAJOR = "major"
HTTP_FORBIDDEN = 403
HTTP_PRECONDITION_FAILED = 412


@dataclass(frozen=True)
class DocumentChoice:
    """A document that the window offers, with what it can publish."""

    mid: str
    title: str
    # "" for a document without an identifier.
    uid: str
    plan: PublicationPlan


def get_publishable_documents(
    documents: Sequence[SDocDocument], role: Optional[str], user: str
) -> List[SDocDocument]:
    """
    The documents that the user publishes, in the order of the project: the
    ones that are not included in another document and that the role allows
    (can_publish_document).
    """
    return [
        document_
        for document_ in documents
        if not document_.document_is_included()
        and can_publish_document(role, user, document_)
    ]


def check_project(
    folder: str,
    *,
    git_access: GitAccess,
    gate: ProjectGate,
    runtime: ProjectRuntime,
) -> Tuple[str, List[str]]:
    """
    Read the names of the server and check the conditions of the project. It
    returns (the refusal, []) or ("", the names of the server).
    """
    service = DesktopGitService(folder, git_access)
    try:
        refusal = _read_server(service, folder)
        if refusal != "":
            return refusal, []
        with gate.hold():
            return _read_project(service, folder, runtime)
    except GitServiceError as error:
        logger.warning("The version could not be prepared: %s", error)
        return get_failure_refusal(), []


def plan_publication(
    folder: str,
    *,
    prefix: str,
    git_access: GitAccess,
    gate: ProjectGate,
    runtime: ProjectRuntime,
    kind: str = "",
    author: Optional[Author] = None,
) -> Tuple[PublicationPlan, str]:
    """
    Read the names of the server, check the conditions, and give the next
    editions of the document that has this prefix. With a kind ("draft" or
    "major"), the version is also created on the computer, in the same
    exclusion as the checks, and its full name ("DOC/A1") is returned with the
    plan ("" when nothing was created).
    """
    service = DesktopGitService(folder, git_access)
    try:
        refusal = _read_server(service, folder)
        if refusal != "":
            return PublicationPlan(refusal), ""
        with gate.hold():
            refusal, tags = _read_project(service, folder, runtime)
            if refusal != "":
                return PublicationPlan(refusal), ""
            plan = plan_document(tags, prefix)
            if plan.refusal != "" or kind == "":
                return plan, ""
            try:
                if kind == KIND_MAJOR:
                    name = next_major_tag(tags, prefix=prefix)
                else:
                    name = next_intermediate_tag(tags, prefix=prefix)
            except NoMajorVersionToTag:
                return (
                    PublicationPlan(
                        gettext("A draft version is needed first."),
                        plan.latest,
                        plan.next_draft,
                        plan.next_major,
                    ),
                    "",
                )
            service.create_tag(folder, name, author)
            return plan, name
    except GitServiceError as error:
        logger.warning("The version could not be prepared: %s", error)
        return PublicationPlan(get_failure_refusal()), ""


def send_version(
    folder: str, name: str, *, git_access: GitAccess
) -> Tuple[bool, str]:
    """
    Send the version that was created, alone. It returns (True, "") when the
    server has it now, and (False, the text for the user) when it does not: the
    version of the computer is then removed.
    """
    service = DesktopGitService(folder, git_access)
    message = ""
    try:
        if service.push_only_tag(folder, name):
            return True, ""
        message = get_concurrent_refusal()
    except GitServiceError as error:
        logger.warning("The version could not be sent: %s", error)
        message = gettext(
            "The version could not be sent to the server, so it is not "
            "published. Try again when the connection is back."
        )
    try:
        service.delete_local_tag(folder, name)
    except GitServiceError:
        logger.exception("The version %s could not be removed.", name)
    return False, message


def get_merge_refusal() -> str:
    return gettext(
        "Choose which version to keep for the items that you and a colleague "
        "changed, then publish the version."
    )


def get_offline_refusal() -> str:
    return gettext(
        "A version can be published only when the server answers. Check your "
        "network and try again."
    )


def get_concurrent_refusal() -> str:
    return gettext(
        "Someone has just published this version of the document. Update the "
        "project, then publish again."
    )


def get_failure_refusal() -> str:
    return gettext(
        "The version could not be prepared for now. Nothing was published."
    )


def get_no_document_refusal() -> str:
    return gettext(
        "No document of this project is yours to publish. A publisher of the "
        "project publishes every document; an author publishes the documents "
        "that name him as owner."
    )


def create_publish_routes(
    *,
    context: ProjectContext,
    folder: str,
    git_access: GitAccess,
    gate: ProjectGate,
    runtime: ProjectRuntime,
) -> APIRouter:
    """
    The routes of the publication, which take the place of the ones of the web
    server for the version of a document (the same paths). The desktop gives
    them to an author; each route then keeps the documents that the user
    publishes (can_publish_document). The version is the edition of one
    document.
    """
    router = APIRouter()

    def get_documents() -> List[SDocDocument]:
        traceability_index = context.export_action.traceability_index
        return list(traceability_index.document_tree.document_list)

    def find_document(document_mid: str) -> Optional[SDocDocument]:
        return find_publishable_document(
            context.export_action.traceability_index, document_mid
        )

    def render(
        request: Request,
        *,
        message: str = "",
        done: str = "",
        done_document: str = "",
        plan: Optional[PublicationPlan] = None,
        choices: Sequence[DocumentChoice] = (),
        selected: str = "",
        status_code: int = 200,
    ) -> Response:
        del request
        output = context.env().render_template_as_markup(
            "stream_publish.jinja.html",
            plan=plan if plan is not None else PublicationPlan(),
            message=message,
            done=done,
            done_document=done_document,
            choices=choices,
            selected=selected,
        )
        return HTMLResponse(
            content=output,
            status_code=status_code,
            headers={"Content-Type": "text/vnd.turbo-stream.html"},
        )

    @router.get(PUBLISH_PATH, response_class=Response)
    def publish_dialog(request: Request, for_mid: str = "") -> Response:
        principal = get_principal(request)
        documents = get_documents()
        publishable = get_publishable_documents(
            documents, principal.role, principal.user
        )
        if len(publishable) == 0:
            return render(request, message=get_no_document_refusal())
        refusal, tags = check_project(
            folder, git_access=git_access, gate=gate, runtime=runtime
        )
        if refusal != "":
            return render(request, plan=PublicationPlan(refusal))
        choices: List[DocumentChoice] = []
        for document_ in publishable:
            prefix, document_refusal = get_document_prefix(document_, documents)
            choice_plan = (
                PublicationPlan(document_refusal)
                if document_refusal != ""
                else plan_document(tags, prefix)
            )
            uid = document_.reserved_uid
            choices.append(
                DocumentChoice(
                    mid=document_.reserved_mid.get_string_value(),
                    title=document_.title,
                    uid=uid if uid is not None else "",
                    plan=choice_plan,
                )
            )
        selected = ""
        for choice_ in choices:
            if choice_.plan.refusal == "" and (
                choice_.mid == for_mid or selected == ""
            ):
                selected = choice_.mid
                if choice_.mid == for_mid:
                    break
        return render(request, choices=choices, selected=selected)

    @router.post(PUBLISH_PATH, response_class=Response)
    def publish(
        request: Request,
        document_mid: str = Form(""),
        kind: str = Form(KIND_DRAFT),
    ) -> Response:
        committer = context.git_committer
        if committer is None:
            return render(request, message=get_failure_refusal())
        document = find_document(document_mid)
        if document is None:
            return render(request, message=get_choose_document_refusal())
        principal = get_principal(request)
        if not can_publish_document(principal.role, principal.user, document):
            return render(
                request,
                message=get_not_allowed_refusal(),
                status_code=HTTP_FORBIDDEN,
            )
        prefix, refusal = get_document_prefix(document, get_documents())
        if refusal != "":
            return render(request, message=refusal)
        if kind not in (KIND_DRAFT, KIND_MAJOR):
            kind = KIND_DRAFT
        # Nobody signed in: refused like every commit (409).
        author = committer.author_provider()
        found, name = plan_publication(
            folder,
            prefix=prefix,
            git_access=git_access,
            gate=gate,
            runtime=runtime,
            kind=kind,
            author=author,
        )
        if name == "":
            return render(request, message=found.refusal)
        is_sent, message = send_version(folder, name, git_access=git_access)
        if not is_sent:
            return render(request, message=message)
        return render(
            request, done=edition_of(name), done_document=document.title
        )

    return router


def _read_server(service: DesktopGitService, folder: str) -> str:
    """
    The refusal ("" if none) of a merge that waits or of a server that does not
    answer. It reads the version names of the server.
    """
    if service.is_operation_in_progress(folder):
        return get_merge_refusal()
    try:
        service.fetch_tags(folder)
    except GitServiceError:
        return get_offline_refusal()
    return ""


def _read_project(
    service: DesktopGitService, folder: str, runtime: ProjectRuntime
) -> Tuple[str, List[str]]:
    """
    The refusal of the project, or ("", the version names). Call it with the
    gate.
    """
    refusal = _get_project_refusal(service, folder, runtime)
    if refusal != "":
        return refusal, []
    return "", list(service.list_tags(folder))


def _get_project_refusal(
    service: DesktopGitService, folder: str, runtime: ProjectRuntime
) -> str:
    """Every condition that a version needs. Call it with the gate."""
    if runtime.is_index_outdated:
        return gettext(
            "The project files cannot be read. Repair them, then publish "
            "the version."
        )
    if len(service.list_changed_paths(folder)) > 0:
        return gettext(
            "Some changes are not saved yet. Save them, then publish the "
            "version."
        )
    unsent = service.read_unsent_commits(folder)
    if unsent is not None and unsent.count > 0:
        return gettext(
            "Your changes are not shared yet. Wait until they are sent, then "
            "publish the version."
        )
    branch = service.current_branch(folder)
    if service.remote_branch_exists(folder, branch):
        behind, _ = service.ahead_behind(folder, branch)
        if behind > 0:
            return gettext(
                "Your colleagues shared changes that you do not have yet. "
                "Update the project first."
            )
    return ""
