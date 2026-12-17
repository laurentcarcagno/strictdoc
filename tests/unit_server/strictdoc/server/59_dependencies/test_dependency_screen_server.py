"""
The screen of the dependencies on the server: who reaches it, what it lists,
the three steps that add a dependency, the removal that warns first, the
change of the followed edition, and what happens when the file is invalid, a
merge waits, the network is out or two administrators work together. The
upstream project is a real repository served on the loopback address.
"""

import logging
import os
import re
import socket
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pytest
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient

from strictdoc.commands.server_config import ServerCommandConfig
from strictdoc.core.project_config import (
    ProjectConfig,
    ProjectConfigLoader,
    ProjectFeature,
)
from strictdoc.features.dependencies import dependency_router
from strictdoc.features.dependencies.dependency_editor import fetch_for
from strictdoc.features.dependencies.dependency_file import (
    DEPENDENCIES_FILE_NAME,
    Dependency,
    DependencyFile,
    save_dependencies,
)
from strictdoc.features.dependencies.edition_fetch import WebMirrorBackend
from strictdoc.features.dependencies.locations import (
    find_edition_folder,
    get_dependency_cache_root,
)
from strictdoc.features.dependencies.upstream_source import (
    SOURCE_STATE_NAME,
    UpstreamSource,
    create_web_source,
)
from strictdoc.features.desktop.local_server import give_principal_provider
from strictdoc.features.desktop.project_gate import (
    UNGATED_ROUTES,
    ProjectGate,
    ProjectGateMiddleware,
)
from strictdoc.features.git_config.config import GitConfig
from strictdoc.features.i18n.languages import set_language
from strictdoc.features.roles.principal import Principal
from strictdoc.features.roles.route_roles import ROUTE_ROLES
from strictdoc.server.app import create_app
from strictdoc.server.project_context import ProjectContext
from tests.support.hierarchy_fixture import (
    ADMIN,
    AUTHOR,
    PROXY,
    READER,
    REVIEWER,
    ROLE_GROUPS,
    as_user,
)
from tests.unit.strictdoc.features.desktop.git_http_server import (
    GitHttpServer,
)

TOKEN = "made-up-token-of-the-server-tests"
SYSTEM = Dependency("SYS", "Sat/SYS", "SYS-SPEC", "B")
OTHER = Dependency("OTH", "Sat/SYS", "OTH-SPEC", "A")
PUBLISHER = as_user("t-publishers", "paul")
ROLES = {**ROLE_GROUPS, "publisher": ["t-publishers"]}
BANNED_WORDS = re.compile(
    r"\b(git|gitlab|commit|commits|committed|push|pushed|pull|pulled|merge|"
    r"merged|branch|origin|repository|rebase|tag|tags|sha)\b",
    re.IGNORECASE,
)
UPSTREAM_A = """[DOCUMENT]
TITLE: System specification
UID: SYS-SPEC

[REQUIREMENT]
UID: REQ-001
TITLE: First
STATEMENT: The system shall work.
"""
UPSTREAM_B = UPSTREAM_A.replace("shall work.", "shall work well.")
UPSTREAM_OTHER = """[DOCUMENT]
TITLE: Other specification
UID: OTH-SPEC

[REQUIREMENT]
UID: OTH-001
TITLE: Other
STATEMENT: The other shall work.
"""
SOFTWARE = """[DOCUMENT]
TITLE: Software

[REQUIREMENT]
UID: SW-1
TITLE: One
STATEMENT: One.
RELATIONS:
- TYPE: Parent
  VALUE: SYS:REQ-001

[REQUIREMENT]
UID: LOCAL-1
TITLE: Local
STATEMENT: Local.
"""
SOFTWARE_WITH_LINK = (
    SOFTWARE
    + """
[REQUIREMENT]
UID: SW-2
TITLE: Two
STATEMENT: >>>
See [LINK: SYS:REQ-001].
<<<
"""
)
ROUTES = (
    ("GET", "/dependencies"),
    ("GET", "/dependencies/editions"),
    ("GET", "/dependencies/remove"),
    ("POST", "/actions/dependencies/fetch"),
    ("POST", "/actions/dependencies/add"),
    ("POST", "/actions/dependencies/remove"),
    ("POST", "/actions/dependencies/edition"),
)
FORMS: Dict[Tuple[str, str], Dict[str, str]] = {
    ("GET", "/dependencies/editions"): {
        "project": "Sat/SYS",
        "document": "SYS-SPEC",
    },
    ("GET", "/dependencies/remove"): {"alias": "SYS"},
    ("POST", "/actions/dependencies/fetch"): {
        "mode": "edition",
        "alias": "SYS",
        "edition": "A",
        "current": "B",
    },
    ("POST", "/actions/dependencies/add"): {
        "alias": "OTH",
        "project": "Sat/SYS",
        "document": "OTH-SPEC",
        "edition": "A",
    },
    ("POST", "/actions/dependencies/remove"): {
        "alias": "SYS",
        "project": "Sat/SYS",
        "document": "SYS-SPEC",
        "edition": "B",
    },
    ("POST", "/actions/dependencies/edition"): {
        "alias": "SYS",
        "edition": "A",
        "current": "B",
    },
}


class _Upstream:
    """The repository of a project on the server, served over HTTP."""

    def __init__(self, root: Path) -> None:
        self.served_path: Path = root / "served"
        self.bare_path: Path = self.served_path / "grp" / "Sat" / "SYS.git"
        self.work_path: Path = root / "work"
        self.bare_path.parent.mkdir(parents=True)
        self.work_path.mkdir()
        self._count: int = 0
        _git(self.bare_path.parent, "init", "-q", "--bare", str(self.bare_path))
        _git(self.work_path, "init", "-q")
        _git(self.work_path, "remote", "add", "origin", str(self.bare_path))

    def publish(self, files: Dict[str, str], tag: str) -> None:
        self._count += 1
        for name_, text_ in {**files, "stamp.txt": str(self._count)}.items():
            (self.work_path / name_).write_text(text_, encoding="utf8")
        _git(self.work_path, "add", "--all")
        _git(self.work_path, "commit", "-q", "-m", "A commit.")
        _git(self.work_path, "tag", "-a", "-m", tag, tag)
        _git(
            self.work_path,
            "push",
            "-q",
            "--force",
            "origin",
            "refs/heads/*:refs/heads/*",
            "refs/tags/*:refs/tags/*",
        )


@dataclass
class _Env:
    client: TestClient
    config: ProjectConfig
    root: Path
    input_path: Path
    cache_root: str
    application: Any
    server: GitHttpServer
    sent: List[bool]

    @property
    def dependencies_file(self) -> Path:
        return self.input_path / DEPENDENCIES_FILE_NAME

    @property
    def software_file(self) -> Path:
        return self.input_path / "software.sdoc"

    @property
    def context(self) -> ProjectContext:
        context: ProjectContext = self.application.state.project_context
        return context

    def git(self, *arguments: str) -> str:
        return _git(self.root, *arguments)

    def count_commits(self) -> int:
        return int(self.git("rev-list", "--count", "HEAD"))

    def last_message(self) -> str:
        return self.git("log", "-1", "--format=%s")

    def get(
        self,
        path: str,
        headers: Optional[Dict[str, str]] = None,
        **parameters: str,
    ) -> Any:
        return self.client.get(
            path,
            params=parameters,
            headers=headers if headers is not None else ADMIN,
            follow_redirects=False,
        )

    def post(
        self,
        path: str,
        headers: Optional[Dict[str, str]] = None,
        **form: str,
    ) -> Any:
        return self.client.post(
            path,
            data=form,
            headers=headers if headers is not None else ADMIN,
            follow_redirects=False,
        )

    def has_external_document(self, alias: str) -> bool:
        index = self.context.export_action.traceability_index
        return any(
            external_.dependency.alias == alias
            for external_ in index.dependency_state.external_documents.values()
        )


@pytest.fixture(autouse=True)
def isolate_the_computer(
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    machine = tmp_path_factory.mktemp("machine")
    home = machine / "home"
    home.mkdir()
    (home / ".gitconfig").write_text("")
    for name_, folder_ in {
        "HOME": home,
        "USERPROFILE": home,
        "XDG_CONFIG_HOME": machine / "config",
        "XDG_CACHE_HOME": machine / "cache",
        "XDG_DATA_HOME": machine / "data",
    }.items():
        folder_.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(name_, str(folder_))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(home / ".gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("DEP_TOKEN", TOKEN)


def _git(cwd: Path, *arguments: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=T", "-c", "user.email=t@t", *arguments],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def _find_closed_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe_:
        probe_.bind(("127.0.0.1", 0))
        return int(probe_.getsockname()[1])


def _visible(html_text: str) -> str:
    text = re.sub(r"<style.*?</style>", " ", html_text, flags=re.DOTALL)
    text = re.sub(r"<script.*?</script>", " ", text, flags=re.DOTALL)
    return re.sub(r"<[^>]+>", " ", text)


def _select(response: Any, test_id: str) -> List[str]:
    soup = BeautifulSoup(response.text, "html.parser")
    return [
        element_.get_text(" ", strip=True)
        for element_ in soup.select(f'[data-testid="{test_id}"]')
    ]


def _setup(
    root: Path,
    server: GitHttpServer,
    *,
    declared: Tuple[Dependency, ...] = (SYSTEM,),
    unfetched: Tuple[Dependency, ...] = (),
    software: str = SOFTWARE,
    suspect: bool = False,
    desktop: bool = False,
    desktop_role: str = "administrator",
    desktop_source: bool = True,
    server_url: Optional[str] = None,
) -> _Env:
    """
    A project in a Git repository that follows the editions B of SYS-SPEC and
    A of OTH-SPEC, of the project Sat/SYS that the server gives. The cache
    holds the declared editions.
    """
    project_root = root / "project"
    input_path = project_root / "input"
    input_path.mkdir(parents=True)
    (input_path / "software.sdoc").write_text(software, encoding="utf8")
    server_config = ServerCommandConfig(
        debug=False,
        command="server",
        input_path=str(input_path),
        output_path=str(root / "output"),
        config=None,
        reload=False,
        host="127.0.0.1",
        port=8001,
    )
    config: ProjectConfig = ProjectConfigLoader.load_using_server_config(
        server_config
    )
    config.suspect_links = suspect
    config.input_documents_editable = True
    config.project_features.append(ProjectFeature.GIT)
    config.git = GitConfig(
        gitlab_url=server_url if server_url is not None else server.url,
        group_path="grp",
        token_env="DEP_TOKEN",
        push_on_tag=False,
    )
    cache_root = get_dependency_cache_root(os.path.abspath(config.output_dir))
    source = create_web_source(config, None)
    for dependency_ in declared:
        outcome = fetch_for(source, dependency_)
        assert outcome.is_ready is True, outcome.message
    if len(declared) + len(unfetched) > 0:
        save_dependencies(str(input_path), DependencyFile(declared + unfetched))
    _git(project_root, "init", "-q", "-b", "main")
    _git(project_root, "add", "-A")
    _git(project_root, "commit", "-q", "-m", "init")
    if desktop:
        config.enable_desktop_mode(
            lambda: Principal(
                user="adam",
                subject="adam",
                email="adam@example.org",
                role=desktop_role,
            )
        )
    else:
        config.auth_mode = "proxy"
        config.trusted_proxies = ["10.89.2.0/24"]
        config.roles = ROLES
    config.audit_dir = str(root / "audit")
    application = create_app(project_config=config)
    sent: List[bool] = []
    if desktop:
        assert config.principal_provider is not None
        give_principal_provider(application, config.principal_provider)
        context = application.state.project_context
        assert context.git_committer is not None
        context.git_committer.after_commit = lambda: sent.append(True)
        if desktop_source:
            desktop_source_value = UpstreamSource(
                backend=WebMirrorBackend(config.git, cache_root),
                server_url=config.git.gitlab_url,
                projects_root="grp",
                cache_root=cache_root,
                own_project=None,
                known_projects=None,
            )
            setattr(
                application.state,
                SOURCE_STATE_NAME,
                lambda: desktop_source_value,
            )
    client = TestClient(
        application, client=PROXY, raise_server_exceptions=False
    )
    return _Env(
        client,
        config,
        project_root,
        input_path,
        cache_root,
        application,
        server,
        sent,
    )


@pytest.fixture(name="served")
def fixture_served(tmp_path: Path) -> Any:
    upstream = _Upstream(tmp_path / "upstream")
    upstream.publish({"system.sdoc": UPSTREAM_A}, "SYS-SPEC/A")
    upstream.publish({"system.sdoc": UPSTREAM_B}, "SYS-SPEC/B")
    upstream.publish({"other.sdoc": UPSTREAM_OTHER}, "OTH-SPEC/A")
    server = GitHttpServer(upstream.served_path, "oauth2", TOKEN)
    server.start()
    yield server
    server.stop()


@pytest.fixture(name="env")
def fixture_env(tmp_path: Path, served: GitHttpServer) -> _Env:
    return _setup(tmp_path, served)


def _add_in_three_steps(env: _Env, **form: str) -> Any:
    values = {
        "project": "Sat/SYS",
        "document": "OTH-SPEC",
        "alias": "OTH",
        **form,
    }
    listing = env.get("/dependencies/editions", **values)
    assert listing.status_code == 200, listing.text
    fetched = env.post(
        "/actions/dependencies/fetch",
        mode="add",
        alias=values["alias"],
        project=values["project"],
        document=values["document"],
        edition="A",
    )
    assert fetched.status_code == 200, fetched.text
    return env.post(
        "/actions/dependencies/add",
        alias=values["alias"],
        project=values["project"],
        document=values["document"],
        edition="A",
    )


@pytest.mark.parametrize("headers", [PUBLISHER, AUTHOR, REVIEWER, READER])
def test_741_only_the_administrator_reaches_the_screen(
    env: _Env, headers: Dict[str, str]
) -> None:
    before = env.dependencies_file.read_bytes()
    commits = env.count_commits()

    for method_, path_ in ROUTES:
        form = FORMS.get((method_, path_), {})
        if method_ == "GET":
            response = env.get(path_, headers, **form)
        else:
            response = env.post(path_, headers, **form)

        assert response.status_code == 403, (method_, path_)
    assert env.dependencies_file.read_bytes() == before
    assert env.count_commits() == commits


@pytest.mark.parametrize("headers", [PUBLISHER, AUTHOR, REVIEWER, READER])
def test_741_every_route_checks_the_role_again(
    env: _Env, headers: Dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # The table does not stop the request: the route itself must refuse.
    for key_ in ROUTES:
        monkeypatch.setitem(ROUTE_ROLES, key_, "reader")
    before = env.dependencies_file.read_bytes()
    commits = env.count_commits()

    for method_, path_ in ROUTES:
        form = FORMS.get((method_, path_), {})
        if method_ == "GET":
            response = env.get(path_, headers, **form)
        else:
            response = env.post(path_, headers, **form)

        assert response.status_code == 403, (method_, path_)
        assert "needs the role of administrator" in response.text
    assert env.dependencies_file.read_bytes() == before
    assert env.count_commits() == commits


def test_741_the_administrator_is_served(env: _Env) -> None:
    commits = env.count_commits()
    add_form = {
        "alias": "OTH",
        "project": "Sat/SYS",
        "document": "OTH-SPEC",
        "edition": "A",
    }
    steps: List[Tuple[Any, int]] = [
        (env.get("/dependencies"), 200),
        (
            env.get(
                "/dependencies/editions",
                project="Sat/SYS",
                document="OTH-SPEC",
            ),
            200,
        ),
        (env.get("/dependencies/remove", alias="SYS"), 200),
        (
            env.post("/actions/dependencies/fetch", mode="add", **add_form),
            200,
        ),
        (env.post("/actions/dependencies/add", **add_form), 303),
        (
            env.post(
                "/actions/dependencies/fetch",
                mode="edition",
                alias="SYS",
                edition="A",
                current="B",
            ),
            200,
        ),
        (
            env.post(
                "/actions/dependencies/edition",
                alias="SYS",
                edition="A",
                current="B",
            ),
            303,
        ),
        (
            env.post(
                "/actions/dependencies/remove",
                alias="SYS",
                project="Sat/SYS",
                document="SYS-SPEC",
                edition="A",
            ),
            303,
        ),
    ]

    for response_, status_ in steps:
        assert response_.status_code == status_, response_.text
    assert env.count_commits() == commits + 3


@pytest.mark.parametrize("role", ["publisher", "author", "reviewer", "reader"])
def test_741_on_the_desktop_the_other_roles_are_refused_too(
    tmp_path: Path, served: GitHttpServer, role: str
) -> None:
    env = _setup(tmp_path, served, desktop=True, desktop_role=role)
    before = env.dependencies_file.read_bytes()

    for method_, path_ in ROUTES:
        form = FORMS.get((method_, path_), {})
        if method_ == "GET":
            response = env.client.get(path_, params=form)
        else:
            response = env.client.post(path_, data=form, follow_redirects=False)

        assert response.status_code == 403, (method_, path_)
    assert env.dependencies_file.read_bytes() == before


def test_742_the_screen_lists_the_dependencies_and_their_state(
    tmp_path: Path, served: GitHttpServer
) -> None:
    # OTH is declared but its edition is not on this computer.
    env = _setup(tmp_path, served, unfetched=(OTHER,))

    response = env.get("/dependencies")

    assert response.status_code == 200
    soup = BeautifulSoup(response.text, "html.parser")
    rows = {
        row_["data-alias"]: row_
        for row_ in soup.select('[data-testid="dependency-row"]')
    }
    assert sorted(rows) == ["OTH", "SYS"]
    assert [
        cell_.get_text(" ", strip=True) for cell_ in rows["SYS"].find_all("td")
    ][:4] == ["SYS", "Sat/SYS", "SYS-SPEC", "B"]
    states = {
        alias_: row_.select_one(
            '[data-testid="dependency-row-state"]'
        ).get_text(" ", strip=True)
        for alias_, row_ in rows.items()
    }
    assert states["SYS"] == "Loaded"
    assert states["OTH"] != "" and states["OTH"] != "Loaded"
    assert 'data-testid="dependency-add-form"' in response.text
    assert response.text.count("dependency-change-edition-action") == 2


def test_743_an_invalid_file_shows_its_errors_and_no_form(
    env: _Env,
) -> None:
    env.dependencies_file.write_text(
        '{"version": 1, "dependencies": [{"alias": "<b>x</b>", '
        '"project": "Sat/SYS", "document": "SYS-SPEC", "edition": "B"}]}',
        encoding="utf8",
    )
    before = env.dependencies_file.read_bytes()
    commits = env.count_commits()
    credentials = set(env.server.seen_credentials)
    unauthenticated = env.server.unauthenticated_request_count
    page = env.get("/dependencies")

    assert page.status_code == 200
    assert 'data-testid="dependency-file-invalid"' in page.text
    assert len(_select(page, "dependency-file-error")) == 1
    assert 'data-testid="dependency-add-form"' not in page.text
    assert 'data-testid="dependency-table"' not in page.text
    assert "<b>x</b>" not in page.text
    for method_, path_ in ROUTES[1:]:
        form = FORMS.get((method_, path_), {})
        if method_ == "GET":
            response = env.get(path_, **form)
        else:
            response = env.post(path_, **form)

        assert response.status_code == 409, (method_, path_)
        assert "The file of the dependencies is invalid" in response.text
        assert len(_select(response, "dependency-file-error")) == 1
    assert env.dependencies_file.read_bytes() == before
    assert env.count_commits() == commits
    assert env.server.seen_credentials == credentials
    assert env.server.unauthenticated_request_count == unauthenticated


def test_744_a_merge_that_waits_refuses_every_change(env: _Env) -> None:
    head = env.git("rev-parse", "HEAD")
    (env.root / ".git" / "MERGE_HEAD").write_text(head + "\n", encoding="utf8")
    before = env.dependencies_file.read_bytes()
    commits = env.count_commits()

    for path_ in (
        "/actions/dependencies/add",
        "/actions/dependencies/remove",
        "/actions/dependencies/edition",
    ):
        response = env.post(path_, **FORMS[("POST", path_)])

        assert response.status_code == 423, path_
    page = env.get("/dependencies")
    assert page.status_code == 200
    assert 'data-testid="dependency-merge-waiting"' in page.text
    assert 'data-testid="dependency-add-form"' not in page.text
    assert "dependency-remove-action" not in page.text
    assert env.dependencies_file.read_bytes() == before
    assert env.count_commits() == commits


def test_745_the_editions_are_read_from_the_server_without_the_token(
    env: _Env, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)

    response = env.get(
        "/dependencies/editions", project="Sat/SYS", document="OTH-SPEC"
    )

    assert response.status_code == 200
    soup = BeautifulSoup(response.text, "html.parser")
    options = soup.select('[data-testid="dependency-edition-option"]')
    assert [option_["data-edition"] for option_ in options] == ["A"]
    assert options[0].has_attr("checked")
    alias_field = soup.select_one('[data-testid="dependency-alias-input"]')
    assert alias_field is not None
    assert alias_field["value"] == "OTH"
    assert TOKEN not in response.text
    assert env.server.url not in response.text
    assert TOKEN not in caplog.text
    application_log = "\n".join(
        record_.getMessage()
        for record_ in caplog.records
        if not record_.name.startswith("git.")
    )
    assert env.server.url not in application_log
    assert env.server.seen_credentials == {f"oauth2:{TOKEN}"}


def test_746_an_administrator_adds_a_dependency_in_three_steps(
    env: _Env,
) -> None:
    commits = env.count_commits()
    editions = env.get(
        "/dependencies/editions",
        project="Sat/SYS",
        document="OTH-SPEC",
        alias="",
    )
    assert editions.status_code == 200
    assert [
        option_["data-edition"]
        for option_ in BeautifulSoup(editions.text, "html.parser").select(
            '[data-testid="dependency-edition-option"]'
        )
    ] == ["A"]
    assert "OTH" in editions.text

    fetched = env.post(
        "/actions/dependencies/fetch",
        mode="add",
        alias="OTH",
        project="Sat/SYS",
        document="OTH-SPEC",
        edition="A",
    )

    assert fetched.status_code == 200
    assert _select(fetched, "dependency-ready-message") == [
        "The edition A of OTH-SPEC is on this computer."
    ]
    assert _select(fetched, "dependency-add-action") == [
        "Add the dependency OTH"
    ]
    assert env.count_commits() == commits
    assert "OTH" not in env.dependencies_file.read_text("utf8")

    added = env.post(
        "/actions/dependencies/add",
        alias="OTH",
        project="Sat/SYS",
        document="OTH-SPEC",
        edition="A",
    )

    assert added.status_code == 303
    assert added.headers["location"] == "/dependencies?done=added&alias=OTH"
    text = env.dependencies_file.read_text("utf8")
    assert '"alias": "OTH"' in text and '"alias": "SYS"' in text
    assert env.count_commits() == commits + 1
    assert env.last_message() == "feat(doc): depend on OTH-SPEC/A as OTH"
    assert env.git("status", "--porcelain") == ""
    assert env.has_external_document("OTH") is True
    page = env.get("/dependencies", done="added", alias="OTH")
    assert _select(page, "dependency-done-message") == [
        "The dependency OTH is added."
    ]
    assert _select(page, "dependency-row-state") == ["Loaded", "Loaded"]


def test_747_the_removal_warns_first_then_keeps_the_documents(
    env: _Env,
) -> None:
    documents = env.software_file.read_bytes()
    commits = env.count_commits()

    warning = env.get("/dependencies/remove", alias="SYS")

    assert warning.status_code == 200
    assert _select(warning, "dependency-reference") == [
        "SW-1 → SYS:REQ-001 (Parent)"
    ]
    assert _select(warning, "dependency-reference-count") == [
        "1 relation of this project points to SYS."
    ]
    assert "They stay written in the documents" in warning.text
    assert "A requirement that keeps one of these relations" in warning.text
    assert 'data-testid="dependency-link-refusal"' not in warning.text
    assert 'data-testid="dependency-remove-confirm-action"' in warning.text
    assert env.count_commits() == commits

    removed = env.post(
        "/actions/dependencies/remove",
        **FORMS[("POST", "/actions/dependencies/remove")],
    )

    assert removed.status_code == 303
    assert removed.headers["location"] == "/dependencies?done=removed&alias=SYS"
    assert env.software_file.read_bytes() == documents
    assert env.count_commits() == commits + 1
    assert env.last_message() == "feat(doc): drop the dependency SYS"
    assert env.has_external_document("SYS") is False
    # The cache holds nothing of the dependency any more.
    assert find_edition_folder(env.cache_root, SYSTEM) is None
    page = env.get("/dependencies", done="removed", alias="SYS")
    assert _select(page, "dependency-done-message") == [
        "The dependency SYS is removed."
    ]
    assert _select(page, "dependency-empty") == [
        "This project has no dependency."
    ]


def test_747_a_link_in_a_text_forbids_the_removal(
    tmp_path: Path, served: GitHttpServer
) -> None:
    env = _setup(tmp_path, served, software=SOFTWARE_WITH_LINK)
    documents = env.software_file.read_bytes()
    before = env.dependencies_file.read_bytes()
    commits = env.count_commits()

    warning = env.get("/dependencies/remove", alias="SYS")

    assert warning.status_code == 200
    assert len(_select(warning, "dependency-link-refusal")) == 1
    assert "SW-2 → SYS:REQ-001 (LINK)" in _select(
        warning, "dependency-reference"
    )
    assert 'data-testid="dependency-remove-confirm-action"' not in warning.text
    refused = env.post(
        "/actions/dependencies/remove",
        **FORMS[("POST", "/actions/dependencies/remove")],
    )

    assert refused.status_code == 409
    assert "Links in the text of this project point to SYS." in refused.text
    assert env.dependencies_file.read_bytes() == before
    assert env.software_file.read_bytes() == documents
    assert env.count_commits() == commits


def test_748_the_followed_edition_changes_backwards(
    tmp_path: Path, served: GitHttpServer
) -> None:
    env = _setup(tmp_path, served, suspect=True)
    commits = env.count_commits()

    editions = env.get("/dependencies/editions", alias="SYS")

    assert editions.status_code == 200
    soup = BeautifulSoup(editions.text, "html.parser")
    options = soup.select('[data-testid="dependency-edition-option"]')
    assert [option_["data-edition"] for option_ in options] == ["B", "A"]
    assert options[0].has_attr("disabled")
    assert "(followed)" in editions.text
    assert not options[1].has_attr("disabled")
    assert options[1].has_attr("checked")
    alias_field = soup.select_one('[data-testid="dependency-alias-input"]')
    assert alias_field is not None and alias_field.has_attr("readonly")

    confirm = env.post(
        "/actions/dependencies/fetch",
        mode="edition",
        alias="SYS",
        edition="A",
        current="B",
    )

    assert confirm.status_code == 200
    assert _select(confirm, "dependency-earlier-message") == [
        "This is an edition earlier than B."
    ]
    assert _select(confirm, "dependency-follow-action") == [
        "Follow the edition A"
    ]
    changed = env.post(
        "/actions/dependencies/edition", alias="SYS", edition="A", current="B"
    )

    assert changed.status_code == 303
    assert changed.headers["location"] == "/suspect_links"
    assert env.count_commits() == commits + 1
    assert env.last_message() == "feat(doc): follow SYS-SPEC/A for SYS"
    assert '"edition": "A"' in env.dependencies_file.read_text("utf8")
    suspects = env.get("/suspect_links")
    assert re.search(r">SW-1</a>", suspects.text)
    assert env.git("status", "--porcelain") == ""


def test_748_without_the_suspect_links_the_screen_shows_the_change(
    env: _Env,
) -> None:
    assert (
        env.post(
            "/actions/dependencies/fetch",
            mode="edition",
            alias="SYS",
            edition="A",
            current="B",
        ).status_code
        == 200
    )

    changed = env.post(
        "/actions/dependencies/edition", alias="SYS", edition="A", current="B"
    )

    assert changed.status_code == 303
    assert changed.headers["location"] == (
        "/dependencies?done=edition&alias=SYS&edition=A"
    )
    page = env.get("/dependencies", done="edition", alias="SYS", edition="A")
    assert _select(page, "dependency-done-message") == [
        "The dependency SYS now follows the edition A."
    ]


def test_749_two_administrators_one_after_the_other(env: _Env) -> None:
    commits = env.count_commits()
    first = _add_in_three_steps(env)
    assert first.status_code == 303
    after_first = env.dependencies_file.read_bytes()

    second = env.post(
        "/actions/dependencies/add",
        alias="OTH",
        project="Sat/SYS",
        document="OTH-SPEC",
        edition="A",
    )

    assert second.status_code == 409
    assert "another dependency already has the alias OTH" in second.text
    document_again = env.post(
        "/actions/dependencies/add",
        alias="OTH2",
        project="Sat/SYS",
        document="OTH-SPEC",
        edition="A",
    )
    assert document_again.status_code == 409
    stale = env.post(
        "/actions/dependencies/remove",
        alias="SYS",
        project="Sat/SYS",
        document="SYS-SPEC",
        edition="A",
    )
    assert stale.status_code == 409
    assert "The dependency SYS was changed meanwhile." in stale.text
    assert (
        env.post(
            "/actions/dependencies/remove",
            alias="NONE",
            project="Sat/SYS",
            document="SYS-SPEC",
            edition="B",
        ).status_code
        == 404
    )
    assert env.dependencies_file.read_bytes() == after_first
    assert env.count_commits() == commits + 1


def test_750_the_routes_have_their_role_and_the_fetch_takes_no_gate() -> None:
    for method_, path_ in ROUTES:
        assert ROUTE_ROLES[(method_, path_)] == "administrator"
    assert ("POST", "/actions/dependencies/fetch") in UNGATED_ROUTES
    for path_ in ("add", "remove", "edition"):
        assert ("POST", f"/actions/dependencies/{path_}") not in UNGATED_ROUTES


def test_751_on_the_desktop_the_change_is_one_commit_sent_without_tool_word(
    tmp_path: Path, served: GitHttpServer
) -> None:
    env = _setup(tmp_path, served, desktop=True, suspect=True)
    # The gate of the desktop commits what a write request left: it must find
    # nothing, the change is one commit that the route made.
    env.application.add_middleware(
        ProjectGateMiddleware,
        gate=ProjectGate(),
        get_committer=lambda: env.context.git_committer,
        is_merge_waiting=lambda: False,
    )
    commits = env.count_commits()
    pages = [env.client.get("/dependencies")]
    pages.append(
        env.client.get(
            "/dependencies/editions",
            params={"project": "Sat/SYS", "document": "OTH-SPEC"},
        )
    )
    pages.append(
        env.client.post(
            "/actions/dependencies/fetch",
            data={
                "mode": "add",
                "alias": "OTH",
                "project": "Sat/SYS",
                "document": "OTH-SPEC",
                "edition": "A",
            },
        )
    )
    pages.append(
        env.client.get("/dependencies/remove", params={"alias": "SYS"})
    )

    added = env.client.post(
        "/actions/dependencies/add",
        data={
            "alias": "OTH",
            "project": "Sat/SYS",
            "document": "OTH-SPEC",
            "edition": "A",
        },
        follow_redirects=False,
    )

    assert added.status_code == 303
    assert env.sent == [True]
    assert env.count_commits() == commits + 1
    # The commit is the one of the route, not one that the gate made later.
    assert env.last_message() == "feat(doc): depend on OTH-SPEC/A as OTH"
    assert env.git("status", "--porcelain") == ""
    pages.append(env.client.get(added.headers["location"]))
    refused = env.client.post(
        "/actions/dependencies/edition",
        data={"alias": "SYS", "edition": "D", "current": "B"},
    )
    assert refused.status_code == 409
    pages.append(refused)
    for page_ in pages:
        assert page_.status_code in (200, 409), page_.text
        assert BANNED_WORDS.findall(_visible(page_.text)) == []


def test_754_a_value_that_is_too_long_is_refused_in_the_language_of_the_page(
    env: _Env,
) -> None:
    long_value = "x" * 201
    try:
        english = env.get("/dependencies", done=long_value)
        set_language("fr")
        french = env.get("/dependencies", done=long_value)
    finally:
        set_language("en")

    assert english.status_code == 422
    assert english.json()["detail"] == "A value is too long."
    assert french.status_code == 422
    assert french.json()["detail"] == "Une valeur est trop longue."


def test_755_without_a_free_alias_the_whole_entry_is_still_checked_early(
    env: _Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Every alias that the document can have is taken: the user types one on
    # the next screen, but a document that is already followed is refused now,
    # and no connection is opened for the list of its editions.
    monkeypatch.setattr(dependency_router, "propose_alias", lambda *_: "")
    before = env.dependencies_file.read_bytes()
    asked: List[str] = []

    def list_editions(*_arguments: Any, **_keywords: Any) -> None:
        asked.append("asked")

    monkeypatch.setattr(dependency_router, "list_editions", list_editions)

    followed = env.get(
        "/dependencies/editions", project="sat/sys", document="SYS-SPEC"
    )

    assert followed.status_code == 409
    assert "SYS-SPEC" in followed.text
    assert asked == []
    assert env.dependencies_file.read_bytes() == before


def test_752_without_network_nothing_is_written(
    tmp_path: Path, served: GitHttpServer
) -> None:
    env = _setup(tmp_path, served)
    env.config.git = GitConfig(
        gitlab_url=f"http://127.0.0.1:{_find_closed_port()}",
        group_path="grp",
        token_env="DEP_TOKEN",
        push_on_tag=False,
    )
    before = env.dependencies_file.read_bytes()
    commits = env.count_commits()

    editions = env.get(
        "/dependencies/editions", project="Sat/SYS", document="OTH-SPEC"
    )

    assert editions.status_code == 200
    assert _select(editions, "dependency-network-message") == [
        (
            "The server of the projects does not answer. Try again when the "
            "network is back."
        )
    ]
    assert 'data-testid="dependency-fetch-form"' not in editions.text
    fetched = env.post(
        "/actions/dependencies/fetch",
        mode="add",
        alias="OTH",
        project="Sat/SYS",
        document="OTH-SPEC",
        edition="A",
    )
    assert fetched.status_code == 502
    assert "does not answer" in fetched.text
    assert 'data-testid="dependency-add-action"' not in fetched.text
    assert env.dependencies_file.read_bytes() == before
    assert env.count_commits() == commits


def test_753_a_desktop_project_without_a_source_says_so(
    tmp_path: Path, served: GitHttpServer
) -> None:
    env = _setup(tmp_path, served, desktop=True, desktop_source=False)
    before = env.dependencies_file.read_bytes()
    commits = env.count_commits()

    page = env.client.get("/dependencies")
    added = env.client.post(
        "/actions/dependencies/add",
        data={
            "alias": "OTH",
            "project": "Sat/SYS",
            "document": "OTH-SPEC",
            "edition": "A",
        },
    )

    assert page.status_code == 200
    assert "The dependencies cannot be managed here." in page.text
    assert 'data-testid="dependency-add-form"' not in page.text
    assert "dependency-remove-action" not in page.text
    assert 'data-alias="SYS"' in page.text
    assert added.status_code == 500
    assert "The dependencies cannot be managed here." in added.text
    assert env.dependencies_file.read_bytes() == before
    assert env.count_commits() == commits
