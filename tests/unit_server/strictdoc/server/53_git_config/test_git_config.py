import subprocess
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

import pytest
from fastapi.testclient import TestClient

from strictdoc.core.project_config import ProjectFeature
from strictdoc.features.git_config.config import GitConfig
from strictdoc.features.git_config.document_version import (
    get_conflict_refusal,
    get_duplicate_uid_refusal,
    get_missing_uid_refusal,
    get_not_allowed_refusal,
    get_uid_characters_refusal,
)
from strictdoc.features.git_config.git_service import (
    GitService,
    GitServiceError,
)
from strictdoc.features.git_config.router import (
    get_repository_tag_gone_message,
)
from strictdoc.features.i18n.languages import set_language
from strictdoc.server.app import create_app
from tests.support.llm_fixture import (
    ADMIN,
    AUTHOR,
    CUSTOMER_DOC,
    FL_2,
    FLIGHT_DOC,
    PROXY,
    READER,
    REVIEWER,
    ROLE_GROUPS,
    as_user,
    make_config,
)

PUBLISHER = as_user("t-publishers", "paul")
OWNED_DOC = "a1" * 16
NO_UID_DOC = "a2" * 16
INVALID_UID_DOC = "a3" * 16
DUP_DOC = "a4" * 16
SAME_DOC = "a5" * 16
MAIN_DOC = "a6" * 16
INCLUDED_DOC = "a7" * 16
NESTED_DOC = "a8" * 16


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


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


def _client(
    root: Path,
    feature: bool = True,
    git_repo: bool = True,
    push_on_tag: bool = False,
    extra_files: Optional[Dict[str, str]] = None,
    tags: Sequence[str] = (),
    nested_repositories: Sequence[str] = (),
) -> Any:
    config = make_config(root, None)
    if extra_files is not None:
        for name_, content_ in extra_files.items():
            file_path = root / "input" / name_
            file_path.parent.mkdir(parents=True, exist_ok=True)
            file_path.write_text(content_, encoding="utf8")
    for folder_ in nested_repositories:
        nested_folder = root / "input" / folder_
        _git(nested_folder, "init", "-q", "-b", "master")
        _git(nested_folder, "config", "user.name", "i")
        _git(nested_folder, "config", "user.email", "i@e")
        _git(nested_folder, "add", "-A")
        _git(nested_folder, "commit", "-q", "-m", "init")
    if git_repo:
        _git(root, "init", "-q", "-b", "master")
        _git(root, "config", "user.name", "i")
        _git(root, "config", "user.email", "i@e")
        _git(root, "add", "-A")
        _git(root, "commit", "-q", "-m", "init", "--allow-empty")
        for name_ in tags:
            _git(root, "tag", name_)
    if feature:
        config.project_features.append(ProjectFeature.GIT)
        config.git = GitConfig(push_on_tag=push_on_tag)
    config.auth_mode = "proxy"
    config.trusted_proxies = ["10.89.2.0/24"]
    config.roles = {**ROLE_GROUPS, "publisher": ["t-publishers"]}
    config.audit_dir = str(root / "audit")
    return TestClient(
        create_app(project_config=config),
        client=PROXY,
        raise_server_exceptions=False,
    )


def test_001_disabled_feature_closes_the_routes(tmp_path: Path) -> None:
    client = _client(tmp_path, feature=False)
    assert client.get("/git", headers=READER).status_code == 412


def test_002_reader_sees_the_page_but_cannot_tag(tmp_path: Path) -> None:
    client = _client(tmp_path)
    page = client.get("/git", headers=READER)
    assert page.status_code == 200
    assert "git-repositories" in page.text
    denied = client.post(
        "/actions/git/tag",
        data={"repository": ".", "kind": "draft"},
        headers=READER,
    )
    assert denied.status_code == 403


def test_003_the_tag_of_a_whole_repository_is_gone(tmp_path: Path) -> None:
    client = _client(tmp_path, push_on_tag=True)
    for headers_ in (ADMIN, PUBLISHER):
        for data_ in (
            {"repository": ".", "kind": "draft"},
            {"repository": ".", "kind": "major"},
            {},
        ):
            response = client.post(
                "/actions/git/tag", data=data_, headers=headers_
            )
            assert response.status_code == 410
            assert "Version document" in response.json()["detail"]
            assert response.json()["detail"] == (
                get_repository_tag_gone_message()
            )
            assert _git(tmp_path, "tag") == ""


def test_004_the_page_has_no_tag_form_any_more(tmp_path: Path) -> None:
    client = _client(tmp_path)
    page = client.get("/git", headers=ADMIN).text
    assert "git-tag-draft" not in page
    assert "git-tag-major" not in page
    assert "/actions/git/tag" not in page
    assert "git-push" in page
    assert "git-version-hint" in page


def test_005_a_major_edition_needs_a_draft_of_the_document(
    tmp_path: Path,
) -> None:
    # Another document and an old project tag have editions: the document
    # itself has none, so a major edition is refused.
    client = _client(tmp_path, tags=("A1", "FLIGHT/A1"))
    response = client.post(
        "/actions/git/version_document",
        data={"for_mid": CUSTOMER_DOC, "kind": "major"},
        headers=ADMIN,
    )
    assert "version-document-error" in response.text
    assert "intermediate version" in response.text
    assert sorted(_git(tmp_path, "tag").split()) == ["A1", "FLIGHT/A1"]


def test_006_saving_a_node_makes_a_commit(tmp_path: Path) -> None:
    client = _client(tmp_path)
    before = _git(tmp_path, "rev-list", "--count", "HEAD")
    response = client.post(
        "/actions/table/update_node_field",
        data={"node_mid": FL_2, "field_name": "TITLE", "field_value": "Reboot"},
        headers=AUTHOR,
    )
    assert response.status_code == 200, response.text
    assert int(_git(tmp_path, "rev-list", "--count", "HEAD")) == int(before) + 1
    assert _git(tmp_path, "log", "-1", "--format=%s") == (
        "feat(doc): update requirement [FSW-2]"
    )
    # One author, whoever is signed in.
    assert _git(tmp_path, "log", "-1", "--format=%an <%ae>") == (
        "Laurent Carcagno <laurent.carcagno@hemeria-group.com>"
    )


SVG = b'<svg xmlns="http://www.w3.org/2000/svg" width="4" height="4"><rect width="4" height="4"/></svg>'


def test_007_uploaded_assets_join_the_next_commit(tmp_path: Path) -> None:
    client = _client(tmp_path)
    upload = client.post(
        f"/actions/document/upload_asset?requirement_mid={FL_2}&document_mid={'f' * 32}",
        files=[("uploaded_files", ("pic.svg", SVG, "image/svg+xml"))],
        headers=AUTHOR,
    )
    assert upload.status_code == 200, upload.text
    # The upload alone makes no commit.
    assert _git(tmp_path, "rev-list", "--count", "HEAD") == "1"
    pending = client.get("/git", headers=READER)
    assert "1 " in pending.text

    client.post(
        "/actions/table/update_node_field",
        data={"node_mid": FL_2, "field_name": "TITLE", "field_value": "Reboot"},
        headers=AUTHOR,
    )
    files = _git(tmp_path, "show", "--name-only", "--format=", "HEAD")
    assert f"input/_assets/{FL_2}/pic.svg" in files
    assert "input/flight.sdoc" in files


def test_008_deleting_a_node_removes_its_assets(tmp_path: Path) -> None:
    client = _client(tmp_path)
    client.post(
        f"/actions/document/upload_asset?requirement_mid={FL_2}&document_mid={'f' * 32}",
        files=[("uploaded_files", ("pic.svg", SVG, "image/svg+xml"))],
        headers=AUTHOR,
    )
    client.post(
        "/actions/table/update_node_field",
        data={"node_mid": FL_2, "field_name": "TITLE", "field_value": "Reboot"},
        headers=AUTHOR,
    )
    folder = tmp_path / "input" / "_assets" / FL_2
    assert (folder / "pic.svg").exists()

    deleted = client.delete(
        "/actions/table/delete_node",
        params={
            "node_id": FL_2,
            "context_document_mid": "f" * 32,
            "confirmed": "true",
        },
        headers=AUTHOR,
    )
    assert deleted.status_code == 200, deleted.text
    assert not folder.exists()
    files = _git(tmp_path, "show", "--name-only", "--format=", "HEAD")
    assert f"input/_assets/{FL_2}/pic.svg" in files
    assert _git(tmp_path, "status", "--porcelain", "-uno") == ""


def test_009_menu_entry_only_when_activated(tmp_path: Path) -> None:
    (tmp_path / "on").mkdir()
    client = _client(tmp_path / "on")
    assert (
        "tree-git-action"
        in client.get("/fragments/project_tree", headers=READER).text
    )
    document = client.get("/UID/FSW-2", headers=READER, follow_redirects=True)
    assert "document-git-action" in document.text

    off = _client(tmp_path / "off", feature=False)
    assert (
        "tree-git-action"
        not in off.get("/fragments/project_tree", headers=READER).text
    )


def _document_mid(client: Any) -> str:
    tree = client.get("/fragments/project_tree", headers=ADMIN).text
    return tree.split('data-document-mid="')[1].split('"')[0]


def test_010_the_document_menu_has_version_document(tmp_path: Path) -> None:
    client = _client(tmp_path)
    tree = client.get("/fragments/project_tree", headers=ADMIN).text
    assert "tree-version-document-action" in tree
    assert "/actions/git/version_document?for_mid={mid}" in tree
    before = tree.split('data-testid="tree-version-document-action"')[0]
    assert 'data-requires-role="author"' in before.split("<a")[-1]


def _published(client: Any, document_mid: str, kind: str, headers: Any) -> Any:
    return client.post(
        "/actions/git/version_document",
        data={"for_mid": document_mid, "kind": kind},
        headers=headers,
    )


def test_011_an_admin_publishes_editions_of_a_document(tmp_path: Path) -> None:
    client = _client(tmp_path)
    form = client.get(
        "/actions/git/version_document",
        params={"for_mid": CUSTOMER_DOC},
        headers=ADMIN,
    )
    assert form.status_code == 200
    assert "version-document-uid" in form.text and "CUSTOMER" in form.text
    assert "version-document-draft" in form.text and "A1" in form.text
    assert "version-document-refusal" not in form.text

    done = _published(client, CUSTOMER_DOC, "draft", ADMIN)
    assert done.status_code == 200
    assert "version-document-done" in done.text
    assert "CUSTOMER/A1" in done.text
    assert _git(tmp_path, "tag").split() == ["CUSTOMER/A1"]

    _published(client, CUSTOMER_DOC, "major", ADMIN)
    assert _git(tmp_path, "tag").split() == ["CUSTOMER/A", "CUSTOMER/A1"]

    # Each document has its own run of editions.
    _published(client, FLIGHT_DOC, "draft", ADMIN)
    assert _git(tmp_path, "tag").split() == [
        "CUSTOMER/A",
        "CUSTOMER/A1",
        "FLIGHT/A1",
    ]


def test_012_who_publishes_a_document_on_the_web(tmp_path: Path) -> None:
    owned = _build_document(
        OWNED_DOC,
        "Owned",
        "OWNED",
        "b1" * 16,
        owners="anna, rita, ruth",
    )
    client = _client(tmp_path, extra_files={"owned.sdoc": owned})
    path = "/actions/git/version_document"
    assert _published(client, FLIGHT_DOC, "draft", PUBLISHER).status_code == 200
    assert _git(tmp_path, "tag").split() == ["FLIGHT/A1"]

    # An author publishes the document that OWNERS names him for.
    form = client.get(path, params={"for_mid": OWNED_DOC}, headers=AUTHOR)
    assert form.status_code == 200
    assert "version-document-refusal" not in form.text
    assert "version-document-draft" in form.text
    assert (
        "version-document-done"
        in _published(client, OWNED_DOC, "draft", AUTHOR).text
    )

    # He does not publish another one: the window says why, the POST is 403.
    refusal = get_not_allowed_refusal()
    form = client.get(path, params={"for_mid": CUSTOMER_DOC}, headers=AUTHOR)
    assert form.status_code == 200
    assert "version-document-refusal" in form.text
    assert refusal in form.text
    assert "version-document-draft" not in form.text
    denied = _published(client, CUSTOMER_DOC, "draft", AUTHOR)
    assert denied.status_code == 403
    assert refusal in denied.text

    # A reader and a reviewer are stopped by the table, even when named.
    for headers_ in (READER, REVIEWER):
        assert (
            client.get(
                path, params={"for_mid": OWNED_DOC}, headers=headers_
            ).status_code
            == 403
        )
        assert (
            _published(client, OWNED_DOC, "draft", headers_).status_code == 403
        )
    assert _git(tmp_path, "tag").split() == ["FLIGHT/A1", "OWNED/A1"]


def test_013_an_unknown_document_is_refused(tmp_path: Path) -> None:
    client = _client(tmp_path)
    for mid_ in ("nope", FL_2, ""):
        response = _published(client, mid_, "draft", ADMIN)
        assert response.status_code == 400, mid_
    assert _git(tmp_path, "tag") == ""


def test_014_a_tag_without_remote_is_kept_and_says_it_is_not_pushed(
    tmp_path: Path,
) -> None:
    client = _client(tmp_path, push_on_tag=True)
    done = _published(client, CUSTOMER_DOC, "draft", ADMIN)
    assert done.status_code == 200
    assert "version-document-done" in done.text
    assert "version-document-note" in done.text
    assert "no remote" in done.text
    assert _git(tmp_path, "tag").split() == ["CUSTOMER/A1"]


def test_015_the_modal_of_the_configuration_management(tmp_path: Path) -> None:
    client = _client(tmp_path)
    stream = {"Accept": "text/vnd.turbo-stream.html"}
    overview = client.get("/actions/git/overview", headers=ADMIN)
    assert overview.status_code == 200
    assert 'target="modal"' in overview.text
    assert "git-repositories" in overview.text
    assert "git-push" in overview.text
    assert "git-version-hint" in overview.text
    assert "git-tag-draft" not in overview.text
    gone = client.post(
        "/actions/git/tag",
        data={"repository": ".", "kind": "draft"},
        headers={**ADMIN, **stream},
    )
    assert gone.status_code == 410
    assert _git(tmp_path, "tag") == ""
    # A reader sees the modal without the actions.
    reader = client.get("/actions/git/overview", headers=READER)
    assert "git-version-hint" in reader.text
    assert "git-push" not in reader.text


def test_016_a_document_that_cannot_be_named_is_refused(
    tmp_path: Path,
) -> None:
    (tmp_path / "bad").mkdir()
    (tmp_path / "conflict").mkdir()
    bad = _client(
        tmp_path / "bad",
        extra_files={
            "nouid.sdoc": _build_document(NO_UID_DOC, "NoUid", None, "b2" * 16),
            "invalid.sdoc": _build_document(
                INVALID_UID_DOC, "Invalid", "SYS:REQ", "b3" * 16
            ),
            "dup.sdoc": _build_document(DUP_DOC, "Dup", "DUP", "b4" * 16),
            "same.sdoc": _build_document(SAME_DOC, "Same", "dup", "b5" * 16),
        },
    )
    conflict = _client(tmp_path / "conflict", tags=("CUSTOMER",))
    cases = (
        (bad, tmp_path / "bad", NO_UID_DOC, get_missing_uid_refusal()),
        (
            bad,
            tmp_path / "bad",
            INVALID_UID_DOC,
            get_uid_characters_refusal("SYS:REQ"),
        ),
        (bad, tmp_path / "bad", DUP_DOC, get_duplicate_uid_refusal("DUP")),
        (bad, tmp_path / "bad", SAME_DOC, get_duplicate_uid_refusal("dup")),
        (
            conflict,
            tmp_path / "conflict",
            CUSTOMER_DOC,
            get_conflict_refusal("CUSTOMER", "CUSTOMER"),
        ),
    )
    for client_, folder_, mid_, text_ in cases:
        before = _git(folder_, "tag")
        form = client_.get(
            "/actions/git/version_document",
            params={"for_mid": mid_},
            headers=ADMIN,
        )
        assert "version-document-refusal" in form.text
        assert text_ in form.text
        answer = _published(client_, mid_, "draft", ADMIN)
        assert text_ in answer.text
        assert "version-document-done" not in answer.text
        assert _git(folder_, "tag") == before


def test_017_the_old_versions_stay_readable_and_are_not_continued(
    tmp_path: Path,
) -> None:
    client = _client(tmp_path, tags=("A1",))
    page = client.get("/git", headers=ADMIN).text
    assert "git-repository" in page and "A1" in page
    done = _published(client, CUSTOMER_DOC, "draft", ADMIN)
    assert "CUSTOMER/A1" in done.text
    assert sorted(_git(tmp_path, "tag").split()) == ["A1", "CUSTOMER/A1"]
    row = client.get("/git", headers=ADMIN).text.split("git-repository")[1]
    assert "<td>A1</td>" in row.split("</tr>")[0]
    versions = client.get(f"/versions/{CUSTOMER_DOC}", headers=READER)
    assert 'value="CUSTOMER/A1"' in versions.text
    assert 'value="A1"' in versions.text
    compare = client.get(
        f"/versions/{CUSTOMER_DOC}/compare",
        params={"from_tag": "A1", "to_tag": "CUSTOMER/A1"},
        headers=READER,
    )
    assert compare.status_code == 200
    assert "version-error" not in compare.text


def test_018_an_edition_is_pushed_to_the_remote(tmp_path: Path) -> None:
    project = tmp_path / "project"
    project.mkdir()
    remote = tmp_path / "origin.git"
    _git(tmp_path, "init", "-q", "--bare", str(remote))
    client = _client(project, push_on_tag=True)
    _git(project, "remote", "add", "origin", str(remote))
    done = _published(client, CUSTOMER_DOC, "draft", ADMIN)
    assert done.status_code == 200
    assert "version-document-done" in done.text
    assert "version-document-note" not in done.text
    assert "refs/tags/CUSTOMER/A1" in _git(
        project, "ls-remote", "--tags", "origin"
    )


def test_019_an_included_document_is_not_published(tmp_path: Path) -> None:
    client = _client(
        tmp_path,
        extra_files={
            "main.sdoc": _build_document(MAIN_DOC, "Main", "MAIN", "b6" * 16)
            + "\n[DOCUMENT_FROM_FILE]\nFILE: included.sdoc\n",
            "included.sdoc": _build_document(
                INCLUDED_DOC, "Included", "INCLUDED", "b7" * 16
            ),
        },
    )
    form = client.get(
        "/actions/git/version_document",
        params={"for_mid": INCLUDED_DOC},
        headers=ADMIN,
    )
    assert form.status_code == 400
    assert _published(client, INCLUDED_DOC, "draft", ADMIN).status_code == 400
    assert _git(tmp_path, "tag") == ""


def test_020_the_edition_is_tagged_in_the_repository_of_the_document(
    tmp_path: Path,
) -> None:
    remote = tmp_path / "origin.git"
    _git(tmp_path, "init", "-q", "--bare", str(remote))
    project = tmp_path / "project"
    project.mkdir()
    client = _client(
        project,
        push_on_tag=True,
        extra_files={
            "sub/nested.sdoc": _build_document(
                NESTED_DOC, "Nested", "NESTED", "b8" * 16
            )
        },
        nested_repositories=("sub",),
    )
    nested = project / "input" / "sub"
    _git(nested, "remote", "add", "origin", str(remote))
    done = _published(client, NESTED_DOC, "draft", ADMIN)
    assert "version-document-done" in done.text
    assert "NESTED/A1" in done.text
    assert _git(nested, "tag").split() == ["NESTED/A1"]
    assert _git(project, "tag") == ""
    assert "refs/tags/NESTED/A1" in _git(
        nested, "ls-remote", "--tags", "origin"
    )


def test_the_screen_is_in_the_frame_of_the_project(tmp_path: Path) -> None:
    client = _client(tmp_path)
    page = client.get("/git", headers=READER).text
    assert 'data-viewtype="git"' in page
    assert 'data-testid="app-screen"' in page
    assert 'data-testid="nav-git"' in page
    # The synchronization opens in the modal; there is no page /git/sync.
    assert 'href="/actions/git/sync_dialog"' in page


def test_021_an_unknown_kind_of_version_is_told_in_the_language(
    tmp_path: Path,
) -> None:
    client = _client(tmp_path)

    english = _published(client, FLIGHT_DOC, "nope", ADMIN)
    set_language("fr")
    try:
        french = _published(client, FLIGHT_DOC, "nope", ADMIN)
    finally:
        set_language("en")

    assert "Unknown kind of version." in english.text
    assert "Type de version inconnu." in french.text
    assert _git(tmp_path, "tag") == ""


def test_022_a_document_outside_a_repository_is_told_in_the_language(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = _client(tmp_path)
    repository_root = GitService.repository_root

    def find_root(self: GitService, path: str) -> str:
        if path.endswith("flight.sdoc"):
            raise GitServiceError(f"{path} is not in a Git repository.")
        return repository_root(self, path)

    monkeypatch.setattr(GitService, "repository_root", find_root)
    params = {"for_mid": FLIGHT_DOC}

    english = client.get(
        "/actions/git/version_document", params=params, headers=ADMIN
    )
    set_language("fr")
    try:
        french = client.get(
            "/actions/git/version_document", params=params, headers=ADMIN
        )
    finally:
        set_language("en")

    assert english.status_code == 400
    assert "The document is not in a Git repository." in english.text
    assert french.status_code == 400
    assert "Le document n'est pas dans un dépôt Git." in french.text
