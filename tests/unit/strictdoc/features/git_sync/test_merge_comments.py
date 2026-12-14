"""
The merge of the review comments of a node, by id: a comment makes no conflict
with the change of the node, nor with the comments of the other side.
"""

from typing import Callable, List, Tuple

import pytest

from strictdoc.backend.markdown.reader import SDMarkdownReader
from strictdoc.backend.sdoc.reader import SDReader
from strictdoc.features.comments.model import Comment, format_comment
from strictdoc.features.git_sync.blocks import (
    join_comments,
    split_blocks,
    split_comments,
    split_markdown_blocks,
)
from strictdoc.features.git_sync.merge3 import (
    COMMENTS_MERGED,
    CONFLICT,
    Region,
    assemble,
    conflict_indexes,
    get_texts_for_commenter,
    list_identities,
    merge3,
)

HEADER = "[DOCUMENT]\nTITLE: Spec\n\n"
MARKDOWN_HEADER = "# Spec\n\nIntro text.\n\n"
EARLY = "2026-01-01T00:00:00Z"
MIDDLE = "2026-01-02T00:00:00Z"
LATE = "2026-01-03T00:00:00Z"


def _make_comment(
    identifier: str,
    author: str,
    date: str,
    body: str,
    status: str = "open",
) -> Comment:
    return Comment(
        body=body, id=identifier, author=author, date=date, status=status
    )


def _comment(
    identifier: str,
    author: str,
    date: str,
    body: str,
    status: str = "open",
) -> str:
    comment = _make_comment(identifier, author, date, body, status)
    return f"COMMENT: >>>\n{format_comment(comment)}\n<<<\n"


def _req(uid: str, statement: str, *comments: str) -> str:
    return (
        f"[REQUIREMENT]\nUID: {uid}\nTITLE: T\n"
        f"STATEMENT: >>>\n{statement}\n<<<\n" + "".join(comments) + "\n"
    )


def _doc(*parts: str) -> str:
    return HEADER + "".join(parts)


def _md_comment(
    identifier: str,
    author: str,
    date: str,
    body: str,
    status: str = "open",
) -> str:
    comment = _make_comment(identifier, author, date, body, status)
    return f"\n**Comment**:\n\n{format_comment(comment)}\n"


def _md_req(uid: str, statement: str, *comments: str) -> str:
    return (
        f"## {uid}\n\n**UID**: {uid}\n\n**Statement**: {statement}\n"
        + "".join(comments)
        + "\n"
    )


def _md_doc(*parts: str) -> str:
    return MARKDOWN_HEADER + "".join(parts)


def _md_plain(statement: str, *comments: str) -> str:
    """A node of a Markdown document that has no UID."""
    return (
        f"## Plain\n\n**Statement**: {statement}\n" + "".join(comments) + "\n"
    )


def _read(text: str, markdown: bool) -> None:
    """The text reads back as a document, or the test fails."""
    if markdown:
        SDMarkdownReader().read(text, file_path="/tmp/merged.md")
    else:
        SDReader.read(text, file_path="/tmp/merged.sdoc")


def _get_comments(text: str, markdown: bool = False) -> List[Comment]:
    """The comments of the first node of a document text."""
    comments: List[Comment] = []
    blocks = split_markdown_blocks(text) if markdown else split_blocks(text)
    for block_ in blocks:
        split = split_comments(block_, markdown)
        assert split is not None
        comments.extend(part_.comment for part_ in split.comments)
    return comments


def _get_kinds(regions: List[Region]) -> List[str]:
    return [region_.kind for region_ in regions]


def _merge_without_conflict(
    base: str, local: str, server: str, markdown: bool = False
) -> str:
    regions = merge3(base, local, server, markdown=markdown)
    assert conflict_indexes(regions) == []
    merged = assemble(regions, {})
    _read(merged, markdown)
    return merged


def _text(statement: str, *comments: str) -> str:
    """A node that has no MID and no UID."""
    return (
        f"[TEXT]\nSTATEMENT: >>>\n{statement}\n<<<\n" + "".join(comments) + "\n"
    )


def _make_moved_documents(
    make_comment: Callable[..., str],
    make_req: Callable[..., str],
    make_doc: Callable[..., str],
    note: str,
) -> Tuple[str, str, str]:
    """The base, the base with R-2 commented, the base with R-2 moved last."""
    del make_comment
    base = make_doc(
        make_req("R-1", "one"),
        make_req("R-2", "two"),
        make_req("R-3", "three"),
        make_req("R-4", "four"),
    )
    commented = make_doc(
        make_req("R-1", "one"),
        make_req("R-2", "two", note),
        make_req("R-3", "three"),
        make_req("R-4", "four"),
    )
    moved = make_doc(
        make_req("R-1", "one"),
        make_req("R-3", "three"),
        make_req("R-4", "four"),
        make_req("R-2", "two"),
    )
    return base, commented, moved


def test_001_split_and_join_give_the_text_back() -> None:
    first = _comment("c1", "anna", EARLY, "First.")
    second = _make_comment("c2", "bob", MIDDLE, "")
    one_line = f"COMMENT: {format_comment(second).rstrip()}\n"
    legacy = "COMMENT: An old remark.\n"
    text = (
        "[REQUIREMENT]\nUID: R-1\nTITLE: T\n"
        "STATEMENT: >>>\none\n<<<\n"
        + legacy
        + "\n"
        + first
        + one_line
        + "RELATIONS:\n- TYPE: Parent\n  VALUE: R-0\n\n"
    )
    block = split_blocks(text)[0]

    split = split_comments(block)

    assert split is not None
    assert [part_.comment_id for part_ in split.comments] == ["c1", "c2"]
    assert split.comments[0].comment.body == "First."
    # The blank line before a comment is a part of it. The old comment, with
    # no header, stays in the body.
    assert split.comments[0].text.startswith("\nCOMMENT: >>>\n")
    assert legacy in split.body
    assert "sdoc-comment" not in split.body
    assert split.follower == "RELATIONS:"
    assert split.position == len(split.body.split("RELATIONS:")[0].splitlines())
    assert join_comments(split, split.comments, []) == text


def test_002_markdown_split_and_join_give_the_text_back() -> None:
    first = _make_comment("c1", "anna", EARLY, "First.")
    second = _make_comment("c2", "bob", MIDDLE, "")
    text = (
        "## R-1\n\n**UID**: R-1\n\n**Statement**:\n\n"
        "```text\n**Comment**:\n\n<!-- sdoc-comment id=fake author=x -->\n"
        "```\n\n"
        f"**Comment**:\n\n{format_comment(first)}\n\n"
        f"**Comment**: {format_comment(second).rstrip()}\n\n"
        "**Rationale**: Because.\n\n"
    )
    block = split_markdown_blocks(MARKDOWN_HEADER + text)[1]

    split = split_comments(block, markdown=True)

    assert split is not None
    # The one in the code block is not taken.
    assert [part_.comment_id for part_ in split.comments] == ["c1", "c2"]
    assert "id=fake" in split.body
    assert split.follower == "**Rationale**: Because."
    assert split.comments[0].text.startswith("\n**Comment**:\n\n<!--")
    assert split.comments[1].text == (
        f"\n**Comment**: {format_comment(second).rstrip()}\n"
    )
    assert join_comments(split, split.comments, []) == block.text


def test_003_a_repeated_id_does_not_split() -> None:
    twice = _comment("c1", "anna", EARLY, "One.") + _comment(
        "c1", "bob", LATE, "Two."
    )
    block = split_blocks(_doc(_req("R-1", "one", twice)))[1]
    assert split_comments(block) is None

    # The merge does what it did before: both sides changed the node.
    base = _doc(_req("R-1", "one"))
    local = _doc(_req("R-1", "one", twice))
    server = _doc(_req("R-1", "one changed"))
    regions = merge3(base, local, server)
    assert len(conflict_indexes(regions)) == 1


@pytest.mark.parametrize("markdown", [False, True])
def test_004_only_the_line_feed_ends_a_line_in_a_merge(markdown: bool) -> None:
    # The characters that str.splitlines takes for line ends are text here:
    # the merge gives them back as they were, with no line feed added.
    odd = "one\x0btwo\x0cthree\x1c\x85four\u2028five\u2029six\rseven"
    if markdown:
        make_comment, make_req, make_doc = _md_comment, _md_req, _md_doc
    else:
        make_comment, make_req, make_doc = _comment, _req, _doc
    note = make_comment("c1", "anna", EARLY, "A remark.")
    base = make_doc(make_req("R-1", odd))
    local = make_doc(make_req("R-1", odd, note))
    server = make_doc(make_req("R-1", odd + " and more"))

    merged = _merge_without_conflict(base, local, server, markdown)

    assert merged == make_doc(make_req("R-1", odd + " and more", note))


def test_010_two_comments_added_on_both_sides_are_both_kept() -> None:
    mine = _comment("c1", "anna", MIDDLE, "Mine.")
    theirs = _comment("c2", "bob", EARLY, "Theirs.")
    base = _doc(_req("R-1", "one"))
    local = _doc(_req("R-1", "one", mine))
    server = _doc(_req("R-1", "one", theirs))

    regions = merge3(base, local, server)

    assert COMMENTS_MERGED in _get_kinds(regions)
    merged = _merge_without_conflict(base, local, server)
    # The order is the one of the dates, whoever is the local side.
    assert merged == _doc(_req("R-1", "one", theirs, mine))


def test_011_the_order_does_not_depend_on_the_side() -> None:
    old = _comment("c0", "carl", LATE, "Old.")
    mine = _comment("c1", "anna", MIDDLE, "Mine.")
    theirs = _comment("c2", "bob", EARLY, "Theirs.")
    base = _doc(_req("R-1", "one", old))
    local = _doc(_req("R-1", "one", old, mine))
    server = _doc(_req("R-1", "one", old, theirs))

    one = _merge_without_conflict(base, local, server)
    other = _merge_without_conflict(base, server, local)

    assert one == other
    # The comment of the base keeps its place before the added ones.
    assert [comment_.id for comment_ in _get_comments(one)] == [
        "c0",
        "c2",
        "c1",
    ]


@pytest.mark.parametrize("comment_is_local", [True, False])
def test_012_a_comment_and_a_change_of_the_statement_merge(
    comment_is_local: bool,
) -> None:
    note = _comment("c1", "anna", EARLY, "A remark.")
    base = _doc(_req("R-1", "one"), _req("R-2", "two"))
    commented = _doc(_req("R-1", "one", note), _req("R-2", "two"))
    changed = _doc(_req("R-1", "one changed"), _req("R-2", "two"))
    local, server = (
        (commented, changed) if comment_is_local else (changed, commented)
    )

    merged = _merge_without_conflict(base, local, server)

    assert merged == _doc(_req("R-1", "one changed", note), _req("R-2", "two"))


@pytest.mark.parametrize("change", ["text", "resolved"])
@pytest.mark.parametrize("removed_is_local", [True, False])
def test_013_a_changed_or_resolved_comment_removed_on_the_other_side_stays(
    change: str, removed_is_local: bool
) -> None:
    original = _comment("c1", "anna", EARLY, "A remark.")
    if change == "text":
        changed = _comment("c1", "anna", EARLY, "A better remark.")
    else:
        changed = _comment("c1", "anna", EARLY, "A remark.", "resolved")
    base = _doc(_req("R-1", "one", original))
    removed = _doc(_req("R-1", "one"))
    kept = _doc(_req("R-1", "one", changed))
    local, server = (removed, kept) if removed_is_local else (kept, removed)

    merged = _merge_without_conflict(base, local, server)

    assert merged == kept


def test_014_the_same_id_with_two_contents_merges_field_by_field() -> None:
    original = _comment("c1", "anna", EARLY, "A remark.")
    edited = _comment("c1", "anna", EARLY, "A remark, edited.")
    resolved = _comment("c1", "anna", EARLY, "A remark.", "resolved")
    base = _doc(_req("R-1", "one", original))

    merged = _merge_without_conflict(
        base,
        _doc(_req("R-1", "one", edited)),
        _doc(_req("R-1", "one", resolved)),
    )

    [comment] = _get_comments(merged)
    assert comment.body == "A remark, edited."
    assert comment.status == "resolved"

    # The text changed on both sides: the server wins.
    local = _doc(_req("R-1", "one", _comment("c1", "anna", EARLY, "Mine.")))
    server = _doc(_req("R-1", "one", _comment("c1", "anna", EARLY, "Theirs.")))
    merged = _merge_without_conflict(base, local, server)
    assert [comment_.body for comment_ in _get_comments(merged)] == ["Theirs."]


def test_015_the_same_id_added_on_both_sides_takes_the_server() -> None:
    base = _doc(_req("R-1", "one"))
    local = _doc(_req("R-1", "one", _comment("c1", "anna", EARLY, "Mine.")))
    server = _doc(_req("R-1", "one", _comment("c1", "bob", LATE, "Theirs.")))

    merged = _merge_without_conflict(base, local, server)

    [comment] = _get_comments(merged)
    assert (comment.author, comment.body) == ("bob", "Theirs.")


@pytest.mark.parametrize("removed_is_local", [True, False])
def test_016_a_removed_node_that_got_a_comment_stays_removed(
    removed_is_local: bool,
) -> None:
    note = _comment("c1", "anna", EARLY, "A remark.")
    base = _doc(_req("R-1", "one"), _req("R-2", "two"), _req("R-3", "three"))
    removed = _doc(_req("R-1", "one"), _req("R-3", "three"))
    commented = _doc(
        _req("R-1", "one"), _req("R-2", "two", note), _req("R-3", "three")
    )
    local, server = (
        (removed, commented) if removed_is_local else (commented, removed)
    )

    merged = _merge_without_conflict(base, local, server)

    assert merged == removed
    assert "sdoc-comment" not in merged


def test_017_a_change_of_the_text_on_both_sides_is_still_a_conflict() -> None:
    note = _comment("c1", "anna", EARLY, "A remark.")
    base = _doc(_req("R-1", "one"))
    local = _doc(_req("R-1", "one mine", note))
    server = _doc(_req("R-1", "one theirs"))

    regions = merge3(base, local, server)

    assert _get_kinds(regions)[1:] == [CONFLICT]
    assert conflict_indexes(regions) == [1]


def test_018_an_old_comment_changed_on_both_sides_is_still_a_conflict() -> None:
    base = _doc(_req("R-1", "one", "COMMENT: Old remark.\n"))
    local = _doc(_req("R-1", "one", "COMMENT: Old remark, mine.\n"))
    server = _doc(_req("R-1", "one", "COMMENT: Old remark, theirs.\n"))

    regions = merge3(base, local, server)

    assert conflict_indexes(regions) == [1]


def test_019_the_comments_go_before_the_relations() -> None:
    note = _comment("c1", "anna", EARLY, "A remark.")
    relations = "RELATIONS:\n- TYPE: Parent\n  VALUE: R-0\n"
    base = _doc(_req("R-0", "zero"), _req("R-1", "one", relations))
    local = _doc(_req("R-0", "zero"), _req("R-1", "one", note, relations))
    server = _doc(_req("R-0", "zero"), _req("R-1", "one changed", relations))

    merged = _merge_without_conflict(base, local, server)

    assert merged == _doc(
        _req("R-0", "zero"), _req("R-1", "one changed", note, relations)
    )


def test_020_a_node_without_mid_or_uid_merges_its_comments() -> None:
    def node(statement: str, *comments: str) -> str:
        return (
            f"[REQUIREMENT]\nTITLE: T\nSTATEMENT: >>>\n{statement}\n<<<\n"
            + "".join(comments)
            + "\n"
        )

    mine = _comment("c1", "anna", MIDDLE, "Mine.")
    theirs = _comment("c2", "bob", EARLY, "Theirs.")
    base = _doc(node("one"))
    local = _doc(node("one", mine))
    server = _doc(node("one", theirs))

    merged = _merge_without_conflict(base, local, server)

    assert merged == _doc(node("one", theirs, mine))

    # The text changed on one side: the node is a removed and an added one.
    # The comment of the other side has nowhere to go, so a person decides.
    regions = merge3(base, local, _doc(node("one changed")))
    assert len(conflict_indexes(regions)) == 1


@pytest.mark.parametrize("markdown", [False, True])
@pytest.mark.parametrize("moved_is_local", [True, False])
def test_021_a_commented_node_that_was_moved_is_still_a_conflict(
    markdown: bool, moved_is_local: bool
) -> None:
    make_comment, make_req, make_doc = (
        (_md_comment, _md_req, _md_doc) if markdown else (_comment, _req, _doc)
    )
    note = make_comment("c1", "anna", EARLY, "A remark.")
    base, commented, moved = _make_moved_documents(
        make_comment, make_req, make_doc, note
    )
    local, server = (moved, commented) if moved_is_local else (commented, moved)

    regions = merge3(base, local, server, markdown=markdown)

    # The node comes back at the end of the document, without its comment:
    # a person decides, as before the comments were merged.
    assert COMMENTS_MERGED not in _get_kinds(regions)
    assert len(conflict_indexes(regions)) > 0


@pytest.mark.parametrize("markdown", [False, True])
def test_022_a_commented_node_whose_uid_changed_is_still_a_conflict(
    markdown: bool,
) -> None:
    make_comment, make_req, make_doc = (
        (_md_comment, _md_req, _md_doc) if markdown else (_comment, _req, _doc)
    )
    note = make_comment("c1", "anna", EARLY, "A remark.")
    base = make_doc(make_req("R-1", "one"), make_req("R-2", "two"))
    local = make_doc(make_req("R-1", "one"), make_req("R-2", "two", note))
    server = make_doc(make_req("R-1", "one"), make_req("R-20", "two"))

    regions = merge3(base, local, server, markdown=markdown)

    assert COMMENTS_MERGED not in _get_kinds(regions)
    assert len(conflict_indexes(regions)) > 0


def test_023_the_line_after_the_comment_changed_on_a_node_with_relations() -> (
    None
):
    note = _comment("c1", "anna", EARLY, "A remark.")
    relations = "RELATIONS:\n- TYPE: Parent\n  VALUE: R-0\n"

    def node(statement: str, rationale: str, *comments: str) -> str:
        return (
            "[REQUIREMENT]\nUID: R-1\nTITLE: T\n"
            f"STATEMENT: >>>\n{statement}\n<<<\n"
            + "".join(comments)
            + f"RATIONALE: {rationale}\n"
            + relations
            + "\n"
        )

    base = _doc(_req("R-0", "zero"), node("one", "r1"))
    local = _doc(_req("R-0", "zero"), node("one", "r1", note))
    server = _doc(_req("R-0", "zero"), node("one changed", "r2"))

    merged = _merge_without_conflict(base, local, server)

    # The line that followed the comment is gone: the comment goes after the
    # fields and before the relations, where the reader wants it.
    expected = _doc(
        _req("R-0", "zero"),
        "[REQUIREMENT]\nUID: R-1\nTITLE: T\n"
        "STATEMENT: >>>\none changed\n<<<\nRATIONALE: r2\n"
        + note
        + relations
        + "\n",
    )
    assert merged == expected


def test_024_the_line_after_the_comment_is_not_looked_for_in_a_value() -> None:
    note = _comment("c1", "anna", EARLY, "A remark.")

    def node(title: str, *comments: str) -> str:
        return (
            f"[REQUIREMENT]\nUID: R-1\nTITLE: {title}\n"
            "STATEMENT: >>>\nRATIONALE: r1\n<<<\n"
            + "".join(comments)
            + "RATIONALE: r1\n\n"
        )

    base = _doc(node("T"))
    local = _doc(node("T", note))
    server = _doc(node("T changed"))

    merged = _merge_without_conflict(base, local, server)

    assert merged == _doc(node("T changed", note))


def test_025_a_comment_in_a_free_text_is_not_a_comment_of_the_node() -> None:
    example = _comment("ex1", "doc", EARLY, "How to comment.")
    free_text = (
        "[FREETEXT]\nHow to write a comment:\n"
        + example
        + "That is all.\n[/FREETEXT]\n"
    )
    base = "[DOCUMENT]\nTITLE: Spec\n\n" + free_text + "\n"
    block = split_blocks(base)[0]

    split = split_comments(block)

    assert split is not None
    assert split.comments == ()
    assert split.body == block.text
    # Two changes of the free text are a conflict: it holds no comment.
    local = base.replace("That is all.", "That is all, really.")
    server = base.replace("How to write", "How to add")
    regions = merge3(base, local, server)
    assert COMMENTS_MERGED not in _get_kinds(regions)
    assert len(conflict_indexes(regions)) == 1


def test_026_markdown_a_comment_with_a_block_of_code_is_kept_whole() -> None:
    body = "See:\n\n```\n**Note**: x\n```\n\nEnd of my remark."
    note = _md_comment("c1", "anna", EARLY, body)
    base = _md_doc(_md_req("R-1", "one"))
    local = _md_doc(_md_req("R-1", "one", note))
    server = _md_doc(_md_req("R-1", "one changed"))
    block = split_markdown_blocks(local)[1]

    split = split_comments(block, markdown=True)

    assert split is not None
    [part] = split.comments
    assert part.comment.body == body
    merged = _merge_without_conflict(base, local, server, markdown=True)
    assert merged == _md_doc(_md_req("R-1", "one changed", note))


def test_027_markdown_the_line_after_the_comment_changed() -> None:
    note = _md_comment("c1", "anna", EARLY, "A remark.")

    def node(statement: str, rationale: str, *comments: str) -> str:
        return (
            f"## R-1\n\n**UID**: R-1\n\n**Statement**: {statement}\n"
            + "".join(comments)
            + f"\n**Rationale**: {rationale}\n\n"
        )

    base = _md_doc(node("one", "r1"))
    local = _md_doc(node("one", "r1", note))
    server = _md_doc(node("one changed", "r2"))

    merged = _merge_without_conflict(base, local, server, markdown=True)

    # The line that followed the comment is gone: the comment goes last.
    assert merged == _md_doc(
        "## R-1\n\n**UID**: R-1\n\n**Statement**: one changed\n\n"
        "**Rationale**: r2\n" + note + "\n"
    )


def test_028_a_merge_that_does_not_read_back_is_a_conflict() -> None:
    first = _comment("c1", "anna", EARLY, "First.")
    second = _comment("c2", "anna", EARLY, "Second.")
    third = _comment("c3", "bob", MIDDLE, "Third.")
    base = _doc(_req("R-1", "one"), _req("R-2", "two"))
    local = _doc(_req("R-1", "one", first), _req("R-2", "two", second))
    server = _doc(_req("R-1", "one", "BOGUS LINE\n"), _req("R-2", "two", third))

    regions = merge3(base, local, server)

    # The node that does not read is a conflict, the other one is merged.
    assert _get_kinds(regions)[1:] == [CONFLICT, COMMENTS_MERGED]


def test_029_a_merge_that_repeats_an_identity_is_a_conflict() -> None:
    note = _comment("c1", "anna", EARLY, "A remark.")

    def node(uid: str, mid: str, *comments: str) -> str:
        return (
            f"[REQUIREMENT]\nMID: {mid * 32}\nUID: {uid}\nTITLE: T\n"
            "STATEMENT: one\n" + "".join(comments) + "\n"
        )

    header = "[DOCUMENT]\nTITLE: Spec\nOPTIONS:\n  ENABLE_MID: True\n\n"
    base = header + node("R-1", "a") + node("R-2", "b")
    local = header + node("R-1", "a", note) + node("R-2", "b")
    # A colleague gives the first node the UID of the second one.
    server = header + node("R-2", "a") + node("R-2", "b")

    regions = merge3(base, local, server)

    assert COMMENTS_MERGED not in _get_kinds(regions)
    assert len(conflict_indexes(regions)) > 0


def test_030_markdown_two_comments_added_on_both_sides_are_both_kept() -> None:
    mine = _md_comment("c1", "anna", MIDDLE, "Mine.")
    theirs = _md_comment("c2", "bob", EARLY, "Theirs.")
    base = _md_doc(_md_req("R-1", "one"))
    local = _md_doc(_md_req("R-1", "one", mine))
    server = _md_doc(_md_req("R-1", "one", theirs))

    merged = _merge_without_conflict(base, local, server, markdown=True)

    assert merged == _md_doc(_md_req("R-1", "one", theirs, mine))


def test_031_markdown_a_comment_and_a_change_of_the_statement_merge() -> None:
    note = _md_comment("c1", "anna", EARLY, "A remark.")
    base = _md_doc(_md_req("R-1", "one"), _md_req("R-2", "two"))
    local = _md_doc(_md_req("R-1", "one", note), _md_req("R-2", "two"))
    server = _md_doc(_md_req("R-1", "one changed"), _md_req("R-2", "two"))

    merged = _merge_without_conflict(base, local, server, markdown=True)

    assert merged == _md_doc(
        _md_req("R-1", "one changed", note), _md_req("R-2", "two")
    )


def test_032_markdown_a_removed_node_that_got_a_comment_stays_removed() -> None:
    note = _md_comment("c1", "anna", EARLY, "A remark.")
    base = _md_doc(_md_req("R-1", "one"), _md_req("R-2", "two"))
    local = _md_doc(_md_req("R-1", "one"))
    server = _md_doc(_md_req("R-1", "one"), _md_req("R-2", "two", note))

    merged = _merge_without_conflict(base, local, server, markdown=True)

    assert merged == local


@pytest.mark.parametrize("markdown", [False, True])
@pytest.mark.parametrize("renamed_is_local", [True, False])
def test_033_a_commented_node_renamed_and_moved_is_still_a_conflict(
    markdown: bool, renamed_is_local: bool
) -> None:
    make_comment, make_req, make_doc = (
        (_md_comment, _md_req, _md_doc) if markdown else (_comment, _req, _doc)
    )
    note = make_comment("c1", "anna", EARLY, "A remark.")
    base = make_doc(
        make_req("R-1", "one"),
        make_req("R-2", "two"),
        make_req("R-3", "three"),
        make_req("R-4", "four"),
    )
    commented = make_doc(
        make_req("R-1", "one"),
        make_req("R-2", "two", note),
        make_req("R-3", "three"),
        make_req("R-4", "four"),
    )
    renamed = make_doc(
        make_req("R-1", "one"),
        make_req("R-3", "three"),
        make_req("R-4", "four"),
        make_req("R-20", "two"),
    )
    local, server = (
        (renamed, commented) if renamed_is_local else (commented, renamed)
    )

    regions = merge3(base, local, server, markdown=markdown)

    # The node is back at the end under another UID, without its comment:
    # that is not a removal, so a person decides.
    assert COMMENTS_MERGED not in _get_kinds(regions)
    assert len(conflict_indexes(regions)) > 0


@pytest.mark.parametrize("markdown", [False, True])
@pytest.mark.parametrize("changed_is_local", [True, False])
def test_034_a_commented_node_without_uid_changed_and_moved_is_a_conflict(
    markdown: bool, changed_is_local: bool
) -> None:
    if markdown:
        make_comment, make_req, make_doc, make_plain = (
            _md_comment,
            _md_req,
            _md_doc,
            _md_plain,
        )
    else:
        make_comment, make_req, make_doc, make_plain = (
            _comment,
            _req,
            _doc,
            _text,
        )
    note = make_comment("c1", "anna", EARLY, "A remark.")
    base = make_doc(
        make_req("R-1", "one"),
        make_plain("Intro."),
        make_req("R-3", "three"),
        make_req("R-4", "four"),
    )
    commented = make_doc(
        make_req("R-1", "one"),
        make_plain("Intro.", note),
        make_req("R-3", "three"),
        make_req("R-4", "four"),
    )
    changed = make_doc(
        make_req("R-1", "one"),
        make_req("R-3", "three"),
        make_req("R-4", "four"),
        make_plain("Intro, changed."),
    )
    local, server = (
        (changed, commented) if changed_is_local else (commented, changed)
    )

    regions = merge3(base, local, server, markdown=markdown)

    assert COMMENTS_MERGED not in _get_kinds(regions)
    assert len(conflict_indexes(regions)) > 0


@pytest.mark.parametrize("removed_is_local", [True, False])
def test_035_a_removal_with_an_added_node_does_not_drop_the_comment(
    removed_is_local: bool,
) -> None:
    note = _comment("c1", "anna", EARLY, "A remark.")
    base = _doc(_req("R-1", "one"), _req("R-2", "two"), _req("R-3", "three"))
    removed = _doc(_req("R-1", "one"), _req("R-3", "three"), _req("R-5", "new"))
    commented = _doc(
        _req("R-1", "one"), _req("R-2", "two", note), _req("R-3", "three")
    )
    local, server = (
        (removed, commented) if removed_is_local else (commented, removed)
    )

    regions = merge3(base, local, server)

    # The removal of a node by itself drops the comment (test_016). With an
    # added node anywhere, the dropped one may be that node under another
    # key, so the removal is not alone: a person decides.
    assert COMMENTS_MERGED not in _get_kinds(regions)
    assert len(conflict_indexes(regions)) > 0


def test_036_the_comments_of_the_server_keep_their_order() -> None:
    first = _comment("c5", "bob", LATE, "Later date, first in the file.")
    second = _comment("c4", "carl", EARLY, "Earlier date, second.")
    mine = _comment("c9", "anna", MIDDLE, "Mine.")
    base = _doc(_req("R-1", "one"))
    local = _doc(_req("R-1", "one", mine))
    server = _doc(_req("R-1", "one", first, second))

    merged = _merge_without_conflict(base, local, server)

    # The two of the server are not sorted by date and are not moved. Mine
    # goes in by its date, before the first one that is later.
    assert [comment_.id for comment_ in _get_comments(merged)] == [
        "c9",
        "c5",
        "c4",
    ]


@pytest.mark.parametrize("markdown", [False, True])
def test_040_a_commenter_gets_the_text_of_the_server_with_his_comments(
    markdown: bool,
) -> None:
    if markdown:
        make_comment = _md_comment
        make_req = _md_req
        make_doc = _md_doc
    else:
        make_comment = _comment
        make_req = _req
        make_doc = _doc
    note = make_comment("c1", "anna", EARLY, "A remark.")
    base = make_doc(make_req("R-1", "one"))
    local = make_doc(make_req("R-1", "one mine", note))
    server = make_doc(make_req("R-1", "one theirs"))
    regions = merge3(base, local, server, markdown=markdown)
    assert len(conflict_indexes(regions)) == 1

    texts = get_texts_for_commenter(regions, markdown)

    assert texts is not None
    merged = assemble(regions, texts)
    assert merged == make_doc(make_req("R-1", "one theirs", note))
    _read(merged, markdown)


def test_041_a_commenter_with_a_conflict_that_does_not_cut_is_blocked() -> None:
    # The comments of the user cannot be put back: nothing is dropped
    # silently, the answer is None and the update waits.
    twice = _comment("c1", "anna", EARLY, "One.") * 2
    base = _doc(_req("R-1", "one"))
    local = _doc(_req("R-1", "one mine", twice))
    server = _doc(_req("R-1", "one theirs"))
    regions = merge3(base, local, server)

    assert get_texts_for_commenter(regions) is None


def test_042_a_commenter_whose_node_has_no_id_and_changed_is_blocked() -> None:
    note = _comment("c1", "anna", EARLY, "A remark.")
    base = _doc(_text("Intro."))
    local = _doc(_text("Intro.", note))
    server = _doc(_text("Intro, changed."))
    regions = merge3(base, local, server)
    assert len(conflict_indexes(regions)) == 1

    assert get_texts_for_commenter(regions) is None


def test_043_a_commenter_whose_node_was_moved_is_blocked() -> None:
    note = _comment("c1", "anna", EARLY, "A remark.")
    base, commented, moved = _make_moved_documents(_comment, _req, _doc, note)
    regions = merge3(base, commented, moved)
    assert len(conflict_indexes(regions)) > 0

    assert get_texts_for_commenter(regions) is None


def test_044_a_commenter_whose_node_changed_its_uid_is_blocked() -> None:
    note = _comment("c1", "anna", EARLY, "A remark.")
    base = _doc(_req("R-1", "one"), _req("R-2", "two"))
    local = _doc(_req("R-1", "one"), _req("R-2", "two", note))
    server = _doc(_req("R-1", "one"), _req("R-20", "two"))
    regions = merge3(base, local, server)
    assert len(conflict_indexes(regions)) > 0

    assert get_texts_for_commenter(regions) is None


@pytest.mark.parametrize("markdown", [False, True])
def test_045_a_commenter_whose_node_was_renamed_and_moved_is_blocked(
    markdown: bool,
) -> None:
    make_comment, make_req, make_doc = (
        (_md_comment, _md_req, _md_doc) if markdown else (_comment, _req, _doc)
    )
    note = make_comment("c1", "anna", EARLY, "A remark.")
    base = make_doc(
        make_req("R-1", "one"),
        make_req("R-2", "two"),
        make_req("R-3", "three"),
        make_req("R-4", "four"),
    )
    local = make_doc(
        make_req("R-1", "one"),
        make_req("R-2", "two", note),
        make_req("R-3", "three"),
        make_req("R-4", "four"),
    )
    server = make_doc(
        make_req("R-1", "one"),
        make_req("R-3", "three"),
        make_req("R-4", "four"),
        make_req("R-20", "two"),
    )
    regions = merge3(base, local, server, markdown=markdown)
    assert len(conflict_indexes(regions)) > 0

    assert get_texts_for_commenter(regions, markdown) is None


@pytest.mark.parametrize("markdown", [False, True])
def test_046_a_commenter_whose_node_without_uid_was_changed_and_moved_is_blocked(
    markdown: bool,
) -> None:
    make_comment, make_req, make_doc, make_plain = (
        (_md_comment, _md_req, _md_doc, _md_plain)
        if markdown
        else (_comment, _req, _doc, _text)
    )
    note = make_comment("c1", "anna", EARLY, "A remark.")
    base = make_doc(
        make_req("R-1", "one"),
        make_plain("Intro."),
        make_req("R-3", "three"),
        make_req("R-4", "four"),
    )
    local = make_doc(
        make_req("R-1", "one"),
        make_plain("Intro.", note),
        make_req("R-3", "three"),
        make_req("R-4", "four"),
    )
    server = make_doc(
        make_req("R-1", "one"),
        make_req("R-3", "three"),
        make_req("R-4", "four"),
        make_plain("Intro, changed."),
    )
    regions = merge3(base, local, server, markdown=markdown)
    assert len(conflict_indexes(regions)) > 0

    assert get_texts_for_commenter(regions, markdown) is None


@pytest.mark.parametrize("markdown", [False, True])
@pytest.mark.parametrize("removed_is_local", [True, False])
def test_047_a_commented_node_that_another_document_has_is_a_conflict(
    markdown: bool, removed_is_local: bool
) -> None:
    make_comment, make_req, make_doc = (
        (_md_comment, _md_req, _md_doc) if markdown else (_comment, _req, _doc)
    )
    note = make_comment("c1", "anna", EARLY, "A remark.")
    base = make_doc(make_req("R-1", "one"), make_req("R-2", "two"))
    removed = make_doc(make_req("R-1", "one"))
    commented = make_doc(make_req("R-1", "one"), make_req("R-2", "two", note))
    other = make_doc(make_req("B-1", "bee"), make_req("R-2", "two"))
    local, server = (
        (removed, commented) if removed_is_local else (commented, removed)
    )

    regions = merge3(
        base,
        local,
        server,
        markdown=markdown,
        other_identities=list_identities(other, markdown),
    )

    assert COMMENTS_MERGED not in _get_kinds(regions)
    assert len(conflict_indexes(regions)) > 0
    # Without that document the node is removed, as in test_016.
    assert (
        conflict_indexes(merge3(base, local, server, markdown=markdown)) == []
    )


@pytest.mark.parametrize("markdown", [False, True])
def test_048_a_commenter_whose_node_is_in_another_document_is_blocked(
    markdown: bool,
) -> None:
    make_comment, make_req, make_doc = (
        (_md_comment, _md_req, _md_doc) if markdown else (_comment, _req, _doc)
    )
    note = make_comment("c1", "anna", EARLY, "A remark.")
    base = make_doc(make_req("R-1", "one"), make_req("R-2", "two"))
    local = make_doc(make_req("R-1", "one"), make_req("R-2", "two", note))
    server = make_doc(make_req("R-1", "one"))
    other = make_doc(make_req("R-2", "two"))
    identities = list_identities(other, markdown)

    regions = merge3(
        base, local, server, markdown=markdown, other_identities=identities
    )

    assert len(conflict_indexes(regions)) > 0
    assert get_texts_for_commenter(regions, markdown, identities) is None


@pytest.mark.parametrize("markdown", [False, True])
def test_049_the_identities_of_a_document_are_its_nodes_without_the_header(
    markdown: bool,
) -> None:
    make_comment, make_req, make_doc = (
        (_md_comment, _md_req, _md_doc) if markdown else (_comment, _req, _doc)
    )
    note = make_comment("c1", "anna", EARLY, "A remark.")
    plain = _md_plain if markdown else _text

    bare = list_identities(
        make_doc(make_req("R-1", "one"), plain("Intro.")), markdown
    )
    commented = list_identities(
        make_doc(make_req("R-1", "one", note), plain("Intro.", note)), markdown
    )

    assert "header" not in bare
    assert "UID:R-1" in bare
    assert len(bare) == 2
    # A comment does not change the identity of a node that has no UID.
    assert commented == bare


@pytest.mark.parametrize("markdown", [False, True])
def test_050_a_node_without_identity_moved_and_changed_is_taken_for_a_removal(
    markdown: bool,
) -> None:
    # The limit that the docstring of merge3.py states: with no MID and no
    # UID, a node that moved to another document and changed there is not
    # found again, so it is a removal here. The comment of the other side
    # goes with it, without a conflict.
    make_comment, make_req, make_doc, make_plain = (
        (_md_comment, _md_req, _md_doc, _md_plain)
        if markdown
        else (_comment, _req, _doc, _text)
    )
    note = make_comment("c1", "anna", EARLY, "A remark.")
    base = make_doc(make_req("R-1", "one"), make_plain("Opening."))
    local = make_doc(make_req("R-1", "one"), make_plain("Opening.", note))
    server = make_doc(make_req("R-1", "one"))
    other = make_doc(make_plain("Opening, changed."))

    regions = merge3(
        base,
        local,
        server,
        markdown=markdown,
        other_identities=list_identities(other, markdown),
    )

    assert conflict_indexes(regions) == []
    assert "id=c1" not in assemble(regions, {})
    # With the node unchanged in the other document, the region is a conflict.
    unchanged = list_identities(make_doc(make_plain("Opening.")), markdown)
    assert (
        len(
            conflict_indexes(
                merge3(
                    base,
                    local,
                    server,
                    markdown=markdown,
                    other_identities=unchanged,
                )
            )
        )
        > 0
    )
