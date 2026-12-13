import json

from strictdoc.backend.sdoc.models.document import SDocDocument
from strictdoc.features.projects.store import ProjectStore
from strictdoc.features.reviewers.reviewers import (
    can_comment,
    document_reviewers,
    parse_reviewers,
    set_document_reviewers,
    set_metadata,
    unknown_reviewers,
)


def test_001_the_store_keeps_the_projects_and_leaves_old_members_alone(
    tmp_path,
):
    path = tmp_path / "state" / "projects.json"
    store = ProjectStore(str(path))
    assert store.projects() == {} and store.stored_member_count() == 0
    assert not hasattr(store, "set_member")
    assert not hasattr(store, "role_of")

    store.add_project("x", "The X", "ann", "2026-01-01T00:00:00+00:00")
    assert ProjectStore(str(path)).projects()["x"]["title"] == "The X"
    assert "members" not in json.loads(path.read_text(encoding="utf8"))

    # A file of an older version: the members stay as they were.
    old = {
        "members": {"x": {"ann": "administrator", "bob": "author"}, "y": {}},
        "projects": {},
    }
    path.write_text(json.dumps(old), encoding="utf8")
    store = ProjectStore(str(path))
    assert store.stored_member_count() == 2
    store.add_project("y", "The Y", "ann", "2026-01-02T00:00:00+00:00")
    saved = json.loads(path.read_text(encoding="utf8"))
    assert saved["members"] == old["members"]
    assert sorted(saved["projects"]) == ["y"]


def test_003_reviewers_are_parsed_and_checked():
    assert parse_reviewers(" Ann, bob;ann  carol ") == ["ann", "bob", "carol"]
    assert parse_reviewers("") == []
    members = {"ann", "bob"}
    assert unknown_reviewers(["ann", "zoe"], members.__contains__) == ["zoe"]
    assert unknown_reviewers(["zoe"], None) == []


def test_004_reviewers_live_in_the_metadata_of_the_document():
    document = SDocDocument(
        mid=None,
        title="D",
        config=None,
        view=None,
        grammar=None,
        section_contents=[],
    )
    assert document_reviewers(document) == []
    set_document_reviewers(document, ["ann", "bob"])
    assert document_reviewers(document) == ["ann", "bob"]
    set_metadata(document, "OTHER", "x")
    set_document_reviewers(document, ["carol"])
    assert document_reviewers(document) == ["carol"]
    set_document_reviewers(document, [])
    assert document_reviewers(document) == []
    assert document.config.custom_metadata is not None
    set_metadata(document, "OTHER", "")
    assert document.config.custom_metadata is None


def test_005_who_may_comment():
    document = SDocDocument(
        mid=None,
        title="D",
        config=None,
        view=None,
        grammar=None,
        section_contents=[],
    )
    set_document_reviewers(document, ["carol"])
    assert can_comment("author", "eric", document)
    assert can_comment("reviewer", "eric", document)
    assert can_comment("reader", "Carol", document)
    assert not can_comment("reader", "dan", document)
    assert not can_comment(None, "dan", document)
