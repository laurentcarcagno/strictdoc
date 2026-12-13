import json
from pathlib import Path

from fastapi.testclient import TestClient

from strictdoc.features.projects.app import create_projects_app
from strictdoc.features.projects.directory import KeycloakDirectory
from strictdoc.features.projects.registry import ProjectSpec
from strictdoc.server.app import create_app
from tests.support.fake_keycloak import SECRET, FakeKeycloak
from tests.support.projects_fixture import (
    ALPHA_DOC,
    ALPHA_REQ,
    PLATFORM_ADMINS,
    ROOT,
    as_user,
    client_for,
    group,
    make_dispatcher,
)

ROOT_ADMIN = as_user(PLATFORM_ADMINS, user="root")
ANN = as_user(group("alpha", "admins"), user="ann")
CAROL = as_user(user="carol")
CAROL_READER = as_user(group("alpha", "readers"), user="carol")
CAROL_AUTHOR = as_user(group("alpha", "authors"), user="carol")
DAN_READER = as_user(group("alpha", "readers"), user="dan")
ERIC_AUTHOR = as_user(group("alpha", "authors"), user="eric")


def _dispatcher(tmp_path, monkeypatch, comments=False, directory=None):
    return make_dispatcher(
        tmp_path, monkeypatch, comments=comments, directory=directory
    )


def _directory(keycloak):
    return KeycloakDirectory(
        base_url=keycloak.url,
        realm="infra",
        client_id="strictdoc-directory",
        client_secret=SECRET,
    )


def _create(portal, slug="gamma", title="Gamma program", headers=ROOT_ADMIN):
    return portal.post(
        "/_projects/create",
        data={"slug": slug, "title": title},
        headers=headers,
        follow_redirects=False,
    )


def test_001_an_administrator_creates_a_project(tmp_path, monkeypatch):
    dispatcher = _dispatcher(tmp_path, monkeypatch)
    portal = client_for(dispatcher, ROOT)
    assert "portal-create" in portal.get("/_projects", headers=ROOT_ADMIN).text

    response = _create(portal)
    assert response.status_code == 303
    # The new project becomes the current one.
    assert response.headers["location"] == "/_projects/select/gamma"

    folder = tmp_path / "data" / "gamma"
    assert (folder / "strictdoc.toml").is_file()
    # Word import and export are on in a new project.
    assert '"DOCX"' in (folder / "strictdoc.toml").read_text()
    store = json.loads((tmp_path / "output" / "projects.json").read_text())
    assert store["projects"]["gamma"]["title"] == "Gamma program"
    # No member is written: the platform group makes the creator administrator.
    assert "members" not in store

    gamma = client_for(dispatcher, f"gamma.{ROOT}")
    assert gamma.get("/", headers=ROOT_ADMIN).status_code == 200
    assert gamma.get("/whoami", headers=ROOT_ADMIN).json()["role"] == (
        "administrator"
    )
    assert "Gamma program" in portal.get("/_projects", headers=ROOT_ADMIN).text
    # The groups of the new project are the ones of its slug.
    reader = as_user(group("gamma", "readers"), user="carol")
    assert gamma.get("/whoami", headers=reader).json()["role"] == "reader"
    assert gamma.get("/", headers=CAROL).status_code == 403


def test_002_somebody_else_cannot_create_a_project(tmp_path, monkeypatch):
    dispatcher = _dispatcher(tmp_path, monkeypatch)
    portal = client_for(dispatcher, ROOT)
    assert "portal-create" not in portal.get("/_projects", headers=ANN).text
    assert _create(portal, headers=ANN).status_code == 403
    assert not (tmp_path / "data" / "gamma").exists()


def test_003_a_bad_or_used_name_is_refused(tmp_path, monkeypatch):
    dispatcher = _dispatcher(tmp_path, monkeypatch)
    portal = client_for(dispatcher, ROOT)
    for slug in ("Bad Name", "../x", "alpha", ""):
        response = _create(portal, slug=slug)
        assert response.status_code == 422, slug
        assert "portal-error" in response.text
    assert sorted(p.name for p in (tmp_path / "data").iterdir()) == [
        "alpha",
        "beta",
    ]


def test_004_the_members_page_is_read_only(tmp_path, monkeypatch):
    dispatcher = _dispatcher(tmp_path, monkeypatch)
    alpha = client_for(dispatcher, f"alpha.{ROOT}")
    page = alpha.get("/members", headers=ANN)
    assert page.status_code == 200
    assert "<form" not in page.text
    # No route writes a member: nothing handles a POST, and the catch-all GET
    # route answers 405.
    for path_ in ("/actions/members/set", "/actions/members/remove"):
        response = alpha.post(
            path_, data={"user": "carol", "role": "reader"}, headers=ANN
        )
        assert response.status_code == 405, path_
    assert alpha.get("/members", headers=CAROL_READER).status_code == 403
    assert alpha.get("/members", headers=CAROL_AUTHOR).status_code == 403


def test_005_a_project_shows_only_its_own_groups(tmp_path, monkeypatch):
    dispatcher = _dispatcher(tmp_path, monkeypatch)
    alpha = client_for(dispatcher, f"alpha.{ROOT}")
    page = alpha.get("/members", headers=ANN).text
    for suffix_ in ("readers", "reviewers", "authors", "publishers", "admins"):
        assert f"/strictdoc/alpha/{suffix_}" in page
    assert PLATFORM_ADMINS in page
    assert "/strictdoc/beta/" not in page


def test_006_an_author_creates_a_document_and_names_its_reviewers(
    tmp_path, monkeypatch
):
    groups = {
        "strictdoc/alpha/authors": [{"username": "carol", "enabled": True}],
        "strictdoc/alpha/reviewers": [{"username": "dan", "enabled": True}],
    }
    with FakeKeycloak([], groups) as keycloak:
        dispatcher = _dispatcher(
            tmp_path,
            monkeypatch,
            comments=True,
            directory=_directory(keycloak),
        )
        alpha = client_for(dispatcher, f"alpha.{ROOT}")
        form = {
            "document_title": "Spec",
            "document_path": "spec.sdoc",
            "reviewers": "Dan, dan",
        }
        # A reader may not create a document.
        assert (
            alpha.post(
                "/actions/project_index/create_document",
                data=form,
                headers=DAN_READER,
            ).status_code
            == 403
        )
        assert (
            "reviewers"
            in alpha.get(
                "/actions/project_index/new_document", headers=CAROL_AUTHOR
            ).text
        )

        # Only members of a group of the project can be named.
        refused = alpha.post(
            "/actions/project_index/create_document",
            data={**form, "reviewers": "dan, zoe"},
            headers=CAROL_AUTHOR,
        )
        assert "Not members of the project: zoe" in refused.text
        assert not (tmp_path / "data" / "alpha" / "spec.sdoc").exists()

        created = alpha.post(
            "/actions/project_index/create_document",
            data=form,
            headers=CAROL_AUTHOR,
        )
        assert created.status_code == 200
        text = (tmp_path / "data" / "alpha" / "spec.sdoc").read_text()
        assert "REVIEWERS: dan" in text


def test_007_only_the_reviewers_of_a_document_comment_on_it(
    tmp_path, monkeypatch
):
    dispatcher = _dispatcher(tmp_path, monkeypatch, comments=True)
    alpha = client_for(dispatcher, f"alpha.{ROOT}")

    def comment(headers):
        return alpha.post(
            "/actions/comments/add",
            data={"node_mid": ALPHA_REQ, "body": "Check this."},
            headers=headers,
        )

    # Nobody is named: a reader cannot, an author can.
    assert comment(CAROL_READER).status_code == 403
    assert comment(ERIC_AUTHOR).status_code == 200

    # The author names carol: she can, dan still cannot.
    named = alpha.post(
        "/actions/reviewers/set",
        data={"document_mid": ALPHA_DOC, "reviewers": "carol"},
        headers=ERIC_AUTHOR,
        follow_redirects=False,
    )
    assert named.status_code == 303
    assert comment(CAROL_READER).status_code == 200
    assert comment(DAN_READER).status_code == 403
    text = (Path(tmp_path) / "data" / "alpha" / "alpha_doc.sdoc").read_text()
    assert "REVIEWERS: carol" in text
    assert "Check this." in text

    # The page tells the browser who may comment, and a reader cannot name.
    page = alpha.get("/alpha/alpha_doc.html", headers=CAROL_READER).text
    assert 'data-reviewers="carol"' in page
    assert (
        alpha.post(
            "/actions/reviewers/set",
            data={"document_mid": ALPHA_DOC, "reviewers": "dan"},
            headers=CAROL_READER,
        ).status_code
        == 403
    )
    # Somebody with no group of the project has no role in it.
    assert comment(CAROL).status_code == 403


def test_008_the_projects_survive_a_restart_and_old_members_stay_untouched(
    tmp_path, monkeypatch, capfd
):
    old_members = {"gamma": {"carol": "reader"}, "alpha": {"dan": "author"}}
    (tmp_path / "output").mkdir()
    store_file = tmp_path / "output" / "projects.json"
    store_file.write_text(
        json.dumps({"members": old_members, "projects": {}}), encoding="utf8"
    )
    dispatcher = _dispatcher(tmp_path, monkeypatch)
    captured = capfd.readouterr()
    assert "projects.json holds 2 members of projects" in captured.err
    assert "give no role" in captured.err
    assert "projects.json" not in captured.out

    portal = client_for(dispatcher, ROOT)
    _create(portal)
    saved = json.loads(store_file.read_text(encoding="utf8"))
    assert saved["members"] == old_members
    assert saved["projects"]["gamma"]["title"] == "Gamma program"

    again = create_projects_app(
        create_app=create_app,
        specs=dispatcher_specs(tmp_path),
        root_host=ROOT,
        output_root=str(tmp_path / "output"),
        audit_root=str(tmp_path / "audit"),
        data_root=str(tmp_path / "data"),
    )
    assert "gamma" in again.projects
    reader = as_user(group("gamma", "readers"), user="carol")
    assert (
        client_for(again, f"gamma.{ROOT}").get("/", headers=reader).status_code
        == 200
    )
    assert json.loads(store_file.read_text(encoding="utf8"))["members"] == (
        old_members
    )


def dispatcher_specs(root):
    return [
        ProjectSpec(
            slug=slug,
            title=f"{slug} program",
            path=str(root / "data" / slug),
        )
        for slug in ("alpha", "beta")
    ]


def test_009_a_project_created_while_running_gets_its_lifespan(
    tmp_path, monkeypatch
):
    dispatcher = _dispatcher(tmp_path, monkeypatch)

    with TestClient(dispatcher):
        portal = client_for(dispatcher, ROOT)
        _create(portal)
        assert "gamma" in dispatcher.projects
        assert dispatcher._stack is not None
    assert dispatcher._stack is None


def test_010_the_members_page_lists_the_members_of_each_group(
    tmp_path, monkeypatch
):
    groups = {
        "strictdoc/alpha/authors": [
            {
                "username": "carol",
                "firstName": "Carol",
                "lastName": "Dupont",
                "email": "carol@example.org",
                "enabled": True,
            },
            {"username": "gone", "enabled": False},
        ],
        "strictdoc/alpha/admins": [],
        "strictdoc/_platform/admins": [{"username": "root", "enabled": True}],
    }
    with FakeKeycloak([], groups) as keycloak:
        dispatcher = _dispatcher(
            tmp_path, monkeypatch, directory=_directory(keycloak)
        )
        alpha = client_for(dispatcher, f"alpha.{ROOT}")
        response = alpha.get("/members", headers=ANN)
        assert response.status_code == 200
        page = response.text
        assert page.count('data-testid="members-group"') == 6
        assert "Carol Dupont" in page and "carol@example.org" in page
        assert "gone" not in page
        # The platform administrators are shown.
        assert PLATFORM_ADMINS in page and "root" in page
        # A group that Keycloak does not have says so.
        assert "This group does not exist in the login server." in page
        assert page.count('data-testid="directory-note"') == 3
        # Somebody who is not an administrator of the project sees nothing.
        assert alpha.get("/members", headers=CAROL).status_code == 403


def test_011_without_keycloak_the_page_names_the_groups(tmp_path, monkeypatch):
    dispatcher = _dispatcher(tmp_path, monkeypatch)
    alpha = client_for(dispatcher, f"alpha.{ROOT}")
    page = alpha.get("/members", headers=ANN).text
    assert page.count('data-testid="members-group"') == 6
    assert page.count("/strictdoc/alpha/") == 5
    assert "The list of the members is not available on this server." in page
    assert "<form" not in page


def test_012_when_keycloak_is_down_the_page_says_so(tmp_path, monkeypatch):
    with FakeKeycloak([], {}) as keycloak:
        keycloak.down = True
        dispatcher = _dispatcher(
            tmp_path, monkeypatch, directory=_directory(keycloak)
        )
        alpha = client_for(dispatcher, f"alpha.{ROOT}")
        page = alpha.get("/members", headers=ANN).text
        assert "The login server does not answer" in page
        assert page.count('data-testid="members-group"') == 6
        assert "/strictdoc/alpha/readers" in page


def test_013_word_import_and_export_are_on_in_every_project(
    tmp_path, monkeypatch
):
    # Alpha has no configuration file, so no DOCX feature of its own.
    dispatcher = _dispatcher(tmp_path, monkeypatch)
    alpha = client_for(dispatcher, ROOT)
    alpha.cookies.set("sdoc_project", "alpha")
    for path_ in (
        "/actions/project_index/import_docx_form",
        "/actions/project_index/export_docx_form",
    ):
        assert alpha.get(path_, headers=ANN).status_code == 200, path_


def test_014_members_of_an_older_store_give_no_role(tmp_path, monkeypatch):
    (tmp_path / "output").mkdir()
    (tmp_path / "output" / "projects.json").write_text(
        json.dumps({"members": {"alpha": {"carol": "administrator"}}}),
        encoding="utf8",
    )
    dispatcher = _dispatcher(tmp_path, monkeypatch)
    portal = client_for(dispatcher, ROOT)
    alpha = client_for(dispatcher, f"alpha.{ROOT}")
    page = portal.get("/_projects", headers=CAROL)
    assert page.status_code == 200
    assert "data-slug" not in page.text
    assert alpha.get("/", headers=CAROL).status_code == 403
    assert alpha.get("/members", headers=CAROL).status_code == 403


def test_015_a_platform_administrator_can_be_named_reviewer(
    tmp_path, monkeypatch
):
    groups = {
        "strictdoc/alpha/authors": [{"username": "carol", "enabled": True}],
        "strictdoc/_platform/admins": [{"username": "root", "enabled": True}],
    }
    with FakeKeycloak([], groups) as keycloak:
        directory = _directory(keycloak)
        dispatcher = _dispatcher(
            tmp_path, monkeypatch, comments=True, directory=directory
        )
        alpha = client_for(dispatcher, f"alpha.{ROOT}")
        created = alpha.post(
            "/actions/project_index/create_document",
            data={
                "document_title": "Spec",
                "document_path": "spec.sdoc",
                "reviewers": "root",
            },
            headers=CAROL_AUTHOR,
        )
        assert created.status_code == 200
        assert "Not members" not in created.text
        text = (tmp_path / "data" / "alpha" / "spec.sdoc").read_text()
        assert "REVIEWERS: root" in text
