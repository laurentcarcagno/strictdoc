import html
from typing import Any, Dict, Optional, Tuple, Union

from strictdoc.backend.sdoc.models.anchor import Anchor
from strictdoc.backend.sdoc.models.document import SDocDocument
from strictdoc.backend.sdoc.models.node import SDocNode
from strictdoc.export.html.document_type import DocumentType
from strictdoc.helpers.string import create_safe_title_string


class LinkRenderer:
    def __init__(self, *, root_path: str, static_path: str) -> None:
        assert isinstance(root_path, str)
        assert isinstance(static_path, str), static_path
        assert len(static_path) > 0, static_path

        self.root_path: str = root_path
        self.static_path: str = (
            f"{root_path}/{static_path}"
            if len(root_path) > 0
            else f"{static_path}"
        )
        self.local_anchor_cache: Dict[Any, str] = {}
        self.req_link_cache: Dict[
            Tuple[DocumentType, int],
            Dict[Union[SDocDocument, SDocNode, Anchor], str],
        ] = {}

    def render_url(self, url: str) -> str:
        url = html.escape(url)
        if len(self.root_path) == 0:
            return url
        return self.root_path + "/" + url

    def render_static_url(self, url: str) -> str:
        return self.static_path + "/" + url

    # This rarely used helper adds slashes to the import statements within
    # <script type="module">, for example project_index/index.jinja.
    # Otherwise, scripts are not imported correctly.
    def render_static_url_with_prefix(self, url: str) -> str:
        static_url = "/" + self.static_path + "/" + url
        return static_url

    def render_local_anchor(
        self, node: Union[Anchor, SDocNode, SDocDocument]
    ) -> str:
        if node in self.local_anchor_cache:
            return self.local_anchor_cache[node]
        if isinstance(node, Anchor):
            return f"{self._string_to_link(node.value)}"

        local_anchor: str
        if node.reserved_uid is not None and len(node.reserved_uid) > 0:
            # UID is unique enough.
            local_anchor = self._string_to_link(node.reserved_uid)
        else:
            # If an element has no UID, provide some uniqueness.
            unique_prefix = node.context.title_number_string
            if isinstance(node, (SDocDocument)):
                local_anchor = (
                    f"{unique_prefix}-{self._string_to_link(node.title)}"
                )
            elif isinstance(node, SDocNode):
                if (
                    node.reserved_title is not None
                    and len(node.reserved_title) > 0
                ):
                    local_anchor = (
                        f"{unique_prefix}-"
                        f"{self._string_to_link(node.reserved_title)}"
                    )
                else:
                    local_anchor = self._string_to_link(node.reserved_mid)
            else:
                raise NotImplementedError(node)
        self.local_anchor_cache[node] = local_anchor
        return local_anchor

    def render_node_link(
        self,
        node: Union[SDocDocument, SDocNode, Anchor],
        context_document: Optional[SDocDocument],
        document_type: DocumentType,
        allow_local: bool = True,
    ) -> str:
        """
        Create an HTML URL for a given node.

        allow_local:     used on the DTR screen where we want to ensure that only
                         full paths are used when jumping to the DOC screen.
        """

        assert isinstance(node, (SDocDocument, SDocNode, Anchor)), node

        assert isinstance(document_type, DocumentType), type(document_type)
        local_link = self.render_local_anchor(node)

        # If the context document is a bundle, all contained documents are
        # merged into this bundle document. In this case, all links are local,
        # so there is no need to resolve links to external documents.
        if context_document is not None and context_document.is_bundle_document:
            return f"#{local_link}"

        including_document = node.get_including_document()
        if (
            including_document is not None
            and including_document == context_document
        ):
            return f"#{local_link}"

        if allow_local and context_document is not None:
            if isinstance(node, SDocDocument):
                if node == context_document:
                    return f"#{local_link}"
            elif node.get_document() == context_document:
                return f"#{local_link}"

        # Now two cases:
        # - Context document exists, and we want to take into account this
        # document's depth.
        # - Context document does not exist, such as when we are on a Search
        # screen. In this case, the level is simply zero.
        level: int = 0
        if context_document is not None:
            assert context_document.meta is not None
            level = context_document.meta.level

        link_cache_key = (document_type, level)
        if link_cache_key in self.req_link_cache:
            document_type_cache = self.req_link_cache[link_cache_key]
            if node in document_type_cache:
                return document_type_cache[node]
        else:
            self.req_link_cache[link_cache_key] = {}

        parent_or_including_document = (
            node.get_parent_or_including_document()
            if not isinstance(node, SDocDocument)
            else node
        )
        assert parent_or_including_document.meta is not None
        document_link = parent_or_including_document.meta.get_html_link(
            document_type,
            level,
        )
        requirement_link = f"{document_link}#{local_link}"
        self.req_link_cache[link_cache_key][node] = requirement_link
        return requirement_link

    @staticmethod
    def _string_to_link(string: str) -> str:
        return create_safe_title_string(string)
