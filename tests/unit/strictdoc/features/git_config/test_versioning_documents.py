import subprocess
from typing import List, Optional

import pytest

from strictdoc.features.git_config.versioning import (
    REASON_CHARACTERS,
    REASON_MISSING,
    InvalidDocumentPrefix,
    InvalidVersionTag,
    NoMajorVersionToTag,
    document_prefix,
    document_tag,
    edition_of,
    latest_valid_tag,
    next_intermediate_tag,
    next_major_tag,
    prefix_conflict,
    sorted_version_tags,
    split_document_tag,
)

ACCEPTED_PREFIXES = ["HERMES-SRS", "doc_1", "A.B", "a"]


@pytest.mark.parametrize("uid", ACCEPTED_PREFIXES)
def test_01_the_prefix_is_the_uid(uid: str) -> None:
    assert document_prefix(uid) == uid


@pytest.mark.parametrize("uid", [None, ""])
def test_02_a_document_without_uid_has_no_prefix(uid: Optional[str]) -> None:
    with pytest.raises(InvalidDocumentPrefix) as error:
        document_prefix(uid)

    assert error.value.reason == REASON_MISSING


@pytest.mark.parametrize(
    "uid",
    ["SYS:REQ", "A B", "A/B", "Ré", ".A", "-A", "A..B", "A.", "A.lock", "A(1)"],
)
def test_03_a_uid_that_a_tag_cannot_hold_is_refused(uid: str) -> None:
    with pytest.raises(InvalidDocumentPrefix) as error:
        document_prefix(uid)

    assert error.value.reason == REASON_CHARACTERS


@pytest.mark.parametrize("prefix", ACCEPTED_PREFIXES)
def test_04_the_accepted_prefixes_are_git_tag_names(prefix: str) -> None:
    result = subprocess.run(
        ["git", "check-ref-format", f"refs/tags/{prefix}/A1"],
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0


def test_05_a_document_tag_is_split_in_prefix_and_edition() -> None:
    parts = split_document_tag("HERMES-SRS/B1")

    assert parts is not None
    assert parts[0] == "HERMES-SRS"
    assert (parts[1].letters, parts[1].number) == ("B", 1)
    for tag_ in ("B1", "A/B/C1", "DOC/b1", "DOC/", "/A1"):
        assert split_document_tag(tag_) is None


def test_06_a_document_tag_is_built_from_prefix_and_edition() -> None:
    assert document_tag("DOC", "A1") == "DOC/A1"
    with pytest.raises(InvalidVersionTag):
        document_tag("DOC", "a1")
    with pytest.raises(InvalidDocumentPrefix):
        document_tag("A/B", "A1")


def test_07_a_document_follows_the_rules_A1_A_B1() -> None:
    assert next_intermediate_tag([], prefix="DOC") == "DOC/A1"
    with pytest.raises(NoMajorVersionToTag):
        next_major_tag([], prefix="DOC")
    tags: List[str] = ["DOC/A1"]
    assert next_intermediate_tag(tags, prefix="DOC") == "DOC/A2"
    tags.append("DOC/A2")
    assert next_major_tag(tags, prefix="DOC") == "DOC/A"
    tags.append("DOC/A")
    with pytest.raises(NoMajorVersionToTag):
        next_major_tag(tags, prefix="DOC")
    assert next_intermediate_tag(tags, prefix="DOC") == "DOC/B1"
    tags.append("DOC/B1")
    assert next_intermediate_tag(tags, prefix="DOC") == "DOC/B2"
    assert next_major_tag(tags, prefix="DOC") == "DOC/B"
    assert latest_valid_tag(tags, prefix="DOC") == "DOC/B1"
    assert next_intermediate_tag(["DOC/Z"], prefix="DOC") == "DOC/ZA1"
    assert next_intermediate_tag(["DOC/ZZ"], prefix="DOC") == "DOC/ZZA1"
    assert latest_valid_tag([], prefix="DOC") == ""


def test_08_a_document_ignores_the_others_and_the_project_tags() -> None:
    tags = ["A1", "A", "C", "DOC/A1", "A/A1", "A1/A2", "doc/B1"]

    assert next_intermediate_tag(tags, prefix="DOC") == "DOC/A2"
    assert next_intermediate_tag(tags, prefix="A") == "A/A2"
    assert next_intermediate_tag(tags, prefix="A1") == "A1/A3"
    assert next_intermediate_tag(tags) == "D1"
    assert latest_valid_tag(tags) == "C"
    assert latest_valid_tag(tags, prefix="DOC") == "DOC/A1"


def test_09_the_project_functions_do_not_see_document_tags() -> None:
    assert sorted_version_tags(["A1", "DOC/A2", "A"]) == ["A1", "A"]
    with pytest.raises(NoMajorVersionToTag):
        next_major_tag(["DOC/A1"])
    assert next_intermediate_tag(["DOC/B1"]) == "A1"


def test_10_the_editions_of_a_document_are_sorted() -> None:
    tags = ["DOC/B1", "OTHER/A1", "DOC/A", "A1", "DOC/A2", "DOC/A1", "DOC/ZA1"]

    assert sorted_version_tags(tags, prefix="DOC") == [
        "DOC/A1",
        "DOC/A2",
        "DOC/A",
        "DOC/B1",
        "DOC/ZA1",
    ]
    assert sorted_version_tags(tags, reverse=True, prefix="DOC") == [
        "DOC/ZA1",
        "DOC/B1",
        "DOC/A",
        "DOC/A2",
        "DOC/A1",
    ]


def test_11_a_prefix_in_conflict_is_reported() -> None:
    assert prefix_conflict("SRS", ["SRS"]) == "SRS"
    assert prefix_conflict("DOC", ["Doc/A1"]) == "Doc/A1"
    assert prefix_conflict("DOC", ["doc"]) == "doc"
    assert prefix_conflict("DOC", ["DOC/A1", "DOC1/A1", "A1"]) is None


def test_12_the_edition_of_a_tag() -> None:
    assert edition_of("DOC/B1") == "B1"
    assert edition_of("B1") == "B1"
    with pytest.raises(InvalidVersionTag):
        edition_of("nope")
