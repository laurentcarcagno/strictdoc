"""
The publication of a version of a document, the menus of the application, and
the words of the pages.
"""

import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest
from git import Actor, Repo
from starlette.applications import Starlette
from starlette.testclient import TestClient

from strictdoc.features.desktop.git_access import (
    DesktopGitService,
    GitAccess,
    get_business_subject,
)
from strictdoc.features.desktop.local_server import (
    create_desktop_project_config,
    create_project_application,
)
from strictdoc.features.desktop.permissions import get_route_role_overrides
from strictdoc.features.desktop.project_gate import ProjectGate
from strictdoc.features.desktop.project_publish import (
    get_document_prefix,
    plan_document,
    plan_publication,
    send_version,
)
from strictdoc.features.desktop.project_runtime import (
    ProjectRuntime,
    get_project_runtime,
)
from strictdoc.features.desktop.wording import APPLICATION_TEXTS
from strictdoc.features.git_config.git_service import Author
from strictdoc.features.i18n import i18n
from strictdoc.features.i18n.i18n import _template_gettext
from strictdoc.features.roles.principal import Principal
from strictdoc.features.roles.route_roles import ROUTE_ROLES

SEED = Actor("Seed", "seed@example.org")
COLLEAGUE = Actor("Colleague", "colleague@example.org")
AUTHOR = Author("Jeanne Dupont", "jeanne@example.org")
DOCUMENT_MID = "1d6c2b5f8a9e4e1fb7c3a0d4e5f60a11"
OTHER_MID = "3f8e4d7bac104a3bd9e5c2f6a7b81c33"
NO_UID_MID = "4a9f5e8cbd214b4ce0f6d3a7b8c92d44"
INVALID_UID_MID = "5bae6f9dce324c5df1a7e4b8c9da3e55"
SAME_UID_MID = "6cbf70aedf434d6e02b8f5c9daeb4f66"
REQUIREMENT_MID = "2e7d3c6a9b0f4f2ac8d4b1e5f6a70b22"
INCLUDED_MID = "b1c4d5e6f7a84bb157a0eabef3a494bb"


def _build_document(
    mid: str,
    title: str,
    uid: Optional[str],
    requirement_mid: str,
    owners: Optional[str] = None,
) -> str:
    return (
        f"[DOCUMENT]\nMID: {mid}\nTITLE: {title}\n"
        + (f"UID: {uid}\n" if uid is not None else "")
        + "OPTIONS:\n  ENABLE_MID: True\n"
        + (f"METADATA:\n  OWNERS: {owners}\n" if owners is not None else "")
        + f"\n[REQUIREMENT]\nMID: {requirement_mid}\n"
        + f"UID: REQ-{title}\nSTATEMENT: The system shall brake.\n"
    )


DOCUMENT = (
    f"[DOCUMENT]\nMID: {DOCUMENT_MID}\nTITLE: Doc\nUID: DOC\n"
    "OPTIONS:\n  ENABLE_MID: True\n\n"
    f"[REQUIREMENT]\nMID: {REQUIREMENT_MID}\nUID: REQ-1\n"
    "STATEMENT: The system shall brake.\n"
)
OTHER_DOCUMENT = _build_document(
    OTHER_MID,
    "Other",
    "OTHER",
    "7dc081bfe0544e7f13c9a6dabfc05077",
    owners="jdupont",
)
NO_UID_DOCUMENT = _build_document(
    NO_UID_MID, "NoUid", None, "8ed192c0f1654f8024dab7ebc0d16188"
)
INVALID_UID_DOCUMENT = _build_document(
    INVALID_UID_MID,
    "Invalid",
    "SYS:REQ",
    "9fe2a3d10275409935ebc8fcd1e27299",
)
INCLUDED_DOCUMENT = _build_document(
    INCLUDED_MID, "Included", "INCLUDED", "c2d5e6f7a8b94cc268b1fbcf04b5a5cc"
)
SAME_UID_DOCUMENT = _build_document(
    SAME_UID_MID, "Same", "doc", "a0f3b4e213864aa046fcd9ade2f383aa"
)
BANNED_WORDS = re.compile(
    r"\b(git|gitlab|commit|commits|committed|push|pushed|pull|pulled|branch|"
    r"merge|merged|rebase|fatal|remote|origin|repository|fetch|tag|tags|sha)\b",
    re.IGNORECASE,
)


@pytest.fixture(name="restore_language", autouse=True)
def fixture_restore_language() -> Any:
    yield
    i18n.set_language(i18n.DEFAULT_LANGUAGE)


class Clone:
    """A clone of the server, with the exclusion and the runtime of its own."""

    def __init__(self, bare: Path, folder: Path) -> None:
        Repo.clone_from(str(bare), str(folder)).close()
        self.bare = bare
        self.folder = folder
        self.gate = ProjectGate()
        self.runtime = ProjectRuntime()

    def plan(self, kind: str = "", prefix: str = "DOC") -> Any:
        return plan_publication(
            str(self.folder),
            prefix=prefix,
            git_access=GitAccess(),
            gate=self.gate,
            runtime=self.runtime,
            kind=kind,
            author=AUTHOR,
        )

    def publish(self, kind: str = "draft", prefix: str = "DOC") -> str:
        """Create and send a version. It returns its name, "" if refused."""
        _, name = self.plan(kind, prefix)
        if name == "":
            return ""
        is_sent, _ = send_version(
            str(self.folder), name, git_access=GitAccess()
        )
        return name if is_sent else ""

    def get_local_tags(self) -> List[str]:
        repo = Repo(self.folder)
        try:
            return sorted(tag_.name for tag_ in repo.tags)
        finally:
            repo.close()

    def get_server_tags(self) -> List[str]:
        repo = Repo(self.bare)
        try:
            return sorted(tag_.name for tag_ in repo.tags)
        finally:
            repo.close()

    def commit_here(self, text: str) -> None:
        document = self.folder / "doc.sdoc"
        document.write_text(
            document.read_text(encoding="utf-8").replace(
                "shall brake", f"shall brake {text}"
            ),
            encoding="utf-8",
        )
        repo = Repo(self.folder)
        repo.index.add(["doc.sdoc"])
        repo.index.commit("Save", author=COLLEAGUE, committer=COLLEAGUE)
        repo.git.push("origin", "main")
        repo.close()


def _create_clone(tmp_path: Path, files: Dict[str, str]) -> Clone:
    work = tmp_path / "work"
    work.mkdir()
    for name_, text_ in files.items():
        (work / name_).write_text(text_, encoding="utf-8")
    repo = Repo.init(work, initial_branch="main")
    repo.index.add(list(files))
    repo.index.commit("Seed", author=SEED, committer=SEED)
    repo.close()
    bare = tmp_path / "remote.git"
    Repo.clone_from(str(work), str(bare), bare=True).close()
    return Clone(bare, tmp_path / "project")


@pytest.fixture(name="clone")
def fixture_clone(tmp_path: Path) -> Clone:
    return _create_clone(tmp_path, {"doc.sdoc": DOCUMENT})


@pytest.fixture(name="two_documents")
def fixture_two_documents(tmp_path: Path) -> Clone:
    return _create_clone(
        tmp_path, {"doc.sdoc": DOCUMENT, "other.sdoc": OTHER_DOCUMENT}
    )


# The next versions.


def test_001_the_names_follow_the_versions_of_the_server(clone: Clone) -> None:
    found, _ = clone.plan()
    assert (found.refusal, found.latest) == ("", "")
    assert (found.next_draft, found.next_major) == ("A1", "")

    assert clone.publish("draft") == "DOC/A1"
    found, _ = clone.plan()
    assert (found.latest, found.next_draft, found.next_major) == (
        "A1",
        "A2",
        "A",
    )

    assert clone.publish("major") == "DOC/A"
    found, _ = clone.plan()
    assert (found.latest, found.next_draft, found.next_major) == (
        "A",
        "B1",
        "",
    )
    assert clone.get_local_tags() == clone.get_server_tags()
    assert clone.get_server_tags() == ["DOC/A", "DOC/A1"]


def test_002_a_version_that_another_clone_published_is_read_first(
    clone: Clone, tmp_path: Path
) -> None:
    other = Clone(clone.bare, tmp_path / "other")
    assert other.publish("draft") == "DOC/A1"

    found, name = clone.plan("draft")

    # The tags of the server were read: the next draft is A2, not A1.
    assert (name, found.latest) == ("DOC/A2", "A1")
    assert clone.get_local_tags() == ["DOC/A1", "DOC/A2"]


def test_003_the_names_that_are_not_editions_of_the_document_are_ignored(
    clone: Clone,
) -> None:
    repo = Repo(clone.folder)
    names = ["release-candidate", "A1", "B", "OTHER/A3", "DOC1/B1"]
    for name_ in names:
        repo.create_tag(name_)
    repo.git.push("origin", *names)
    repo.close()

    found, _ = clone.plan()

    # "doc/B1" is not here: it is a conflict (test_027), not a name to ignore.
    assert found.refusal == ""
    assert (found.latest, found.next_draft) == ("", "A1")


# The refusals: each one a text, and no version on the computer.


def _assert_refused(clone: Clone, expected: str) -> None:
    found, name = clone.plan("draft")
    assert name == ""
    assert expected in found.refusal
    assert BANNED_WORDS.findall(found.refusal) == []
    assert clone.get_local_tags() == []


def test_004_offline_nothing_is_published(clone: Clone) -> None:
    Repo(clone.folder).git.remote("set-url", "origin", "/nowhere/at/all")

    _assert_refused(clone, "only when the server answers")


def test_005_a_merge_that_waits_refuses(clone: Clone) -> None:
    repo = Repo(clone.folder)
    head = repo.head.commit.hexsha
    (Path(repo.git_dir) / "MERGE_HEAD").write_text(head + "\n")
    repo.close()

    _assert_refused(clone, "Choose which version to keep")


def test_006_a_change_that_waits_to_be_sent_refuses(clone: Clone) -> None:
    document = clone.folder / "doc.sdoc"
    document.write_text(DOCUMENT.replace("brake", "brake hard"))
    repo = Repo(clone.folder)
    repo.index.add(["doc.sdoc"])
    repo.index.commit("Save", author=COLLEAGUE, committer=COLLEAGUE)
    repo.close()

    _assert_refused(clone, "not shared yet")


def test_007_a_project_that_is_late_on_the_server_refuses(
    clone: Clone, tmp_path: Path
) -> None:
    Clone(clone.bare, tmp_path / "other").commit_here("hard")

    _assert_refused(clone, "Update the project first")


def test_008_a_change_that_is_not_saved_refuses(clone: Clone) -> None:
    (clone.folder / "doc.sdoc").write_text(DOCUMENT.replace("brake", "stop"))

    _assert_refused(clone, "not saved yet")


def test_009_an_index_that_is_late_refuses(clone: Clone) -> None:
    clone.runtime.mark_files_changed()

    _assert_refused(clone, "cannot be read")


def test_010_a_major_version_needs_a_draft_first(clone: Clone) -> None:
    found, name = clone.plan("major")

    assert name == ""
    assert "draft version is needed" in found.refusal
    assert clone.get_local_tags() == []


# The sending: the tag alone, and no orphan.


def test_011_two_clones_that_publish_the_same_version_leave_no_orphan(
    clone: Clone, tmp_path: Path
) -> None:
    other = Clone(clone.bare, tmp_path / "other")
    # Both prepare A1 before either sends it.
    _, name_here = clone.plan("draft")
    _, name_there = other.plan("draft")
    assert (name_here, name_there) == ("DOC/A1", "DOC/A1")

    here_sent, here_message = send_version(
        str(clone.folder), "DOC/A1", git_access=GitAccess()
    )
    there_sent, there_message = send_version(
        str(other.folder), "DOC/A1", git_access=GitAccess()
    )

    assert (here_sent, here_message) == (True, "")
    assert there_sent is False
    assert "Someone has just published" in there_message
    assert BANNED_WORDS.findall(there_message) == []
    assert clone.get_server_tags() == ["DOC/A1"]
    assert clone.get_local_tags() == ["DOC/A1"]
    # The loser has no version of the computer that the server lacks.
    assert other.get_local_tags() == []


def test_012_a_version_that_cannot_be_sent_is_removed_from_the_computer(
    clone: Clone,
) -> None:
    _, name = clone.plan("draft")
    assert name == "DOC/A1"
    Repo(clone.folder).git.remote("set-url", "origin", "/nowhere/at/all")

    is_sent, message = send_version(
        str(clone.folder), name, git_access=GitAccess()
    )

    assert is_sent is False
    assert "not published" in message
    assert BANNED_WORDS.findall(message) == []
    assert clone.get_local_tags() == []
    assert clone.get_server_tags() == []


def test_013_only_the_version_goes_to_the_server(clone: Clone) -> None:
    head = Repo(clone.bare).commit("main").hexsha

    assert clone.publish("draft") == "DOC/A1"

    repo = Repo(clone.bare)
    assert repo.commit("main").hexsha == head
    assert [ref_.name for ref_ in repo.heads] == ["main"]
    assert repo.tags["DOC/A1"].commit.hexsha == head
    repo.close()


# The routes, the menus.


def _create_application(
    clone: Clone, role: str, user: str = "jdupont"
) -> Starlette:
    config = create_desktop_project_config(
        input_path=str(clone.folder),
        port=None,
        principal_provider=lambda: Principal(user=user, role=role),
    )
    return create_project_application(config, lambda: AUTHOR, GitAccess())


def _get_documents(application: Starlette) -> List[Any]:
    context = application.state.project_context
    return list(
        context.export_action.traceability_index.document_tree.document_list
    )


def _get_rows(dialog: str) -> Dict[str, str]:
    """The HTML of each row of the table of the window, by document UID."""
    marker = 'data-testid="publish-document-row" data-document-uid="'
    rows: Dict[str, str] = {}
    for part_ in dialog.split(marker)[1:]:
        uid, _, rest = part_.partition('"')
        rows[uid] = rest.split("</tr>")[0]
    return rows


def _post(client: TestClient, mid: str, kind: str = "draft") -> Any:
    return client.post(
        "/actions/git/version_document",
        data={"document_mid": mid, "kind": kind},
    )


@pytest.mark.parametrize("role", ["publisher", "administrator"])
def test_014_a_publisher_and_an_administrator_publish_every_document(
    two_documents: Clone, role: str
) -> None:
    client = TestClient(_create_application(two_documents, role))

    dialog = client.get("/actions/git/version_document").text

    rows = _get_rows(dialog)
    assert list(rows) == ["DOC", "OTHER"]
    assert 'data-testid="publish-next-draft">A1<' in rows["DOC"]
    assert 'data-testid="publish-major"' in dialog
    visible = _get_visible_text(dialog)
    assert "Publish a version" in visible
    assert BANNED_WORDS.findall(visible) == []

    answer = _post(client, DOCUMENT_MID)

    assert answer.status_code == 200
    assert "Version A1 of Doc is published." in _get_visible_text(answer.text)
    assert two_documents.get_server_tags() == ["DOC/A1"]
    assert two_documents.get_local_tags() == ["DOC/A1"]
    assert _post(client, OTHER_MID).status_code == 200
    assert two_documents.get_server_tags() == ["DOC/A1", "OTHER/A1"]
    assert two_documents.get_local_tags() == ["DOC/A1", "OTHER/A1"]
    get_project_runtime(str(two_documents.folder)).leases.close()


def test_015_the_refusal_is_in_the_window_in_french(clone: Clone) -> None:
    client = TestClient(_create_application(clone, "administrator"))
    Repo(clone.folder).git.remote("set-url", "origin", "/nowhere/at/all")
    i18n.set_language("fr")

    dialog = client.get("/actions/git/version_document").text

    visible = _get_visible_text(dialog)
    assert (
        "Une version ne peut être publiée que si le serveur répond" in visible
    )
    assert 'data-testid="publish-draft"' not in dialog
    assert BANNED_WORDS.findall(visible) == []
    assert clone.get_local_tags() == []


def _get_visible_text(page: str) -> str:
    without_scripts = re.sub(r"<script.*?</script>", " ", page, flags=re.DOTALL)
    return re.sub(r"<[^>]+>", " ", without_scripts)


def _get_environment(application: Starlette) -> Any:
    context = application.state.project_context
    return context.html_templates.jinja_environment().environment


def test_016_the_menus_have_no_git_and_the_web_server_keeps_its_own(
    clone: Clone, monkeypatch: pytest.MonkeyPatch
) -> None:
    application = _create_application(clone, "administrator")
    client = TestClient(application)

    tree = client.get("/fragments/project_tree").text
    page = client.get("/git").text

    for name_ in (
        "tree-git-action",
        "tree-sync-action",
        "tree-version-document-action",
    ):
        assert name_ not in tree, name_
    assert 'data-testid="tree-update-action"' in tree
    assert 'data-testid="tree-publish-action"' in tree
    assert 'data-requires-role="administrator"' in tree
    assert 'data-testid="nav-git"' not in page
    assert 'href="/git"' not in page
    assert "/actions/git/overview" not in tree

    environment = _get_environment(application)
    monkeypatch.delitem(environment.globals, "desktop_application")
    monkeypatch.delitem(environment.globals, "desktop_indicator")
    web_tree = client.get("/fragments/project_tree").text
    web_page = client.get("/git").text

    for name_ in (
        "tree-git-action",
        "tree-sync-action",
        "tree-version-document-action",
    ):
        assert name_ in web_tree, name_
    assert "tree-update-action" not in web_tree
    assert "tree-publish-action" not in web_tree
    assert 'data-testid="nav-git"' in web_page
    assert 'href="/git"' in web_page
    # The same separators and spaces as before around the entries.
    assert (
        '<hr class="sdoc-tree-menu__separator"/>\n    <a\n  '
        'class="sdoc-tree-menu__item"' in web_tree
    )
    get_project_runtime(str(clone.folder)).leases.close()


def test_017_the_routes_and_pages_of_git_are_still_served(
    clone: Clone,
) -> None:
    client = TestClient(_create_application(clone, "administrator"))

    assert client.get("/git").status_code == 200
    assert client.get("/actions/git/overview").status_code == 200


# The words.


def test_018_a_shared_text_is_said_in_words_of_work_in_the_application(
    clone: Clone, monkeypatch: pytest.MonkeyPatch
) -> None:
    application = _create_application(clone, "administrator")
    environment = _get_environment(application)
    template = environment.from_string(
        '{{ _("No commit changed this item yet.") }}|'
        '{{ _("Export to PDF without revision marks") }}|'
        '{{ _("Version %(tag)s", tag="A1") }}'
    )

    english = template.render()
    i18n.set_language("fr")
    french = template.render()
    monkeypatch.setitem(environment.globals, "gettext", _template_gettext)
    i18n.set_language("en")
    web = template.render()

    assert english == (
        "No change has been saved for this item yet.|"
        "Export to PDF without change marks|Version A1"
    )
    assert "Aucune modification n'a encore été enregistrée" in french
    assert "sans les marques de modification" in french
    assert BANNED_WORDS.findall(french) == []
    # The web server keeps the text of the template.
    assert web == (
        "No commit changed this item yet.|"
        "Export to PDF without revision marks|Version A1"
    )


def test_019_every_text_of_the_table_has_a_french_translation() -> None:
    i18n.set_language("fr")

    for replacement_ in APPLICATION_TEXTS.values():
        assert i18n.gettext(replacement_) != replacement_, replacement_
        assert BANNED_WORDS.findall(replacement_) == []


def test_020_the_history_of_an_item_has_no_identifier_and_no_header_of_git(
    clone: Clone,
) -> None:
    service = DesktopGitService(str(clone.folder), GitAccess())
    path = str(clone.folder / "doc.sdoc")

    revisions = service.history_of_lines(path, 8, 11)

    assert len(revisions) > 0
    for revision_ in revisions:
        assert revision_.commit == ""
        assert "diff --git" not in revision_.patch
    assert revisions[0].patch != ""


def test_021_the_message_of_a_merge_is_said_in_words_of_work() -> None:
    assert get_business_subject("Merge origin/main") == (
        "Changes of colleagues combined with yours"
    )
    assert get_business_subject("chore: save doc.sdoc") == (
        "chore: save doc.sdoc"
    )


def test_022_the_versions_of_a_document_say_what_changed_in_words_of_work(
    clone: Clone,
) -> None:
    # The old form of the name, a version of the whole project.
    repo = Repo(clone.folder)
    repo.create_tag("A1")
    repo.git.push("origin", "A1")
    repo.close()
    service = DesktopGitService(str(clone.folder), GitAccess())

    tags = service.version_tags_of(str(clone.folder / "doc.sdoc"))

    assert [tag_.name for tag_ in tags] == ["A1"]


# Who publishes which document.


def test_023_an_author_named_in_owners_publishes_that_document_only(
    two_documents: Clone,
) -> None:
    client = TestClient(_create_application(two_documents, "author"))

    dialog = client.get("/actions/git/version_document").text

    assert list(_get_rows(dialog)) == ["OTHER"]
    answer = _post(client, OTHER_MID)
    assert answer.status_code == 200
    assert "Version A1 of Other is published." in _get_visible_text(answer.text)
    refused = _post(client, DOCUMENT_MID)
    assert refused.status_code == 403
    assert "Only a publisher of the project" in _get_visible_text(refused.text)
    assert two_documents.get_server_tags() == ["OTHER/A1"]
    assert two_documents.get_local_tags() == ["OTHER/A1"]
    get_project_runtime(str(two_documents.folder)).leases.close()


@pytest.mark.parametrize(
    ("role", "document", "mid", "get_status"),
    [
        # An author that no document names as owner.
        ("author", DOCUMENT, DOCUMENT_MID, 200),
        # The gate of the roles: a reader and a reviewer, even when named.
        ("reviewer", OTHER_DOCUMENT, OTHER_MID, 403),
        ("reader", OTHER_DOCUMENT, OTHER_MID, 403),
    ],
)
def test_024_the_others_do_not_publish(
    tmp_path: Path, role: str, document: str, mid: str, get_status: int
) -> None:
    clone = _create_clone(tmp_path, {"doc.sdoc": document})
    client = TestClient(_create_application(clone, role))

    dialog = client.get("/actions/git/version_document")

    assert dialog.status_code == get_status
    if get_status == 200:
        assert "No document of this project is yours to publish" in (
            _get_visible_text(dialog.text)
        )
        assert "publish-documents" not in dialog.text
    assert _post(client, mid).status_code == 403
    assert clone.get_local_tags() == []
    assert clone.get_server_tags() == []
    get_project_runtime(str(clone.folder)).leases.close()


def test_025_a_document_without_a_usable_uid_is_refused_with_its_reason(
    tmp_path: Path,
) -> None:
    clone = _create_clone(
        tmp_path,
        {
            "doc.sdoc": DOCUMENT,
            "no_uid.sdoc": NO_UID_DOCUMENT,
            "invalid.sdoc": INVALID_UID_DOCUMENT,
        },
    )
    client = TestClient(_create_application(clone, "administrator"))

    rows = _get_rows(client.get("/actions/git/version_document").text)

    assert sorted(rows) == ["", "DOC", "SYS:REQ"]
    assert not re.search(r"\bdisabled\b", rows["DOC"])
    assert re.search(r"\bdisabled\b", rows[""])
    assert re.search(r"\bdisabled\b", rows["SYS:REQ"])
    assert "has no identifier" in rows[""]
    assert "publish-document-refusal" in rows["SYS:REQ"]
    assert "cannot name a version" in rows["SYS:REQ"]
    for mid_, reason_ in (
        (NO_UID_MID, "has no identifier"),
        (INVALID_UID_MID, "cannot name a version"),
    ):
        answer = _post(client, mid_)
        assert answer.status_code == 200
        assert reason_ in _get_visible_text(answer.text)
    assert clone.get_local_tags() == []
    assert clone.get_server_tags() == []
    get_project_runtime(str(clone.folder)).leases.close()


def test_026_a_uid_shared_by_two_documents_is_refused(tmp_path: Path) -> None:
    clone = _create_clone(
        tmp_path, {"doc.sdoc": DOCUMENT, "same.sdoc": SAME_UID_DOCUMENT}
    )
    application = _create_application(clone, "administrator")
    documents = _get_documents(application)

    assert len(documents) == 2
    for document_ in documents:
        prefix, refusal = get_document_prefix(document_, documents)
        assert prefix == ""
        assert "Another document of the project has the identifier" in refusal
    client = TestClient(application)
    answer = _post(client, DOCUMENT_MID)
    assert "has the identifier DOC" in _get_visible_text(answer.text)
    assert clone.get_local_tags() == []
    assert clone.get_server_tags() == []
    get_project_runtime(str(clone.folder)).leases.close()


def test_027_a_uid_in_conflict_with_a_version_is_refused(clone: Clone) -> None:
    assert "too close" in plan_document(["DOC"], "DOC").refusal
    assert "too close" in plan_document(["Doc/A1"], "DOC").refusal
    found = plan_document(["A1", "OTHER/B1"], "DOC")
    assert (found.refusal, found.latest) == ("", "")
    assert (found.next_draft, found.next_major) == ("A1", "")
    repo = Repo(clone.folder)
    repo.create_tag("Doc/A1")
    repo.git.push("origin", "Doc/A1")
    repo.close()

    found, name = clone.plan("draft")

    assert name == ""
    assert "too close" in found.refusal
    assert clone.get_local_tags() == ["Doc/A1"]


def test_028_the_versions_of_the_project_are_never_continued(
    clone: Clone,
) -> None:
    repo = Repo(clone.folder)
    repo.create_tag("A1")
    repo.create_tag("A")
    repo.git.push("origin", "A1", "A")
    repo.close()

    assert clone.publish("draft") == "DOC/A1"

    assert clone.get_server_tags() == ["A", "A1", "DOC/A1"]
    assert clone.get_local_tags() == ["A", "A1", "DOC/A1"]


def test_029_an_unknown_document_is_refused(tmp_path: Path) -> None:
    clone = _create_clone(
        tmp_path,
        {
            "doc.sdoc": DOCUMENT
            + "\n[DOCUMENT_FROM_FILE]\nFILE: included.sdoc\n",
            "included.sdoc": INCLUDED_DOCUMENT,
        },
    )
    client = TestClient(_create_application(clone, "administrator"))

    # Nothing, an unknown MID, a bad one, the MID of a requirement, and the
    # MID of a document that another document includes.
    for mid_ in ("", "0" * 32, "x", REQUIREMENT_MID, INCLUDED_MID):
        answer = _post(client, mid_)
        assert answer.status_code == 200
        assert "Choose the document to publish." in _get_visible_text(
            answer.text
        )
    assert clone.get_local_tags() == []
    assert clone.get_server_tags() == []
    get_project_runtime(str(clone.folder)).leases.close()


def test_030_two_documents_are_published_at_the_same_time(
    two_documents: Clone, tmp_path: Path
) -> None:
    other = Clone(two_documents.bare, tmp_path / "other")
    _, name_here = two_documents.plan("draft", "DOC")
    _, name_there = other.plan("draft", "OTHER")
    assert (name_here, name_there) == ("DOC/A1", "OTHER/A1")

    here = send_version(
        str(two_documents.folder), name_here, git_access=GitAccess()
    )
    there = send_version(str(other.folder), name_there, git_access=GitAccess())

    assert (here, there) == ((True, ""), (True, ""))
    assert two_documents.get_server_tags() == ["DOC/A1", "OTHER/A1"]


def test_031_the_window_preselects_the_asked_document(
    two_documents: Clone,
) -> None:
    client = TestClient(_create_application(two_documents, "administrator"))

    asked = client.get(f"/actions/git/version_document?for_mid={OTHER_MID}")
    default = client.get("/actions/git/version_document")

    assert f'value="{OTHER_MID}" checked' in asked.text
    assert f'value="{DOCUMENT_MID}" checked' not in asked.text
    assert f'value="{DOCUMENT_MID}" checked' in default.text
    assert f'value="{OTHER_MID}" checked' not in default.text
    get_project_runtime(str(two_documents.folder)).leases.close()


def test_032_an_author_reaches_the_publication_on_the_desktop_and_the_web() -> (
    None
):
    overrides = get_route_role_overrides()

    for method_ in ("GET", "POST"):
        key = (method_, "/actions/git/version_document")
        assert ROUTE_ROLES[key] == "author"
        assert key not in overrides
