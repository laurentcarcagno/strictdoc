import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

import pytest
from git import Actor, Repo
from starlette.testclient import TestClient

from strictdoc.features.desktop import window
from strictdoc.features.desktop.home_app import create_home_app
from strictdoc.features.desktop.project_opener import ProjectOpener
from strictdoc.features.desktop.project_runtime import get_project_runtime
from strictdoc.features.desktop.project_servers import ProjectServerManager
from strictdoc.features.desktop.send_queue import SendQueue
from strictdoc.features.desktop.settings import (
    DesktopSettings,
    load_settings,
    save_settings,
)
from strictdoc.features.desktop.workspace import normalize_clone_url
from strictdoc.features.i18n import i18n

IDENTIFIER = "demo/isis"
ACTOR = Actor("Test", "test@example.org")
START_URL = "http://127.0.0.1:5999/__desktop/start?code=abc"
DIRECT_URL = "http://127.0.0.1:5999/"


class FakeProjectServer:
    def __init__(self, folder: str) -> None:
        self.folder: str = folder
        self.is_running: bool = False
        self.is_bootstrapped: bool = False
        self.start_url: str = START_URL
        self.direct_url: str = DIRECT_URL

    def set_bootstrap_listener(self, listener: Any) -> None:
        del listener

    def start(self) -> None:
        self.is_running = True

    def wait_until_ready(self) -> None:
        # The folder holds the project when the server starts.
        assert os.path.isfile(os.path.join(self.folder, "doc.sdoc"))

    def stop(self) -> None:
        self.is_running = False


class Environment:
    def __init__(self, tmp_path: Path) -> None:
        self.tmp_path: Path = tmp_path
        self.settings_path: Path = tmp_path / "config" / "settings.json"
        self.servers: List[FakeProjectServer] = []
        self.clone_url: str = self._create_bare_repository()
        self._write_catalog(self.clone_url)
        self.updated_folders: List[str] = []
        self.manager: ProjectServerManager = ProjectServerManager(
            server_factory=self._create_server,
            updater=self._update,
            settings_path=self.settings_path,
            eviction_delay_seconds=0,
        )
        self.opener: ProjectOpener = ProjectOpener(
            manager=self.manager, settings_path=self.settings_path
        )
        self.application = create_home_app(
            settings_path=self.settings_path, opener=self.opener
        )

    def write_catalog(self, clone_url: str) -> None:
        self._write_catalog(clone_url)

    def get_project_folders(self) -> Dict[str, str]:
        return load_settings(self.settings_path).project_folders

    def _update(self, folder: str) -> bool:
        self.updated_folders.append(folder)
        return False

    def _create_server(
        self, folder: str, identity: object = None
    ) -> FakeProjectServer:
        del identity
        server = FakeProjectServer(folder)
        self.servers.append(server)
        return server

    def _create_bare_repository(self) -> str:
        work_path = self.tmp_path / "work"
        work_path.mkdir()
        (work_path / "doc.sdoc").write_text("[DOCUMENT]\nTITLE: Doc\n")
        work_repo = Repo.init(work_path)
        work_repo.index.add(["doc.sdoc"])
        actor = Actor("Test", "test@example.org")
        work_repo.index.commit(
            "Add the document", author=actor, committer=actor
        )
        work_repo.close()
        bare_path = self.tmp_path / "remote.git"
        Repo.clone_from(str(work_path), str(bare_path), bare=True).close()
        return f"file://{bare_path}"

    def _write_catalog(self, clone_url: str) -> None:
        catalog_path = self.tmp_path / "catalog.json"
        catalog_path.write_text(
            json.dumps(
                [
                    {
                        "identifier": IDENTIFIER,
                        "title": "ISIS",
                        "display_path": "Satellites/ISIS",
                        "description": "",
                        "clone_url": clone_url,
                        "role": "author",
                    }
                ]
            ),
            encoding="utf-8",
        )
        save_settings(
            DesktopSettings(
                catalog_provider="fake", fake_catalog_path=str(catalog_path)
            ),
            self.settings_path,
        )


@pytest.fixture(name="environment")
def fixture_environment(tmp_path: Path) -> Environment:
    return Environment(tmp_path)


@pytest.fixture(name="client")
def fixture_client(environment: Environment) -> Iterator[TestClient]:
    # The context manager runs the shutdown of the application.
    with TestClient(environment.application, follow_redirects=False) as client_:
        yield client_


def _wait_for_job(client: TestClient, job_url: str) -> Dict[str, Any]:
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        status: Dict[str, Any] = client.get(job_url + "/status").json()
        if status["state"] != "running":
            return status
        time.sleep(0.05)
    raise AssertionError("The job did not end.")


def _post_folder(client: TestClient, folder: Optional[str]) -> Any:
    data = {"identifier": IDENTIFIER}
    if folder is not None:
        data["folder"] = folder
    return client.post("/projects/folder", data=data)


def test_001_first_choice_asks_for_a_folder(client: TestClient) -> None:
    response = client.post("/projects/open", data={"identifier": IDENTIFIER})

    assert response.status_code == 200
    assert 'data-testid="folder-input"' in response.text
    assert 'data-testid="folder-message"' not in response.text


def test_002_folder_that_is_not_empty_is_refused_and_nothing_is_written(
    client: TestClient, environment: Environment, tmp_path: Path
) -> None:
    folder = tmp_path / "notes"
    folder.mkdir()
    (folder / "notes.txt").write_text("notes")

    response = _post_folder(client, str(folder))

    assert response.status_code == 200
    assert 'data-testid="folder-message"' in response.text
    assert "is not empty" in response.text
    assert environment.get_project_folders() == {}
    assert environment.servers == []
    assert os.listdir(folder) == ["notes.txt"]


def test_003_empty_folder_gets_the_clone_and_is_remembered(
    client: TestClient, environment: Environment, tmp_path: Path
) -> None:
    folder = tmp_path / "workspace"
    folder.mkdir()

    response = _post_folder(client, str(folder))

    assert response.status_code == 303
    job_url = response.headers["location"]
    assert job_url.startswith("/jobs/")
    page = client.get(job_url)
    assert 'data-testid="job-cloning"' in page.text
    status = _wait_for_job(client, job_url)
    assert status["state"] == "done"
    assert status["url"] == START_URL
    assert (folder / "doc.sdoc").is_file()
    assert environment.get_project_folders() == {IDENTIFIER: str(folder)}
    assert [server_.folder for server_ in environment.servers] == [str(folder)]


def test_004_open_project_is_joined_without_a_new_server(
    client: TestClient, environment: Environment, tmp_path: Path
) -> None:
    folder = tmp_path / "workspace"
    folder.mkdir()
    job_url = _post_folder(client, str(folder)).headers["location"]
    _wait_for_job(client, job_url)

    response = client.post("/projects/open", data={"identifier": IDENTIFIER})

    # No job, no check of the folder: the address of the running server.
    assert response.status_code == 303
    assert response.headers["location"] == START_URL
    assert environment.get_project_folders() == {IDENTIFIER: str(folder)}
    assert len(environment.servers) == 1
    assert environment.servers[0].is_running


def test_004b_window_that_has_the_cookie_gets_the_direct_address(
    client: TestClient, environment: Environment, tmp_path: Path
) -> None:
    folder = tmp_path / "workspace"
    folder.mkdir()
    job_url = _post_folder(client, str(folder)).headers["location"]
    _wait_for_job(client, job_url)
    environment.servers[0].is_bootstrapped = True

    response = client.post("/projects/open", data={"identifier": IDENTIFIER})

    assert response.headers["location"] == DIRECT_URL


def test_004c_home_page_marks_the_open_projects(
    client: TestClient, tmp_path: Path
) -> None:
    assert 'data-open="true"' not in client.get("/").text
    folder = tmp_path / "workspace"
    folder.mkdir()
    _wait_for_job(client, _post_folder(client, str(folder)).headers["location"])

    page = client.get("/").text

    assert 'data-open="true"' in page
    assert 'data-testid="catalog-project-opened"' in page


def test_005_folder_that_disappeared_is_said_and_asked_again(
    client: TestClient, environment: Environment, tmp_path: Path
) -> None:
    missing_folder = tmp_path / "gone"
    save_settings(
        DesktopSettings(
            catalog_provider="fake",
            fake_catalog_path=str(tmp_path / "catalog.json"),
            project_folders={IDENTIFIER: str(missing_folder)},
        ),
        environment.settings_path,
    )

    response = client.post("/projects/open", data={"identifier": IDENTIFIER})

    assert response.status_code == 200
    assert "no longer exists" in response.text
    assert str(missing_folder) in response.text
    assert 'data-testid="folder-input"' in response.text


def test_006_failed_clone_is_a_message_and_leaves_the_folder_empty(
    client: TestClient, environment: Environment, tmp_path: Path
) -> None:
    environment.write_catalog(f"file://{tmp_path}/absent.git")
    folder = tmp_path / "workspace"
    folder.mkdir()

    job_url = _post_folder(client, str(folder)).headers["location"]
    status = _wait_for_job(client, job_url)

    assert status["state"] == "failed"
    assert status["message"].startswith("The clone of the project failed")
    assert os.listdir(folder) == []
    assert environment.get_project_folders() == {}
    assert environment.servers == []


def test_007_folder_with_the_clone_of_the_project_is_used_as_it_is(
    client: TestClient, environment: Environment, tmp_path: Path
) -> None:
    folder = tmp_path / "existing"
    Repo.clone_from(environment.clone_url, str(folder)).close()

    response = _post_folder(client, str(folder))

    assert response.status_code == 303
    assert (
        'data-testid="job-opening"'
        in client.get(response.headers["location"]).text
    )
    assert _wait_for_job(client, response.headers["location"])["state"] == (
        "done"
    )


def test_008_unknown_project_is_a_message(client: TestClient) -> None:
    response = client.post("/projects/open", data={"identifier": "unknown"})

    assert response.status_code == 200
    assert "The project is not in the catalog." in response.text


def test_009_dialog_of_the_window_gives_the_folder(
    client: TestClient,
    environment: Environment,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    folder = tmp_path / "chosen"
    folder.mkdir()
    monkeypatch.setattr(window, "is_window_open", lambda: True)
    monkeypatch.setattr(window, "choose_folder", lambda _: str(folder))

    response = client.post("/projects/open", data={"identifier": IDENTIFIER})

    assert response.status_code == 303
    job_url = response.headers["location"]
    assert _wait_for_job(client, job_url)["state"] == "done"
    assert environment.get_project_folders() == {IDENTIFIER: str(folder)}


def test_010_cancelled_dialog_goes_back_to_the_catalog(
    client: TestClient,
    environment: Environment,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(window, "is_window_open", lambda: True)
    monkeypatch.setattr(window, "choose_folder", lambda _: None)

    response = client.post("/projects/open", data={"identifier": IDENTIFIER})

    assert response.status_code == 303
    assert response.headers["location"] == "/"
    assert environment.get_project_folders() == {}


def test_011_refused_folder_of_the_dialog_offers_the_dialog_again(
    client: TestClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    folder = tmp_path / "notes"
    folder.mkdir()
    (folder / "notes.txt").write_text("notes")
    monkeypatch.setattr(window, "is_window_open", lambda: True)
    monkeypatch.setattr(window, "choose_folder", lambda _: str(folder))

    response = client.post("/projects/open", data={"identifier": IDENTIFIER})

    assert response.status_code == 200
    assert "is not empty" in response.text
    assert 'data-testid="folder-choose"' in response.text
    assert 'data-testid="folder-input"' not in response.text


def test_012_empty_field_asks_for_a_path(client: TestClient) -> None:
    response = _post_folder(client, "  ")

    assert response.status_code == 200
    assert "Enter the path of a folder." in response.text


def test_013_servers_of_the_projects_stop_with_the_application(
    environment: Environment, tmp_path: Path
) -> None:
    folder = tmp_path / "workspace"
    folder.mkdir()
    with TestClient(environment.application, follow_redirects=False) as client:
        job_url = _post_folder(client, str(folder)).headers["location"]
        assert _wait_for_job(client, job_url)["state"] == "done"
        assert environment.servers[0].is_running

    assert not environment.servers[0].is_running


def test_014_unknown_job(client: TestClient) -> None:
    assert client.get("/jobs/unknown").headers["location"] == "/"
    assert client.get("/jobs/unknown/status").status_code == 404


def test_015_screens_are_in_french_when_the_language_is_french(
    client: TestClient, tmp_path: Path
) -> None:
    i18n.set_language("fr")
    try:
        ask_page = client.post(
            "/projects/open", data={"identifier": IDENTIFIER}
        )
        folder = tmp_path / "notes"
        folder.mkdir()
        (folder / "notes.txt").write_text("notes")
        refused_page = _post_folder(client, str(folder))
        empty_folder = tmp_path / "workspace"
        empty_folder.mkdir()
        job_url = _post_folder(client, str(empty_folder)).headers["location"]
        job_page = client.get(job_url)
        _wait_for_job(client, job_url)
    finally:
        i18n.set_language(i18n.DEFAULT_LANGUAGE)

    assert "Dossier du projet ISIS" in ask_page.text
    assert "Utiliser ce dossier" in ask_page.text
    assert "n&#39;est pas vide" in refused_page.text
    assert "Clonage du projet ISIS" in job_page.text
    assert "Retour au catalogue" in job_page.text


def _open_project(
    client: TestClient, tmp_path: Path, name: str = "workspace"
) -> Path:
    """Open the project in a new folder, and wait for its server."""
    folder = tmp_path / name
    folder.mkdir()
    job_url = _post_folder(client, str(folder)).headers["location"]
    assert _wait_for_job(client, job_url)["state"] == "done"
    return folder


def _commit_locally(folder: Path, name: str) -> None:
    (folder / name).write_text(name)
    repo = Repo(folder)
    repo.index.add([name])
    repo.index.commit(f"Add {name}", author=ACTOR, committer=ACTOR)
    repo.close()


def _count_commits(folder: Path) -> int:
    repo = Repo(folder)
    try:
        return len(list(repo.iter_commits()))
    finally:
        repo.close()


def _clone(environment: Environment, folder: Path) -> Path:
    Repo.clone_from(environment.clone_url, str(folder)).close()
    return folder


def _forget(client: TestClient, folder: Path) -> Any:
    return client.post(
        "/projects/forget/confirm",
        data={"identifier": IDENTIFIER, "folder": str(folder)},
    )


def _change_folder(client: TestClient, folder: Path) -> Any:
    return client.post(
        "/projects/change-folder/apply",
        data={"identifier": IDENTIFIER, "folder": str(folder)},
    )


def test_016_home_shows_the_folder_and_the_actions_of_a_project_on_the_computer(
    client: TestClient, tmp_path: Path
) -> None:
    before = client.get("/").text
    folder = _open_project(client, tmp_path)

    page = client.get("/").text
    client.post("/projects/close", data={"identifier": IDENTIFIER})
    closed_page = client.get("/").text

    assert 'data-testid="catalog-project-folder"' not in before
    assert 'data-testid="catalog-project-forget"' not in before
    assert f"Folder: {folder}" in page
    assert 'data-testid="catalog-project-close"' in page
    assert 'data-testid="catalog-project-change-folder"' in page
    assert 'data-testid="catalog-project-forget"' in page
    assert 'data-testid="catalog-project-close"' not in closed_page
    assert 'data-testid="catalog-project-forget"' in closed_page


def test_017_close_stops_the_server_and_keeps_the_folder(
    client: TestClient, environment: Environment, tmp_path: Path
) -> None:
    folder = _open_project(client, tmp_path)

    response = client.post("/projects/close", data={"identifier": IDENTIFIER})

    assert response.status_code == 303
    assert response.headers["location"] == "/"
    assert not environment.servers[0].is_running
    assert environment.get_project_folders() == {IDENTIFIER: str(folder)}
    reopening = client.post("/projects/open", data={"identifier": IDENTIFIER})
    assert reopening.status_code == 303
    assert reopening.headers["location"].startswith("/jobs/")
    assert _wait_for_job(client, reopening.headers["location"])["state"] == (
        "done"
    )
    assert len(environment.servers) == 2
    assert environment.servers[1].is_running


def test_018_close_is_refused_while_an_editor_is_open(
    client: TestClient, environment: Environment, tmp_path: Path
) -> None:
    folder = _open_project(client, tmp_path)
    leases = get_project_runtime(str(folder)).leases
    leases.renew("page-1")
    try:
        response = client.post(
            "/projects/close", data={"identifier": IDENTIFIER}
        )
    finally:
        leases.release("page-1")

    assert response.status_code == 200
    assert "An editor is open in this project" in response.text
    assert environment.servers[0].is_running
    assert environment.get_project_folders() == {IDENTIFIER: str(folder)}


def test_019_forget_page_names_the_folder_and_the_changes_not_sent(
    client: TestClient, tmp_path: Path
) -> None:
    folder = _open_project(client, tmp_path)
    _commit_locally(folder, "local.txt")

    response = client.post("/projects/forget", data={"identifier": IDENTIFIER})

    assert response.status_code == 200
    assert 'data-testid="forget-project"' in response.text
    assert str(folder) in response.text
    assert 'data-testid="forget-unsent"' in response.text
    assert "1 change of this folder is not sent yet" in response.text
    assert 'data-testid="forget-choice-waiting"' not in response.text
    assert "forgetting it closes it" in response.text


def test_020_forget_stops_the_server_and_keeps_the_folder(
    client: TestClient, environment: Environment, tmp_path: Path
) -> None:
    folder = _open_project(client, tmp_path)
    _commit_locally(folder, "local.txt")
    commit_count = _count_commits(folder)

    response = _forget(client, folder)

    assert response.status_code == 303
    assert response.headers["location"] == "/"
    assert environment.get_project_folders() == {}
    assert not environment.servers[0].is_running
    assert (folder / "doc.sdoc").is_file()
    assert (folder / "local.txt").is_file()
    assert _count_commits(folder) == commit_count


def test_021_forget_with_another_folder_changes_nothing(
    client: TestClient, environment: Environment, tmp_path: Path
) -> None:
    folder = _open_project(client, tmp_path)

    response = _forget(client, tmp_path / "other")

    assert response.status_code == 200
    assert "changed in the meantime" in response.text
    assert environment.get_project_folders() == {IDENTIFIER: str(folder)}
    assert environment.servers[0].is_running


def test_022_forget_is_refused_while_the_project_is_being_opened(
    client: TestClient,
    environment: Environment,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    is_released = threading.Event()
    monkeypatch.setattr(
        FakeProjectServer,
        "wait_until_ready",
        lambda _: is_released.wait(20),
    )
    folder = tmp_path / "workspace"
    folder.mkdir()
    job_url = _post_folder(client, str(folder)).headers["location"]
    try:
        # The job remembers the folder before it starts the server.
        deadline = time.monotonic() + 20
        while (
            len(environment.get_project_folders()) == 0
            and time.monotonic() < deadline
        ):
            time.sleep(0.05)
        assert environment.get_project_folders() == {IDENTIFIER: str(folder)}

        response = _forget(client, folder)

        assert response.status_code == 200
        assert "The project is being opened" in response.text
        assert environment.get_project_folders() == {IDENTIFIER: str(folder)}
    finally:
        is_released.set()
        assert _wait_for_job(client, job_url)["state"] == "done"


def test_022b_close_is_refused_while_the_project_is_being_opened(
    client: TestClient,
    environment: Environment,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    is_released = threading.Event()
    monkeypatch.setattr(
        FakeProjectServer,
        "wait_until_ready",
        lambda _: is_released.wait(20),
    )
    folder = tmp_path / "workspace"
    folder.mkdir()
    job_url = _post_folder(client, str(folder)).headers["location"]
    try:
        deadline = time.monotonic() + 20
        while (
            len(environment.get_project_folders()) == 0
            and time.monotonic() < deadline
        ):
            time.sleep(0.05)
        assert environment.get_project_folders() == {IDENTIFIER: str(folder)}

        response = client.post(
            "/projects/close", data={"identifier": IDENTIFIER}
        )

        assert response.status_code == 200
        assert "The project is being opened" in response.text
    finally:
        is_released.set()
        assert _wait_for_job(client, job_url)["state"] == "done"
    assert environment.servers[0].is_running


def test_023_forgotten_project_opens_again_from_the_same_folder(
    client: TestClient, environment: Environment, tmp_path: Path
) -> None:
    folder = _open_project(client, tmp_path)
    _commit_locally(folder, "local.txt")
    _forget(client, folder)

    asked = client.post("/projects/open", data={"identifier": IDENTIFIER})
    response = _post_folder(client, str(folder))

    assert 'data-testid="folder-input"' in asked.text
    assert response.status_code == 303
    assert (
        'data-testid="job-opening"'
        in client.get(response.headers["location"]).text
    )
    assert _wait_for_job(client, response.headers["location"])["state"] == (
        "done"
    )
    assert environment.get_project_folders() == {IDENTIFIER: str(folder)}
    assert (folder / "local.txt").is_file()
    assert environment.servers[-1].is_running


def test_024_change_folder_page_names_the_current_folder(
    client: TestClient, tmp_path: Path
) -> None:
    folder = _open_project(client, tmp_path)
    _commit_locally(folder, "local.txt")

    response = client.post(
        "/projects/change-folder", data={"identifier": IDENTIFIER}
    )

    assert response.status_code == 200
    assert 'data-testid="change-folder"' in response.text
    assert f"Current folder: {folder}" in response.text
    assert 'data-testid="change-folder-unsent"' in response.text
    assert "1 change of the current folder is not sent yet" in response.text
    assert "the change of folder closes it" in response.text
    assert 'data-testid="folder-input"' in response.text


def test_025_change_folder_refuses_an_empty_folder(
    client: TestClient, environment: Environment, tmp_path: Path
) -> None:
    folder = _open_project(client, tmp_path)
    empty_folder = tmp_path / "empty"
    empty_folder.mkdir()

    response = _change_folder(client, empty_folder)

    assert response.status_code == 200
    assert 'data-testid="folder-message"' in response.text
    assert "is empty" in response.text
    assert environment.get_project_folders() == {IDENTIFIER: str(folder)}
    assert environment.servers[0].is_running
    assert os.listdir(empty_folder) == []


def test_026_change_folder_refuses_the_clone_of_another_project(
    client: TestClient, environment: Environment, tmp_path: Path
) -> None:
    folder = _open_project(client, tmp_path)
    other_bare = tmp_path / "other.git"
    Repo.clone_from(environment.clone_url, str(other_bare), bare=True).close()
    other_clone = tmp_path / "other"
    Repo.clone_from(f"file://{other_bare}", str(other_clone)).close()

    response = _change_folder(client, other_clone)

    assert response.status_code == 200
    assert "another project" in response.text
    assert normalize_clone_url(f"file://{other_bare}") in response.text
    assert environment.get_project_folders() == {IDENTIFIER: str(folder)}
    assert environment.servers[0].is_running


def test_027_change_folder_refuses_the_current_folder(
    client: TestClient, environment: Environment, tmp_path: Path
) -> None:
    folder = _open_project(client, tmp_path)

    response = _change_folder(client, folder)

    assert response.status_code == 200
    assert "already the folder of the project" in response.text
    assert environment.get_project_folders() == {IDENTIFIER: str(folder)}
    assert environment.servers[0].is_running


def test_028_change_folder_refuses_the_folder_of_another_project(
    client: TestClient, environment: Environment, tmp_path: Path
) -> None:
    folder = _open_project(client, tmp_path)
    other_clone = _clone(environment, tmp_path / "other")
    settings = load_settings(environment.settings_path)
    settings.project_folders["other/project"] = str(other_clone)
    save_settings(settings, environment.settings_path)

    response = _change_folder(client, other_clone)

    assert response.status_code == 200
    assert "already used by another project" in response.text
    assert environment.get_project_folders() == {
        IDENTIFIER: str(folder),
        "other/project": str(other_clone),
    }
    assert environment.servers[0].is_running


def test_029_change_folder_opens_the_project_from_the_new_clone(
    client: TestClient, environment: Environment, tmp_path: Path
) -> None:
    folder = _open_project(client, tmp_path)
    commit_count = _count_commits(folder)
    second_clone = _clone(environment, tmp_path / "second")
    _commit_locally(second_clone, "second.txt")

    response = _change_folder(client, second_clone)

    assert response.status_code == 303
    assert response.headers["location"].startswith("/jobs/")
    assert (
        'data-testid="job-opening"'
        in client.get(response.headers["location"]).text
    )
    assert _wait_for_job(client, response.headers["location"])["state"] == (
        "done"
    )
    assert not environment.servers[0].is_running
    assert environment.servers[1].folder == str(second_clone)
    assert environment.servers[1].is_running
    assert environment.get_project_folders() == {IDENTIFIER: str(second_clone)}
    assert (folder / "doc.sdoc").is_file()
    assert _count_commits(folder) == commit_count


def test_029b_change_folder_is_in_the_settings_before_the_queue_hears_of_it(
    client: TestClient,
    environment: Environment,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    folder = _open_project(client, tmp_path)
    second_clone = _clone(environment, tmp_path / "second")
    # What the settings kept when the queue was told about the change.
    seen_by_the_queue: List[Dict[str, str]] = []
    original_forget_folder = SendQueue.forget_folder
    original_wake = SendQueue.wake

    def forget_folder(queue: SendQueue, folder_to_forget: str) -> None:
        seen_by_the_queue.append(environment.get_project_folders())
        original_forget_folder(queue, folder_to_forget)

    def wake(queue: SendQueue) -> None:
        seen_by_the_queue.append(environment.get_project_folders())
        original_wake(queue)

    monkeypatch.setattr(SendQueue, "forget_folder", forget_folder)
    monkeypatch.setattr(SendQueue, "wake", wake)
    # The job of the opening waits: only the route has run.
    is_released = threading.Event()
    monkeypatch.setattr(
        FakeProjectServer,
        "wait_until_ready",
        lambda _: is_released.wait(20),
    )
    new_state = {IDENTIFIER: str(second_clone)}
    try:
        response = _change_folder(client, second_clone)
    except BaseException:
        is_released.set()
        raise
    try:
        assert response.status_code == 303
        assert environment.get_project_folders() == new_state
        assert seen_by_the_queue == [new_state, new_state]
    finally:
        is_released.set()
    job_url = response.headers["location"]
    assert _wait_for_job(client, job_url)["state"] == "done"
    assert (folder / "doc.sdoc").is_file()


def test_030_change_folder_is_refused_while_an_editor_is_open(
    client: TestClient, environment: Environment, tmp_path: Path
) -> None:
    folder = _open_project(client, tmp_path)
    second_clone = _clone(environment, tmp_path / "second")
    leases = get_project_runtime(str(folder)).leases
    leases.renew("page-1")
    try:
        response = _change_folder(client, second_clone)
    finally:
        leases.release("page-1")

    assert response.status_code == 200
    assert "An editor is open in this project" in response.text
    assert environment.get_project_folders() == {IDENTIFIER: str(folder)}
    assert len(environment.servers) == 1
    assert environment.servers[0].is_running


def test_031_screens_of_the_actions_are_in_french(
    client: TestClient, environment: Environment, tmp_path: Path
) -> None:
    folder = _open_project(client, tmp_path)
    _commit_locally(folder, "local.txt")
    i18n.set_language("fr")
    try:
        home_page = client.get("/")
        forget_page = client.post(
            "/projects/forget", data={"identifier": IDENTIFIER}
        )
        change_page = client.post(
            "/projects/change-folder", data={"identifier": IDENTIFIER}
        )
        same_folder_page = _change_folder(client, folder)
    finally:
        i18n.set_language(i18n.DEFAULT_LANGUAGE)

    assert "Changer de dossier" in home_page.text
    assert "Oublier" in home_page.text
    assert "Oublier ce projet" in forget_page.text
    assert "n'est pas encore envoyée" in forget_page.text
    assert "Changer le dossier du projet ISIS" in change_page.text
    assert "Ce dossier est déjà celui du projet." in same_folder_page.text
    assert environment.servers[0].is_running


def test_032_a_page_of_the_summary_opens_with_a_new_server(
    client: TestClient, environment: Environment, tmp_path: Path
) -> None:
    _open_project(client, tmp_path)
    client.post("/projects/close", data={"identifier": IDENTIFIER})
    assert not environment.servers[0].is_running

    response = client.post(
        "/projects/open", data={"identifier": IDENTIFIER, "page": "comments"}
    )

    assert response.status_code == 303
    job_url, _, query = response.headers["location"].partition("?")
    assert job_url.startswith("/jobs/")
    assert query == "page=comments"
    # The page carries the key to the state of the job.
    assert (
        f'data-status-url="{job_url}/status?page=comments"'
        in client.get(response.headers["location"]).text
    )
    assert _wait_for_job(client, job_url)["state"] == "done"
    status = client.get(f"{job_url}/status", params={"page": "comments"}).json()
    assert status["url"] == START_URL + "&page=comments"
    assert len(environment.servers) == 2
    assert environment.servers[1].is_running


def test_033_a_running_project_opens_at_the_page(
    client: TestClient, environment: Environment, tmp_path: Path
) -> None:
    _open_project(client, tmp_path)

    not_started = client.post(
        "/projects/open", data={"identifier": IDENTIFIER, "page": "comments"}
    )
    environment.servers[0].is_bootstrapped = True
    started = client.post(
        "/projects/open", data={"identifier": IDENTIFIER, "page": "versions"}
    )

    assert not_started.headers["location"] == START_URL + "&page=comments"
    assert started.headers["location"] == "http://127.0.0.1:5999/diff"
    assert len(environment.servers) == 1


def test_034_an_unknown_page_is_ignored(
    client: TestClient, tmp_path: Path
) -> None:
    _open_project(client, tmp_path)

    running = client.post(
        "/projects/open", data={"identifier": IDENTIFIER, "page": "../x"}
    )
    client.post("/projects/close", data={"identifier": IDENTIFIER})
    closed = client.post(
        "/projects/open", data={"identifier": IDENTIFIER, "page": "//other"}
    )

    assert running.headers["location"] == START_URL
    assert closed.headers["location"].startswith("/jobs/")
    assert "?" not in closed.headers["location"]
    job_url = closed.headers["location"]
    assert _wait_for_job(client, job_url)["state"] == "done"
    status = client.get(f"{job_url}/status", params={"page": "//other"}).json()
    assert status["url"] == START_URL
    # The page of the job does not carry a key that is not on the list.
    job_page = client.get(job_url, params={"page": "../x"})
    assert f'data-status-url="{job_url}/status"' in job_page.text
    assert "page=" not in job_page.text


def test_035_the_summary_route_reads_the_kept_folders_without_a_server(
    client: TestClient, environment: Environment, tmp_path: Path
) -> None:
    _open_project(client, tmp_path)
    client.post("/projects/close", data={"identifier": IDENTIFIER})
    client.get("/")
    servers_before = len(environment.servers)

    response = client.get("/dashboard")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.text.count(f'data-identifier="{IDENTIFIER}"') == 1
    # The title comes from the catalog that the home screen showed.
    assert "ISIS" in response.text
    assert len(environment.servers) == servers_before
    assert not environment.servers[0].is_running


def test_036_the_summary_marks_the_open_projects_and_the_home_asks_for_it(
    client: TestClient, tmp_path: Path
) -> None:
    _open_project(client, tmp_path)
    client.get("/")

    running = client.get("/dashboard")
    home = client.get("/")
    client.post("/projects/close", data={"identifier": IDENTIFIER})
    closed = client.get("/dashboard")

    assert 'data-testid="dashboard-opened"' in running.text
    assert 'data-testid="dashboard-opened"' not in closed.text
    assert 'data-testid="dashboard"' in home.text
    assert 'data-url="/dashboard"' in home.text
