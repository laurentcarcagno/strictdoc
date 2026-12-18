import dataclasses
import functools
import html
import logging
import os
import re
import runpy
import threading
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple
from urllib.parse import parse_qs, urlparse

import pytest
from git import Repo
from git.exc import GitCommandError
from starlette.testclient import TestClient

from strictdoc.commands.new_command import NewCommand
from strictdoc.features.desktop import home_app, project_creation, window
from strictdoc.features.desktop.catalog_cache import CatalogCache
from strictdoc.features.desktop.git_access import DesktopGitService, GitAccess
from strictdoc.features.desktop.gitlab_client import (
    create_catalog_client,
    create_gitlab_client,
)
from strictdoc.features.desktop.home_app import create_home_app
from strictdoc.features.desktop.oauth_gitlab import (
    CALLBACK_PATH,
    GitLabSession,
    GitLabSignIn,
    GitLabTokens,
    GitLabUser,
)
from strictdoc.features.desktop.oidc_keycloak import (
    KeycloakSignIn,
    create_keycloak_keeper,
)
from strictdoc.features.desktop.project_creation import (
    CreationError,
    ProjectCreator,
    check_new_folder,
    check_project_path,
    check_project_title,
    find_collision,
    get_groups_to_create,
    is_platform_administrator_signed_in,
    write_project_skeleton,
)
from strictdoc.features.desktop.project_opener import ProjectOpener
from strictdoc.features.desktop.project_principals import ProjectPrincipals
from strictdoc.features.desktop.project_servers import (
    ProjectIdentity,
    ProjectServerManager,
)
from strictdoc.features.desktop.secret_store import MemorySecretStore
from strictdoc.features.desktop.send_queue import SendQueue
from strictdoc.features.desktop.session_token import PUBLIC_PATHS_STATE_NAME
from strictdoc.features.desktop.settings import (
    DesktopSettings,
    load_settings,
    save_settings,
)
from strictdoc.features.desktop.token_store import SignInStatus, TokenKeeper
from strictdoc.features.i18n import i18n
from tests.end2end.desktop.fake_gitlab import (
    CATALOG_UNAVAILABLE,
    CLIENT_ID,
    CREATE_FORBIDDEN,
    CREATE_GRANT,
    CREATE_LOST_ANSWER,
    CREATE_MISSING_REPOSITORY,
    DEVELOPER,
    DISPLAY_NAME,
    KEYCLOAK_CLIENT_ID,
    FakeGitLab,
    create_jwt,
    follow_keycloak_authorization,
)

PORT = 18084
PLATFORM_ADMINS = "/strictdoc/_platform/admins"
PATH = "Satellites/ISIS-SRS"
TITLE = "ISIS software"
SKELETON_FILES = {
    "docs/high_level_requirements.md",
    "docs/low_level_requirements.md",
    "strictdoc_config.py",
}
# The words that the user never reads (the tool, and its names for things).
BANNED_WORDS = re.compile(
    r"\b(git|gitlab|commit|commits|committed|push|pushed|pull|pulled|merge|"
    r"merged|branch|origin|repository|rebase|tag|tags|sha)\b",
    re.IGNORECASE,
)
WAIT_SECONDS = 30.0


class Clock:
    def __init__(self) -> None:
        self.now: float = time.time()

    def __call__(self) -> float:
        return self.now


class FakeProjectServer:
    def __init__(
        self, folder: str, identity: Optional[ProjectIdentity]
    ) -> None:
        self.folder: str = folder
        self.identity: Optional[ProjectIdentity] = identity
        self.is_running: bool = False
        self.is_bootstrapped: bool = False
        self.start_url: str = "http://127.0.0.1:5999/__desktop/start?code=a"
        self.direct_url: str = "http://127.0.0.1:5999/"

    def set_bootstrap_listener(self, listener: Any) -> None:
        del listener

    def start(self) -> None:
        self.is_running = True

    def wait_until_ready(self) -> None:
        pass

    def stop(self) -> None:
        self.is_running = False


class Environment:
    """
    The home application with the catalog of the fake GitLab. The user is a
    platform administrator, unless a test changes the groups before it signs
    in. The project servers are fakes.
    """

    def __init__(
        self,
        tmp_path: Path,
        fake_gitlab: FakeGitLab,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.tmp_path: Path = tmp_path
        self.clock: Callable[[], float] = clock
        self.fake_gitlab: FakeGitLab = fake_gitlab
        self.settings_path: Path = tmp_path / "config" / "settings.json"
        self.server_path: Path = tmp_path / "server"
        self.server_path.mkdir()
        fake_gitlab.repositories_root = str(self.server_path)
        fake_gitlab.keycloak_groups = [PLATFORM_ADMINS]
        save_settings(
            DesktopSettings(
                catalog_provider="gitlab",
                gitlab_url=fake_gitlab.url,
                oauth_client_id=CLIENT_ID,
                keycloak_url=fake_gitlab.keycloak_url,
                keycloak_client_id=KEYCLOAK_CLIENT_ID,
                gitlab_projects_root="demo",
            ),
            self.settings_path,
        )
        self.keeper_store: MemorySecretStore = MemorySecretStore()
        self.keeper: TokenKeeper = TokenKeeper(
            self.keeper_store, use_timer=False, clock=clock
        )
        self.keycloak_store: MemorySecretStore = MemorySecretStore()
        self.keycloak_keeper: TokenKeeper = create_keycloak_keeper(
            self.keycloak_store, use_timer=False, clock=clock
        )
        self.principals: ProjectPrincipals = ProjectPrincipals(self.keeper)
        self.servers: List[FakeProjectServer] = []
        self.manager: ProjectServerManager = ProjectServerManager(
            server_factory=self._create_server,
            updater=lambda _: False,
            settings_path=self.settings_path,
            eviction_delay_seconds=0,
            identity_factory=self.principals.create_identity,
        )
        self.opener: ProjectOpener = ProjectOpener(
            manager=self.manager, settings_path=self.settings_path
        )
        self.catalog_cache: CatalogCache = CatalogCache(
            tmp_path / "cache" / "catalog.json", clock=clock
        )
        self.application = create_home_app(
            settings_path=self.settings_path,
            opener=self.opener,
            keeper=self.keeper,
            keycloak_keeper=self.keycloak_keeper,
            principals=self.principals,
            catalog_cache=self.catalog_cache,
        )

    def sign_in(self) -> None:
        """Sign in to GitLab, then to Keycloak, as the home screen does."""
        self.sign_in_to_gitlab()
        self.sign_in_to_keycloak()

    def sign_in_to_gitlab(self) -> None:
        sign_in = GitLabSignIn(
            session_listener=self.keeper.adopt_sign_in, clock=self.clock
        )
        authorization_url = sign_in.start(
            settings=load_settings(self.settings_path), port=PORT
        )
        callback = _authorize(authorization_url)
        query = parse_qs(urlparse(callback).query)
        sign_in.complete(state=query["state"][0], code=query["code"][0])

    def sign_in_to_keycloak(self) -> None:
        sign_in = KeycloakSignIn(
            session_listener=self.keycloak_keeper.adopt_sign_in,
            clock=self.clock,
        )
        authorization_url = sign_in.start(
            settings=load_settings(self.settings_path),
            port=PORT,
            is_silent=True,
        )
        query = follow_keycloak_authorization(authorization_url)
        session = self.keeper.session
        sign_in.complete(
            state=query["state"],
            code=query["code"],
            gitlab_user=session.user if session is not None else None,
        )

    def create_client(self) -> TestClient:
        """A client of the home application, as the window would be."""
        return TestClient(
            self.application,
            base_url=f"http://127.0.0.1:{PORT}",
            follow_redirects=False,
        )

    def get_project_id(self, full_path: str) -> str:
        for id_, project_ in self.fake_gitlab.projects.items():
            if project_["path_with_namespace"] == full_path:
                return str(id_)
        raise AssertionError(f"The fake server has no project {full_path}.")

    def close(self) -> None:
        self.keeper.close()
        self.keycloak_keeper.close()

    def _create_server(
        self, folder: str, identity: Optional[ProjectIdentity]
    ) -> FakeProjectServer:
        server = FakeProjectServer(folder, identity)
        self.servers.append(server)
        return server


@dataclass
class Permission:
    """The creation that was confirmed and waits for the permission."""

    location: str
    state: str


@pytest.fixture(name="restore_language", autouse=True)
def fixture_restore_language() -> Iterator[None]:
    yield
    i18n.set_language(i18n.DEFAULT_LANGUAGE)


@pytest.fixture(name="fake_gitlab")
def fixture_fake_gitlab() -> Iterator[FakeGitLab]:
    with FakeGitLab() as fake_gitlab:
        yield fake_gitlab


@pytest.fixture(name="environment")
def fixture_environment(
    tmp_path: Path, fake_gitlab: FakeGitLab
) -> Iterator[Environment]:
    environment = Environment(tmp_path, fake_gitlab)
    yield environment
    environment.close()


@pytest.fixture(name="client")
def fixture_client(environment: Environment) -> Iterator[TestClient]:
    """A client of an administrator who is signed in, with the lifespan."""
    with environment.create_client() as client:
        environment.sign_in()
        yield client


def _authorize(authorization_url: str) -> str:
    """The callback that the fake server gives, as a path with its query."""
    with urllib.request.urlopen(authorization_url, timeout=10) as answer_:
        page = answer_.read().decode("utf-8")
    found = re.search(r'window\.location = "([^"]+)";', page)
    assert found is not None
    parts = urlparse(found.group(1))
    return f"{parts.path}?{parts.query}"


def _confirm(
    client: TestClient, path: str, title: str, folder: Path
) -> Permission:
    """Check the values, confirm them, and get the page of the permission."""
    values = {"path": path, "title": title, "folder": str(folder)}
    checked = client.post("/projects/create/check", data=values)
    assert checked.status_code == 200
    assert 'data-testid="creation-confirm"' in checked.text, checked.text
    response = client.post("/projects/create/confirm", data=values)
    assert response.status_code == 303
    location = response.headers["location"]
    state = parse_qs(urlparse(location).query)["state"][0]
    return Permission(location, state)


def _give_permission(client: TestClient, permission: Permission) -> str:
    """The server calls back: the page that the application gives."""
    return client.get(_authorize(permission.location)).text


def _wait_for_job(client: TestClient, continue_page: str) -> str:
    """The page of the job once it is over."""
    found = re.search(
        r'href="(/projects/create/jobs/[0-9a-f]+)"', continue_page
    )
    assert found is not None, continue_page
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        page = client.get(found.group(1)).text
        if 'data-state="running"' not in page:
            return page
        time.sleep(0.05)
    raise AssertionError("The creation did not end.")


def _create_project(
    client: TestClient, path: str, title: str, folder: Path
) -> str:
    """The whole creation. It returns the page of the end of the job."""
    permission = _confirm(client, path, title, folder)
    return _wait_for_job(client, _give_permission(client, permission))


def _get_text(page: str) -> str:
    """The text that the user reads."""
    page = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", page, flags=re.S)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", page)).split())


def _get_groups(page: str) -> List[str]:
    return [
        html.unescape(group_)
        for group_ in re.findall(r'data-testid="creation-group">([^<]+)<', page)
    ]


def _get_files(folder: Path) -> List[str]:
    return sorted(
        str(path_.relative_to(folder))
        for path_ in folder.rglob("*")
        if path_.is_file()
    )


# The rules of the path, the title and the folder.


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("ISIS", "ISIS"),
        ("Satellites/ISIS-SRS", "Satellites/ISIS-SRS"),
        ("a/b/c/d/e", "a/b/c/d/e"),
        (" /Sat/ISIS/ ", "Sat/ISIS"),
        ("a" * 64, "a" * 64),
        ("a_b-c", "a_b-c"),
    ],
)
def test_001_valid_project_paths(path: str, expected: str) -> None:
    assert check_project_path(path, "demo") == (expected, None)


@pytest.mark.parametrize(
    ("path", "expected_text"),
    [
        ("", "Enter the path of the project."),
        ("   ", "Enter the path of the project."),
        ("a//b", "is not valid"),
        ("a b", "is not valid"),
        ("-a", "is not valid"),
        ("a-", "is not valid"),
        ("a.b", "is not valid"),
        ("../a", "is not valid"),
        ("a/.git", "is not valid"),
        ("_platform/x", "is not valid"),
        ("x/admins", "is kept for the groups of the roles"),
        ("Readers", "is kept for the groups of the roles"),
        ("a/b/c/d/e/f", "is not valid"),
        ("a" * 65, "is not valid"),
        ("été", "is not valid"),
        ("demo/x", "Type the path under demo, without it."),
        ("DEMO", "Type the path under demo, without it."),
    ],
)
def test_002_invalid_project_paths_are_refused(
    path: str, expected_text: str
) -> None:
    _, refusal = check_project_path(path, "demo")

    assert refusal is not None
    assert expected_text in refusal


def test_003_titles_are_cleaned_and_checked() -> None:
    assert check_project_title("  ISIS   software ") == (TITLE, None)
    assert check_project_title("x" * 120) == ("x" * 120, None)
    tricky_title = 'Système "Hermès" l\'été \\'
    assert check_project_title(tricky_title) == (tricky_title, None)
    for title_ in ("", "   ", "x" * 121, "a\x00b", "a\x1bb"):
        _, refusal = check_project_title(title_)
        assert refusal is not None
        assert "1 to 120 characters" in refusal


def test_004_new_folder_is_absent_or_empty_and_apart_from_other_projects(
    tmp_path: Path,
) -> None:
    kept_folder = tmp_path / "kept"
    kept_folder.mkdir()
    (kept_folder / "file.txt").write_text("x")
    settings = DesktopSettings(project_folders={"1": str(kept_folder)})

    # A new folder whose parent exists, and an empty folder.
    assert check_new_folder(str(tmp_path / "new"), settings) is None
    empty_folder = tmp_path / "empty"
    empty_folder.mkdir()
    assert check_new_folder(str(empty_folder), settings) is None
    # The parent is missing.
    refusal = check_new_folder(str(tmp_path / "missing" / "new"), settings)
    assert refusal is not None
    assert "parent folder" in refusal
    assert str(tmp_path / "missing") in refusal
    # A file.
    file_path = tmp_path / "file.txt"
    file_path.write_text("x")
    refusal = check_new_folder(str(file_path), settings)
    assert refusal is not None
    assert "is a file, not a folder" in refusal
    # A folder that is not empty.
    full_folder = tmp_path / "full"
    full_folder.mkdir()
    (full_folder / "file.txt").write_text("x")
    refusal = check_new_folder(str(full_folder), settings)
    assert refusal is not None
    assert "is not empty" in refusal
    # The folder of a project, a folder inside it, a folder around it.
    for folder_ in (kept_folder, kept_folder / "inside", tmp_path):
        refusal = check_new_folder(str(folder_), settings)
        assert refusal is not None, folder_
        assert "holds a project of this computer" in refusal
    # Another case of the same folder is the same folder on a system that
    # ignores the case: the comparison goes through normcase and realpath.
    link = tmp_path / "link"
    link.symlink_to(kept_folder)
    refusal = check_new_folder(str(link), settings)
    assert refusal is not None
    assert "holds a project of this computer" in refusal


def test_005_groups_to_create_are_the_five_groups_in_order() -> None:
    assert get_groups_to_create("Satellites/ISIS-SRS") == [
        "/strictdoc/Satellites/ISIS-SRS/readers",
        "/strictdoc/Satellites/ISIS-SRS/reviewers",
        "/strictdoc/Satellites/ISIS-SRS/authors",
        "/strictdoc/Satellites/ISIS-SRS/publishers",
        "/strictdoc/Satellites/ISIS-SRS/admins",
    ]


def test_006_only_the_exact_platform_group_may_create(
    environment: Environment,
) -> None:
    fake_gitlab = environment.fake_gitlab
    settings = load_settings(environment.settings_path)

    def can_create() -> bool:
        return is_platform_administrator_signed_in(
            settings, environment.keeper, environment.keycloak_keeper
        )

    # No session at all, then GitLab alone.
    assert not can_create()
    environment.sign_in_to_gitlab()
    assert not can_create()
    environment.sign_in_to_keycloak()
    assert can_create()
    for groups_ in (
        ["/strictdoc/_Platform/admins"],
        ["/strictdoc/_platform/admins/x"],
        ["/strictdoc/_platform/readers"],
        ["/strictdoc/satellites/isis/admins"],
        ["/other/strictdoc/_platform/admins"],
        [],
    ):
        fake_gitlab.keycloak_groups = groups_
        environment.sign_in_to_keycloak()
        assert not can_create(), groups_
    fake_gitlab.keycloak_groups = ["/infra-admins", PLATFORM_ADMINS]
    environment.sign_in_to_keycloak()
    assert can_create()

    # A Keycloak session of another user does not count.
    environment.keycloak_keeper.adopt(
        gitlab_url=fake_gitlab.keycloak_url,
        client_id=KEYCLOAK_CLIENT_ID,
        session=GitLabSession(
            tokens=GitLabTokens(
                access_token=create_jwt(
                    {"groups": [PLATFORM_ADMINS], "exp": time.time() + 300}
                ),
                refresh_token=None,
                expires_at=time.time() + 300,
            ),
            user=GitLabUser("other", "Other", "other@example.org"),
        ),
    )
    assert not can_create()
    environment.sign_in_to_keycloak()
    assert can_create()
    # The simulated catalog never creates.
    settings.catalog_provider = "fake"
    assert not can_create()


def test_007_skeleton_is_the_one_of_strictdoc_new_with_the_title(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    title = 'Say "hello" \\ and l\'été'
    folder = tmp_path / "project"

    written = write_project_skeleton(str(folder), title)

    _, template_files = NewCommand._get_template_files(tmp_path / "template")
    assert {
        os.path.relpath(path_, folder).replace(os.sep, "/") for path_ in written
    } == SKELETON_FILES
    assert {
        os.path.relpath(path_, tmp_path / "template").replace(os.sep, "/")
        for path_ in template_files
    } == SKELETON_FILES
    config = runpy.run_path(str(folder / "strictdoc_config.py"))
    assert config["create_config"]().project_title == title
    assert "**UID**: HLR-1" in (
        folder / "docs" / "high_level_requirements.md"
    ).read_text(encoding="utf-8")

    # A skeleton with no title line is an error, not a silent default.
    monkeypatch.setattr(
        NewCommand,
        "_get_template_files",
        staticmethod(
            lambda output_path_: (
                [output_path_],
                {output_path_ / "strictdoc_config.py": "x = 1\n"},
            )
        ),
    )
    with pytest.raises(ValueError, match="no title"):
        write_project_skeleton(str(tmp_path / "other"), title)


# The collisions on the server.


def test_008_a_project_at_the_path_is_a_collision(
    environment: Environment,
) -> None:
    fake_gitlab = environment.fake_gitlab
    fake_gitlab.add_project(
        5, "ISIS-SRS", "file:///x.git", DEVELOPER, subgroup="satellites"
    )
    environment.sign_in()
    client = create_catalog_client(
        load_settings(environment.settings_path), environment.keeper
    )

    for path_ in (PATH, "satellites/isis-srs", "SATELLITES/ISIS-srs"):
        collision = find_collision(client, "demo", path_)
        assert collision is not None, path_
        assert f"A project already has the path {path_}." == collision
    assert find_collision(client, "demo", "Satellites/Other") is None
    assert find_collision(client, "demo", "Free") is None


def test_009_a_folder_at_the_path_is_a_collision(
    environment: Environment,
) -> None:
    environment.fake_gitlab.add_group("demo/satellites/isis-srs")
    environment.sign_in()
    client = create_catalog_client(
        load_settings(environment.settings_path), environment.keeper
    )

    collision = find_collision(client, "demo", PATH)

    assert collision is not None
    assert "is already a folder of projects on the server" in collision


def test_010_a_project_at_a_parent_path_is_a_collision(
    environment: Environment,
) -> None:
    environment.fake_gitlab.add_project(6, "Satellites", "file:///x.git", 30)
    environment.sign_in()
    client = create_catalog_client(
        load_settings(environment.settings_path), environment.keeper
    )

    collision = find_collision(client, "demo", PATH)

    assert collision is not None
    assert collision.startswith("Satellites is a project")


def test_011_a_server_that_fails_during_the_check_creates_nothing(
    environment: Environment, client: TestClient, tmp_path: Path
) -> None:
    fake_gitlab = environment.fake_gitlab
    fake_gitlab.catalog_mode = CATALOG_UNAVAILABLE
    settings = load_settings(environment.settings_path)
    catalog_client = create_catalog_client(settings, environment.keeper)

    with pytest.raises(CreationError, match="cannot be reached"):
        find_collision(catalog_client, "demo", PATH)
    page = client.post(
        "/projects/create/check",
        data={"path": PATH, "title": TITLE, "folder": str(tmp_path / "p")},
    ).text

    assert 'data-testid="creation-message"' in page
    assert "The server cannot be reached to check the path" in page
    assert 'data-testid="creation-confirm"' not in page
    assert fake_gitlab.created_project_paths == []
    assert fake_gitlab.created_group_paths == []
    assert not (tmp_path / "p").exists()


# Who creates.


def test_012_home_offers_the_creation_to_a_platform_administrator_only(
    environment: Environment, client: TestClient
) -> None:
    assert 'data-testid="create-project"' in client.get("/").text

    environment.fake_gitlab.keycloak_groups = [
        "/strictdoc/satellites/isis/admins"
    ]
    environment.sign_in_to_keycloak()

    assert 'data-testid="create-project"' not in client.get("/").text


def test_013_creation_routes_refuse_another_user(
    environment: Environment, client: TestClient, tmp_path: Path
) -> None:
    fake_gitlab = environment.fake_gitlab
    fake_gitlab.keycloak_groups = ["/strictdoc/satellites/isis/admins"]
    environment.sign_in_to_keycloak()
    folder = tmp_path / "project"
    values = {"path": PATH, "title": TITLE, "folder": str(folder)}
    authorization_count = len(fake_gitlab.authorization_requests)

    responses = [
        client.get("/projects/create"),
        client.post("/projects/create/check", data=values),
        client.post("/projects/create/confirm", data=values),
        client.get("/projects/create/jobs/0123456789abcdef"),
    ]

    for response_ in responses:
        assert response_.status_code == 403
        assert "Only the administrators of the platform" in response_.text
    assert len(fake_gitlab.authorization_requests) == authorization_count
    assert fake_gitlab.creation_tokens == []
    assert fake_gitlab.created_group_paths == []
    assert fake_gitlab.created_project_paths == []
    assert not folder.exists()


def test_027_creation_is_not_offered_offline_or_with_the_simulated_catalog(
    tmp_path: Path, fake_gitlab: FakeGitLab
) -> None:
    clock = Clock()
    environment = Environment(tmp_path, fake_gitlab, clock=clock)
    try:
        with environment.create_client() as client:
            environment.sign_in()
            assert 'data-testid="create-project"' in client.get("/").text

            # The server goes, the access tokens end: the status is offline.
            fake_gitlab.stop()
            clock.now += 7200 + 10
            environment.keeper.get_access_token()
            assert environment.keeper.status is SignInStatus.OFFLINE

            response = client.get("/projects/create")
            assert response.status_code == 403
            assert "needs the connection to the server" in response.text
            assert 'data-testid="create-project"' not in client.get("/").text
            for route_ in (
                "/projects/create/check",
                "/projects/create/confirm",
            ):
                response = client.post(
                    route_,
                    data={
                        "path": PATH,
                        "title": TITLE,
                        "folder": str(tmp_path / "p"),
                    },
                )
                assert response.status_code == 403

            # The simulated catalog has no creation.
            settings = load_settings(environment.settings_path)
            settings.catalog_provider = "fake"
            save_settings(settings, environment.settings_path)
            response = client.get("/projects/create")
            assert response.status_code == 403
            assert "not available with this catalog" in response.text
            assert 'data-testid="create-project"' not in client.get("/").text
        assert not (tmp_path / "p").exists()
    finally:
        environment.close()


# What the screens show.


def test_014_check_page_lists_the_five_groups(
    client: TestClient, tmp_path: Path
) -> None:
    form = client.get("/projects/create")
    assert form.status_code == 200
    assert 'data-testid="creation-path"' in form.text
    assert 'data-testid="creation-title"' in form.text
    assert 'data-testid="creation-folder"' in form.text

    page = client.post(
        "/projects/create/check",
        data={
            "path": f" /{PATH}/ ",
            "title": f"  {TITLE}  ",
            "folder": str(tmp_path / "project"),
        },
    ).text

    assert _get_groups(page) == [
        "/strictdoc/Satellites/ISIS-SRS/readers",
        "/strictdoc/Satellites/ISIS-SRS/reviewers",
        "/strictdoc/Satellites/ISIS-SRS/authors",
        "/strictdoc/Satellites/ISIS-SRS/publishers",
        "/strictdoc/Satellites/ISIS-SRS/admins",
    ]
    assert "demo/Satellites/ISIS-SRS" in page
    assert 'data-testid="creation-change"' in page
    # The folder is not made by the check.
    assert not (tmp_path / "project").exists()


def test_015_confirm_asks_a_permission_limited_to_the_creation(
    environment: Environment, client: TestClient, tmp_path: Path
) -> None:
    permission = _confirm(client, PATH, TITLE, tmp_path / "project")

    parts = urlparse(permission.location)
    query = {
        name_: values_[0] for name_, values_ in parse_qs(parts.query).items()
    }
    assert f"{parts.scheme}://{parts.netloc}" == environment.fake_gitlab.url
    assert parts.path == "/oauth/authorize"
    assert query["scope"] == "api"
    assert query["client_id"] == CLIENT_ID
    assert query["redirect_uri"] == f"http://127.0.0.1:{PORT}{CALLBACK_PATH}"
    assert query["code_challenge_method"] == "S256"
    assert len(query["code_challenge"]) > 0
    # Nothing is created before the permission, and the callback needs it.
    assert environment.fake_gitlab.created_project_paths == []
    assert not (tmp_path / "project").exists()
    public_path_checker = getattr(
        environment.application.state, PUBLIC_PATHS_STATE_NAME
    )[CALLBACK_PATH]
    assert public_path_checker({"state": [permission.state]})
    assert not public_path_checker({"state": ["unknown"]})


# The creation.


def test_016_creation_makes_the_project_and_sends_its_first_content(
    environment: Environment, client: TestClient, tmp_path: Path
) -> None:
    fake_gitlab = environment.fake_gitlab
    folder = tmp_path / "project"

    page = _create_project(client, PATH, TITLE, folder)

    assert 'data-state="done"' in page
    assert 'data-testid="creation-done"' in page
    assert (
        f"The project {PATH} is created and its first content is sent."
        in _get_text(page)
    )
    assert _get_groups(page) == get_groups_to_create(PATH)
    assert fake_gitlab.created_group_paths == ["demo/Satellites"]
    assert fake_gitlab.created_project_paths == ["demo/Satellites/ISIS-SRS"]
    # The bare repository has "main" with one record, which holds the skeleton.
    bare_path = environment.server_path / "demo/Satellites/ISIS-SRS.git"
    bare = Repo(bare_path)
    assert [head_.name for head_ in bare.heads] == ["main"]
    commits = list(bare.iter_commits("main"))
    assert len(commits) == 1
    assert commits[0].message.strip() == f"Create the project {TITLE}"
    assert commits[0].author.name == DISPLAY_NAME
    assert set(bare.git.ls_tree("-r", "--name-only", "main").split("\n")) == (
        SKELETON_FILES
    )
    bare.close()
    # The folder is the working copy of the project, which knows its server.
    project_id = environment.get_project_id("demo/Satellites/ISIS-SRS")
    working_copy = Repo(folder)
    assert working_copy.remotes.origin.url == f"file://{bare_path}"
    assert working_copy.active_branch.name == "main"
    working_copy.close()
    assert {
        path_ for path_ in _get_files(folder) if not path_.startswith(".git")
    } == SKELETON_FILES
    assert load_settings(environment.settings_path).project_folders == {
        project_id: str(folder)
    }
    # The catalog lists the project, which opens without asking for a folder.
    home = client.get("/").text
    assert "ISIS-SRS" in home
    response = client.post("/projects/open", data={"identifier": project_id})
    assert response.status_code == 303
    assert response.headers["location"].startswith("/jobs/")
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        status = client.get(response.headers["location"] + "/status").json()
        if status["state"] != "running":
            break
        time.sleep(0.05)
    assert status["state"] == "done", status
    assert [server_.folder for server_ in environment.servers] == [str(folder)]


def test_017_creation_token_is_revoked_and_written_nowhere(
    environment: Environment,
    client: TestClient,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    fake_gitlab = environment.fake_gitlab
    caplog.set_level(logging.DEBUG)
    session = environment.keeper.session
    assert session is not None
    session_token = session.tokens.access_token
    revocation_count = len(fake_gitlab.revoke_requests)
    permission = _confirm(client, PATH, TITLE, tmp_path / "project")
    pages = [_give_permission(client, permission)]
    pages.append(_wait_for_job(client, pages[0]))

    creation_tokens = set(fake_gitlab.creation_tokens)
    api_tokens = {
        token_
        for token_, scope_ in fake_gitlab.token_scopes.items()
        if scope_ == "api"
    }
    assert len(creation_tokens) == 1
    assert creation_tokens == api_tokens
    # The token and its refresh token were revoked, and nothing else.
    assert creation_tokens <= set(fake_gitlab.revoked_tokens)
    assert len(fake_gitlab.revoke_requests) == revocation_count + 2
    # The token of the session never had the scope of the creation.
    assert "api" not in fake_gitlab.token_scopes[session_token].split()
    assert session_token not in fake_gitlab.revoked_tokens
    # Nothing keeps the token: no file, no record of the keyring, no log, no
    # page, no setting.
    # Every token that was revoked is one of the creation: the access token
    # and its refresh token. The tokens of the session are still good.
    assert len(fake_gitlab.revoked_tokens) == 2
    secrets = {token_.encode("ascii") for token_ in fake_gitlab.revoked_tokens}
    machine = Path(os.environ["HOME"]).parent
    for root_ in (tmp_path, machine):
        for path_ in root_.rglob("*"):
            if path_.is_file() and not path_.is_symlink():
                content = path_.read_bytes()
                for secret_ in secrets:
                    assert secret_ not in content, path_
    assert (tmp_path / "project" / ".git" / "config").is_file()
    for store_ in (environment.keeper_store, environment.keycloak_store):
        for secret_ in secrets:
            assert all(
                secret_.decode() not in value_
                for value_ in store_._secrets.values()
            )
    for secret_ in secrets:
        assert secret_.decode() not in caplog.text
        assert all(secret_.decode() not in page_ for page_ in pages)
    # The environment of Git never held it either: the first sending went
    # with the ordinary token (see the fake: no creation request used it).
    assert session_token not in fake_gitlab.creation_tokens


def test_018_a_permission_of_another_account_is_refused(
    environment: Environment, client: TestClient, tmp_path: Path
) -> None:
    fake_gitlab = environment.fake_gitlab
    fake_gitlab.other_user_scopes = {"api"}
    folder = tmp_path / "project"
    permission = _confirm(client, PATH, TITLE, folder)

    page = _give_permission(client, permission)

    assert "The permission was given by another account than yours" in page
    assert "Nothing was created." in page
    assert fake_gitlab.created_group_paths == []
    assert fake_gitlab.created_project_paths == []
    assert fake_gitlab.creation_tokens == []
    api_tokens = {
        token_
        for token_, scope_ in fake_gitlab.token_scopes.items()
        if scope_ == "api"
    }
    assert len(api_tokens) == 1
    assert api_tokens <= set(fake_gitlab.revoked_tokens)
    assert not folder.exists()
    assert load_settings(environment.settings_path).project_folders == {}


@pytest.mark.parametrize("is_folder_present", [False, True])
def test_019_a_refusal_of_the_server_puts_the_folder_back(
    environment: Environment,
    client: TestClient,
    tmp_path: Path,
    is_folder_present: bool,
) -> None:
    fake_gitlab = environment.fake_gitlab
    fake_gitlab.creation_mode = CREATE_FORBIDDEN
    folder = tmp_path / "project"
    if is_folder_present:
        folder.mkdir()

    page = _create_project(client, "ISIS-SRS", TITLE, folder)

    text = _get_text(page)
    assert 'data-state="failed"' in page
    assert 'data-testid="creation-error"' in page
    assert (
        "The project cannot be created. Nothing was created on the server"
        in (text)
    )
    assert f"the folder {folder} is as it was before" in text
    assert "Your account may not create projects under demo" in text
    assert folder.is_dir() is is_folder_present
    assert not folder.exists() or list(folder.iterdir()) == []
    assert fake_gitlab.created_project_paths == []
    assert fake_gitlab.projects == {}
    assert load_settings(environment.settings_path).project_folders == {}
    # The groups of Keycloak are not listed for a project that does not exist.
    assert 'data-testid="creation-group"' not in page
    assert 'data-testid="creation-open"' not in page
    assert all(
        token_ in fake_gitlab.revoked_tokens
        for token_ in fake_gitlab.creation_tokens
    )


def test_020_a_collision_found_at_creation_time_creates_nothing(
    environment: Environment, client: TestClient, tmp_path: Path
) -> None:
    fake_gitlab = environment.fake_gitlab
    folder = tmp_path / "project"
    permission = _confirm(client, PATH, TITLE, folder)
    # Somebody makes the project between the check and the permission, in
    # another case.
    fake_gitlab.add_project(
        9, "isis-srs", "file:///x.git", DEVELOPER, subgroup="satellites"
    )

    page = _wait_for_job(client, _give_permission(client, permission))

    assert 'data-state="failed"' in page
    assert f"A project already has the path {PATH}." in _get_text(page)
    assert not folder.exists()
    assert fake_gitlab.created_group_paths == []
    assert fake_gitlab.created_project_paths == []
    assert list(fake_gitlab.projects) == [9]
    assert all(
        token_ in fake_gitlab.revoked_tokens
        for token_ in fake_gitlab.token_scopes
        if fake_gitlab.token_scopes[token_] == "api"
    )


def test_021_server_folders_left_empty_are_named(
    environment: Environment, client: TestClient, tmp_path: Path
) -> None:
    fake_gitlab = environment.fake_gitlab
    fake_gitlab.creation_mode = CREATE_FORBIDDEN

    page = _create_project(client, PATH, TITLE, tmp_path / "project")

    assert fake_gitlab.created_group_paths == ["demo/Satellites"]
    assert 'data-testid="creation-notice"' in page
    assert (
        "These folders were created on the server and stay empty: "
        "demo/Satellites." in _get_text(page)
    )
    assert not (tmp_path / "project").exists()


def test_022_a_failed_first_sending_keeps_the_project_and_the_folder(
    environment: Environment, client: TestClient, tmp_path: Path
) -> None:
    fake_gitlab = environment.fake_gitlab
    fake_gitlab.creation_mode = CREATE_MISSING_REPOSITORY
    folder = tmp_path / "project"

    page = _create_project(client, PATH, TITLE, folder)

    text = _get_text(page)
    assert 'data-state="done"' in page
    assert "is created, but its first content is not sent yet" in text
    assert (
        f"It stays in {folder} and leaves as soon as the server accepts it"
        in (text)
    )
    assert _get_groups(page) == get_groups_to_create(PATH)
    assert fake_gitlab.created_project_paths == ["demo/Satellites/ISIS-SRS"]
    project_id = environment.get_project_id("demo/Satellites/ISIS-SRS")
    assert load_settings(environment.settings_path).project_folders == {
        project_id: str(folder)
    }
    unsent = DesktopGitService(str(folder), GitAccess()).read_unsent_commits(
        str(folder)
    )
    assert unsent is not None
    assert unsent.count == 1
    assert (folder / ".git").is_dir()
    assert sorted(
        path_ for path_ in _get_files(folder) if not path_.startswith(".git")
    ) == sorted(SKELETON_FILES)
    assert 'data-testid="creation-open"' in page


def test_023_a_lost_answer_is_settled_by_reading_the_project(
    environment: Environment, client: TestClient, tmp_path: Path
) -> None:
    fake_gitlab = environment.fake_gitlab
    fake_gitlab.creation_mode = CREATE_LOST_ANSWER
    folder = tmp_path / "project"

    page = _create_project(client, PATH, TITLE, folder)

    assert 'data-state="done"' in page
    assert "is created and its first content is sent" in _get_text(page)
    assert fake_gitlab.created_project_paths == ["demo/Satellites/ISIS-SRS"]
    bare = Repo(environment.server_path / "demo/Satellites/ISIS-SRS.git")
    assert [head_.name for head_ in bare.heads] == ["main"]
    bare.close()
    assert len(load_settings(environment.settings_path).project_folders) == 1


def test_023b_a_lost_answer_without_creator_keeps_the_folder(
    environment: Environment,
    client: TestClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_gitlab = environment.fake_gitlab
    fake_gitlab.creation_mode = CREATE_LOST_ANSWER
    send_json = fake_gitlab.send_json

    def send_json_without_creator(
        handler: Any, status: int, body: Dict[str, Any]
    ) -> None:
        # The project loses its creator before the lost answer is sent, so
        # that the read of the project cannot come first.
        if status == 503:
            for project_ in fake_gitlab.projects.values():
                project_.pop("creator_id", None)
        send_json(handler, status, body)

    monkeypatch.setattr(fake_gitlab, "send_json", send_json_without_creator)
    folder = tmp_path / "project"

    page = _create_project(client, PATH, TITLE, folder)

    assert 'data-state="done"' not in page
    assert "which may exist: refresh the catalog" in _get_text(page)
    assert (folder / "strictdoc_config.py").is_file()
    assert os.path.isdir(folder / ".git")
    assert len(load_settings(environment.settings_path).project_folders) == 0


def test_023c_a_lost_answer_with_an_unknown_account_keeps_the_folder(
    environment: Environment, client: TestClient, tmp_path: Path
) -> None:
    fake_gitlab = environment.fake_gitlab
    fake_gitlab.creation_mode = CREATE_LOST_ANSWER
    session = environment.keeper.session
    assert session is not None
    # The session of an account whose number is not known.
    environment.keeper._session = dataclasses.replace(
        session, user=dataclasses.replace(session.user, user_id=0)
    )
    folder = tmp_path / "project"

    page = _create_project(client, PATH, TITLE, folder)

    assert 'data-state="done"' not in page
    assert "which may exist: refresh the catalog" in _get_text(page)
    assert (folder / "strictdoc_config.py").is_file()
    assert os.path.isdir(folder / ".git")


def test_024_unknown_state_or_refused_permission_creates_nothing(
    environment: Environment, client: TestClient, tmp_path: Path
) -> None:
    fake_gitlab = environment.fake_gitlab
    folder = tmp_path / "project"
    public_path_checker = getattr(
        environment.application.state, PUBLIC_PATHS_STATE_NAME
    )[CALLBACK_PATH]
    token_request_count = len(fake_gitlab.token_requests)

    # A state that nobody started is not accepted without a session, and the
    # route that answers it creates nothing.
    assert not public_path_checker({"state": ["forged"]})
    assert not public_path_checker({})
    response = client.get(f"{CALLBACK_PATH}?state=forged&code=abc")
    assert 'data-testid="creation-continue"' not in response.text
    assert "not valid or has expired" in response.text

    # The user refuses on the page of the server.
    permission = _confirm(client, PATH, TITLE, folder)
    refused = client.get(
        f"{CALLBACK_PATH}?error=access_denied&state={permission.state}"
    )
    assert (
        "The server did not allow the creation (access_denied). Nothing was "
        "created." in _get_text(refused.text)
    )
    assert not public_path_checker({"state": [permission.state]})

    # The application of the server does not allow the scope.
    permission = _confirm(client, PATH, TITLE, folder)
    refused = client.get(
        f"{CALLBACK_PATH}?error=invalid_scope&state={permission.state}"
    )
    assert "does not let the application create projects" in refused.text

    assert len(fake_gitlab.token_requests) == token_request_count
    assert fake_gitlab.created_group_paths == []
    assert fake_gitlab.created_project_paths == []
    assert not folder.exists()
    # A state works once.
    again = client.get(f"{CALLBACK_PATH}?code=abc&state={permission.state}")
    assert "not valid or has expired" in again.text


def test_025_one_creation_at_a_time(
    tmp_path: Path,
    fake_gitlab: FakeGitLab,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entered = threading.Event()
    release = threading.Event()

    def create_blocked_client(gitlab_url: str, access_token: str) -> Any:
        entered.set()
        assert release.wait(WAIT_SECONDS)
        return create_gitlab_client(gitlab_url, access_token)

    monkeypatch.setattr(
        home_app,
        "ProjectCreator",
        functools.partial(ProjectCreator, create_client=create_blocked_client),
    )
    environment = Environment(tmp_path, fake_gitlab)
    try:
        with environment.create_client() as client:
            environment.sign_in()
            permission = _confirm(client, PATH, TITLE, tmp_path / "first")
            continue_page = _give_permission(client, permission)
            assert entered.wait(WAIT_SECONDS)

            # The first creation holds the work: a second confirmation waits.
            values = {
                "path": "Other",
                "title": "Other",
                "folder": str(tmp_path / "second"),
            }
            page = client.post("/projects/create/confirm", data=values).text
            assert 'data-testid="creation-message"' in page
            assert (
                "A project is being created: wait for the end, then try again."
                in _get_text(page)
            )

            release.set()
            final_page = _wait_for_job(client, continue_page)
            assert 'data-state="done"' in final_page
            assert not (tmp_path / "second").exists()
            # The work is free again.
            response = client.post("/projects/create/confirm", data=values)
            assert response.status_code == 303
    finally:
        release.set()
        environment.close()


def test_026_creation_screens_are_in_french_and_never_name_the_server(
    client: TestClient, tmp_path: Path
) -> None:
    def read_screens(path: str, folder: Path) -> List[str]:
        values = {"path": path, "title": TITLE, "folder": str(folder)}
        form = client.get("/projects/create").text
        confirm = client.post("/projects/create/check", data=values).text
        refused = client.post(
            "/projects/create/check", data={**values, "path": "a/readers"}
        ).text
        end = _create_project(client, path, TITLE, folder)
        return [_get_text(page_) for page_ in (form, confirm, refused, end)]

    i18n.set_language("en")
    form, confirm, refused, end = read_screens(
        "Satellites/ISIS-en", tmp_path / "en"
    )
    assert "Create a project" in form
    assert "Groups to create in Keycloak" in confirm
    assert "Create these five groups, with their parent groups" in confirm
    assert "Groups to create in Keycloak" in end
    assert "is created and its first content is sent." in end
    assert "is kept for the groups of the roles" in refused

    i18n.set_language("fr")
    form_fr, confirm_fr, refused_fr, end_fr = read_screens(
        "Satellites/ISIS-fr", tmp_path / "fr"
    )
    assert "Créer un projet" in form_fr
    assert "Groupes à créer dans Keycloak" in confirm_fr
    assert "Créez ces cinq groupes, avec leurs groupes parents" in confirm_fr
    assert "Groupes à créer dans Keycloak" in end_fr
    assert (
        "Le projet Satellites/ISIS-fr est créé et son premier contenu est "
        "envoyé." in end_fr
    )
    assert "est réservé aux groupes des rôles" in refused_fr
    # The tool and its words are never on a screen, in any language.
    for text_ in (form, confirm, refused, end, form_fr, confirm_fr, end_fr):
        assert BANNED_WORDS.search(text_) is None, text_
    assert BANNED_WORDS.search(refused_fr) is None


# The closing, the window, the texts of a failed preparation and the checks
# at each step.


def _get_api_tokens(fake_gitlab: FakeGitLab) -> List[str]:
    return [
        token_
        for token_, scope_ in fake_gitlab.token_scopes.items()
        if scope_ == "api"
    ]


def _wait_for_revocation(fake_gitlab: FakeGitLab) -> None:
    """The work ends with the revocation of its token: wait for it."""
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        api_tokens = _get_api_tokens(fake_gitlab)
        if len(api_tokens) > 0 and set(api_tokens) <= set(
            fake_gitlab.revoked_tokens
        ):
            return
        time.sleep(0.05)
    raise AssertionError("The token of the creation was not revoked.")


def _join_creation_threads() -> None:
    for thread_ in threading.enumerate():
        if thread_.name == "strictdoc-create-project":
            thread_.join(WAIT_SECONDS)


def test_028_closing_the_application_revokes_the_token_of_a_creation(
    tmp_path: Path,
    fake_gitlab: FakeGitLab,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entered = threading.Event()
    release = threading.Event()

    def create_blocked_client(gitlab_url: str, access_token: str) -> Any:
        entered.set()
        assert release.wait(WAIT_SECONDS)
        return create_gitlab_client(gitlab_url, access_token)

    monkeypatch.setattr(
        home_app,
        "ProjectCreator",
        functools.partial(ProjectCreator, create_client=create_blocked_client),
    )
    monkeypatch.setattr(project_creation, "CLOSE_WAIT_SECONDS", 0.2)
    environment = Environment(tmp_path, fake_gitlab)
    try:
        with environment.create_client() as client:
            environment.sign_in()
            permission = _confirm(client, PATH, TITLE, tmp_path / "first")
            _give_permission(client, permission)
            assert entered.wait(WAIT_SECONDS)
            revoked_before = list(fake_gitlab.revoked_tokens)
            api_tokens = _get_api_tokens(fake_gitlab)
            assert len(api_tokens) == 1
            assert api_tokens[0] not in revoked_before
        # The application closed while the work was held: the closing gave
        # the access token and the refresh token back.
        revoked_by_closing = fake_gitlab.revoked_tokens[len(revoked_before) :]
        assert api_tokens[0] in revoked_by_closing
        assert len(revoked_by_closing) == 2
    finally:
        release.set()
        _join_creation_threads()
        environment.close()
    # The work that ends later does not revoke a second time.
    assert len(fake_gitlab.revoked_tokens) == len(
        set(fake_gitlab.revoked_tokens)
    )


def test_029_with_the_window_a_refused_folder_can_be_changed(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    full = tmp_path / "full"
    full.mkdir()
    (full / "notes.txt").write_text("x", encoding="utf-8")
    answers: List[Optional[str]] = [
        str(full),
        str(tmp_path / "good"),
        str(tmp_path / "other"),
        None,
    ]
    initial_folders: List[str] = []

    def choose_folder(initial_folder: str) -> Optional[str]:
        initial_folders.append(initial_folder)
        return answers[len(initial_folders) - 1]

    monkeypatch.setattr(window, "is_window_open", lambda: True)
    monkeypatch.setattr(window, "choose_folder", choose_folder)
    values = {"path": PATH, "title": TITLE}
    check = "/projects/create/check"

    form = client.get("/projects/create").text
    assert 'data-testid="creation-choose"' in form
    assert 'data-testid="creation-folder-chosen"' not in form

    # The first folder is refused: it is shown, and it can be changed.
    refused = client.post(check, data={**values, "folder": ""}).text
    assert f"The folder {full} is not empty" in _get_text(refused)
    assert 'data-testid="creation-folder-chosen"' in refused
    assert str(full) in refused
    assert 'data-testid="creation-choose"' in refused
    assert len(initial_folders) == 1

    # The button opens the dialog again, whatever folder is shown.
    good = client.post(
        check, data={**values, "folder": str(full), "choose": "1"}
    ).text
    assert len(initial_folders) == 2
    assert 'data-testid="creation-confirm"' in good
    assert str(tmp_path / "good") in good

    # "Change" brings the form back with the folder, and the folder can be
    # changed there too.
    changed = client.get(
        "/projects/create",
        params={**values, "folder": str(tmp_path / "good")},
    ).text
    assert 'data-testid="creation-folder-chosen"' in changed
    assert 'data-testid="creation-choose"' in changed
    other = client.post(
        check, data={**values, "folder": str(tmp_path / "good"), "choose": "1"}
    ).text
    assert len(initial_folders) == 3
    assert str(tmp_path / "other") in other
    assert 'data-testid="creation-confirm"' in other

    # "Check" keeps the folder that is shown, with no dialog.
    kept = client.post(
        check, data={**values, "folder": str(tmp_path / "other")}
    ).text
    assert len(initial_folders) == 3
    assert 'data-testid="creation-confirm"' in kept

    # A dialog that is cancelled keeps the folder that was shown.
    cancelled = client.post(
        check, data={**values, "folder": str(tmp_path / "other"), "choose": "1"}
    ).text
    assert len(initial_folders) == 4
    assert 'data-testid="creation-confirm"' not in cancelled
    assert str(tmp_path / "other") in cancelled
    assert not (tmp_path / "good").exists()


def test_030_the_text_of_an_error_of_git_is_never_shown(
    environment: Environment,
    client: TestClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def fail_to_record(*arguments: Any) -> bool:
        del arguments
        raise GitCommandError("git commit", 128, stderr="fatal: boom-secret")

    monkeypatch.setattr(DesktopGitService, "commit_paths", fail_to_record)
    folder = tmp_path / "project"

    with caplog.at_level(logging.WARNING):
        page = _create_project(client, PATH, TITLE, folder)

    text = _get_text(page)
    assert 'data-state="failed"' in page
    assert (
        "The project cannot be created. Nothing was created on the server"
        in text
    )
    assert "could not be prepared" not in text
    for forbidden_ in ("boom-secret", "Cmd(", "git commit", "fatal"):
        assert forbidden_ not in text
    assert "GitCommandError" in caplog.text
    assert "boom-secret" not in caplog.text
    assert not folder.exists()
    assert environment.fake_gitlab.created_project_paths == []

    # The text of the disk is the only one that is given.
    def fail_to_write(*arguments: Any) -> List[str]:
        del arguments
        raise OSError("The disk is full")

    monkeypatch.setattr(
        project_creation, "write_project_skeleton", fail_to_write
    )
    page = _create_project(client, PATH, TITLE, folder)

    assert "The folder could not be prepared (The disk is full)." in _get_text(
        page
    )
    assert not folder.exists()


def test_031_the_texts_of_a_failed_preparation_are_translated(
    client: TestClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:

    def refuse_to_record(*arguments: Any) -> bool:
        del arguments
        return False

    monkeypatch.setattr(DesktopGitService, "commit_paths", refuse_to_record)
    folder = tmp_path / "project"
    i18n.set_language("fr")

    page = _create_project(client, PATH, TITLE, folder)

    text = _get_text(page)
    assert (
        "Le dossier n'a pas pu être préparé (Rien n'a été enregistré.)." in text
    )
    assert "Nothing was recorded" not in text
    assert not folder.exists()


def test_032_the_administrator_is_checked_when_the_permission_comes_back(
    environment: Environment, client: TestClient, tmp_path: Path
) -> None:
    fake_gitlab = environment.fake_gitlab
    folder = tmp_path / "project"
    permission = _confirm(client, PATH, TITLE, folder)
    # The user stops being a platform administrator on the page of the server.
    fake_gitlab.keycloak_groups = ["/strictdoc/satellites/isis/admins"]
    environment.sign_in_to_keycloak()
    token_request_count = len(fake_gitlab.token_requests)

    response = client.get(_authorize(permission.location))

    assert response.status_code == 403
    assert "Only the administrators of the platform" in response.text
    assert 'data-testid="creation-continue"' not in response.text
    # The code was not even exchanged, and the state does not work twice.
    assert len(fake_gitlab.token_requests) == token_request_count
    assert _get_api_tokens(fake_gitlab) == []
    assert fake_gitlab.created_project_paths == []
    assert not folder.exists()
    public_path_checker = getattr(
        environment.application.state, PUBLIC_PATHS_STATE_NAME
    )[CALLBACK_PATH]
    assert not public_path_checker({"state": [permission.state]})


def test_033_the_work_checks_the_administrator_again_before_any_call(
    environment: Environment,
    client: TestClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_gitlab = environment.fake_gitlab
    folder = tmp_path / "project"
    permission = _confirm(client, PATH, TITLE, folder)
    exchange_code = project_creation.exchange_code

    def exchange_then_lose_the_group(pending: Any, code: str) -> GitLabTokens:
        tokens = exchange_code(pending, code)
        # The route checked the administrator before this exchange; the
        # group goes between the route and the work.
        fake_gitlab.keycloak_groups = ["/strictdoc/satellites/isis/admins"]
        environment.sign_in_to_keycloak()
        return tokens

    monkeypatch.setattr(
        project_creation, "exchange_code", exchange_then_lose_the_group
    )

    response = client.get(_authorize(permission.location))
    assert 'data-testid="creation-continue"' in response.text
    _wait_for_revocation(fake_gitlab)
    _join_creation_threads()

    assert fake_gitlab.creation_tokens == []
    assert fake_gitlab.created_group_paths == []
    assert fake_gitlab.created_project_paths == []
    assert not folder.exists()
    assert load_settings(environment.settings_path).project_folders == {}


def test_034_a_root_that_the_account_cannot_read_creates_nothing(
    environment: Environment, client: TestClient, tmp_path: Path
) -> None:
    fake_gitlab = environment.fake_gitlab
    settings = load_settings(environment.settings_path)
    settings.gitlab_projects_root = "other/root"
    save_settings(settings, environment.settings_path)
    folder = tmp_path / "project"

    page = _create_project(client, PATH, TITLE, folder)

    assert 'data-state="failed"' in page
    assert (
        "The root of the projects other/root cannot be read on the server "
        "with your account." in _get_text(page)
    )
    # No folder is made at or above the root, and nothing is written.
    assert fake_gitlab.created_group_paths == []
    assert fake_gitlab.created_project_paths == []
    assert not folder.exists()
    assert 'data-testid="creation-group"' not in page


def test_035_a_second_permission_waits_for_the_creation_that_runs(
    tmp_path: Path,
    fake_gitlab: FakeGitLab,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    entered = threading.Event()
    release = threading.Event()

    def create_blocked_client(gitlab_url: str, access_token: str) -> Any:
        entered.set()
        assert release.wait(WAIT_SECONDS)
        return create_gitlab_client(gitlab_url, access_token)

    monkeypatch.setattr(
        home_app,
        "ProjectCreator",
        functools.partial(ProjectCreator, create_client=create_blocked_client),
    )
    environment = Environment(tmp_path, fake_gitlab)
    try:
        with environment.create_client() as client:
            environment.sign_in()
            # Both creations were confirmed while none ran.
            first = _confirm(client, PATH, TITLE, tmp_path / "first")
            second = _confirm(client, "Other", TITLE, tmp_path / "second")
            continue_page = _give_permission(client, first)
            assert entered.wait(WAIT_SECONDS)
            token_request_count = len(fake_gitlab.token_requests)

            page = _give_permission(client, second)

            assert (
                "A project is being created: wait for the end, then try again."
                in _get_text(page)
            )
            assert 'data-testid="creation-continue"' not in page
            # The code of the second permission was not exchanged.
            assert len(fake_gitlab.token_requests) == token_request_count
            assert len(_get_api_tokens(fake_gitlab)) == 1

            release.set()
            assert 'data-state="done"' in _wait_for_job(client, continue_page)
            assert not (tmp_path / "second").exists()
    finally:
        release.set()
        _join_creation_threads()
        environment.close()


@pytest.mark.parametrize(
    ("creation_mode", "is_sending_waiting"),
    [(CREATE_MISSING_REPOSITORY, True), (CREATE_GRANT, False)],
)
def test_036_a_first_sending_that_fails_wakes_the_send_queue(
    environment: Environment,
    client: TestClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    creation_mode: str,
    is_sending_waiting: bool,
) -> None:
    calls: List[Tuple[str, str]] = []
    notify = SendQueue.notify
    wake = SendQueue.wake

    def record_notify(self: SendQueue, folder: str) -> None:
        calls.append(("notify", folder))
        notify(self, folder)

    def record_wake(self: SendQueue) -> None:
        calls.append(("wake", ""))
        wake(self)

    monkeypatch.setattr(SendQueue, "notify", record_notify)
    monkeypatch.setattr(SendQueue, "wake", record_wake)
    environment.fake_gitlab.creation_mode = creation_mode
    folder = tmp_path / "project"

    page = _create_project(client, PATH, TITLE, folder)

    assert 'data-state="done"' in page
    if is_sending_waiting:
        assert ("notify", str(folder)) in calls
        assert calls.index(("notify", str(folder))) < calls.index(("wake", ""))
    else:
        assert ("notify", str(folder)) not in calls


def test_037_a_creation_can_start_after_a_refusal_of_another_account(
    environment: Environment, client: TestClient, tmp_path: Path
) -> None:
    fake_gitlab = environment.fake_gitlab
    fake_gitlab.other_user_scopes = {"api"}
    refused = _give_permission(
        client, _confirm(client, PATH, TITLE, tmp_path / "first")
    )
    assert "The permission was given by another account than yours" in refused

    fake_gitlab.other_user_scopes = set()
    page = _create_project(client, "Other", TITLE, tmp_path / "second")

    assert 'data-state="done"' in page
    assert "A project is being created" not in page


def test_038_closing_waits_a_little_for_the_work_and_names_what_is_left(
    tmp_path: Path,
    fake_gitlab: FakeGitLab,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    entered = threading.Event()
    release = threading.Event()

    def create_blocked_client(gitlab_url: str, access_token: str) -> Any:
        entered.set()
        assert release.wait(WAIT_SECONDS)
        return create_gitlab_client(gitlab_url, access_token)

    monkeypatch.setattr(
        home_app,
        "ProjectCreator",
        functools.partial(ProjectCreator, create_client=create_blocked_client),
    )
    monkeypatch.setattr(project_creation, "CLOSE_WAIT_SECONDS", 0.5)
    environment = Environment(tmp_path, fake_gitlab)
    folder = tmp_path / "first"
    caplog.set_level(logging.WARNING, logger=project_creation.__name__)
    try:
        with environment.create_client() as client:
            environment.sign_in()
            _give_permission(client, _confirm(client, PATH, TITLE, folder))
            assert entered.wait(WAIT_SECONDS)
            api_token = _get_api_tokens(fake_gitlab)[0]
            started_at = time.monotonic()
        waited_seconds = time.monotonic() - started_at
        # The closing waited for the work, and no longer than the delay.
        assert 0.5 <= waited_seconds < WAIT_SECONDS
        messages = [
            record_.getMessage()
            for record_ in caplog.records
            if record_.name == project_creation.__name__
        ]
        assert len(messages) == 1
        assert str(folder) in messages[0]
        assert "checking" in messages[0] or "preparing" in messages[0]
        assert api_token not in messages[0]
    finally:
        release.set()
        _join_creation_threads()
        environment.close()
