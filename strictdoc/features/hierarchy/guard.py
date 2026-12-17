"""
Keeps the write routes away from input documents and dependency documents.

The can_edit_* predicates of the traceability index already protect the
routes that call them and hide the edit controls. A write route that does not
call a predicate (create, move, upload, table edits) is covered here: the
nodes and documents it names, in the query or in the form, must not be in a
read-only input document.

A document that comes from a dependency is read-only for everyone, also for a
review comment: the guard refuses every route that names one of its nodes,
the comment routes and the publication (for_mid) included.
"""

from typing import (
    TYPE_CHECKING,
    Any,
    Awaitable,
    Callable,
    Iterable,
    List,
    Optional,
)

from fastapi import HTTPException, Request

from strictdoc.backend.sdoc.models.document import SDocDocument
from strictdoc.backend.sdoc.models.node import SDocNode
from strictdoc.features.dependencies.index_state import ExternalDocument
from strictdoc.features.i18n.i18n import gettext
from strictdoc.helpers.cast import assert_cast
from strictdoc.helpers.mid import MID

if TYPE_CHECKING:
    from strictdoc.core.traceability_index import TraceabilityIndex

COMMENT_ROUTES = "/actions/comments/"

# The parameters that name the node or the document a route works on.
MID_PARAMETERS = (
    "document_mid",
    "context_document_mid",
    "doc_mid",
    "requirement_mid",
    "node_mid",
    "node_id",
    "target_mid",
    "target_node_mid",
    "moved_node_mid",
)
# The parameters that can name a document of a dependency. for_mid is the
# document that the web publication tags: it is not an input-document check,
# since an input document can be published.
EXTERNAL_MID_PARAMETERS = (*MID_PARAMETERS, "for_mid")


def create_input_guard(
    get_index: Callable[[], "TraceabilityIndex"],
) -> Callable[[Request], Awaitable[None]]:
    async def guard(request: Request) -> None:
        index = get_index()
        is_comment_route = request.url.path.startswith(COMMENT_ROUTES)
        query_params = request.query_params
        form: Any = None
        content_type = request.headers.get("content-type", "")
        if content_type.startswith(
            ("application/x-www-form-urlencoded", "multipart/form-data")
        ):
            form = await request.form()
        for parameters_ in (query_params, form):
            if parameters_ is None:
                continue
            for mid_ in _values(parameters_, EXTERNAL_MID_PARAMETERS):
                _refuse_external_document(index, mid_)
        # A review comment is not an edit of the document: reviewers comment
        # on the customer's text (the comments feature checks its own role).
        if is_comment_route:
            return
        values: List[str] = list(_values(query_params, MID_PARAMETERS))
        if form is not None:
            values.extend(_values(form, MID_PARAMETERS))
        for mid in values:
            document = _get_document(index, mid)
            if document is None:
                continue
            if not index.input_allows_edit(document):
                raise HTTPException(
                    status_code=403,
                    detail=(
                        "This is an input document: it is read-only. "
                        "Import a new revision to change it."
                    ),
                )

    return guard


def get_read_only_message(external: ExternalDocument) -> str:
    """The refusal for a document that comes from a dependency."""
    return gettext(
        "This document comes from another project (dependency "
        "%(alias)s, edition %(tag)s): it is read-only."
    ) % {
        "alias": external.dependency.alias,
        "tag": external.dependency.tag,
    }


def _get_document(
    index: "TraceabilityIndex", mid: str
) -> Optional[SDocDocument]:
    node: Any = index.get_node_by_mid_weak(MID(mid))
    if isinstance(node, SDocNode):
        return assert_cast(
            node.get_parent_or_including_document(), SDocDocument
        )
    if isinstance(node, SDocDocument):
        return node
    return None


def _refuse_external_document(index: "TraceabilityIndex", mid: str) -> None:
    document = _get_document(index, mid)
    if document is None:
        return
    external = index.get_external_document(document)
    if external is None:
        return
    raise HTTPException(status_code=403, detail=get_read_only_message(external))


def _values(parameters: Any, names: Iterable[str]) -> Iterable[str]:
    for name_ in names:
        value = parameters.get(name_)
        if isinstance(value, str) and len(value) > 0:
            yield value
