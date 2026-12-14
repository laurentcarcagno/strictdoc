"""
A three-way merge of documents, node by node.

`merge3(base, local, server)` cuts the three texts into blocks
(blocks.py) and merges the sequences like diff3 does with lines. The result
is a list of regions, in the order of the merged document:

  same      the three agree, or both sides made the same change
  local     only the local side changed: the merged text is the local one
  server    only the server side changed: the merged text is the server one
  comments_merged
            both sides changed the block, one of them only in its comments:
            the text of the other side, with the comments of both
  conflict  both sides changed the same blocks in different ways

The "local" side is the repository of the project, the "server" side is what
the remote has (origin). A conflict has no merged text until a choice is made.

The review comments of a node are merged by their id, so that in most cases a
comment makes no conflict with the change of the node or with the comments of
the other side (blocks.py: split_comments). The region stays a conflict when
the merge would lose a comment or would not read back as a document: an id
that is twice in a block, a node without MID and UID or with a changed UID
that one side commented, a commented node that was moved, an old comment
without header that both sides changed, a text that the reader refuses. A
node that one side removed stays removed with the comments of the other side,
but only when the removal is alone: if that side added or renamed a node
anywhere, the removed one may be the same node under another key, and a
person decides. A node that was moved to another document is a removal here,
because a merge sees one file. The caller gives the identities of the nodes
that the other documents of the project have in the commit of either side
(list_identities), and a commented node that is in that set is never taken
for a plain removal: the region is a conflict.

A limit, accepted: a node with neither MID nor UID, moved to another document
and changed there, has no identity that both documents share (its identity is
its text). The merge cannot tell the move from a removal, so the node is
removed and the comment of the other side goes with it. With a MID,
a UID, or the same text in the other document, the region stays a conflict.
"""

import difflib
import re
from dataclasses import dataclass, field, fields, replace
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from strictdoc.backend.markdown.reader import SDMarkdownReader
from strictdoc.backend.sdoc.reader import SDReader
from strictdoc.features.comments.model import Comment, format_comment
from strictdoc.features.git_sync.blocks import (
    Block,
    BlockComments,
    CommentPart,
    join_comments,
    split_blocks,
    split_comments,
    split_markdown_blocks,
)
from strictdoc.helpers.exception import StrictDocException

SAME = "same"
LOCAL = "local"
SERVER = "server"
COMMENTS_MERGED = "comments_merged"
CONFLICT = "conflict"

_LEADING_BLANK_LINES = re.compile(r"(?:[ \t]*\r?\n)*")


@dataclass
class Region:
    kind: str
    base: List[Block]
    local: List[Block]
    server: List[Block]
    merged: List[Block] = field(default_factory=list)

    @staticmethod
    def _text(blocks: Sequence[Block]) -> str:
        return "".join(block_.text for block_ in blocks)

    @property
    def base_text(self) -> str:
        return self._text(self.base)

    @property
    def local_text(self) -> str:
        return self._text(self.local)

    @property
    def server_text(self) -> str:
        return self._text(self.server)

    def merged_text(self) -> Optional[str]:
        """The text of the region, None for a conflict."""
        if self.kind == SERVER:
            return self.server_text
        if self.kind in (LOCAL, SAME):
            return self.local_text
        if self.kind == COMMENTS_MERGED:
            return self._text(self.merged)
        return None

    def choice_text(self, choice: str) -> str:
        """The text for a choice on a conflict: local, server or both."""
        if choice == "server":
            return self.server_text
        if choice == "both":
            return self.local_text + self.server_text
        return self.local_text


def _texts(blocks: Sequence[Block]) -> List[str]:
    return [block_.text for block_ in blocks]


def _matches(base_keys: List[str], other_keys: List[str]) -> Dict[int, int]:
    """For each block of the base that is found in the other side: where."""
    matcher = difflib.SequenceMatcher(
        None, base_keys, other_keys, autojunk=False
    )
    found: Dict[int, int] = {}
    for tag_, i1, i2, j1, _j2 in matcher.get_opcodes():
        if tag_ == "equal":
            for offset_ in range(i2 - i1):
                found[i1 + offset_] = j1 + offset_
    return found


def _chunk_region(
    base: List[Block],
    local: List[Block],
    server: List[Block],
    markdown: bool = False,
) -> Optional[Region]:
    """The region of a stretch between two anchors; None when it is empty."""
    if not base and not local and not server:
        return None
    base_t, local_t, server_t = _texts(base), _texts(local), _texts(server)
    if local_t == server_t:
        kind = SAME
    elif local_t == base_t:
        kind = SERVER
    elif server_t == base_t:
        kind = LOCAL
    else:
        merged = _merge_comments_of(base, local, server, markdown)
        if merged is not None:
            return Region(COMMENTS_MERGED, base, local, server, merged)
        kind = CONFLICT
    return Region(kind, base, local, server)


def _anchor_region(
    base: Block, local: Block, server: Block, markdown: bool = False
) -> Region:
    """A block that the three versions have: changed by one side, or not."""
    if local.text == server.text:
        kind = SAME
    elif local.text == base.text:
        kind = SERVER
    elif server.text == base.text:
        kind = LOCAL
    else:
        merged = _merge_comments_of([base], [local], [server], markdown)
        if merged is not None:
            return Region(COMMENTS_MERGED, [base], [local], [server], merged)
        kind = CONFLICT
    return Region(kind, [base], [local], [server])


def _without_base(
    local: List[Block], server: List[Block], markdown: bool = False
) -> List[Region]:
    """Both sides added the file: only what they share is not a conflict."""
    matcher = difflib.SequenceMatcher(
        None,
        [block_.key for block_ in local],
        [block_.key for block_ in server],
        autojunk=False,
    )
    regions: List[Region] = []
    for tag_, i1, i2, j1, j2 in matcher.get_opcodes():
        local_part, server_part = local[i1:i2], server[j1:j2]
        if tag_ == "equal":
            for offset_ in range(i2 - i1):
                local_block = local_part[offset_]
                server_block = server_part[offset_]
                if local_block.text == server_block.text:
                    kind = SAME
                    merged = None
                else:
                    kind = CONFLICT
                    merged = _merge_comments_of(
                        [], [local_block], [server_block], markdown
                    )
                    if merged is not None:
                        kind = COMMENTS_MERGED
                regions.append(
                    Region(
                        kind,
                        [],
                        [local_block],
                        [server_block],
                        merged if merged is not None else [],
                    )
                )
        else:
            regions.append(Region(CONFLICT, [], local_part, server_part))
    return regions


def merge_blocks(
    base: List[Block],
    local: List[Block],
    server: List[Block],
    markdown: bool = False,
    other_identities: Optional[Set[str]] = None,
) -> List[Region]:
    """
    The regions of the three versions. A region of merged comments is kept
    only when two checks pass on the whole result: no comment of a node that
    exists elsewhere is dropped (in the document, or in another document of
    the project: other_identities, see list_identities), and the document
    reads back with the reader of its format, without a MID or a UID twice.
    Else the region is a conflict, as it was before the comments were merged.
    """
    regions = _merge_regions(base, local, server, markdown)
    _keep_comments(regions, markdown, other_identities or set())
    _keep_readable(regions, markdown)
    return regions


def merge3(
    base_text: str,
    local_text: str,
    server_text: str,
    markdown: bool = False,
    other_identities: Optional[Set[str]] = None,
) -> List[Region]:
    split = split_markdown_blocks if markdown else split_blocks
    return merge_blocks(
        split(base_text),
        split(local_text),
        split(server_text),
        markdown,
        other_identities,
    )


def conflict_indexes(regions: Sequence[Region]) -> List[int]:
    return [
        i_ for i_, region_ in enumerate(regions) if region_.kind == CONFLICT
    ]


def get_texts_for_commenter(
    regions: Sequence[Region],
    markdown: bool = False,
    other_identities: Optional[Set[str]] = None,
) -> Optional[Dict[int, str]]:
    """
    The text of each conflict for a user who does not decide: the text of the
    server, with the comments of both sides put back. It returns None when a
    comment would be lost: the text of the server cannot receive all of them
    (an id twice in a block, a commented node that the server changed, moved
    or renamed, a node without MID and UID that the server changed, a
    commented node that the text of the server drops and that another
    document has: other_identities).
    """
    merged_by_index: Dict[int, List[Block]] = {}
    for index_ in conflict_indexes(regions):
        region = regions[index_]
        merged = _merge_comments_of(
            region.base, region.local, region.server, markdown, "server"
        )
        if merged is None:
            return None
        merged_by_index[index_] = merged
    located = [
        _list_identities(
            merged_by_index[index_]
            if index_ in merged_by_index
            else _get_result_blocks(region_),
            markdown,
        )
        for index_, region_ in enumerate(regions)
    ]
    for index_, merged_ in merged_by_index.items():
        lost = _find_lost_identities(regions[index_], merged_, markdown)
        if _is_dropped_with_a_trace(
            lost,
            located,
            index_,
            regions,
            markdown,
            {"server"},
            other_identities or set(),
        ):
            return None
    return {
        index_: "".join(block_.text for block_ in merged_)
        for index_, merged_ in merged_by_index.items()
    }


def assemble(regions: Sequence[Region], texts: Dict[int, str]) -> str:
    """
    The merged document. `texts` gives the text of each conflict, by the index
    of its region; a missing one raises KeyError.
    """
    parts: List[str] = []
    for index_, region_ in enumerate(regions):
        merged = region_.merged_text()
        parts.append(texts[index_] if merged is None else merged)
    return "".join(parts)


def list_identities(text: str, markdown: bool = False) -> Set[str]:
    """
    The identities of the nodes of a document text, as merge3 knows them (MID,
    else UID, else the text without its comments). The identities of the other
    documents of a project go to merge3 as other_identities. The header of a
    document is in every document, so it is not one of them.
    """
    split = split_markdown_blocks if markdown else split_blocks
    identities = _list_identities(split(text), markdown)
    identities.discard("header")
    return identities


def _merge_regions(
    base: List[Block],
    local: List[Block],
    server: List[Block],
    markdown: bool,
) -> List[Region]:
    if not base:
        return _without_base(local, server, markdown)
    base_keys = [block_.key for block_ in base]
    in_local = _matches(base_keys, [block_.key for block_ in local])
    in_server = _matches(base_keys, [block_.key for block_ in server])
    anchors: List[Tuple[int, int, int]] = [
        (i, in_local[i], in_server[i])
        for i in sorted(set(in_local) & set(in_server))
    ]
    regions: List[Region] = []
    previous = (-1, -1, -1)
    for anchor in anchors + [(len(base), len(local), len(server))]:
        between = _chunk_region(
            base[previous[0] + 1 : anchor[0]],
            local[previous[1] + 1 : anchor[1]],
            server[previous[2] + 1 : anchor[2]],
            markdown,
        )
        if between is not None:
            regions.append(between)
        if anchor[0] < len(base):
            regions.append(
                _anchor_region(
                    base[anchor[0]],
                    local[anchor[1]],
                    server[anchor[2]],
                    markdown,
                )
            )
        previous = anchor
    return regions


@dataclass(frozen=True)
class _Cut:
    """A block with its identity and its comments cut out."""

    identity: str
    block: Block
    split: BlockComments


def _get_identity(block: Block, split: BlockComments) -> str:
    """
    The identity of a block across the versions: its key. A comment changes
    the hash of a block that has no MID and no UID, so its body stands for it.
    """
    return "body:" + split.body if block.key.startswith("hash:") else block.key


def _cut_blocks(
    blocks: Sequence[Block], markdown: bool
) -> Optional[List[_Cut]]:
    """The blocks cut in body and comments; None when one cannot be."""
    cuts: List[_Cut] = []
    seen = set()
    for block_ in blocks:
        split = split_comments(block_, markdown)
        if split is None:
            return None
        identity = _get_identity(block_, split)
        if identity in seen:
            return None
        seen.add(identity)
        cuts.append(_Cut(identity, block_, split))
    return cuts


def _merge_comments_of(
    base: List[Block],
    local: List[Block],
    server: List[Block],
    markdown: bool,
    body_side: Optional[str] = None,
) -> Optional[List[Block]]:
    """
    The blocks of a region that the two sides changed, when the change of one
    of them is only in the comments: the blocks of the other side, with the
    comments of the three versions merged by id. None when it cannot be done.
    body_side ("local" or "server") gives the side of the text without asking
    that the other one left it alone.
    """
    cuts: Dict[str, List[_Cut]] = {}
    for name_, blocks_ in (
        ("base", base),
        ("local", local),
        ("server", server),
    ):
        cut = _cut_blocks(blocks_, markdown)
        if cut is None:
            return None
        cuts[name_] = cut
    suites = {
        name_: [(cut_.identity, cut_.split.body) for cut_ in cuts_]
        for name_, cuts_ in cuts.items()
    }
    side = body_side
    if side is None:
        if suites["local"] == suites["server"]:
            side = "local"
        elif suites["local"] == suites["base"]:
            side = "server"
        elif suites["server"] == suites["base"]:
            side = "local"
        else:
            return None
    if _would_lose_comments(cuts, side):
        return None
    versions = {
        name_: {cut_.identity: cut_ for cut_ in cuts_}
        for name_, cuts_ in cuts.items()
    }
    return [
        _merge_block(
            own_,
            versions["base"].get(own_.identity),
            versions["local"].get(own_.identity),
            versions["server"].get(own_.identity),
            side,
            markdown,
        )
        for own_ in cuts[side]
    ]


def _would_lose_comments(cuts: Dict[str, List[_Cut]], side: str) -> bool:
    """
    A block that one side changed in its key (a node without MID and UID that
    got a new text, a node with a new UID) is a removed block and an added
    one. A comment of the other side on the removed one has nowhere to go.
    """
    kept = {cut_.identity for cut_ in cuts[side]}
    for name_ in ("local", "server"):
        if name_ == side:
            continue
        identities = {cut_.identity for cut_ in cuts[name_]}
        replaced = any(identity_ not in identities for identity_ in kept)
        lost = any(
            cut_.identity not in kept and len(cut_.split.comments) > 0
            for cut_ in cuts[name_]
        )
        if replaced and lost:
            return True
    return False


def _keep_comments(
    regions: List[Region], markdown: bool, other_identities: Set[str]
) -> None:
    """
    A region of merged comments that drops the comments of a node is a
    conflict when the node is somewhere else in the document or in another
    document (a node that was moved), or when the side of the text has a block
    that the base does not have (a node that was added or renamed, so that the
    dropped one may be the same node under another key). Only a removal by
    itself leaves the node removed, whatever the comments of the other side.
    """
    while True:
        if not any(region_.kind == COMMENTS_MERGED for region_ in regions):
            return
        located = [
            _list_identities(_get_result_blocks(region_), markdown)
            for region_ in regions
        ]
        is_changed = False
        for index_, region_ in enumerate(regions):
            if region_.kind != COMMENTS_MERGED:
                continue
            lost = _find_lost_identities(region_, region_.merged, markdown)
            if _is_dropped_with_a_trace(
                lost,
                located,
                index_,
                regions,
                markdown,
                None,
                other_identities,
            ):
                _make_conflict(region_)
                is_changed = True
        if not is_changed:
            return


def _get_result_blocks(region: Region) -> List[Block]:
    """The blocks that a region can put in the document."""
    if region.kind == COMMENTS_MERGED:
        return region.merged
    if region.kind == SERVER:
        return region.server
    if region.kind == CONFLICT:
        return region.local + region.server
    return region.local


def _list_identities(blocks: Sequence[Block], markdown: bool) -> Set[str]:
    identities: Set[str] = set()
    for block_ in blocks:
        if block_.key.startswith("hash:"):
            split = split_comments(block_, markdown)
            if split is not None:
                identities.add(_get_identity(block_, split))
                continue
        identities.add(block_.key)
    return identities


def _find_lost_identities(
    region: Region, merged: Sequence[Block], markdown: bool
) -> Dict[str, Set[str]]:
    """
    The nodes that have comments on a side and are not in the merged text,
    each with the sides ("local", "server") that comment it.
    """
    kept = _list_identities(merged, markdown)
    lost: Dict[str, Set[str]] = {}
    for side_, blocks_ in (("local", region.local), ("server", region.server)):
        for cut_ in _cut_blocks(blocks_, markdown) or []:
            if len(cut_.split.comments) > 0 and cut_.identity not in kept:
                lost.setdefault(cut_.identity, set()).add(side_)
    return lost


def _is_dropped_with_a_trace(
    lost: Dict[str, Set[str]],
    located: List[Set[str]],
    index: int,
    regions: Sequence[Region],
    markdown: bool,
    body_sides: Optional[Set[str]],
    other_identities: Set[str],
) -> bool:
    """
    True when a dropped node is not a plain removal: it is in the result of
    a region other than the index, it is in another document, or the side of
    the text has a block that the base lacks. The side of the text is
    body_sides, or else the side that does not comment the node.
    """
    if len(set(lost) & other_identities) > 0:
        return True
    if _is_found_elsewhere(set(lost), located, index):
        return True
    for sides_ in lost.values():
        text_sides = (
            body_sides
            if body_sides is not None
            else ({"local", "server"} - sides_) or {"local", "server"}
        )
        for side_ in sorted(text_sides):
            if _has_added_block(regions, side_, markdown):
                return True
    return False


def _has_added_block(
    regions: Sequence[Region], side: str, markdown: bool
) -> bool:
    """True when a side has, anywhere, a block that the base lacks."""
    base: List[Block] = []
    blocks: List[Block] = []
    for region_ in regions:
        base.extend(region_.base)
        blocks.extend(region_.local if side == "local" else region_.server)
    return (
        len(
            _list_identities(blocks, markdown)
            - _list_identities(base, markdown)
        )
        > 0
    )


def _is_found_elsewhere(
    identities: Set[str], located: List[Set[str]], index: int
) -> bool:
    """True when a node is in the result of a region other than the index."""
    for identity_ in identities:
        for other_index_, other_ in enumerate(located):
            if other_index_ != index and identity_ in other_:
                return True
    return False


def _make_conflict(region: Region) -> None:
    region.kind = CONFLICT
    region.merged = []


def _keep_readable(regions: List[Region], markdown: bool) -> None:
    """
    The document is read back with the reader of its format, and no MID or UID
    may be in it twice. It is read whole: with all the merged regions, then,
    when that fails, with the local text everywhere and one merged region at a
    time, to keep the ones that read. A document that does not read even with
    the local text everywhere (a grammar from a file, for example) keeps no
    merged region.
    """
    indexes = [
        index_
        for index_, region_ in enumerate(regions)
        if region_.kind == COMMENTS_MERGED
    ]
    if len(indexes) == 0 or _is_readable(regions, set(indexes), markdown):
        return
    kept: Set[int] = set()
    if _is_readable(regions, set(), markdown):
        kept = {
            index_
            for index_ in indexes
            if _is_readable(regions, {index_}, markdown)
        }
        if len(kept) > 0 and not _is_readable(regions, kept, markdown):
            kept = set()
    for index_ in indexes:
        if index_ not in kept:
            _make_conflict(regions[index_])


def _is_readable(
    regions: Sequence[Region], merged_indexes: Set[int], markdown: bool
) -> bool:
    """
    The document with the merged text of the regions of merged_indexes, the
    local text for the other merged regions and for the conflicts.
    """
    parts: List[str] = []
    for index_, region_ in enumerate(regions):
        text = region_.merged_text()
        if region_.kind == COMMENTS_MERGED and index_ not in merged_indexes:
            text = region_.local_text
        parts.append(region_.local_text if text is None else text)
    try:
        reader = SDMarkdownReader().read if markdown else SDReader.read
        document = reader("".join(parts), file_path=None)
    except StrictDocException:
        return False
    return len(_find_duplicate_identity(document)) == 0


def _find_duplicate_identity(document: Any) -> str:
    """A MID or a UID that two nodes of the document have, or ""."""
    seen: Set[str] = set()
    stack = list(document.section_contents)
    while len(stack) > 0:
        node = stack.pop(0)
        stack = list(getattr(node, "section_contents", []) or []) + stack
        for name_, value_ in (
            ("MID", getattr(node, "reserved_mid", None)),
            ("UID", getattr(node, "reserved_uid", None)),
        ):
            if value_ is None:
                continue
            key = f"{name_} {value_}"
            if key in seen:
                return key
            seen.add(key)
    return ""


def _merge_block(
    own: _Cut,
    base_cut: Optional[_Cut],
    local_cut: Optional[_Cut],
    server_cut: Optional[_Cut],
    side: str,
    markdown: bool,
) -> Block:
    """A block of the side of the text, with the comments of the versions."""
    splits = [
        cut_.split
        for cut_ in (local_cut, server_cut, base_cut)
        if cut_ is not None
    ]
    base_parts = _get_parts_by_id(base_cut)
    local_parts = _get_parts_by_id(local_cut)
    server_parts = _get_parts_by_id(server_cut)
    own_parts = _get_parts_by_id(own)
    other_parts = server_parts if side == "local" else local_parts
    identifiers = list(base_parts)
    for identifier_ in list(local_parts) + list(server_parts):
        if identifier_ not in identifiers:
            identifiers.append(identifier_)
    merged: Dict[str, Comment] = {}
    for identifier_ in identifiers:
        comment = _merge_comment(
            _get_comment(base_parts, identifier_),
            _get_comment(local_parts, identifier_),
            _get_comment(server_parts, identifier_),
        )
        if comment is not None:
            merged[identifier_] = comment
    ordered = _order_comments(merged, base_parts, server_parts)
    parts = [
        _get_part(
            merged[identifier_],
            [own_parts, other_parts],
            server_parts.get(identifier_),
            markdown,
        )
        for identifier_ in ordered
    ]
    if tuple(parts) == own.split.comments:
        return own.block
    return Block(
        own.block.kind,
        own.block.key,
        join_comments(own.split, parts, splits, markdown),
    )


def _order_comments(
    merged: Dict[str, Comment],
    base_parts: Dict[str, CommentPart],
    server_parts: Dict[str, CommentPart],
) -> List[str]:
    """
    The comments of the base keep their order, then come the added ones. The
    ones that the server added keep the order of the server, and the other
    added ones go in by date and id before the first one that is later.
    """
    ordered = [id_ for id_ in merged if id_ in base_parts]
    added = [
        id_ for id_ in server_parts if id_ in merged and id_ not in base_parts
    ]
    others = sorted(
        (
            id_
            for id_ in merged
            if id_ not in base_parts and id_ not in server_parts
        ),
        key=lambda id_: (merged[id_].date, id_),
    )
    for other_ in others:
        key = (merged[other_].date, other_)
        position = len(added)
        for index_, id_ in enumerate(added):
            if (merged[id_].date, id_) > key:
                position = index_
                break
        added.insert(position, other_)
    return ordered + added


def _get_parts_by_id(cut: Optional[_Cut]) -> Dict[str, CommentPart]:
    if cut is None:
        return {}
    return {part_.comment_id: part_ for part_ in cut.split.comments}


def _get_comment(
    parts: Dict[str, CommentPart], identifier: str
) -> Optional[Comment]:
    part = parts.get(identifier)
    return None if part is None else part.comment


def _merge_comment(
    base: Optional[Comment], local: Optional[Comment], server: Optional[Comment]
) -> Optional[Comment]:
    """The comment of an id after both sides: a change of one side wins."""
    if local == server:
        return local
    if local == base:
        return server
    if server == base:
        return local
    if local is None:
        return server
    if server is None:
        return local
    values: Dict[str, Any] = {}
    for field_ in fields(Comment):
        if field_.name == "legacy":
            continue
        local_value = getattr(local, field_.name)
        server_value = getattr(server, field_.name)
        if local_value == server_value:
            values[field_.name] = server_value
        elif base is not None and server_value == getattr(base, field_.name):
            values[field_.name] = local_value
        else:
            values[field_.name] = server_value
    return replace(server, **values)


def _get_part(
    comment: Comment,
    candidates: List[Dict[str, CommentPart]],
    server_part: Optional[CommentPart],
    markdown: bool,
) -> CommentPart:
    """The text of a comment: one that has it as it is, else a new one."""
    for parts_ in candidates:
        part = parts_.get(comment.id)
        if part is not None and part.comment == comment:
            return part
    value = format_comment(comment)
    if len(comment.body) == 0:
        # The header alone, without the blank line of the text.
        value = value.rstrip("\n")
    if not markdown:
        return CommentPart(comment.id, f"COMMENT: >>>\n{value}\n<<<\n", comment)
    leading = "\n"
    if server_part is not None:
        blank_lines = _LEADING_BLANK_LINES.match(server_part.text)
        if blank_lines is not None:
            leading = blank_lines.group(0)
    if len(comment.body) == 0:
        return CommentPart(
            comment.id, f"{leading}**Comment**: {value}\n", comment
        )
    return CommentPart(
        comment.id, f"{leading}**Comment**:\n\n{value}\n", comment
    )
