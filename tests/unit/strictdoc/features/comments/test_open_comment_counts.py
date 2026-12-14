"""
The number of open comments of each document, for the project tree.
"""

from typing import Dict, List, Optional

import pytest

from strictdoc.backend.markdown.reader import SDMarkdownReader
from strictdoc.backend.sdoc.models.document import SDocDocument
from strictdoc.backend.sdoc.reader import SDReader
from strictdoc.features.comments import counts as counts_module
from strictdoc.features.comments.counts import (
    FileStamp,
    OpenCommentCounts,
    open_comments_label,
)
from strictdoc.features.comments.model import (
    STATUS_RESOLVED,
    Comment,
    format_comment,
)
from strictdoc.features.i18n.languages import set_language
from tests.unit.helpers.fake_document_meta import create_fake_document_meta

OPEN_COMMENT = Comment(
    body="Why?", id="c0000001", author="rita", date="2026-12-14T10:00:00Z"
)
RESOLVED_COMMENT = Comment(
    body="Done.",
    id="c0000002",
    author="rita",
    date="2026-12-14T10:00:00Z",
    status=STATUS_RESOLVED,
    resolved_by="anna",
    resolved_on="2026-12-14T11:00:00Z",
)
PATH = "/tmp/root_folder/fake_doc.sdoc"
LEGACY_COMMENT = "An old remark without header."


def _sdoc(*node_comments: List[str], mid: str = "d1") -> str:
    text = (
        f"[DOCUMENT]\nMID: {mid}\nTITLE: Spec\nOPTIONS:\n  ENABLE_MID: True\n"
    )
    for index_, values_ in enumerate(node_comments):
        text += f"\n[REQUIREMENT]\nMID: n{index_}\nSTATEMENT: Shall.\n"
        for value_ in values_:
            text += f"COMMENT: >>>\n{value_}\n<<<\n"
    return text


def _read(text: str, path: str = PATH) -> SDocDocument:
    document = SDReader.read(text, file_path=path)
    document.meta = create_fake_document_meta()
    return document


def _three_comments() -> List[List[str]]:
    return [
        [format_comment(OPEN_COMMENT), LEGACY_COMMENT],
        [format_comment(RESOLVED_COMMENT)],
    ]


def _counter(
    stamps: Dict[str, FileStamp], monkeypatch: pytest.MonkeyPatch
) -> OpenCommentCounts:
    calls: List[int] = []
    original = counts_module.count_open_comments

    def counting(document: SDocDocument) -> int:
        calls.append(1)
        return original(document)

    monkeypatch.setattr(counts_module, "count_open_comments", counting)

    def stamp(document: SDocDocument) -> Optional[FileStamp]:
        assert document.meta is not None
        return stamps.get(document.meta.input_doc_full_path)

    counter = OpenCommentCounts(stamp)
    counter.calls = calls  # type: ignore[attr-defined]
    return counter


def test_001_open_and_legacy_comments_count_and_resolved_ones_do_not() -> None:
    document = _read(_sdoc(*_three_comments()))
    assert OpenCommentCounts().counts([document]) == {"d1": 2}


def test_002_a_markdown_document_counts_its_comments_the_same_way() -> None:
    text = "# Spec\n\n## First\n\n**UID**: R-1\n\n**Statement**: Shall.\n\n"
    for value_ in (
        format_comment(OPEN_COMMENT),
        LEGACY_COMMENT,
        format_comment(RESOLVED_COMMENT),
    ):
        text += f"**Comment**: {value_}\n\n"
    document = SDMarkdownReader().read(text, file_path="/tmp/spec.md")
    assert OpenCommentCounts().counts([document]) == {
        document.reserved_mid.get_string_value(): 2
    }


def test_003_a_document_without_open_comments_is_left_out() -> None:
    without = _read(_sdoc([]), "/tmp/a.sdoc")
    resolved = _read(
        _sdoc([format_comment(RESOLVED_COMMENT)], mid="d2"), "/tmp/b.sdoc"
    )
    assert OpenCommentCounts().counts([without, resolved]) == {}


def test_004_an_unchanged_document_is_not_counted_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    document = _read(_sdoc(*_three_comments()))
    counter = _counter({PATH: (PATH, 1, 10)}, monkeypatch)
    assert counter.counts([document]) == {"d1": 2}
    assert counter.counts([document]) == {"d1": 2}
    assert len(counter.calls) == 1  # type: ignore[attr-defined]


def test_005_a_changed_file_is_counted_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    document = _read(_sdoc(*_three_comments()))
    stamps = {PATH: (PATH, 1, 10)}
    counter = _counter(stamps, monkeypatch)
    counter.counts([document])
    stamps[PATH] = (PATH, 2, 10)
    counter.counts([document])
    assert len(counter.calls) == 2  # type: ignore[attr-defined]


def test_006_a_new_document_object_is_counted_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    stamps = {PATH: (PATH, 1, 10)}
    counter = _counter(stamps, monkeypatch)
    assert counter.counts([_read(_sdoc(*_three_comments()))]) == {"d1": 2}
    reread = _read(_sdoc([format_comment(OPEN_COMMENT)]))
    assert counter.counts([reread]) == {"d1": 1}
    assert len(counter.calls) == 2  # type: ignore[attr-defined]


def test_007_a_forgotten_document_is_counted_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    document = _read(_sdoc(*_three_comments()))
    counter = _counter({PATH: (PATH, 1, 10)}, monkeypatch)
    counter.counts([document])
    counter.forget(document)
    counter.counts([document])
    assert len(counter.calls) == 2  # type: ignore[attr-defined]


def test_008_a_document_without_a_file_is_counted_at_each_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    document = _read(_sdoc(*_three_comments()))
    counter = _counter({}, monkeypatch)
    counter.counts([document])
    counter.counts([document])
    assert len(counter.calls) == 2  # type: ignore[attr-defined]


def test_009_the_label_follows_the_language_and_the_plural() -> None:
    try:
        set_language("en")
        assert open_comments_label(1) == "1 open comment"
        assert open_comments_label(2) == "2 open comments"
        set_language("fr")
        assert open_comments_label(1) == "1 commentaire ouvert"
        assert open_comments_label(2) == "2 commentaires ouverts"
    finally:
        set_language("en")
