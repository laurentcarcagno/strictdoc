"""
The catalog is kept five minutes, and the last known list serves when the
server cannot be reached.
"""

import time
from pathlib import Path
from typing import Any, Callable, Iterator

import pytest
from starlette.testclient import TestClient

from strictdoc.features.desktop import catalog_cache
from strictdoc.features.desktop.catalog_cache import CachedCatalog
from strictdoc.features.desktop.settings import load_settings
from strictdoc.features.desktop.token_store import SignInStatus
from strictdoc.features.i18n import i18n
from strictdoc.features.project_catalog.catalog import (
    CatalogProject,
    CatalogRole,
)
from strictdoc.features.project_catalog.registry import create_catalog
from tests.end2end.desktop.fake_gitlab import (
    CATALOG_FORBIDDEN,
    DEVELOPER,
    REFRESH_INVALID_GRANT,
    USERNAME,
    FakeGitLab,
)
from tests.unit.strictdoc.features.desktop.test_project_roles import (
    IDENTIFIER,
    Environment,
)

CATALOG_ERROR = 'data-testid="catalog-error"'
LAST_KNOWN = 'data-testid="catalog-last-known"'
TOKEN_LIFETIME_SECONDS = 7200


class Clock:
    def __init__(self) -> None:
        self.now: float = time.time()

    def __call__(self) -> float:
        return self.now


@pytest.fixture(name="restore_language", autouse=True)
def fixture_restore_language() -> Iterator[None]:
    yield
    i18n.set_language(i18n.DEFAULT_LANGUAGE)


@pytest.fixture(name="fake_gitlab")
def fixture_fake_gitlab() -> Iterator[FakeGitLab]:
    with FakeGitLab() as fake_gitlab:
        yield fake_gitlab


@pytest.fixture(name="clock")
def fixture_clock() -> Clock:
    return Clock()


@pytest.fixture(name="environment")
def fixture_environment(
    tmp_path: Path, fake_gitlab: FakeGitLab, clock: Clock
) -> Iterator[Environment]:
    environment = Environment(tmp_path, fake_gitlab, clock=clock)
    yield environment
    environment.keeper.close()


def _create_client(environment: Environment) -> TestClient:
    return TestClient(environment.application, follow_redirects=False)


def _open_cloned_project(
    environment: Environment, client: TestClient, tmp_path: Path
) -> Path:
    """Open the project once, so that its folder is on the computer."""
    folder = tmp_path / "workspace"
    folder.mkdir()
    environment.open_project(client, folder)
    environment.manager.stop_servers()
    environment.principals.clear()
    environment.servers.clear()
    return folder


def test_001_the_home_reads_gitlab_once_in_five_minutes(
    environment: Environment, clock: Clock
) -> None:
    fake_gitlab = environment.fake_gitlab
    environment.sign_in()
    client = _create_client(environment)

    assert "ISIS" in client.get("/").text
    count = fake_gitlab.project_request_count
    assert count > 0

    assert "ISIS" in client.get("/").text
    assert fake_gitlab.project_request_count == count

    clock.now += 301
    assert "ISIS" in client.get("/").text
    assert fake_gitlab.project_request_count > count


def test_002_refresh_reads_the_catalog_again(environment: Environment) -> None:
    fake_gitlab = environment.fake_gitlab
    environment.sign_in()
    client = _create_client(environment)
    page = client.get("/").text
    assert 'data-testid="catalog-refresh"' in page
    count = fake_gitlab.project_request_count

    response = client.post("/catalog/refresh")

    assert response.status_code == 303
    assert response.headers["location"] == "/"
    assert fake_gitlab.project_request_count == count
    client.get("/")
    assert fake_gitlab.project_request_count > count


def test_003_a_new_session_reads_again_and_the_sign_out_forgets_the_list(
    environment: Environment,
) -> None:
    fake_gitlab = environment.fake_gitlab
    environment.sign_in()
    client = _create_client(environment)
    client.get("/")
    count = fake_gitlab.project_request_count

    environment.sign_in()
    client.get("/")

    assert fake_gitlab.project_request_count > count
    assert environment.catalog_cache.path.exists()

    client.post("/sign-out")

    assert not environment.catalog_cache.path.exists()


def test_004_gitlab_out_of_reach_shows_the_last_list(
    environment: Environment,
) -> None:
    environment.sign_in()
    client = _create_client(environment)
    client.get("/")
    client.post("/catalog/refresh")
    environment.fake_gitlab.stop()

    page = client.get("/").text

    assert "ISIS" in page
    assert LAST_KNOWN in page
    assert "this list dates from" in page
    assert CATALOG_ERROR not in page
    i18n.set_language("fr")
    assert "Le serveur ne répond pas" in client.get("/").text


def test_005_a_cloned_project_opens_without_network_with_the_last_role(
    environment: Environment, tmp_path: Path
) -> None:
    environment.fake_gitlab.access_levels[1] = DEVELOPER
    environment.sign_in()
    client = _create_client(environment)
    folder = _open_cloned_project(environment, client, tmp_path)
    environment.fake_gitlab.stop()

    response = client.post("/projects/open", data={"identifier": IDENTIFIER})

    assert response.status_code == 303
    _wait_for_job(client, response.headers["location"])
    assert len(environment.servers) == 1
    assert environment.servers[0].folder == str(folder)
    principal = environment.get_principal()
    assert principal is not None
    assert (principal.user, principal.role) == (USERNAME, "author")
    assert environment.principals.get_role(IDENTIFIER) == "author"


def test_006_offline_after_the_end_of_the_token_the_project_opens_too(
    environment: Environment, tmp_path: Path, clock: Clock
) -> None:
    environment.fake_gitlab.access_levels[1] = DEVELOPER
    environment.sign_in()
    client = _create_client(environment)
    _open_cloned_project(environment, client, tmp_path)
    environment.fake_gitlab.stop()
    clock.now += TOKEN_LIFETIME_SECONDS + 10

    response = client.post("/projects/open", data={"identifier": IDENTIFIER})

    assert environment.keeper.status is SignInStatus.OFFLINE
    assert response.status_code == 303
    _wait_for_job(client, response.headers["location"])
    assert len(environment.servers) == 1
    assert environment.principals.get_role(IDENTIFIER) == "author"


def test_007_a_project_not_on_this_computer_is_not_opened_offline(
    environment: Environment, tmp_path: Path
) -> None:
    environment.sign_in()
    client = _create_client(environment)
    client.get("/")
    environment.fake_gitlab.stop()
    folder = tmp_path / "empty"
    folder.mkdir()

    response = client.post(
        "/projects/folder",
        data={"identifier": IDENTIFIER, "folder": str(folder)},
    )

    assert response.status_code == 200
    assert "this project is not on this computer yet" in response.text
    assert environment.servers == []
    assert list(folder.iterdir()) == []


def test_008_the_list_of_another_user_is_not_used(
    environment: Environment,
) -> None:
    settings = load_settings(environment.settings_path)
    environment.catalog_cache.save(
        CachedCatalog(
            gitlab_url=settings.gitlab_url,
            projects_root=settings.gitlab_projects_root,
            username="someone_else",
            display_name="Someone Else",
            email="else@example.org",
            saved_at=environment.catalog_cache.now(),
            projects=(
                CatalogProject(
                    identifier=IDENTIFIER,
                    title="ISIS",
                    display_path="satellites/ISIS",
                    description="",
                    clone_url=environment.clone_url,
                    role=CatalogRole.ADMINISTRATOR,
                ),
            ),
        )
    )
    environment.sign_in()
    environment.fake_gitlab.stop()
    client = _create_client(environment)

    page = client.get("/").text

    assert CATALOG_ERROR in page
    assert "The server cannot be reached and the list" in page
    assert "GitLab" not in page
    assert "ISIS" not in page
    assert LAST_KNOWN not in page
    i18n.set_language("fr")
    assert "Le serveur ne répond pas et la liste" in client.get("/").text
    response = client.post("/projects/open", data={"identifier": IDENTIFIER})
    assert response.status_code == 200
    assert environment.servers == []


def test_009_a_refusal_of_gitlab_does_not_use_the_last_list(
    environment: Environment,
) -> None:
    environment.sign_in()
    client = _create_client(environment)
    assert "ISIS" in client.get("/").text
    environment.fake_gitlab.catalog_mode = CATALOG_FORBIDDEN

    client.post("/catalog/refresh")
    page = client.get("/").text

    assert CATALOG_ERROR in page
    assert LAST_KNOWN not in page
    assert "ISIS" not in page


def test_010_a_refused_renewal_ends_the_session_and_nothing_opens(
    environment: Environment, tmp_path: Path, clock: Clock
) -> None:
    environment.fake_gitlab.access_levels[1] = DEVELOPER
    environment.sign_in()
    client = _create_client(environment)
    _open_cloned_project(environment, client, tmp_path)
    environment.fake_gitlab.refresh_mode = REFRESH_INVALID_GRANT
    clock.now += TOKEN_LIFETIME_SECONDS + 10

    response = client.post("/projects/open", data={"identifier": IDENTIFIER})

    assert response.status_code == 200
    assert environment.keeper.status is SignInStatus.SIGNED_OUT
    assert environment.servers == []
    page = client.get("/").text
    assert LAST_KNOWN not in page
    assert "ISIS" not in page
    assert not environment.catalog_cache.path.exists()


def test_011_a_reading_begun_before_a_sign_out_does_not_write_the_list(
    environment: Environment, monkeypatch: pytest.MonkeyPatch
) -> None:
    environment.sign_in()
    client = _create_client(environment)
    # The listener of the session calls clear() when the session ends.
    _run_during_the_reading(monkeypatch, environment.catalog_cache.clear)

    assert "ISIS" in client.get("/").text

    assert not environment.catalog_cache.path.exists()


def test_012_a_reading_begun_before_a_refresh_does_not_cancel_it(
    environment: Environment, monkeypatch: pytest.MonkeyPatch, clock: Clock
) -> None:
    fake_gitlab = environment.fake_gitlab
    environment.sign_in()
    client = _create_client(environment)
    client.get("/")
    clock.now += 301
    _run_during_the_reading(monkeypatch, environment.catalog_cache.expire)
    client.get("/")
    count = fake_gitlab.project_request_count

    client.get("/")

    assert fake_gitlab.project_request_count > count


def test_013_the_next_launch_reads_the_catalog_again(
    environment: Environment,
) -> None:
    fake_gitlab = environment.fake_gitlab
    environment.sign_in()
    client = _create_client(environment)
    client.get("/")
    count = fake_gitlab.project_request_count
    # The cache is fresh: the same launch does not read again.
    client.get("/")
    assert fake_gitlab.project_request_count == count
    # A new launch has no session in memory, only the record of the last one.
    environment.keeper._session = None
    settings = load_settings(environment.settings_path)

    environment.keeper.restore(
        gitlab_url=settings.gitlab_url, client_id=settings.oauth_client_id
    )

    client.get("/")
    assert fake_gitlab.project_request_count > count


def _run_during_the_reading(
    monkeypatch: pytest.MonkeyPatch, action: Callable[[], Any]
) -> None:
    """Run the action once, after the reading began and before it ends."""
    is_done = False

    def create_catalog_with_action(settings: Any, gitlab_client: Any) -> Any:
        nonlocal is_done
        if not is_done:
            is_done = True
            action()
        return create_catalog(settings, gitlab_client)

    monkeypatch.setattr(
        catalog_cache, "create_catalog", create_catalog_with_action
    )


def _wait_for_job(client: TestClient, job_url: str) -> None:
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        status = client.get(job_url + "/status").json()
        if status["state"] != "running":
            assert status["state"] == "done", status
            return
        time.sleep(0.05)
    raise AssertionError("The job did not end.")
