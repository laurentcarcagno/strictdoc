"""
A .sdoc or .md text as a list of blocks, the unit of the merge.

A block starts at a line that opens a node ("[REQUIREMENT]", "[[SECTION]]",
"[TEXT]", ...) or closes a section ("[[/SECTION]]") and runs to the next such
line. The text before the first node (the document header, its free text and
its grammar) is the first block. The text of a block is kept as it is, so a
merged file is the concatenation of the blocks and nothing is re-written.

A block has a key that tells it from the others across versions: its MID, else
its UID, else a hash of its text (then a changed block is a removed and an
added one). The closing line of a section has the key of its section.

In a Markdown document (split_markdown_blocks) a block starts at a heading and
runs to the next one: the title, the metadata and the text before the first
heading below the title are the first block. A section has no closing line,
its depth is the level of its heading.

The review comments of a node (the COMMENT fields that carry a complete
"sdoc-comment" header with an id, see features/comments/model.py) can be cut
out of a block (split_comments): what is left is its body, the comments are
its parts, in the order of the file. The position is the line of the body where
the first part was, and the follower is the first line of text after that
position: with them, join_comments puts the parts back in a body that has none.
A COMMENT without a complete header is text like any other: it stays in the
body.
"""

import hashlib
import re
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from strictdoc.backend.markdown.reader import SDMarkdownReader
from strictdoc.features.comments.model import Comment, parse_comment

# A line that opens a node or a section, or closes a section. "[/FREETEXT]"
# (one bracket) is part of its block.
_MARKER = re.compile(r"^\[\[?(/?)([A-Z][A-Z0-9_]*)\]\]?\s*$")
# The lines of the header: they do not open a node.
_HEADER_MARKERS = ("DOCUMENT", "FREETEXT", "GRAMMAR")
_IDENTITY = re.compile(r"^(MID|UID): *(\S.*?)\s*$")
_HEADING = re.compile(r"^(#{1,6})[ \t]")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_MARKDOWN_IDENTITY = re.compile(
    r"^\*\*(MID|UID)\*\*: *`?([^`\s\\]+)`?[ \t]*\\?\s*$"
)
_COMMENT_HEADER_START = "<!-- sdoc-comment"
_SDOC_COMMENT_OPEN = re.compile(r"^COMMENT: *>>>\s*$")
_SDOC_COMMENT_LINE = re.compile(r"^COMMENT: *(<!-- sdoc-comment.*-->)\s*$")
_RELATIONS_LINE = "RELATIONS:"


@dataclass(frozen=True)
class Block:
    kind: str  # "header", the node type, or "/SECTION" (a closing line)
    key: str
    text: str

    @property
    def title(self) -> str:
        for line_ in _split_lines(self.text):
            if line_.startswith("TITLE:"):
                return line_[len("TITLE:") :].strip()
            if _HEADING.match(line_):
                return line_.lstrip("#").strip()
        return ""


@dataclass(frozen=True)
class CommentPart:
    """One comment of a block, as it is written in the file."""

    comment_id: str
    # The lines of the comment, with the blank lines before it.
    text: str
    comment: Comment


@dataclass(frozen=True)
class BlockComments:
    """A block cut in its body and its comments."""

    body: str
    comments: Tuple[CommentPart, ...]
    # The index, in the lines of the body (see _split_lines), of the first
    # comment that was cut out; -1 when the block has none.
    position: int
    # The first line of text of the body from the position, without its line
    # ending; "" when there is none.
    follower: str


def split_comments(
    block: Block, markdown: bool = False
) -> Optional[BlockComments]:
    """
    The body and the comments of a block. It returns None when an id is found
    twice in the block: such a block is not cut.
    """
    lines = _split_lines(block.text)
    if markdown:
        spans = _find_markdown_comments(lines)
    else:
        spans = _find_sdoc_comments(lines)
    parts: List[CommentPart] = []
    body_lines: List[str] = []
    position = -1
    cursor = 0
    seen = set()
    for start_, end_, comment_ in spans:
        if comment_.id in seen:
            return None
        seen.add(comment_.id)
        body_lines.extend(lines[cursor:start_])
        if position < 0:
            position = len(body_lines)
        parts.append(
            CommentPart(comment_.id, "".join(lines[start_:end_]), comment_)
        )
        cursor = end_
    body_lines.extend(lines[cursor:])
    follower = ""
    if position >= 0:
        searchable = _get_searchable_lines(body_lines, markdown)
        for line_index_ in range(position, len(body_lines)):
            line_ = body_lines[line_index_]
            if searchable[line_index_] and len(line_.strip()) > 0:
                follower = line_.rstrip("\r\n")
                break
    return BlockComments("".join(body_lines), tuple(parts), position, follower)


def join_comments(
    body: BlockComments,
    comments: Sequence[CommentPart],
    hints: Sequence[BlockComments],
    markdown: bool = False,
) -> str:
    """
    The text of a block: the body with the comments put in together. They go
    where the body had its own, else before the first line of the body that
    follows the comments in the first of the hints that has some, else at the
    end of the body, before its blank lines (and before the relations of a
    .sdoc node, which close its fields).
    """
    if len(comments) == 0:
        return body.body
    lines = _split_lines(body.body)
    index = _get_insertion_index(lines, body, hints, markdown)
    pieces = lines[:index] + [part_.text for part_ in comments] + lines[index:]
    # A part or a line that was the end of a file has no line ending.
    ended = [
        piece_ if piece_.endswith("\n") else piece_ + "\n"
        for piece_ in pieces[:-1]
    ]
    return "".join(ended) + pieces[-1]


def _identity(lines: List[str]) -> Optional[str]:
    """MID, else UID, of a block (outside the multiline values)."""
    found = {}
    inside = False
    for line_ in lines:
        if inside:
            if line_.rstrip() == "<<<":
                inside = False
            continue
        if line_.rstrip().endswith(">>>"):
            inside = True
            continue
        match = _IDENTITY.match(line_)
        if match is not None and match.group(1) not in found:
            found[match.group(1)] = match.group(2)
    for name_ in ("MID", "UID"):
        if name_ in found:
            return f"{name_}:{found[name_]}"
    return None


def split_blocks(text: str) -> List[Block]:
    """The blocks of a document text; "".join(b.text) gives the text back."""
    lines = _split_lines(text)
    raw: List[Tuple[str, List[str]]] = []  # (kind, [lines])
    current_kind = "header"
    current: List[str] = []
    inside = False  # in a multiline value (">>>" ... "<<<")
    for line_ in lines:
        if inside:
            current.append(line_)
            if line_.rstrip() == "<<<":
                inside = False
            continue
        match = _MARKER.match(line_.rstrip("\r\n"))
        starts = False
        kind = ""
        if match is not None:
            closing, name = match.group(1), match.group(2)
            double = line_.lstrip().startswith("[[")
            if closing and double:
                starts, kind = True, "/" + name
            elif not closing and name not in _HEADER_MARKERS:
                starts, kind = True, name
        if starts:
            raw.append((current_kind, current))
            current_kind, current = kind, []
        current.append(line_)
        if line_.rstrip().endswith(">>>"):
            inside = True
    raw.append((current_kind, current))

    blocks: List[Block] = []
    stack: List[str] = []  # the keys of the open sections
    for kind_, block_lines in raw:
        if kind_ == "header" and not block_lines:
            continue
        body = "".join(block_lines)
        identity = _identity(block_lines)
        if kind_.startswith("/"):
            opened = stack.pop() if stack else "?"
            key = f"close:{opened}"
        else:
            if identity is None:
                digest = hashlib.sha1(body.encode("utf8")).hexdigest()[:12]
                identity = f"hash:{kind_}:{digest}"
            key = identity
            if kind_ == "header":
                key = "header"
            elif kind_ in ("SECTION", "COMPOSITE_REQUIREMENT"):
                stack.append(key)
        blocks.append(Block(kind_, key, body))
    return blocks


def _markdown_identity(lines: List[str]) -> Optional[str]:
    """MID, else UID, in the meta block that follows the heading."""
    found = {}
    started = False
    for line_ in lines[1:]:
        if len(line_.strip()) == 0:
            if started:
                break
            continue
        started = True
        match = _MARKDOWN_IDENTITY.match(line_.rstrip("\r\n"))
        if match is not None and match.group(1) not in found:
            found[match.group(1)] = match.group(2)
    for name_ in ("MID", "UID"):
        if name_ in found:
            return f"{name_}:{found[name_]}"
    return None


def split_markdown_blocks(text: str) -> List[Block]:
    """The blocks of a Markdown document; "".join(b.text) gives the text back."""
    raw: List[Tuple[str, List[str]]] = []
    current_kind = "header"
    current: List[str] = []
    fence: Optional[str] = None
    title_seen = False
    for line_ in _split_lines(text):
        fence_match = _FENCE.match(line_)
        if fence_match is not None:
            marker = fence_match.group(1)
            if fence is None:
                fence = marker
            elif marker[0] == fence[0] and len(marker) >= len(fence):
                fence = None
        elif fence is None and _HEADING.match(line_):
            if not title_seen:
                title_seen = True
            else:
                raw.append((current_kind, current))
                current_kind, current = "NODE", []
        current.append(line_)
    raw.append((current_kind, current))

    blocks: List[Block] = []
    for kind_, block_lines in raw:
        if kind_ == "header" and not block_lines:
            continue
        body = "".join(block_lines)
        if kind_ == "header":
            key = "header"
        else:
            key = _markdown_identity(block_lines) or (
                "hash:NODE:"
                + hashlib.sha1(body.encode("utf8")).hexdigest()[:12]
            )
        blocks.append(Block(kind_, key, body))
    return blocks


def _get_insertion_index(
    lines: List[str],
    body: BlockComments,
    hints: Sequence[BlockComments],
    markdown: bool,
) -> int:
    if body.position >= 0:
        return min(body.position, len(lines))
    follower = ""
    for hint_ in hints:
        if hint_.position >= 0:
            follower = hint_.follower
            break
    searchable = _get_searchable_lines(lines, markdown)
    index = len(lines)
    found = False
    if len(follower) > 0:
        for line_index_, line_ in enumerate(lines):
            if searchable[line_index_] and line_.rstrip("\r\n") == follower:
                index = line_index_
                found = True
                break
    if not found and not markdown:
        # The relations close the fields of a node: the comments go before.
        for line_index_, line_ in enumerate(lines):
            if searchable[line_index_] and line_.rstrip() == _RELATIONS_LINE:
                index = line_index_
                break
    while index > 0 and len(lines[index - 1].strip()) == 0:
        index -= 1
    return index


def _get_searchable_lines(lines: List[str], markdown: bool) -> List[bool]:
    """
    For each line: True when it can be the start of a field, that is when it
    is outside a multiline value and a free text (.sdoc) or a block of code
    (.md).
    """
    flags: List[bool] = []
    if markdown:
        fence: Optional[str] = None
        for line_ in lines:
            fence_match = _FENCE.match(line_)
            if fence_match is not None:
                marker = fence_match.group(1)
                if fence is None:
                    fence = marker
                elif marker[0] == fence[0] and len(marker) >= len(fence):
                    fence = None
                flags.append(False)
            else:
                flags.append(fence is None)
        return flags
    in_value = False
    in_free_text = False
    for line_ in lines:
        stripped = line_.rstrip()
        if in_value:
            flags.append(False)
            if stripped == "<<<":
                in_value = False
        elif in_free_text:
            flags.append(False)
            if stripped == "[/FREETEXT]":
                in_free_text = False
        else:
            flags.append(True)
            if stripped == "[FREETEXT]":
                in_free_text = True
            elif stripped.endswith(">>>"):
                in_value = True
    return flags


def _find_sdoc_comments(lines: List[str]) -> List[Tuple[int, int, Comment]]:
    """The comments of a .sdoc block: (first line, end line, comment)."""
    found: List[Tuple[int, int, Comment]] = []
    searchable = _get_searchable_lines(lines, False)
    index = 0
    previous_end = 0
    while index < len(lines):
        if not searchable[index]:
            index += 1
            continue
        line = lines[index]
        end = -1
        comment: Optional[Comment] = None
        if _SDOC_COMMENT_OPEN.match(line.rstrip("\r\n")) is not None:
            end, comment = _read_sdoc_comment(lines, index)
        else:
            match = _SDOC_COMMENT_LINE.match(line.rstrip("\r\n"))
            if match is not None:
                candidate = parse_comment(match.group(1))
                if not candidate.legacy and len(candidate.id) > 0:
                    end, comment = index + 1, candidate
        if comment is not None:
            start = _skip_blank_lines_back(lines, index, previous_end)
            found.append((start, end, comment))
            previous_end = end
            index = end
            continue
        index += 1
    return found


def _read_sdoc_comment(
    lines: List[str], index: int
) -> Tuple[int, Optional[Comment]]:
    """The end line and the comment of a "COMMENT: >>>" at the index."""
    if index + 1 >= len(lines) or not lines[index + 1].startswith(
        _COMMENT_HEADER_START
    ):
        return -1, None
    for end_ in range(index + 2, len(lines)):
        if lines[end_].rstrip() == "<<<":
            candidate = parse_comment("".join(lines[index + 1 : end_]))
            if candidate.legacy or len(candidate.id) == 0:
                return -1, None
            return end_ + 1, candidate
    return -1, None


def _find_markdown_comments(
    lines: List[str],
) -> List[Tuple[int, int, Comment]]:
    """The comments of a .md block: (first line, end line, comment)."""
    found: List[Tuple[int, int, Comment]] = []
    fence: Optional[str] = None
    previous_end = 0
    index = 0
    while index < len(lines):
        line = lines[index]
        fence_match = _FENCE.match(line)
        if fence_match is not None:
            marker = fence_match.group(1)
            if fence is None:
                fence = marker
            elif marker[0] == fence[0] and len(marker) >= len(fence):
                fence = None
            index += 1
            continue
        field = (
            SDMarkdownReader.plain_field_pattern.match(line.rstrip("\r\n"))
            if fence is None
            else None
        )
        if field is not None and field.group("name").upper() == "COMMENT":
            end, comment = _read_markdown_comment(
                lines, index, field.group("value").strip()
            )
            if comment is not None:
                start = _skip_blank_lines_back(lines, index, previous_end)
                found.append((start, end, comment))
                previous_end = end
                index = end
                continue
        index += 1
    return found


def _read_markdown_comment(
    lines: List[str], index: int, value: str
) -> Tuple[int, Optional[Comment]]:
    """The end line and the comment of a "**Comment**:" at the index."""
    header_index = index
    header = value
    if len(value) == 0:
        header_index = index + 1
        while (
            header_index < len(lines) and len(lines[header_index].strip()) == 0
        ):
            header_index += 1
        if header_index >= len(lines):
            return -1, None
        header = lines[header_index].strip()
    if not header.startswith(_COMMENT_HEADER_START):
        return -1, None
    end = header_index + 1
    fence: Optional[str] = None
    while end < len(lines):
        fence_match = _FENCE.match(lines[end])
        if fence_match is not None:
            marker = fence_match.group(1)
            if fence is None:
                fence = marker
            elif marker[0] == fence[0] and len(marker) >= len(fence):
                fence = None
        elif fence is None and (
            SDMarkdownReader.plain_field_pattern.match(
                lines[end].rstrip("\r\n")
            )
            is not None
            or _HEADING.match(lines[end]) is not None
        ):
            break
        end += 1
    while end > header_index + 1 and len(lines[end - 1].strip()) == 0:
        end -= 1
    comment = parse_comment(
        header + "\n" + "".join(lines[header_index + 1 : end])
    )
    if comment.legacy or len(comment.id) == 0:
        return -1, None
    return end, comment


def _skip_blank_lines_back(lines: List[str], index: int, floor: int) -> int:
    """The first line of the blank lines that come right before the index."""
    while index > floor and len(lines[index - 1].strip()) == 0:
        index -= 1
    return index


def _split_lines(text: str) -> List[str]:
    """
    The lines of a text, each with its line feed. Only the line feed ends a
    line: the other separators of str.splitlines (a lone carriage return,
    vertical tab, form feed, file, group and record separators, NEL, U+2028,
    U+2029) are characters of the text, and a merge gives them back as they
    were.
    """
    pieces = text.split("\n")
    lines = [piece_ + "\n" for piece_ in pieces[:-1]]
    if len(pieces[-1]) > 0:
        lines.append(pieces[-1])
    return lines
