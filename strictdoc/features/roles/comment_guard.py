"""
The guard of the commits of a user whose role lets him change only his own
comments (reader, reviewer).

The rule: before the desktop application commits a change for such a user,
the change may only add, change or remove comments that he wrote. Any other
change is refused, nothing is committed, and the user is told why.

The guard does not compare lines. It reads the previous version of a document
and the new one with the reader of the application (.sdoc and .md), then
compares what was read:

- the document: title, configuration, grammar and view;
- the nodes, in the same order and with the same nesting, and for each node
  all its fields and relations, except the field COMMENT;
- the COMMENT fields of the other users, which must be the same, node by
  node, in the same order. A COMMENT is the comment of a user when its value
  starts with the header "<!-- sdoc-comment id=... author=... -->" (see
  features/comments/model.py) and the author is that user. A COMMENT with no
  header, or with the header of another user, is not his: he cannot change it;
- the header of the comments of the user: he may set the fields that the
  application writes for a comment of a person (id, author, date, status,
  resolved_by, resolved_on, anchor, anchor_n, and source=web). Any other
  field, such as source=llm, accepted_by or the fields of a draft of a
  language model, is refused when he adds it or changes it. A comment that
  already had such a field keeps it while the field does not change. The
  fields are compared comment by comment (the node and the id of the
  comment): a field cannot pass from one comment of the user to another;
- the MID: a node or a document that had one keeps it. One that had none may
  receive one only if it is new, as the application makes it: not used by any
  other node of the document and not used before.

A text of a comment that makes one more node, field or title when it is read
changes what was read, so it is refused whatever the text looks like.

The previous version is first written again with the reader and the writer
that the application uses to save a document (see create_document_rewriter):
the application writes the whole document each time (line width, order of the
fields), so a document that it never saved can receive a comment and the
commit holds the changes of form of the writer too. A previous version that
cannot be read is refused. So is a new version that cannot be read.

The check runs on the computer of the user: it is a safeguard against an
error, not a defence against a user who changes the application.
"""

import os
import posixpath
from collections import Counter
from dataclasses import dataclass
from enum import Enum
from typing import (
    Any,
    Callable,
    Dict,
    List,
    Optional,
    Sequence,
    Set,
    Tuple,
)
from urllib.parse import unquote

from strictdoc.backend.markdown.reader import SDMarkdownReader
from strictdoc.backend.markdown.writer import SDMarkdownWriter
from strictdoc.backend.sdoc.grammar_reader import SDocGrammarReader
from strictdoc.backend.sdoc.models.document import SDocDocument
from strictdoc.backend.sdoc.models.document_from_file import DocumentFromFile
from strictdoc.backend.sdoc.models.document_grammar import DocumentGrammar
from strictdoc.backend.sdoc.models.node import SDocNode, SDocNodeField
from strictdoc.backend.sdoc.reader import SDReader
from strictdoc.backend.sdoc.writer import SDWriter
from strictdoc.core.project_config import ProjectConfig
from strictdoc.features.comments.model import parse_comment
from strictdoc.features.i18n.i18n import gettext
from strictdoc.features.roles.principal import PrincipalProvider
from strictdoc.features.roles.role_service import ACTION_EDIT, can_do_action
from strictdoc.helpers.file_system import file_open_read_utf8

DOCUMENT_SUFFIXES = (".sdoc", ".md", ".markdown")
MARKDOWN_SUFFIXES = (".md", ".markdown")

_HEADER_START = "<!-- sdoc-comment"
_HEADER_END = "-->"
# The header fields that the application writes for a comment of a person (see
# Comment.new and the routes of the comments), and the one value of "source"
# that it writes.
_PERSON_HEADER_KEYS = frozenset(
    {
        "id",
        "author",
        "date",
        "status",
        "resolved_by",
        "resolved_on",
        "anchor",
        "anchor_n",
    }
)
_PERSON_SOURCE = "web"
_COMMENT_FIELD_NAME = "COMMENT"
_MID_FIELD_NAME = "MID"
# What a description of the document leaves out: the links to the parent, the
# identifiers that the reader makes at random and the state of a run.
_IGNORED_ATTRIBUTES = frozenset(
    {"parent", "mid", "reserved_mid", "mid_permanent", "context", "meta"}
)


@dataclass(frozen=True)
class FileChange:
    # The path from the root of the project, with "/" as separator.
    path: str
    # None: the file is new.
    old_content: Optional[bytes]
    # None: the file is deleted.
    new_content: Optional[bytes]


# What the guard says about a change: None to accept it, or the text for the
# user to refuse it.
CommitGuard = Callable[[Sequence[FileChange]], Optional[str]]

# The document that a text holds, from the path of the document and its text.
# It raises an exception when the text cannot be read.
DocumentReader = Callable[[str, str], SDocDocument]

# The text of a document, written again as the application writes it: from the
# path of the document and its text. None when the text cannot be read.
DocumentRewriter = Callable[[str, str], Optional[str]]


@dataclass(frozen=True)
class _Facts:
    """What the guard keeps of a document that was read."""

    # The document and the nodes, without the COMMENT fields and the MID.
    core: Any
    # For each node, in order, the COMMENT values that are not the user's.
    other_comments: Tuple[Tuple[str, ...], ...]
    # The MID of the document, then of each node, in order. None: no MID.
    mids: Tuple[Optional[str], ...]
    # The header fields of the comments of the user that a person does not
    # write, as (position of the node, id of the comment, key, value), in
    # order. The position is the index of the node in the order of reading.
    extra_fields: Tuple[Tuple[int, str, str, str], ...]


class _OpenCommentError(Exception):
    """A comment whose header does not end."""


def is_comment_only_role(role: Optional[str]) -> bool:
    """True when the role may change only the comments of its own user."""
    return role is not None and not can_do_action(role, ACTION_EDIT)


def create_comment_guard(
    principal_provider: PrincipalProvider,
    reader: Optional[DocumentReader] = None,
    rewriter: Optional[DocumentRewriter] = None,
) -> CommitGuard:
    """
    The guard of a project: at each call it reads the principal. Without a
    principal (nobody is signed in, and the commit has no author anyway) or
    with a role that may edit, it accepts.
    """

    def guard(changes: Sequence[FileChange]) -> Optional[str]:
        principal = principal_provider()
        if principal is None or not is_comment_only_role(principal.role):
            return None
        return check_comment_only_changes(
            changes, principal.user, reader, rewriter
        )

    return guard


def create_document_reader(
    project_config: ProjectConfig, project_root: str
) -> DocumentReader:
    """
    The function that reads a document as the traceability index builder
    does when it loads the project.
    """

    def read(path: str, text: str) -> SDocDocument:
        return _read_document(project_config, project_root, path, text)

    return read


def create_document_rewriter(
    project_config: ProjectConfig, project_root: str
) -> DocumentRewriter:
    """
    The function that reads a document and writes it again with the reader and
    the writer that the application uses to save it.
    """

    def rewrite(path: str, text: str) -> Optional[str]:
        try:
            document = _read_document(project_config, project_root, path, text)
            if path.lower().endswith(MARKDOWN_SUFFIXES):
                return SDMarkdownWriter.write(
                    document, line_width=project_config.document_line_width
                )
            return SDWriter(project_config).write(document)
        except Exception:  # noqa: BLE001
            return None

    return rewrite


def check_comment_only_changes(
    changes: Sequence[FileChange],
    user: str,
    reader: Optional[DocumentReader] = None,
    rewriter: Optional[DocumentRewriter] = None,
) -> Optional[str]:
    """
    None when the changes only add, change or remove comments of the user, or
    else the text of the first refusal. Without a reader, the documents are
    read with the default configuration; without a rewriter, the previous
    version is read as it is.
    """
    if reader is None:
        reader = create_document_reader(
            ProjectConfig.default_config(), os.getcwd()
        )
    changed = sorted(
        (
            change_
            for change_ in changes
            if change_.old_content != change_.new_content
        ),
        key=lambda change_: change_.path,
    )
    moves = _find_moves(changed)
    for change_ in changed:
        reason = _get_refusal_reason(change_, user, reader, rewriter, moves)
        if reason is not None:
            return get_refusal_text(reason)
    return None


def get_refusal_text(reason: str) -> str:
    return gettext(
        "Your last change was not saved: your role lets you change only "
        "your own comments. %(reason)s"
    ) % {"reason": reason}


def _find_moves(changes: Sequence[FileChange]) -> Dict[str, Tuple[str, str]]:
    """
    The files that were moved: for the old path and for the new path, the pair
    (old path, new path). A moved file is a deleted file whose content is the
    content of a new file.
    """
    moves: Dict[str, Tuple[str, str]] = {}
    for deleted_ in changes:
        if deleted_.new_content is not None or deleted_.old_content is None:
            continue
        for created_ in changes:
            if (
                created_.old_content is None
                and created_.new_content == deleted_.old_content
                and created_.path not in moves
            ):
                pair = (deleted_.path, created_.path)
                moves[deleted_.path] = pair
                moves[created_.path] = pair
                break
    return moves


def _get_refusal_reason(
    change: FileChange,
    user: str,
    reader: DocumentReader,
    rewriter: Optional[DocumentRewriter],
    moves: Dict[str, Tuple[str, str]],
) -> Optional[str]:
    file = change.path
    if file in moves:
        return gettext("The file %(file)s is moved to %(new_file)s.") % {
            "file": moves[file][0],
            "new_file": moves[file][1],
        }
    if change.old_content is None:
        return gettext("The file %(file)s is new.") % {"file": file}
    if change.new_content is None:
        return gettext("The file %(file)s is deleted.") % {"file": file}
    if not file.lower().endswith(DOCUMENT_SUFFIXES):
        return gettext("The file %(file)s is not a document.") % {"file": file}
    old_text = _decode(change.old_content)
    new_text = _decode(change.new_content)
    if old_text is None or new_text is None:
        return gettext("The file %(file)s is not a text file.") % {"file": file}

    cannot_read = gettext(
        "The previous version of %(file)s cannot be read."
    ) % {"file": file}
    try:
        original = reader(file, old_text)
        rewritten = (
            rewriter(file, old_text) if rewriter is not None else old_text
        )
        if rewritten is None:
            return cannot_read
        old_facts = _read_facts(reader(file, rewritten), user)
        original_mids = _read_facts(original, user).mids
    except _OpenCommentError:
        return _get_open_comment_reason(file)
    except Exception:  # noqa: BLE001
        return cannot_read
    try:
        new_facts = _read_facts(reader(file, new_text), user)
    except _OpenCommentError:
        return _get_open_comment_reason(file)
    except Exception:  # noqa: BLE001
        # A text that cannot be read has no structure to compare. Only the
        # words of the reason depend on what it looks like.
        if _has_open_header(new_text):
            return _get_open_comment_reason(file)
        return _get_outside_reason(file)

    if old_facts.core != new_facts.core or not _are_mids_allowed(
        original_mids, new_facts.mids
    ):
        return _get_outside_reason(file)
    if old_facts.other_comments != new_facts.other_comments:
        return gettext(
            "The change touches a comment by another user in %(file)s."
        ) % {"file": file}
    added = _get_added_fields(old_facts, new_facts)
    if len(added) > 0:
        return gettext(
            "Your comment in %(file)s has a header field that is not "
            "allowed: %(key)s."
        ) % {"file": file, "key": added[0][2]}
    return None


def _get_open_comment_reason(file: str) -> str:
    return gettext("A comment in %(file)s does not end.") % {"file": file}


def _get_outside_reason(file: str) -> str:
    return gettext(
        "The change touches text outside the comments in %(file)s."
    ) % {"file": file}


def _decode(content: bytes) -> Optional[str]:
    """The text of a file with the line ends of Unix, or None."""
    if b"\0" in content:
        return None
    try:
        return content.decode("utf-8-sig").replace("\r\n", "\n")
    except UnicodeDecodeError:
        return None


def _has_open_header(text: str) -> bool:
    """True when a line starts a comment header that does not end."""
    return any(
        line_.strip().startswith(_HEADER_START)
        and not line_.strip().endswith("-->")
        for line_ in text.split("\n")
    )


def _get_added_fields(
    old_facts: _Facts, new_facts: _Facts
) -> List[Tuple[int, str, str, str]]:
    """
    The extra header fields of the new version that the old one lacks, comment
    by comment: a field of a comment is not covered by the same field of
    another comment.
    """
    added = Counter(new_facts.extra_fields) - Counter(old_facts.extra_fields)
    return [field_ for field_ in new_facts.extra_fields if field_ in added]


def _are_mids_allowed(
    previous: Tuple[Optional[str], ...], current: Tuple[Optional[str], ...]
) -> bool:
    """
    A MID that existed does not change. A node that had none may get one if
    it is not used by another node of the document and was not used before.
    """
    if len(previous) != len(current):
        return False
    used_before: Set[str] = {mid_ for mid_ in previous if mid_ is not None}
    uses = Counter(mid_ for mid_ in current if mid_ is not None)
    for before_, now_ in zip(previous, current):
        if before_ is not None:
            if now_ != before_:
                return False
        elif now_ is not None and (now_ in used_before or uses[now_] != 1):
            return False
    return True


def _read_document(
    project_config: ProjectConfig, project_root: str, path: str, text: str
) -> SDocDocument:
    absolute = os.path.join(project_root, *path.split("/"))
    if path.lower().endswith(MARKDOWN_SUFFIXES):
        return SDMarkdownReader.read(text, absolute, project_config)
    document = SDReader.read(text, absolute)
    _import_grammar(document, project_config, project_root, absolute)
    return document


def _import_grammar(
    document: SDocDocument,
    project_config: ProjectConfig,
    project_root: str,
    absolute: str,
) -> None:
    """
    Give the document the grammar that it imports from a file, as the
    traceability index builder does when it loads the project.
    """
    grammar = document.grammar
    if grammar is None or grammar.import_from_file is None:
        return
    name = grammar.import_from_file
    if name.startswith("@"):
        grammar_path = os.path.join(
            project_root,
            *posixpath.normpath(project_config.grammars[name]).split("/"),
        )
    else:
        grammar_path = os.path.join(os.path.dirname(absolute), name)
    with file_open_read_utf8(grammar_path) as file_:
        imported = SDocGrammarReader.read(file_.read(), file_path=grammar_path)
    grammar.update_with_elements(imported.elements)
    if not grammar.has_text_element():
        grammar.add_element_first(
            DocumentGrammar.create_default_text_element(
                grammar, enable_mid=document.config.enable_mid is True
            )
        )
    grammar.parent = document


def _read_facts(document: SDocDocument, user: str) -> _Facts:
    """Raise _OpenCommentError for a COMMENT whose header does not end."""
    other_comments: List[Tuple[str, ...]] = []
    extra_fields: List[Tuple[int, str, str, str]] = []
    mids: List[Optional[str]] = [
        str(document.reserved_mid) if document.mid_permanent else None
    ]
    nodes = _read_elements(
        document.section_contents, user, other_comments, extra_fields, mids
    )
    header = _describe((document.title, document.config, document.grammar))
    view = _describe(document.view)
    return _Facts(
        core=(header, view, nodes),
        other_comments=tuple(other_comments),
        mids=tuple(mids),
        extra_fields=tuple(extra_fields),
    )


def _read_elements(
    elements: Sequence[Any],
    user: str,
    other_comments: List[Tuple[str, ...]],
    extra_fields: List[Tuple[int, str, str, str]],
    mids: List[Optional[str]],
) -> Tuple[Any, ...]:
    described: List[Any] = []
    for element_ in elements:
        if isinstance(element_, SDocNode):
            described.append(
                _read_node(element_, user, other_comments, extra_fields, mids)
            )
        elif isinstance(element_, DocumentFromFile):
            described.append(("fragment", element_.file))
        else:
            described.append(("element", type(element_).__name__))
    return tuple(described)


def _read_node(
    node: SDocNode,
    user: str,
    other_comments: List[Tuple[str, ...]],
    extra_fields: List[Tuple[int, str, str, str]],
    mids: List[Optional[str]],
) -> Any:
    mids.append(str(node.reserved_mid) if node.mid_permanent else None)
    others: List[str] = []
    other_comments.append(())
    position = len(other_comments) - 1
    fields: List[Tuple[str, str]] = []
    for name_, node_fields_ in node.ordered_fields_lookup.items():
        if name_ == _MID_FIELD_NAME:
            continue
        for field_ in node_fields_:
            value = _read_field_value(field_)
            if name_ != _COMMENT_FIELD_NAME:
                fields.append((name_, value))
            elif not _is_comment_of_user(value, user):
                others.append(value)
            else:
                comment_id = parse_comment(value).id
                extra_fields.extend(
                    (position, comment_id, key_, decoded_)
                    for key_, decoded_ in _get_extra_fields(value)
                )
    other_comments[position] = tuple(others)
    children = _read_elements(
        node.section_contents, user, other_comments, extra_fields, mids
    )
    return (
        type(node).__name__,
        node.node_type,
        node.is_composite,
        tuple(fields),
        _describe(node.relations),
        children,
    )


def _read_field_value(field: SDocNodeField) -> str:
    """
    The value of a field. A value of several lines ends with the line ends
    that separate it from the next field, and a value of one line does not:
    the line ends at the end of a value are not part of it.
    """
    value = field.get_text_value()
    if field.is_multiline():
        return value.rstrip("\n")
    return value


def _is_comment_of_user(value: str, user: str) -> bool:
    """
    True when the COMMENT has a header and the user wrote it. Raise
    _OpenCommentError for a header that does not end with "-->".
    """
    comment = parse_comment(value)
    if comment.legacy:
        if value.strip("\n").startswith(_HEADER_START):
            raise _OpenCommentError
        return False
    return comment.author != "" and comment.author == user


def _get_extra_fields(value: str) -> List[Tuple[str, str]]:
    """
    The fields of the header of a COMMENT that a person does not write: a key
    that the application does not write for a comment of a person, and a
    source other than "web". The value is decoded as the reader decodes it.
    """
    first_line = value.strip("\n").partition("\n")[0].strip()
    inner = first_line[len(_HEADER_START) :]
    if inner.endswith(_HEADER_END):
        inner = inner[: -len(_HEADER_END)]
    extra: List[Tuple[str, str]] = []
    for item_ in inner.split():
        key, separator, raw = item_.partition("=")
        if separator == "":
            continue
        decoded = unquote(raw)
        if key == "source":
            if decoded != _PERSON_SOURCE:
                extra.append((key, decoded))
        elif key not in _PERSON_HEADER_KEYS:
            extra.append((key, decoded))
    return extra


def _describe(value: Any, seen: Optional[Set[int]] = None) -> Any:
    """
    What an object of the model holds, as values that can be compared: the
    same text gives the same description each time it is read.
    """
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Enum):
        return str(value.value)
    if seen is None:
        seen = set()
    if isinstance(value, (list, tuple)):
        return tuple(_describe(item_, seen) for item_ in value)
    if isinstance(value, (set, frozenset)):
        return tuple(
            sorted((_describe(item_, seen) for item_ in value), key=repr)
        )
    if isinstance(value, dict):
        return tuple(
            (repr(key_), _describe(item_, seen))
            for key_, item_ in value.items()
        )
    attributes = getattr(value, "__dict__", None)
    if attributes is None:
        return repr(value)
    if id(value) in seen:
        return type(value).__name__
    seen.add(id(value))
    described = (
        type(value).__name__,
        tuple(
            (name_, _describe(attribute_, seen))
            for name_, attribute_ in sorted(attributes.items())
            if name_ not in _IGNORED_ATTRIBUTES
            and not name_.startswith(("ng_", "_"))
        ),
    )
    seen.discard(id(value))
    return described
