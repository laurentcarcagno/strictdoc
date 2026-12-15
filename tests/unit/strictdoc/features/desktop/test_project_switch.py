"""
The project picker of the sidebar: the list, the change of project, the
refusals, the middleware of the server of a project, and the texts.
"""

import json
import re
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

import pytest
from git import Actor, Repo
from jinja2 import BaseLoader
from jinja2 import Environment as JinjaEnvironment
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient

from strictdoc.features.desktop import home_app
from strictdoc.features.desktop.git_access import GitAccess
from strictdoc.features.desktop.home_app import create_home_app
from strictdoc.features.desktop.local_server import (
    create_desktop_project_config,
    create_project_application,
)
from strictdoc.features.desktop.project_opener import (
    JobState,
    OpenJob,
    ProjectOpener,
)
from strictdoc.features.desktop.project_runtime import get_project_runtime
from strictdoc.features.desktop.project_servers import ProjectServerManager
from strictdoc.features.desktop.project_switch import (
    MAXIMUM_IDENTIFIER_LENGTH,
    PROJECTS_PATH,
    SWITCH_PATH,
    ProjectSwitcher,
    ProjectSwitchMiddleware,
    SwitchAnswer,
    SwitchEntry,
    clear_project_switcher,
    get_project_switcher,
    set_project_switcher,
)
from strictdoc.features.desktop.settings import (
    DesktopSettings,
    load_settings,
    save_settings,
)
from strictdoc.features.desktop.workspace import check_folder
from strictdoc.features.git_config.git_service import Author
from strictdoc.features.i18n import i18n
from strictdoc.features.project_catalog.catalog import (
    CatalogProject,
    CatalogRole,
)
from strictdoc.features.project_catalog.registry import GITLAB_PROVIDER_NAME
from strictdoc.features.roles.principal import Principal
from strictdoc.server.app import create_app

ALPHA = "demo/alpha"
BETA = "demo/beta"
GAMMA = "demo/gamma"
DELTA = "demo/delta"
OLD = "demo/old"
ACTOR = Actor("Test", "test@example.org")
AUTHOR = Author("Jeanne Dupont", "jeanne@example.org")
EDITOR_OPEN_TEXT = "An editor is open in this project: save or close it first."


class FakeProjectServer:
    def __init__(
        self, folder: str, port: int, environment: "Environment"
    ) -> None:
        self.folder: str = folder
        self.is_running: bool = False
        self.is_bootstrapped: bool = False
        self.start_url: str = f"http://127.0.0.1:{port}/__desktop/start?code=a"
        self.direct_url: str = f"http://127.0.0.1:{port}/"
        self._environment: Environment = environment

    def set_bootstrap_listener(self, listener: Any) -> None:
        del listener

    def start(self) -> None:
        self.is_running = True

    def wait_until_ready(self) -> None:
        if self._environment.release is not None:
            self._environment.release.wait(20)
        if self._environment.failure is not None:
            raise self._environment.failure

    def stop(self) -> None:
        self.is_running = False


class Environment:
    def __init__(self, tmp_path: Path) -> None:
        self.tmp_path: Path = tmp_path
        self.settings_path: Path = tmp_path / "config" / "settings.json"
        self.catalog_path: Path = tmp_path / "catalog.json"
        self.servers: List[FakeProjectServer] = []
        # A server waits for this event when it is set, and fails with this
        # error when it is set.
        self.release: Optional[threading.Event] = None
        self.failure: Optional[Exception] = None
        self.clone_urls: Dict[str, str] = {
            ALPHA: self._create_bare_repository("alpha"),
            BETA: self._create_bare_repository("beta"),
            GAMMA: f"file://{tmp_path}/gamma.git",
            DELTA: f"file://{tmp_path}/delta.git",
        }
        self.alpha_folder: Path = self._clone(ALPHA, "alpha")
        self.beta_folder: Path = self._clone(BETA, "beta")
        self.delta_folder: Path = tmp_path / "delta"
        self.old_folder: Path = tmp_path / "old"
        self.old_folder.mkdir()
        self.write_catalog([ALPHA, BETA, GAMMA, DELTA])
        save_settings(
            DesktopSettings(
                catalog_provider="fake",
                fake_catalog_path=str(self.catalog_path),
                project_folders={
                    ALPHA: str(self.alpha_folder),
                    BETA: str(self.beta_folder),
                    DELTA: str(self.delta_folder),
                    OLD: str(self.old_folder),
                },
            ),
            self.settings_path,
        )
        self.manager: ProjectServerManager = ProjectServerManager(
            server_factory=self._create_server,
            updater=lambda _: False,
            settings_path=self.settings_path,
            eviction_delay_seconds=0,
        )
        self.opener: ProjectOpener = ProjectOpener(
            manager=self.manager, settings_path=self.settings_path
        )
        self.application = create_home_app(
            settings_path=self.settings_path, opener=self.opener
        )

    def write_catalog(self, identifiers: List[str]) -> None:
        titles = {
            ALPHA: "Alpha",
            BETA: "Beta",
            GAMMA: "Gamma",
            DELTA: "Delta",
        }
        self.catalog_path.write_text(
            json.dumps(
                [
                    {
                        "identifier": identifier_,
                        "title": titles[identifier_],
                        "display_path": f"Demo/{titles[identifier_]}",
                        "description": "",
                        "clone_url": self.clone_urls[identifier_],
                        "role": "author",
                    }
                    for identifier_ in identifiers
                ]
            ),
            encoding="utf-8",
        )

    def open_project(self, identifier: str) -> str:
        folders = load_settings(self.settings_path).project_folders
        return self.manager.open(identifier, folders[identifier])

    def get_project_folders(self) -> Dict[str, str]:
        return load_settings(self.settings_path).project_folders

    def get_catalog_project(self, identifier: str) -> CatalogProject:
        return CatalogProject(
            identifier=identifier,
            title=identifier,
            display_path=identifier,
            description="",
            clone_url=self.clone_urls[identifier],
            role=CatalogRole.AUTHOR,
        )

    def replace_folder_by_clone_of(self, folder: Path, identifier: str) -> None:
        shutil.rmtree(folder)
        Repo.clone_from(self.clone_urls[identifier], str(folder)).close()

    def _create_server(
        self, folder: str, identity: object = None
    ) -> FakeProjectServer:
        del identity
        server = FakeProjectServer(folder, 6001 + len(self.servers), self)
        self.servers.append(server)
        return server

    def _create_bare_repository(self, name: str) -> str:
        work_path = self.tmp_path / f"{name}_work"
        work_path.mkdir()
        (work_path / "doc.sdoc").write_text(f"[DOCUMENT]\nTITLE: {name}\n")
        work_repo = Repo.init(work_path)
        work_repo.index.add(["doc.sdoc"])
        work_repo.index.commit(
            "Add the document", author=ACTOR, committer=ACTOR
        )
        work_repo.close()
        bare_path = self.tmp_path / f"{name}.git"
        Repo.clone_from(str(work_path), str(bare_path), bare=True).close()
        return f"file://{bare_path}"

    def _clone(self, identifier: str, name: str) -> Path:
        folder = self.tmp_path / name
        Repo.clone_from(self.clone_urls[identifier], str(folder)).close()
        return folder


@pytest.fixture(name="environment")
def fixture_environment(tmp_path: Path) -> Environment:
    return Environment(tmp_path)


@pytest.fixture(name="switcher")
def fixture_switcher(environment: Environment) -> Iterator[ProjectSwitcher]:
    # The context manager runs the start and the end of the application.
    with TestClient(environment.application):
        switcher = get_project_switcher()
        assert switcher is not None
        yield switcher
    environment.release = None


@pytest.fixture(name="clean_registry", autouse=True)
def fixture_clean_registry() -> Iterator[None]:
    yield
    switcher = get_project_switcher()
    if switcher is not None:
        clear_project_switcher(switcher)


def _names(entries: List[SwitchEntry]) -> List[str]:
    return [entry_.title for entry_ in entries]


def test_001_list_has_the_projects_whose_folder_is_on_this_computer(
    environment: Environment, switcher: ProjectSwitcher
) -> None:
    # Alpha is open, Beta is kept and closed, Gamma was never opened, the
    # folder of Delta is gone, and "demo/old" is not in the catalog.
    environment.open_project(ALPHA)

    entries = switcher.list_projects(str(environment.alpha_folder))

    assert entries == [
        SwitchEntry(ALPHA, "Alpha", "Demo/Alpha", is_current=True),
        SwitchEntry(BETA, "Beta", "Demo/Beta", is_current=False),
    ]
    beta_entries = switcher.list_projects(str(environment.beta_folder))
    assert [entry_.is_current for entry_ in beta_entries] == [False, True]


def test_002_list_is_empty_without_a_catalog(
    environment: Environment, switcher: ProjectSwitcher
) -> None:
    folder = str(environment.alpha_folder)
    save_settings(
        DesktopSettings(
            catalog_provider="fake",
            fake_catalog_path=str(environment.tmp_path / "absent.json"),
            project_folders=environment.get_project_folders(),
        ),
        environment.settings_path,
    )
    assert switcher.list_projects(folder) == []

    save_settings(
        DesktopSettings(
            catalog_provider=GITLAB_PROVIDER_NAME,
            project_folders=environment.get_project_folders(),
        ),
        environment.settings_path,
    )
    assert switcher.list_projects(folder) == []


def test_003_switch_to_an_open_project_gives_its_address_and_starts_nothing(
    environment: Environment, switcher: ProjectSwitcher
) -> None:
    environment.open_project(ALPHA)
    beta_url = environment.open_project(BETA)
    assert len(environment.servers) == 2

    answer = switcher.switch(BETA)

    assert answer == SwitchAnswer(url=beta_url)
    assert beta_url == environment.servers[1].start_url
    assert len(environment.servers) == 2
    assert environment.servers[0].is_running


def test_004_switch_to_a_kept_project_starts_its_server(
    environment: Environment, switcher: ProjectSwitcher
) -> None:
    environment.open_project(ALPHA)
    folders_before = environment.get_project_folders()
    assert len(environment.servers) == 1

    answer = switcher.switch(BETA)

    assert len(environment.servers) == 2
    assert environment.servers[1].folder == str(environment.beta_folder)
    assert answer == SwitchAnswer(url=environment.servers[1].start_url)
    assert environment.get_project_folders() == folders_before
    assert environment.servers[0].is_running
    assert environment.servers[1].is_running


@pytest.mark.parametrize(
    "case",
    [
        "no_folder",
        "folder_gone",
        "folder_emptied",
        "other_repository",
        "absent",
        "opening_in_progress",
    ],
)
def test_005_switch_refusals_name_the_reason(
    environment: Environment, switcher: ProjectSwitcher, case: str
) -> None:
    identifier = BETA
    job: Optional[OpenJob] = None
    if case == "no_folder":
        identifier = GAMMA
        expected = "This project has no folder on this computer."
    elif case == "folder_gone":
        identifier = DELTA
        expected = (
            f"The folder {environment.delta_folder} of this project no longer "
            "exists. Open the project from the home screen to choose "
            "another folder."
        )
    elif case == "folder_emptied":
        shutil.rmtree(environment.beta_folder)
        environment.beta_folder.mkdir()
        expected = (
            "The folder of this project no longer holds a copy of it. Open "
            "the project from the home screen."
        )
    elif case == "other_repository":
        environment.replace_folder_by_clone_of(environment.beta_folder, ALPHA)
        check = check_folder(
            str(environment.beta_folder), environment.clone_urls[BETA]
        )
        assert check.reason != ""
        expected = check.reason
    elif case == "opening_in_progress":
        environment.release = threading.Event()
        job = environment.opener.start_job(
            environment.get_catalog_project(BETA),
            str(environment.beta_folder),
            is_clone_needed=False,
        )
        expected = (
            "The project is being opened: wait for the end, then try again."
        )
    else:
        identifier = "demo/unknown"
        expected = "The project is not in the catalog."

    try:
        answer = switcher.switch(identifier)
    finally:
        if job is not None:
            assert environment.release is not None
            environment.release.set()
            _wait_for_end(environment.opener, job.job_id)

    assert answer == SwitchAnswer(refusal=expected)
    # Only the job that was already running started a server.
    assert len(environment.servers) == (0 if job is None else 1)


def test_006_switch_to_a_project_whose_rights_were_removed_stops_its_server(
    environment: Environment, switcher: ProjectSwitcher
) -> None:
    environment.open_project(BETA)
    environment.write_catalog([ALPHA, GAMMA, DELTA])

    answer = switcher.switch(BETA)

    assert answer == SwitchAnswer(
        refusal="You no longer have access to this project."
    )
    assert not environment.servers[0].is_running
    assert BETA in environment.get_project_folders()


def test_007_failed_or_slow_opening_is_a_refusal(
    environment: Environment,
    switcher: ProjectSwitcher,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    environment.failure = RuntimeError("the server did not start")

    failed = switcher.switch(BETA)

    assert failed == SwitchAnswer(
        refusal="The project cannot be opened: the server did not start"
    )

    environment.failure = None
    environment.release = threading.Event()
    monkeypatch.setattr(home_app, "SWITCH_WAIT_SECONDS", 0.2)
    try:
        slow = switcher.switch(BETA)
    finally:
        environment.release.set()

    assert slow == SwitchAnswer(
        refusal="The project is still opening. Choose it again in a moment."
    )
    # The work went on: the server runs, and a new choice finds it.
    deadline = time.monotonic() + 20
    while len(environment.manager.get_open_identifiers()) == 0:
        assert time.monotonic() < deadline
        time.sleep(0.05)
    assert switcher.switch(BETA).url is not None


def test_008_switcher_lives_with_the_home_application(
    environment: Environment,
) -> None:
    assert get_project_switcher() is None

    with TestClient(environment.application):
        registered = get_project_switcher()
        assert registered is not None
        other = ProjectSwitcher(
            list_projects=lambda _: [],
            switch=lambda _: SwitchAnswer(refusal="other"),
        )
        clear_project_switcher(other)
        assert get_project_switcher() is registered

    assert get_project_switcher() is None


def _create_switch_application(folder: Optional[str]) -> Starlette:
    application = Starlette(
        routes=[Route("/other", lambda _: PlainTextResponse("other"))]
    )
    application.add_middleware(
        ProjectSwitchMiddleware,
        folder=folder,
        runtime=get_project_runtime(folder) if folder is not None else None,
    )
    return application


class RecordingSwitcher:
    def __init__(self, answer: SwitchAnswer) -> None:
        self.answer: SwitchAnswer = answer
        self.chosen: List[str] = []
        self.folders: List[str] = []

    def create(self) -> ProjectSwitcher:
        return ProjectSwitcher(
            list_projects=self._list_projects, switch=self._switch
        )

    def _list_projects(self, folder: str) -> List[SwitchEntry]:
        self.folders.append(folder)
        return [
            SwitchEntry("a", "Alpha", "Demo/Alpha", is_current=True),
            SwitchEntry("b", "Beta", "Demo/Beta", is_current=False),
        ]

    def _switch(self, identifier: str) -> SwitchAnswer:
        self.chosen.append(identifier)
        return self.answer


def test_009_middleware_lists_the_projects_with_the_current_one(
    tmp_path: Path,
) -> None:
    recorder = RecordingSwitcher(SwitchAnswer(url="http://127.0.0.1:1/"))
    set_project_switcher(recorder.create())
    client = TestClient(_create_switch_application(str(tmp_path)))

    answer = client.get(PROJECTS_PATH)

    assert answer.status_code == 200
    assert answer.headers["Cache-Control"] == "no-store"
    assert answer.json() == [
        {
            "identifier": "a",
            "title": "Alpha",
            "path": "Demo/Alpha",
            "current": True,
        },
        {
            "identifier": "b",
            "title": "Beta",
            "path": "Demo/Beta",
            "current": False,
        },
    ]
    assert recorder.folders == [str(tmp_path)]
    assert client.get("/other").text == "other"


def test_010_middleware_refuses_the_switch_while_an_editor_is_open(
    tmp_path: Path,
) -> None:
    recorder = RecordingSwitcher(SwitchAnswer(url="http://127.0.0.1:2/"))
    set_project_switcher(recorder.create())
    client = TestClient(_create_switch_application(str(tmp_path)))
    leases = get_project_runtime(str(tmp_path)).leases
    leases.renew("page-1")
    try:
        refused = client.post(SWITCH_PATH, json={"identifier": "b"})
    finally:
        leases.release("page-1")
    allowed = client.post(SWITCH_PATH, json={"identifier": "b"})

    assert refused.status_code == 409
    assert refused.json() == {"refusal": EDITOR_OPEN_TEXT}
    assert refused.headers["Cache-Control"] == "no-store"
    assert recorder.chosen == ["b"]
    assert allowed.status_code == 200
    assert allowed.json() == {"url": "http://127.0.0.1:2/"}


def test_011_middleware_answers_the_address_or_the_refusal(
    tmp_path: Path,
) -> None:
    recorder = RecordingSwitcher(SwitchAnswer(url="http://127.0.0.1:3/"))
    set_project_switcher(recorder.create())
    client = TestClient(_create_switch_application(str(tmp_path)))

    opened = client.post(SWITCH_PATH, json={"identifier": "b"})
    recorder.answer = SwitchAnswer(refusal="Not now.")
    refused = client.post(SWITCH_PATH, json={"identifier": "b"})

    assert opened.status_code == 200
    assert opened.json() == {"url": "http://127.0.0.1:3/"}
    assert opened.headers["Cache-Control"] == "no-store"
    assert refused.status_code == 409
    assert refused.json() == {"refusal": "Not now."}
    assert refused.headers["Cache-Control"] == "no-store"


def test_012_middleware_without_switcher_or_with_a_bad_request(
    tmp_path: Path,
) -> None:
    client = TestClient(_create_switch_application(str(tmp_path)))

    assert client.get(PROJECTS_PATH).json() == []
    missing = client.post(SWITCH_PATH, json={"identifier": "b"})
    assert missing.status_code == 404
    assert missing.json() == {"error": "no switch"}

    recorder = RecordingSwitcher(SwitchAnswer(url="http://127.0.0.1:4/"))
    set_project_switcher(recorder.create())
    bad_bodies: List[bytes] = [
        b"not json",
        b"[]",
        b"{}",
        json.dumps({"identifier": 5}).encode(),
        json.dumps({"identifier": ""}).encode(),
        json.dumps(
            {"identifier": "x" * (MAXIMUM_IDENTIFIER_LENGTH + 1)}
        ).encode(),
        json.dumps({"identifier": "b", "padding": "x" * 5000}).encode(),
    ]
    for body_ in bad_bodies:
        answer = client.post(SWITCH_PATH, content=body_)
        assert answer.status_code == 400, body_[:20]
        assert answer.json() == {"error": "bad request"}
    assert recorder.chosen == []

    without_folder = TestClient(_create_switch_application(None))
    assert without_folder.get(PROJECTS_PATH).json() == []


def _create_project(root: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv("STRICTDOC_AUTH_MODE", raising=False)
    project_path = root / "project"
    project_path.mkdir()
    (project_path / "doc.sdoc").write_text(
        "[DOCUMENT]\nTITLE: Doc\n\n[REQUIREMENT]\nUID: REQ-1\n"
        "TITLE: Braking\nSTATEMENT: The system shall brake.\n"
    )
    repo = Repo.init(project_path, initial_branch="main")
    repo.index.add(["doc.sdoc"])
    repo.index.commit("Seed", author=ACTOR, committer=ACTOR)
    repo.close()
    return project_path


def test_013_project_pages_have_the_picker_of_the_application(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project_path = _create_project(tmp_path, monkeypatch)
    config = create_desktop_project_config(
        input_path=str(project_path),
        port=None,
        principal_provider=lambda: Principal(
            user="jdupont", role="administrator"
        ),
    )
    application = create_project_application(
        config, lambda: AUTHOR, GitAccess(), None
    )

    page = TestClient(application).get("/").text

    assert 'data-project-picker-mode="desktop"' in page
    assert f'data-src="{PROJECTS_PATH}"' in page
    assert f'data-switch="{SWITCH_PATH}"' in page
    assert "project-picker-notice" in page
    assert application.user_middleware[0].cls is ProjectSwitchMiddleware


def test_014_web_pages_are_the_same_to_the_character(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project_path = _create_project(tmp_path, monkeypatch)
    config = create_desktop_project_config(
        input_path=str(project_path), port=None
    )
    # The web server: no function of the application is given to it.
    web_application = create_app(project_config=config)
    context = web_application.state.project_context
    environment = context.html_templates.jinja_environment().environment
    client = TestClient(web_application)
    pages = {path_: client.get(path_).text for path_ in ("/", "/doc.html")}
    for page_ in pages.values():
        assert "data-project-picker-mode" not in page_
        assert "/__desktop/" not in page_

    # The same pages, from the template without the branch of the application.
    original_loader = environment.loader
    assert original_loader is not None

    class StrippedLoader(BaseLoader):
        def get_source(
            self, environment: JinjaEnvironment, template: str
        ) -> Any:
            source, name, uptodate = original_loader.get_source(
                environment, template
            )
            if template == "_shared/nav.jinja.html":
                stripped = _strip_branch_of_the_application(source)
                assert stripped != source, template
                source = stripped
            return source, name, None

    environment.loader = StrippedLoader()
    environment.cache.clear()
    stripped_pages = {
        path_: client.get(path_).text for path_ in ("/", "/doc.html")
    }

    assert pages == stripped_pages


def _strip_branch_of_the_application(source: str) -> str:
    return re.sub(
        r"\{%- elif [^%]*desktop_application is defined %\}.*?"
        r"(?=\{%- endif %\})",
        "",
        source,
        flags=re.DOTALL,
    )


def test_015_picker_texts_are_in_french(
    environment: Environment,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(home_app, "SWITCH_WAIT_SECONDS", 0.2)
    try:
        i18n.set_language("fr")
        with TestClient(environment.application):
            switcher = get_project_switcher()
            assert switcher is not None
            gone = switcher.switch(DELTA)
            environment.release = threading.Event()
            try:
                slow = switcher.switch(BETA)
            finally:
                environment.release.set()
            client = TestClient(_create_switch_application(str(tmp_path)))
            leases = get_project_runtime(str(tmp_path)).leases
            leases.renew("page-1")
            try:
                editing = client.post(SWITCH_PATH, json={"identifier": BETA})
            finally:
                leases.release("page-1")
        catalog = i18n.js_catalog()
    finally:
        i18n.set_language(i18n.DEFAULT_LANGUAGE)

    assert gone.refusal == (
        f"Le dossier {environment.delta_folder} de ce projet n'existe plus. "
        "Ouvrez le projet depuis l'accueil pour choisir un autre dossier."
    )
    assert slow.refusal == (
        "Le projet est encore en cours d'ouverture. Choisissez-le à nouveau "
        "dans un instant."
    )
    assert editing.json() == {
        "refusal": (
            "Un éditeur est ouvert dans ce projet : enregistrez-le ou "
            "fermez-le d'abord."
        )
    }
    assert catalog["Opening the project..."] == "Ouverture du projet..."
    assert (
        catalog[
            "The project could not be opened. Try again, or use the home screen."
        ]
        == "Le projet n'a pas pu être ouvert. Réessayez, ou passez par l'accueil."
    )


def test_016_two_switches_to_the_same_closed_project_start_one_server(
    environment: Environment, switcher: ProjectSwitcher
) -> None:
    answers: List[SwitchAnswer] = []
    barrier = threading.Barrier(2)

    def switch() -> None:
        barrier.wait(20)
        answers.append(switcher.switch(BETA))

    threads = [threading.Thread(target=switch) for _ in range(2)]
    for thread_ in threads:
        thread_.start()
    for thread_ in threads:
        thread_.join(30)

    assert len(answers) == 2
    assert len(environment.servers) == 1
    started_url = environment.servers[0].start_url
    for answer_ in answers:
        assert answer_.url == started_url or answer_.refusal != ""


def _wait_for_end(opener: ProjectOpener, job_id: str) -> None:
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        job = opener.get_job(job_id)
        if job is not None and job.state is not JobState.RUNNING:
            return
        time.sleep(0.05)
    raise AssertionError("The job did not end.")
