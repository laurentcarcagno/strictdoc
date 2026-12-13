import re
from dataclasses import dataclass
from typing import Callable, Iterator, List, Optional, Sequence

import pytest

from strictdoc.core.project_config import ProjectConfig
from strictdoc.features.i18n import i18n
from strictdoc.features.roles.comment_guard import (
    FileChange,
    check_comment_only_changes,
    create_comment_guard,
    create_document_reader,
    create_document_rewriter,
    get_refusal_text,
    is_comment_only_role,
)
from strictdoc.features.roles.principal import Principal
from strictdoc.features.roles.roles import (
    ROLE_ADMINISTRATOR,
    ROLE_AUTHOR,
    ROLE_PUBLISHER,
    ROLE_READER,
    ROLE_REVIEWER,
)

USER = "rita"
OTHER = "anna"
# The words of the tool that shares the changes (as in test_project_status).
FORBIDDEN_WORDS = re.compile(
    r"\b(git|gitlab|commit|commits|push|pull|branch|merge|rebase|fatal|remote|"
    r"origin|repository|fetch)\b",
    re.IGNORECASE,
)


@pytest.fixture(name="english", autouse=True)
def fixture_english() -> Iterator[None]:
    i18n.set_language("en")
    yield
    i18n.set_language(i18n.DEFAULT_LANGUAGE)


@dataclass(frozen=True)
class DocumentForm:
    path: str
    is_markdown: bool

    def block(
        self,
        author: str,
        text: str,
        status: str = "open",
        identifier: str = "c1",
        fields: str = "source=web",
    ) -> str:
        header = (
            f"<!-- sdoc-comment id={identifier} author={author} "
            f"date=2026-10-10T17%3A52%3A24Z status={status} {fields} -->"
        )
        if self.is_markdown:
            return f"**Comment**:\n\n{header}\n\n{text}\n"
        return f"COMMENT: >>>\n{header}\n\n{text}\n<<<\n"

    def legacy(self, text: str) -> str:
        if self.is_markdown:
            return f"**Comment**:\n\n{text}\n"
        return f"COMMENT: >>>\n{text}\n<<<\n"

    def node(self, uid: str, statement: str, blocks: Sequence[str] = ()) -> str:
        if self.is_markdown:
            parts = [
                f"## {uid}",
                f"**UID**: {uid}",
                f"**Statement**:\n\n{statement}",
            ]
            parts.extend(block_.rstrip("\n") for block_ in blocks)
            return "\n\n".join(parts) + "\n"
        return (
            f"[REQUIREMENT]\nUID: {uid}\nSTATEMENT: >>>\n{statement}\n<<<\n"
            + "".join(blocks)
        )

    def document(self, nodes: Sequence[str], title: str = "Doc") -> str:
        if self.is_markdown:
            return f"# {title}\n\n" + "\n".join(nodes)
        return f"[DOCUMENT]\nTITLE: {title}\n\n" + "\n".join(nodes)


SDOC = DocumentForm("docs/a.sdoc", False)
MARKDOWN = DocumentForm("docs/a.md", True)
FORMS = [
    pytest.param(SDOC, id="sdoc"),
    pytest.param(MARKDOWN, id="md"),
]


def _change(
    document_format: DocumentForm, old_text: str, new_text: str
) -> List[FileChange]:
    return [
        FileChange(
            document_format.path,
            old_text.encode("utf-8"),
            new_text.encode("utf-8"),
        )
    ]


def _cannot_read(path: str, text: str) -> Optional[str]:
    del path, text
    return None


def _provide_nobody() -> Optional[Principal]:
    return None


def _create_provider(role: Optional[str]) -> Callable[[], Optional[Principal]]:
    def provide() -> Optional[Principal]:
        return Principal(user=USER, role=role)

    return provide


def _refusal(reason: str) -> str:
    return get_refusal_text(reason)


@pytest.mark.parametrize("document_format", FORMS)
def test_001_the_reviewer_adds_changes_and_removes_his_own_comment(
    document_format: DocumentForm,
) -> None:
    form = document_format
    mine = form.block(USER, "Not testable.")
    theirs = form.block(OTHER, "Check it.", identifier="c2")
    other_theirs = form.block(OTHER, "Again.", identifier="c3")
    cases = [
        # The first comment of the node, then one after a comment of another.
        ([form.node("R-1", "S")], [form.node("R-1", "S", [mine])]),
        (
            [form.node("R-1", "S", [theirs])],
            [form.node("R-1", "S", [theirs, mine])],
        ),
        # The text and the status of the comment.
        (
            [form.node("R-1", "S", [mine])],
            [
                form.node(
                    "R-1",
                    "S",
                    [form.block(USER, "Clearer.", status="resolved")],
                )
            ],
        ),
        # The last field of the node, then between two comments of another.
        ([form.node("R-1", "S", [mine])], [form.node("R-1", "S")]),
        (
            [form.node("R-1", "S", [theirs, mine, other_theirs])],
            [form.node("R-1", "S", [theirs, other_theirs])],
        ),
        # The comment goes to another node.
        (
            [form.node("R-1", "S", [mine]), form.node("R-2", "T")],
            [form.node("R-1", "S"), form.node("R-2", "T", [mine])],
        ),
    ]
    for old_nodes_, new_nodes_ in cases:
        changes = _change(
            form, form.document(old_nodes_), form.document(new_nodes_)
        )
        assert check_comment_only_changes(changes, USER) is None, (
            old_nodes_,
            new_nodes_,
        )


@pytest.mark.parametrize("document_format", FORMS)
def test_002_a_comment_of_another_user_is_refused(
    document_format: DocumentForm,
) -> None:
    form = document_format
    theirs = form.block(OTHER, "Check it.", identifier="c2")
    reason = f"The change touches a comment by another user in {form.path}."
    cases = [
        # The text of the comment of another changes.
        (
            [form.node("R-1", "S", [theirs])],
            [
                form.node(
                    "R-1", "S", [form.block(OTHER, "Edited.", identifier="c2")]
                )
            ],
        ),
        # The comment of another is removed.
        ([form.node("R-1", "S", [theirs])], [form.node("R-1", "S")]),
        # A comment is added in the name of another.
        (
            [form.node("R-1", "S")],
            [form.node("R-1", "S", [form.block(OTHER, "Forged.")])],
        ),
        # The author of a comment of another becomes the user.
        (
            [form.node("R-1", "S", [theirs])],
            [
                form.node(
                    "R-1", "S", [form.block(USER, "Check it.", identifier="c2")]
                )
            ],
        ),
    ]
    for old_nodes_, new_nodes_ in cases:
        changes = _change(
            form, form.document(old_nodes_), form.document(new_nodes_)
        )
        assert check_comment_only_changes(changes, USER) == _refusal(reason), (
            old_nodes_,
            new_nodes_,
        )


@pytest.mark.parametrize("document_format", FORMS)
def test_003_text_outside_the_comments_is_refused(
    document_format: DocumentForm,
) -> None:
    form = document_format
    mine = form.block(USER, "Not testable.")
    old_text = form.document(
        [
            form.node("R-1", "The system shall brake.", [mine]),
            form.node("R-2", "The system shall stop."),
        ]
    )
    reason = f"The change touches text outside the comments in {form.path}."
    # What a comment of the user may hold, and that makes one more node, field
    # or title when the document is read.
    if form.is_markdown:
        injections = [
            "x\n**Statement**: injected",
            "x\n\n## Injected",
            "ok\n\nInjected\n--------\n\nThe system shall NOT stop.",
            "ok\n\n  ## Injected\n\nThe system shall NOT stop.",
            "> ## Injected\n\nThe system shall NOT stop.",
            "- ## Injected\n\nThe system shall NOT stop.",
            "1. ## Injected\n\nThe system shall NOT stop.",
        ]
    else:
        injections = [
            "x\n<<<\nSTATEMENT: injected",
            "x\n<<<\n\n[REQUIREMENT]\nUID: R-9\nSTATEMENT: >>>\nNOT stop.",
        ]
    new_texts = [
        # The statement, the title of the document.
        old_text.replace("brake", "halt"),
        old_text.replace("Doc", "Other"),
        # A blank line in the middle of a statement.
        old_text.replace("shall stop.", "shall\n\nstop."),
    ]
    for injection_ in injections:
        new_texts.append(
            form.document(
                [
                    form.node(
                        "R-1",
                        "The system shall brake.",
                        [mine, form.block(USER, injection_, identifier="c9")],
                    ),
                    form.node("R-2", "The system shall stop."),
                ]
            )
        )
    for new_text_ in new_texts:
        changes = _change(form, old_text, new_text_)
        assert check_comment_only_changes(changes, USER) == _refusal(reason), (
            new_text_
        )

    # A comment without a header is text: the reviewer cannot change it.
    legacy_old = form.document(
        [form.node("R-1", "S", [form.legacy("Old remark.")])]
    )
    legacy_new = form.document(
        [form.node("R-1", "S", [form.legacy("New remark.")])]
    )
    assert check_comment_only_changes(
        _change(form, legacy_old, legacy_new), USER
    ) == _refusal(
        f"The change touches a comment by another user in {form.path}."
    )


def test_003b_a_header_made_up_inside_a_statement_is_refused() -> None:
    # The statement of R-1 holds a line that looks like a comment of the user.
    # It is text of the requirement, not a comment.
    form = SDOC
    header = (
        "<!-- sdoc-comment id=c1 author=rita date=2026-10-10T17%3A52%3A24Z "
        "status=open The system shall NOT brake -->"
    )
    old_text = form.document(
        [form.node("R-1", "The system shall brake.\nSecond line.")]
    )
    new_text = old_text.replace(
        "brake.\nSecond line.", f"brake.\nCOMMENT: {header}\nSecond line."
    )
    reason = f"The change touches text outside the comments in {form.path}."

    assert check_comment_only_changes(
        _change(form, old_text, new_text), USER
    ) == _refusal(reason)
    # The same line in the text of the Markdown document.
    markdown = MARKDOWN.document(
        [MARKDOWN.node("R-1", "The system shall brake.\n\nSecond line.")]
    )
    changed = markdown.replace("brake.\n\n", f"brake.\n\n{header}\n\n")
    assert check_comment_only_changes(
        _change(MARKDOWN, markdown, changed), USER
    ) == _refusal(
        f"The change touches text outside the comments in {MARKDOWN.path}."
    )


def test_004_a_new_a_deleted_or_a_moved_file_is_refused() -> None:
    content = SDOC.document([SDOC.node("R-1", "S")]).encode("utf-8")

    assert check_comment_only_changes(
        [FileChange("docs/b.sdoc", None, content)], USER
    ) == _refusal("The file docs/b.sdoc is new.")
    assert check_comment_only_changes(
        [FileChange("docs/b.sdoc", content, None)], USER
    ) == _refusal("The file docs/b.sdoc is deleted.")
    moved = [
        FileChange("docs/a.sdoc", None, content),
        FileChange("docs/old.sdoc", content, None),
    ]
    expected = _refusal("The file docs/old.sdoc is moved to docs/a.sdoc.")
    assert check_comment_only_changes(moved, USER) == expected
    assert check_comment_only_changes(list(reversed(moved)), USER) == expected


def test_005_a_file_that_is_not_a_document_or_not_text_is_refused() -> None:
    for path_ in ("docs/_assets/a.png", "strictdoc_config.py", "docs/a.sgra"):
        changes = [FileChange(path_, b"a", b"b")]
        assert check_comment_only_changes(changes, USER) == _refusal(
            f"The file {path_} is not a document."
        )
    text = SDOC.document([SDOC.node("R-1", "S")]).encode("utf-8")
    for content_ in (text + b"\0", text + b"\xff\xfe"):
        for changes_ in (
            [FileChange("a.sdoc", text, content_)],
            [FileChange("a.sdoc", content_, text)],
        ):
            assert check_comment_only_changes(changes_, USER) == _refusal(
                "The file a.sdoc is not a text file."
            )


@pytest.mark.parametrize("document_format", FORMS)
def test_006_a_comment_that_does_not_end_is_refused(
    document_format: DocumentForm,
) -> None:
    form = document_format
    old_text = form.document([form.node("R-1", "S")])
    reason = f"A comment in {form.path} does not end."
    header = "<!-- sdoc-comment id=x author=rita"
    if form.is_markdown:
        endless = [
            old_text + f"\n**Comment**: {header}\n",
            old_text + f"\n**Comment**:\n\n{header}\n\ntext\n",
        ]
    else:
        endless = [
            old_text + f"COMMENT: {header}\n",
            old_text + f"COMMENT: >>>\n{header}\n\ntext\n<<<\n",
        ]
    for new_text_ in endless:
        assert check_comment_only_changes(
            _change(form, old_text, new_text_), USER
        ) == _refusal(reason), new_text_
    # The same on the side of the previous text.
    for old_endless_ in endless:
        assert check_comment_only_changes(
            _change(form, old_endless_, old_text), USER
        ) == _refusal(reason), old_endless_


def test_006b_a_block_without_its_end_cannot_be_read() -> None:
    form = SDOC
    old_text = form.document([form.node("R-1", "S")])
    header = (
        "<!-- sdoc-comment id=x author=rita date=2026-10-10T17%3A52%3A24Z "
        "status=open -->"
    )
    endless = old_text + f"COMMENT: >>>\n{header}\n\ntext\n"

    # A new text that the reader refuses has nothing to compare.
    assert check_comment_only_changes(
        _change(form, old_text, endless), USER
    ) == _refusal(
        f"The change touches text outside the comments in {form.path}."
    )
    # A previous text that the reader refuses cannot be the base.
    assert check_comment_only_changes(
        _change(form, endless, old_text), USER
    ) == _refusal(f"The previous version of {form.path} cannot be read.")


@pytest.mark.parametrize("document_format", FORMS)
def test_007_no_change_and_an_unchanged_file_are_accepted(
    document_format: DocumentForm,
) -> None:
    text = document_format.document([document_format.node("R-1", "S")])

    assert check_comment_only_changes([], USER) is None
    assert (
        check_comment_only_changes(_change(document_format, text, text), USER)
        is None
    )
    for path_ in ("docs/_assets/a.png", "strictdoc_config.py"):
        assert (
            check_comment_only_changes([FileChange(path_, b"a", b"a")], USER)
            is None
        )


def test_008_the_one_line_forms_and_crlf_are_read() -> None:
    header = (
        "<!-- sdoc-comment id=c1 author=rita date=2026-10-10T17%3A52%3A24Z "
        "status=open -->"
    )
    sdoc_old = SDOC.document([SDOC.node("R-1", "S")])
    sdoc_new = SDOC.document([SDOC.node("R-1", "S", [f"COMMENT: {header}\n"])])
    markdown_old = MARKDOWN.document([MARKDOWN.node("R-1", "S")])
    markdown_new = MARKDOWN.document(
        [MARKDOWN.node("R-1", "S", [f"**Comment**: {header}\n"])]
    )
    assert (
        check_comment_only_changes(_change(SDOC, sdoc_old, sdoc_new), USER)
        is None
    )
    assert (
        check_comment_only_changes(
            _change(MARKDOWN, markdown_old, markdown_new), USER
        )
        is None
    )

    for document_format_, old_text_, block_ in (
        (SDOC, sdoc_old, SDOC.block(USER, "Not testable.")),
        (MARKDOWN, markdown_old, MARKDOWN.block(USER, "Not testable.")),
    ):
        new_text = document_format_.document(
            [document_format_.node("R-1", "S", [block_])]
        )
        changes = _change(
            document_format_,
            old_text_.replace("\n", "\r\n"),
            new_text.replace("\n", "\r\n"),
        )
        assert check_comment_only_changes(changes, USER) is None


@pytest.mark.parametrize("document_format", FORMS)
def test_009_the_guard_follows_the_role(document_format: DocumentForm) -> None:
    old_text = document_format.document(
        [document_format.node("R-1", "The system shall brake.")]
    )
    new_text = old_text.replace("brake", "stop")
    changes = _change(document_format, old_text, new_text)
    expected_refusal = _refusal(
        f"The change touches text outside the comments in "
        f"{document_format.path}."
    )
    table = {
        None: False,
        ROLE_READER: True,
        ROLE_REVIEWER: True,
        ROLE_AUTHOR: False,
        ROLE_PUBLISHER: False,
        ROLE_ADMINISTRATOR: False,
    }

    for role_, is_limited_ in table.items():
        assert is_comment_only_role(role_) is is_limited_
        guard = create_comment_guard(_create_provider(role_))
        assert guard(changes) == (expected_refusal if is_limited_ else None)

    # Nobody is signed in: the commit has no author and is refused elsewhere.
    assert create_comment_guard(_provide_nobody)(changes) is None


def test_010_the_texts_are_translated_and_name_no_tool() -> None:
    form = SDOC
    mine = form.block(USER, "Mine.")
    theirs = form.block(OTHER, "Theirs.")
    old_text = form.document(
        [form.node("R-1", "The system shall brake.", [theirs])]
    )
    content = old_text.encode("utf-8")
    unreadable_changes = _change(
        form,
        old_text,
        form.document(
            [form.node("R-1", "The system shall brake.", [theirs, mine])]
        ),
    )
    scenarios = {
        "new": lambda: check_comment_only_changes(
            [FileChange("a.sdoc", None, content)], USER
        ),
        "deleted": lambda: check_comment_only_changes(
            [FileChange("a.sdoc", content, None)], USER
        ),
        "moved": lambda: check_comment_only_changes(
            [
                FileChange("a.sdoc", None, content),
                FileChange("b.sdoc", content, None),
            ],
            USER,
        ),
        "not a document": lambda: check_comment_only_changes(
            [FileChange("a.png", b"a", b"b")], USER
        ),
        "not text": lambda: check_comment_only_changes(
            [FileChange("a.sdoc", content, b"\0")], USER
        ),
        "does not end": lambda: check_comment_only_changes(
            _change(
                form, old_text, old_text + "COMMENT: >>>\n<!-- sdoc-comment"
            ),
            USER,
        ),
        "other user": lambda: check_comment_only_changes(
            _change(
                form,
                old_text,
                form.document([form.node("R-1", "The system shall brake.")]),
            ),
            USER,
        ),
        "header field": lambda: check_comment_only_changes(
            _change(
                form,
                old_text,
                form.document(
                    [
                        form.node(
                            "R-1",
                            "The system shall brake.",
                            [
                                theirs,
                                form.block(USER, "x", fields="source=llm"),
                            ],
                        )
                    ]
                ),
            ),
            USER,
        ),
        "outside": lambda: check_comment_only_changes(
            _change(form, old_text, old_text.replace("brake", "stop")), USER
        ),
        "unreadable": lambda: check_comment_only_changes(
            unreadable_changes, USER, rewriter=_cannot_read
        ),
    }

    english = {}
    for language_ in ("en", "fr"):
        i18n.set_language(language_)
        for name_, scenario_ in scenarios.items():
            text = scenario_()
            assert text is not None and text != "", name_
            assert FORBIDDEN_WORDS.search(text) is None, text
            if language_ == "en":
                english[name_] = text
            else:
                assert text != english[name_], name_
                assert text.startswith("Votre dernière modification")
                assert "a.sdoc" in text or "a.png" in text
    assert len(set(english.values())) == len(scenarios), english


def test_011_the_previous_text_is_written_again_before_the_comparison() -> None:
    form = SDOC
    mine = form.block(USER, "Not testable.")

    # What the writer does to a value that it wraps.
    def rewriter(path: str, text: str) -> Optional[str]:
        del path
        return text.replace("a long line", "a long\nline")

    raw = form.document([form.node("R-1", "S a long line")])
    saved = form.document([form.node("R-1", "S a long\nline", [mine])])
    changes = _change(form, raw, saved)

    # The comparison with the text as it is refuses what the writer changes.
    reason = f"The change touches text outside the comments in {form.path}."
    assert check_comment_only_changes(changes, USER) == _refusal(reason)
    assert check_comment_only_changes(changes, USER, rewriter=rewriter) is None
    # A second change in the same save is still seen.
    other = saved.replace("TITLE: Doc", "TITLE: Other")
    assert check_comment_only_changes(
        _change(form, raw, other), USER, rewriter=rewriter
    ) == _refusal(reason)
    # A previous text that cannot be rewritten.
    assert check_comment_only_changes(
        changes, USER, rewriter=_cannot_read
    ) == _refusal(f"The previous version of {form.path} cannot be read.")


def test_012_the_real_writer_and_the_real_reader_accept_a_raw_document() -> (
    None
):
    form = SDOC
    mine = form.block(USER, "Not testable.")
    raw = (
        "[DOCUMENT]\nTITLE: Doc\nOPTIONS:\n  ENABLE_MID: True\n\n"
        "[REQUIREMENT]\nUID: R-1\nSTATEMENT: S\n\n"
        "[REQUIREMENT]\nUID: R-2\nSTATEMENT: T\n"
    )
    configuration = ProjectConfig.default_config()
    reader = create_document_reader(configuration, "/nowhere")
    rewriter = create_document_rewriter(configuration, "/nowhere")
    # What the application saves: a MID for the document and each node, the
    # statement in the form of several lines, and the comment.
    saved = (
        "[DOCUMENT]\nMID: " + "a" * 32 + "\nTITLE: Doc\nOPTIONS:\n"
        "  ENABLE_MID: True\n\n"
        "[REQUIREMENT]\nMID: " + "b" * 32 + "\nUID: R-1\n"
        "STATEMENT: >>>\nS\n<<<\n" + mine + "\n"
        "[REQUIREMENT]\nMID: " + "c" * 32 + "\nUID: R-2\nSTATEMENT: T\n"
    )

    assert (
        check_comment_only_changes(
            _change(form, raw, saved), USER, reader, rewriter
        )
        is None
    )
    # A statement that changed in the same save is seen.
    assert check_comment_only_changes(
        _change(form, raw, saved.replace("STATEMENT: T", "STATEMENT: U")),
        USER,
        reader,
        rewriter,
    ) == _refusal(
        f"The change touches text outside the comments in {form.path}."
    )


def test_013_the_two_forms_of_a_field_of_one_line_count_as_equal() -> None:
    form = SDOC
    block = form.block(USER, "Not testable.")
    one_line = (
        "[DOCUMENT]\nTITLE: Doc\n\n[REQUIREMENT]\nUID: R-1\n"
        "STATEMENT: The system shall brake.\n"
    )
    saved = (
        "[DOCUMENT]\nTITLE: Doc\n\n[REQUIREMENT]\nUID: R-1\n"
        "STATEMENT: >>>\nThe system shall brake.\n<<<\n" + block
    )
    reason = f"The change touches text outside the comments in {form.path}."

    assert (
        check_comment_only_changes(_change(form, one_line, saved), USER) is None
    )
    assert check_comment_only_changes(
        _change(form, one_line, saved.replace("brake", "stop")), USER
    ) == _refusal(reason)

    # A field of one line that is read from the value of another field: the
    # forms are not the same text, and R-2 would be lost in the statement.
    absorbing_old = (
        "[DOCUMENT]\nTITLE: Doc\n\n[REQUIREMENT]\nUID: R-1\n"
        "STATEMENT: >>>\nIntro\nNOTE: >>>\nv\n<<<\n\n"
        "[REQUIREMENT]\nUID: R-2\nSTATEMENT: >>>\nS2\n<<<\n"
    )
    absorbing_new = absorbing_old.replace("NOTE: >>>\nv\n<<<\n", "NOTE: v\n")
    assert check_comment_only_changes(
        _change(form, absorbing_old, absorbing_new), USER
    ) == _refusal(reason)


def test_014_the_names_of_the_fields_of_the_grammar_are_read() -> None:
    form = SDOC
    block = form.block(USER, "Not testable.")
    grammar = (
        "[DOCUMENT]\nTITLE: Doc\n\n[GRAMMAR]\nELEMENTS:\n"
        "- TAG: REQUIREMENT\n  FIELDS:\n"
        "  - TITLE: UID\n    TYPE: String\n    REQUIRED: True\n"
        "  - TITLE: REQ-TYPE\n    TYPE: String\n    REQUIRED: False\n"
        "  - TITLE: FIELD2\n    TYPE: String\n    REQUIRED: False\n"
        "  - TITLE: STATEMENT\n    TYPE: String\n    REQUIRED: True\n"
        "  - TITLE: COMMENT\n    TYPE: String\n    REQUIRED: False\n\n"
    )
    old_text = (
        grammar + "[REQUIREMENT]\nUID: R-1\nREQ-TYPE: Functional\nFIELD2: >>>\n"
        "Two\n<<<\nSTATEMENT: S\n"
    )
    reason = f"The change touches text outside the comments in {form.path}."

    # Only a comment is added: the fields with such names are the same.
    assert (
        check_comment_only_changes(
            _change(form, old_text, old_text + block), USER
        )
        is None
    )
    # The value of one of them changes.
    assert check_comment_only_changes(
        _change(
            form,
            old_text,
            (old_text + block).replace("Functional", "Other"),
        ),
        USER,
    ) == _refusal(reason)


def test_015_a_new_mid_must_be_new_and_unique() -> None:
    form = SDOC
    mine = form.block(USER, "Not testable.")
    document_mid = "d" * 32
    first_mid = "e" * 32

    def build(
        first: str, second: str, document: str = document_mid, comment: str = ""
    ) -> str:
        first_line = f"MID: {first}\n" if first != "" else ""
        second_line = f"MID: {second}\n" if second != "" else ""
        return (
            f"[DOCUMENT]\nMID: {document}\nTITLE: Doc\nOPTIONS:\n"
            "  ENABLE_MID: True\n\n"
            f"[REQUIREMENT]\n{first_line}UID: R-1\nSTATEMENT: S\n{comment}\n"
            f"[REQUIREMENT]\n{second_line}UID: R-2\nSTATEMENT: T\n"
        )

    reason = f"The change touches text outside the comments in {form.path}."
    refused = _refusal(reason)
    kept = build(first_mid, "", comment=mine)

    # A node that had no MID gets a new one: accepted, as the application does.
    assert (
        check_comment_only_changes(
            _change(form, kept, build(first_mid, "f" * 32, comment=mine)), USER
        )
        is None
    )
    # The MID that the user chooses is the one of another node, of the
    # document, or the same on two nodes: refused.
    for second_ in (first_mid, document_mid):
        assert (
            check_comment_only_changes(
                _change(form, kept, build(first_mid, second_, comment=mine)),
                USER,
            )
            == refused
        ), second_
    # The MID of a node that had one cannot change, nor go.
    for changed_ in (build("a" * 32, "", comment=mine), build("", "")):
        assert (
            check_comment_only_changes(_change(form, kept, changed_), USER)
            == refused
        )
    # Two nodes that get the same new MID.
    twice = build("", "")
    assert (
        check_comment_only_changes(
            _change(form, twice, build("9" * 32, "9" * 32, comment=mine)),
            USER,
        )
        == refused
    )
    # A new MID that another node of the document had before.
    assert (
        check_comment_only_changes(
            _change(
                form,
                build(first_mid, ""),
                build("1" * 32, first_mid, comment=mine),
            ),
            USER,
        )
        == refused
    )


@pytest.mark.parametrize("document_format", FORMS)
def test_016_a_header_field_of_a_draft_is_refused_on_his_comment(
    document_format: DocumentForm,
) -> None:
    form = document_format
    old_text = form.document([form.node("R-1", "S")])
    reason = (
        f"Your comment in {form.path} has a header field that is not "
        "allowed: %s."
    )
    drafted = [
        ("source=llm", "source"),
        ("source=web accepted_by=rita", "accepted_by"),
        ("source=web model=m provider=p", "model"),
        ("source=web prompt=why", "prompt"),
        ("source=web other=1", "other"),
        ("source=word", "source"),
        ("", None),
    ]
    for fields_, key_ in drafted:
        new_text = form.document(
            [form.node("R-1", "S", [form.block(USER, "Mine.", fields=fields_)])]
        )
        text = check_comment_only_changes(
            _change(form, old_text, new_text), USER
        )
        if key_ is None:
            assert text is None
        else:
            assert text == _refusal(reason % key_), fields_


@pytest.mark.parametrize("document_format", FORMS)
def test_017_a_person_comment_a_reply_and_a_resolution_are_accepted(
    document_format: DocumentForm,
) -> None:
    form = document_format
    theirs = form.block(OTHER, "Check it.", identifier="c2")
    anchored = form.block(
        USER,
        "Reply.",
        identifier="c3",
        fields="source=web anchor=the%20system anchor_n=0",
    )
    resolved = form.block(
        USER,
        "Reply.",
        status="resolved",
        identifier="c3",
        fields="source=web resolved_by=rita resolved_on=2026-10-11T08%3A00%3A00Z",
    )
    steps = [
        [form.node("R-1", "S", [theirs])],
        [form.node("R-1", "S", [theirs, anchored])],
        [form.node("R-1", "S", [theirs, resolved])],
    ]
    for before_, after_ in zip(steps, steps[1:]):
        changes = _change(form, form.document(before_), form.document(after_))
        assert check_comment_only_changes(changes, USER) is None, after_


@pytest.mark.parametrize("document_format", FORMS)
def test_018_a_draft_field_that_was_there_may_stay_but_not_change(
    document_format: DocumentForm,
) -> None:
    form = document_format
    drafted = form.block(USER, "Draft.", fields="source=llm accepted_by=rita")
    edited = form.block(USER, "Edited.", fields="source=llm accepted_by=rita")
    changed = form.block(USER, "Edited.", fields="source=llm accepted_by=anna")
    old_text = form.document([form.node("R-1", "S", [drafted])])
    kept = _change(
        form, old_text, form.document([form.node("R-1", "S", [edited])])
    )
    assert check_comment_only_changes(kept, USER) is None
    altered = _change(
        form, old_text, form.document([form.node("R-1", "S", [changed])])
    )
    assert check_comment_only_changes(altered, USER) == _refusal(
        f"Your comment in {form.path} has a header field that is not "
        "allowed: accepted_by."
    )


@pytest.mark.parametrize("document_format", FORMS)
def test_019_a_draft_field_does_not_pass_to_another_comment(
    document_format: DocumentForm,
) -> None:
    form = document_format
    draft_fields = "source=llm accepted_by=rita"
    first_draft = form.block(USER, "One.", identifier="c1", fields=draft_fields)
    first_plain = form.block(USER, "One.", identifier="c1")
    second_draft = form.block(
        USER, "Two.", identifier="c2", fields=draft_fields
    )
    second_plain = form.block(USER, "Two.", identifier="c2")
    reason = _refusal(
        f"Your comment in {form.path} has a header field that is not "
        "allowed: source."
    )

    def nodes(first: str, second: str, same_node: bool) -> List[str]:
        if same_node:
            return [form.node("R-1", "S", [first, second])]
        return [form.node("R-1", "S", [first]), form.node("R-2", "T", [second])]

    for same_node_ in (True, False):
        old_text = form.document(nodes(first_draft, second_plain, same_node_))
        # The draft field goes from the first comment to the second one.
        moved = form.document(nodes(first_plain, second_draft, same_node_))
        assert (
            check_comment_only_changes(_change(form, old_text, moved), USER)
            == reason
        ), same_node_
        # The first comment keeps its field, the second is edited: accepted.
        edited = form.document(
            nodes(
                first_draft,
                form.block(USER, "Edited.", identifier="c2"),
                same_node_,
            )
        )
        assert (
            check_comment_only_changes(_change(form, old_text, edited), USER)
            is None
        ), same_node_
    # The first comment goes, a new one takes its field: refused.
    old_text = form.document(
        [form.node("R-1", "S", [first_draft, second_plain])]
    )
    replaced = form.document([form.node("R-1", "S", [second_draft])])
    assert (
        check_comment_only_changes(_change(form, old_text, replaced), USER)
        == reason
    )
