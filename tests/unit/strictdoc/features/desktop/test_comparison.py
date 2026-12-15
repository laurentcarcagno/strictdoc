"""
The application compares the published versions of the project, and a
published version with the current state. Any other value gets a message of
the user, and the web server keeps its own pages.
"""

import asyncio
import os
import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest
from git import Actor, Repo
from starlette.testclient import TestClient

from strictdoc.commands.server_config import ServerCommandConfig
from strictdoc.core.project_config import (
    ProjectConfig,
    ProjectConfigLoader,
    ProjectFeature,
)
from strictdoc.features.desktop import project_comparison
from strictdoc.features.desktop.git_access import (
    DesktopGitService,
    GitAccess,
)
from strictdoc.features.desktop.last_update import (
    read_last_update,
    remember_update,
)
from strictdoc.features.desktop.local_server import (
    create_desktop_project_config,
    create_project_application,
)
from strictdoc.features.desktop.paths import get_project_cache_dir
from strictdoc.features.desktop.project_comparison import (
    COMPARISON_FOLDER_NAME,
    CURRENT_STATE,
    PreviousState,
    select_versions,
)
from strictdoc.features.desktop.project_gate import (
    ProjectGate,
    get_project_gate,
)
from strictdoc.features.diff_and_changelog.change_generator import (
    ChangeGenerator,
)
from strictdoc.features.git_config.git_service import Author, GitServiceError
from strictdoc.features.i18n import i18n
from strictdoc.server.app import create_app

SEED = Actor("Seed", "seed@example.org")
AUTHOR = Author("Jeanne Dupont", "jeanne@example.org")

DOCUMENT = (
    "[DOCUMENT]\n"
    "MID: 1d6c2b5f8a9e4e1fb7c3a0d4e5f60a11\n"
    "TITLE: Doc\n"
    "OPTIONS:\n"
    "  ENABLE_MID: True\n"
    "\n"
    "[REQUIREMENT]\n"
    "MID: 2e7d3c6a9b0f4f2ac8d4b1e5f6a70b22\n"
    "UID: REQ-1\n"
    "STATEMENT: The system shall brake.\n"
    "\n"
    "[REQUIREMENT]\n"
    "MID: 3f8e4d7bac104a3bd9e5c2f6a7b81c33\n"
    "UID: REQ-2\n"
    "STATEMENT: The system shall steer.\n"
)

# The project declares the feature, as a project of the web server may.
CONFIGURATION = (
    "from strictdoc.core.project_config import ProjectConfig\n"
    "def create_config():\n"
    "    return ProjectConfig(\n"
    '        project_title="P",\n'
    '        project_features=["DIFF", "SEARCH"],\n'
    "    )\n"
)

# What the user never reads: the tool, and its names for things.
BANNED_WORDS = re.compile(
    r"\b(git|gitlab|commit|commits|committed|push|pushed|pull|pulled|branch|"
    r"merge|merged|rebase|fatal|remote|origin|repository|fetch|tag|tags|sha|"
    r"head|revision|revisions)\b",
    re.IGNORECASE,
)

OTHER_DOCUMENT = (
    "[DOCUMENT]\n"
    "MID: 5b0a6f9dce304c5df1a7e4b8c9d03e55\n"
    "TITLE: Other\n"
    "UID: OTHER\n"
    "OPTIONS:\n"
    "  ENABLE_MID: True\n"
    "\n"
    "[REQUIREMENT]\n"
    "MID: 6c1b70aedf415d6e02b8f5c9d0e14f66\n"
    "UID: OTHER-1\n"
    "STATEMENT: The system shall signal.\n"
)

REFUSED_MESSAGE = "Choose published versions of the project"

SAME_DOCUMENT_MESSAGE = "Choose two versions of the same document."


@pytest.fixture(name="restore_language", autouse=True)
def fixture_restore_language() -> Any:
    yield
    i18n.set_language(i18n.DEFAULT_LANGUAGE)


class Project:
    """
    A project in a repository: the version A1, the version A2 (a change of
    REQ-1), then a change of REQ-2 that is not saved in a commit.
    """

    def __init__(self, folder: Path, repository_folder: Path) -> None:
        self.folder = folder
        self.repository_folder = repository_folder
        self.client: Optional[TestClient] = None

    def get_repository(self) -> Repo:
        repository = Repo(self.repository_folder)
        writer = repository.config_writer()
        writer.set_value("user", "name", "Seed")
        writer.set_value("user", "email", "seed@example.org")
        writer.release()
        return repository

    def edit(self, old: str, new: str) -> None:
        document = self.folder / "doc.sdoc"
        document.write_text(
            document.read_text(encoding="utf-8").replace(old, new),
            encoding="utf-8",
        )

    def save(self, message: str) -> None:
        repository = self.get_repository()
        repository.git.add("-A")
        repository.index.commit(message, author=SEED, committer=SEED)
        repository.close()

    def tag(self, name: str, *, is_annotated: bool = False) -> None:
        repository = self.get_repository()
        if is_annotated:
            repository.create_tag(name, message=f"Version {name}")
        else:
            repository.create_tag(name)
        repository.close()

    def delete_tag(self, name: str) -> None:
        repository = self.get_repository()
        repository.delete_tag(repository.tags[name])
        repository.close()

    def get_commit(self, tag: str) -> str:
        repository = self.get_repository()
        commit = str(repository.tags[tag].commit.hexsha)
        repository.close()
        return commit

    def get_client(self) -> TestClient:
        if self.client is None:
            self.client = _create_client(self.folder)
        return self.client

    def get_cache_folder(self) -> Path:
        return get_project_cache_dir(str(self.folder)) / COMPARISON_FOLDER_NAME


def _create_client(folder: Path) -> TestClient:
    config = create_desktop_project_config(input_path=str(folder), port=None)
    application = create_project_application(
        config, lambda: AUTHOR, GitAccess()
    )
    return TestClient(application)


def _create_project(
    root: Path,
    *,
    sub_folder: str = "",
    with_versions: bool = True,
    uid: str = "",
) -> Project:
    repository_folder = root / "repository"
    folder = (
        repository_folder / sub_folder
        if sub_folder != ""
        else (repository_folder)
    )
    folder.mkdir(parents=True)
    (folder / "doc.sdoc").write_text(
        (
            DOCUMENT.replace("TITLE: Doc\n", f"TITLE: Doc\nUID: {uid}\n")
            if uid != ""
            else DOCUMENT
        ),
        encoding="utf-8",
    )
    Repo.init(repository_folder, initial_branch="main").close()
    project = Project(folder, repository_folder)
    project.save("Seed")
    if with_versions:
        project.tag("A1")
        project.edit("shall brake.", "shall brake hard.")
        project.save("Brake")
        project.tag("A2", is_annotated=True)
        project.edit("shall steer.", "shall steer quickly.")
    return project


def _create_project_with_all_changes(root: Path) -> Project:
    """
    The current state, against the version A1: REQ-1 changed, REQ-2 removed,
    and REQ-3 added with a relation to REQ-1.
    """
    project = _create_project(root)
    document = project.folder / "doc.sdoc"
    text = document.read_text(encoding="utf-8")
    start = text.index("[REQUIREMENT]\nMID: 3f8e4d7b")
    document.write_text(
        text[:start] + "[REQUIREMENT]\n"
        "MID: 4a9f5e8cbd214b4ce0f6d3a7b8c92d44\n"
        "UID: REQ-3\n"
        "STATEMENT: The system shall stop.\n"
        "RELATIONS:\n"
        "- TYPE: Parent\n"
        "  VALUE: REQ-1\n",
        encoding="utf-8",
    )
    return project


class _TextReader(HTMLParser):
    """The text that a page shows: no script, no style."""

    def __init__(self) -> None:
        super().__init__()
        self.texts: List[str] = []
        self._ignored = 0

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        del attrs
        if tag in ("script", "style"):
            self._ignored += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style"):
            self._ignored -= 1

    def handle_data(self, data: str) -> None:
        if self._ignored == 0 and data.strip() != "":
            self.texts.append(data.strip())


def _read_text(page: str) -> str:
    reader = _TextReader()
    reader.feed(page)
    return " ".join(" ".join(reader.texts).split())


def test_001_the_comparison_is_offered_to_a_project_that_does_not_declare_it(
    tmp_path: Path,
) -> None:
    project = _create_project(tmp_path)
    configuration = project.folder / "strictdoc_config.py"
    configuration.write_text(
        CONFIGURATION.replace('"DIFF", ', ""), encoding="utf-8"
    )
    before = configuration.read_bytes()

    config = create_desktop_project_config(
        input_path=str(project.folder), port=None
    )

    assert ProjectFeature.DIFF in config.project_features
    assert config.is_activated_diff() is True
    # The other features stay, and the project file does not change.
    assert ProjectFeature.SEARCH in config.project_features
    assert configuration.read_bytes() == before
    page = TestClient(create_project_application(config)).get("/").text
    assert 'data-testid="project-tree-link-diff"' in page


def test_002_without_a_value_the_last_version_is_compared_with_the_current_state(
    tmp_path: Path,
) -> None:
    project = _create_project(tmp_path)
    client = project.get_client()

    page = client.get("/diff")

    assert page.status_code == 200
    # The lists hold the versions, and the right one the current state first.
    assert re.search(
        r'<option value="A2" selected>Version A2 \(\d{4}-\d{2}-\d{2}\) - '
        r"Brake</option>",
        page.text,
    )
    assert re.search(
        r'<option value="current" selected>Current state</option>', page.text
    )
    # The result is asked for at once.
    assert (
        '<turbo-frame id="diff_result" src="/diff_result?tab=diff'
        "&left_revision=A2&right_revision=current"
    ) in page.text
    result = client.get(
        "/diff_result",
        params={"left_revision": "A2", "right_revision": "current"},
    )
    assert result.status_code == 200
    # The change that is not saved in a commit is in the result.
    assert "shall steer quickly" in _read_text(result.text)
    assert result.text.count("modified=") >= 1
    without_value = client.get("/diff_result")
    assert without_value.status_code == 200
    assert "shall steer quickly" in _read_text(without_value.text)


def test_003_a_version_is_compared_with_another_version(
    tmp_path: Path,
) -> None:
    project = _create_project(tmp_path)
    client = project.get_client()

    result = client.get(
        "/diff_result",
        params={"left_revision": "A1", "right_revision": "A2"},
    )

    assert result.status_code == 200
    text = _read_text(result.text)
    assert "shall brake hard" in text
    # What is not saved in a commit is not in a version.
    assert "quickly" not in text


def test_004_a_version_is_compared_with_the_current_state(
    tmp_path: Path,
) -> None:
    project = _create_project(tmp_path)
    client = project.get_client()

    result = client.get(
        "/diff_result",
        params={"left_revision": "A1", "right_revision": "current"},
    )

    assert result.status_code == 200
    text = _read_text(result.text)
    assert "shall brake hard" in text
    assert "shall steer quickly" in text
    # The web server writes the current state "HEAD+": it is accepted on the
    # right, and shown as the current state.
    alias = client.get(
        "/diff_result",
        params={"left_revision": "A2", "right_revision": "HEAD+"},
    )
    assert alias.status_code == 200
    assert "shall steer quickly" in _read_text(alias.text)
    assert "HEAD" not in alias.text


def test_005_the_changelog_names_the_versions_and_shows_no_tag(
    tmp_path: Path,
) -> None:
    project = _create_project(tmp_path)
    client = project.get_client()

    result = client.get(
        "/diff_result",
        params={
            "left_revision": "A1",
            "right_revision": "current",
            "tab": "changelog",
        },
    )

    assert result.status_code == 200
    text = _read_text(result.text)
    assert "Compared versions" in text
    assert "Version A1" in text
    assert "Current state" in text
    assert "tags" not in text.lower()
    assert "Summary of the changes" in text


def test_006_a_project_without_a_version_invites_to_publish_one(
    tmp_path: Path,
) -> None:
    project = _create_project(tmp_path, with_versions=False)
    client = project.get_client()

    page = client.get("/diff")

    assert page.status_code == 200
    assert 'data-testid="diff-screen-notice"' in page.text
    assert "No version has been published yet" in _read_text(page.text)
    # There is no result to ask for.
    assert 'turbo-frame id="diff_result" src' not in page.text
    result = client.get("/diff_result")
    assert result.status_code == 200
    assert "<turbo-frame" in result.text
    assert "diff_node_fields" not in result.text


@pytest.mark.parametrize(
    "left_revision, right_revision",
    [
        ("{commit}", "current"),
        ("A1", "{commit}"),
        ("main", "current"),
        ("A1", "main"),
        ("HEAD+", "current"),
        ("HEAD", "HEAD+"),
        ("Z9", "current"),
        ("A1", "Z9"),
        ("current", "A2"),
        ("A1", ""),
        ("", "A2"),
    ],
)
def test_007_another_value_gets_a_message_of_the_user(
    tmp_path: Path, left_revision: str, right_revision: str
) -> None:
    project = _create_project(tmp_path)
    repository = Repo(project.repository_folder)
    commit = str(repository.head.commit.hexsha)
    repository.close()
    client = project.get_client()
    params = {
        "left_revision": left_revision.replace("{commit}", commit),
        "right_revision": right_revision.replace("{commit}", commit),
    }

    for path_ in ("/diff", "/diff_result"):
        answer = client.get(path_, params=params)

        assert answer.status_code == 422, (path_, params)
        text = _read_text(answer.text)
        assert REFUSED_MESSAGE in text
        # The value that came is not repeated.
        for value_ in params.values():
            if value_ not in ("", "A1", "A2", "current"):
                assert value_ not in text, (path_, value_)
                assert f'value="{value_}"' not in answer.text, (path_, value_)
                assert f"={value_}" not in answer.text, (path_, value_)
        assert commit not in answer.text
    # No tree of a version was written for a value that was refused.
    assert not project.get_cache_folder().exists()


def test_008_a_tab_that_does_not_exist_gets_a_message(
    tmp_path: Path,
) -> None:
    project = _create_project(tmp_path)
    client = project.get_client()

    for path_ in ("/diff", "/diff_result"):
        answer = client.get(path_, params={"tab": "other"})

        assert answer.status_code == 422
        assert "This tab does not exist." in answer.text


def test_009_a_project_in_a_folder_of_the_repository_is_compared(
    tmp_path: Path,
) -> None:
    project = _create_project(tmp_path, sub_folder="documents/project")
    client = project.get_client()

    result = client.get(
        "/diff_result",
        params={"left_revision": "A1", "right_revision": "current"},
    )

    assert result.status_code == 200
    text = _read_text(result.text)
    assert "shall brake hard" in text
    assert "shall steer quickly" in text
    # The tree of the version holds the folder of the project.
    assert (
        project.get_cache_folder()
        / project.get_commit("A1")
        / "documents"
        / "project"
        / "doc.sdoc"
    ).is_file()


def test_010_a_tree_that_was_cut_short_is_written_again(
    tmp_path: Path,
) -> None:
    project = _create_project(tmp_path)
    tree_folder = project.get_cache_folder() / project.get_commit("A1")
    cut_folder = tree_folder.with_name(tree_folder.name + ".partial")
    cut_folder.mkdir(parents=True)
    (cut_folder / "left-over.txt").write_text("cut", encoding="utf-8")
    client = project.get_client()

    result = client.get(
        "/diff_result",
        params={"left_revision": "A1", "right_revision": "A2"},
    )

    assert result.status_code == 200
    assert (tree_folder / "doc.sdoc").is_file()
    assert not cut_folder.exists()
    assert not (tree_folder / "left-over.txt").exists()
    # What is written as a whole is not written again.
    sentinel = tree_folder / "sentinel.txt"
    sentinel.write_text("kept", encoding="utf-8")
    client.get(
        "/diff_result",
        params={"left_revision": "A1", "right_revision": "A2"},
    )
    assert sentinel.is_file()


def test_011_a_version_that_cannot_be_read_gets_a_message(
    tmp_path: Path,
) -> None:
    project = _create_project(tmp_path)
    project.edit("[REQUIREMENT]", "[NOT_A_NODE]")
    project.save("Broken")
    project.tag("A3")
    # The project itself is readable again.
    project.edit("[NOT_A_NODE]", "[REQUIREMENT]")
    project.save("Repaired")
    client = project.get_client()

    result = client.get(
        "/diff_result",
        params={"left_revision": "A3", "right_revision": "A2"},
    )

    assert result.status_code == 422
    text = _read_text(result.text)
    assert "The comparison could not be made" in text
    assert "Traceback" not in result.text
    # The same page of the other versions still works.
    assert (
        client.get(
            "/diff_result",
            params={"left_revision": "A1", "right_revision": "A2"},
        ).status_code
        == 200
    )


def test_012_no_page_shows_a_word_of_git_or_the_name_of_the_current_state(
    tmp_path: Path,
) -> None:
    project = _create_project(tmp_path)
    client = project.get_client()
    values = {"left_revision": "A1", "right_revision": "current"}

    pages = [
        client.get("/diff"),
        client.get("/diff", params={**values, "tab": "changelog"}),
        client.get("/diff_result", params={**values, "tab": "diff"}),
        client.get("/diff_result", params={**values, "tab": "changelog"}),
        client.get("/diff", params={"left_revision": "main"}),
    ]

    assert [page_.status_code for page_ in pages] == [200, 200, 200, 200, 422]
    for page_ in pages:
        text = _read_text(page_.text)
        assert BANNED_WORDS.search(text) is None, BANNED_WORDS.search(text)
        assert "HEAD+" not in page_.text
        assert "HEAD%2B" not in page_.text
        assert "127.0.0.1:5111" not in page_.text


def test_013_the_words_follow_the_language(tmp_path: Path) -> None:
    project = _create_project(tmp_path)
    client = project.get_client()
    i18n.set_language("fr")

    page = client.get("/diff")
    result = client.get(
        "/diff_result",
        params={
            "left_revision": "A1",
            "right_revision": "current",
            "tab": "changelog",
        },
    )
    refused = client.get("/diff", params={"left_revision": "main"})

    assert "Version A2" in page.text
    assert "État actuel" in page.text
    assert "Versions comparées" in _read_text(result.text)
    assert "Résumé des modifications" in _read_text(result.text)
    assert "Choisissez des versions publiées" in refused.text


def test_014_the_web_server_keeps_its_fields_and_its_legend(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("STRICTDOC_AUTH_MODE", raising=False)
    folder = tmp_path / "web_project"
    folder.mkdir()
    (folder / "doc.sdoc").write_text(DOCUMENT, encoding="utf-8")
    (folder / "strictdoc_config.py").write_text(CONFIGURATION, encoding="utf-8")
    server_config = ServerCommandConfig(
        debug=False,
        command="server",
        input_path=str(folder),
        output_path=str(tmp_path / "web_output"),
        config=None,
        reload=False,
        host="127.0.0.1",
        port=None,
        watch=False,
    )
    config: ProjectConfig = ProjectConfigLoader.load_using_server_config(
        server_config
    )
    client = TestClient(create_app(project_config=config))

    page = client.get("/diff")

    assert page.status_code == 200
    assert 'type="text"' in page.text
    assert 'placeholder="Enter the LHS revision here"' in page.text
    assert "<select" not in page.text
    assert ">Git branch</div>" in page.text
    assert "http://127.0.0.1:5111/diff?left_revision=HEAD" in page.text


def test_026_the_words_of_the_changes_and_the_relations_follow_the_language(
    tmp_path: Path,
) -> None:
    project = _create_project_with_all_changes(tmp_path)
    client = project.get_client()
    parameters = {
        "left_revision": "A1",
        "right_revision": "current",
    }
    i18n.set_language("fr")

    changelog = client.get(
        "/diff_result", params={**parameters, "tab": "changelog"}
    )
    page = client.get("/diff_result", params=parameters)

    text = _read_text(changelog.text)
    assert "(1 supprimé(s), 1 modifié(s), 1 ajouté(s))" in text
    assert "removed" not in text
    assert "modified)" not in text
    assert 'text="lien"' in page.text
    assert 'text="lien enfant"' in page.text
    assert 'text="relation"' not in page.text
    assert 'text="child-relation"' not in page.text


def test_027_the_words_of_the_changes_and_the_relations_stay_in_english(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("STRICTDOC_AUTH_MODE", raising=False)
    project = _create_project_with_all_changes(tmp_path)
    # The web server reads the revisions in the current folder.
    monkeypatch.chdir(project.repository_folder)
    (project.folder / "strictdoc_config.py").write_text(
        CONFIGURATION, encoding="utf-8"
    )
    server_config = ServerCommandConfig(
        debug=False,
        command="server",
        input_path=str(project.folder),
        output_path=str(tmp_path / "web_output"),
        config=None,
        reload=False,
        host="127.0.0.1",
        port=None,
        watch=False,
    )
    config: ProjectConfig = ProjectConfigLoader.load_using_server_config(
        server_config
    )
    client = TestClient(create_app(project_config=config))
    parameters = {"left_revision": "A1", "right_revision": "HEAD+"}
    i18n.set_language("fr")

    changelog = client.get(
        "/diff_result", params={**parameters, "tab": "changelog"}
    )
    page = client.get("/diff_result", params=parameters)

    assert changelog.status_code == 200
    assert page.status_code == 200
    assert "(1 removed, 1 modified, 1 added)" in _read_text(changelog.text)
    assert 'text="relation"' in page.text
    assert 'text="child-relation"' in page.text
    assert 'text="lien' not in page.text


def test_015_the_names_are_checked_against_the_versions() -> None:
    names = ["B", "A2", "A1"]

    assert select_versions(None, None, names).right_revision == CURRENT_STATE
    assert select_versions("", "", names).left_revision == "B"
    assert select_versions("A1", "B", names).error_message is None
    assert select_versions("A1", CURRENT_STATE, names).error_message is None
    assert select_versions("A1", "HEAD+", names).right_revision == CURRENT_STATE
    assert select_versions(CURRENT_STATE, "A1", names).error_message is not None
    assert select_versions("A1", None, names).error_message is not None
    # A value that is not a version never stays in the selection.
    refused = select_versions("deadbeef", "A1", names)
    assert refused.left_revision == ""
    assert refused.right_revision == "A1"
    empty = select_versions(None, None, [])
    assert empty.notice is not None
    assert empty.has_results() is False
    # Without a version, a request with no left side gets the same notice, not
    # an error: the form of a project with no version sends the right side only.
    assert select_versions(None, CURRENT_STATE, []).notice is not None
    assert select_versions("", "HEAD+", []).error_message is None
    assert select_versions("A1", CURRENT_STATE, []).error_message is not None
    # Versions that cannot be read are not the absence of a version.
    unreadable = select_versions(None, None, None)
    assert unreadable.notice is None
    assert unreadable.error_message is not None
    assert unreadable.is_unavailable is True
    assert unreadable.get_status_code() == 503


def test_016_the_files_of_a_version_are_read_without_the_network(
    tmp_path: Path,
) -> None:
    project = _create_project(tmp_path, sub_folder="documents/project")
    service = DesktopGitService(str(project.repository_folder), GitAccess())
    cache_folder = project.get_cache_folder()
    index_before = (project.repository_folder / ".git" / "index").read_bytes()

    first = service.write_version_tree(str(project.folder), "A1", cache_folder)

    folder = cache_folder / project.get_commit("A1")
    assert first == str(folder / "documents" / "project")
    text = (folder / "documents" / "project" / "doc.sdoc").read_text(
        encoding="utf-8"
    )
    assert "shall brake." in text
    assert "hard" not in text
    # The index and the files of the project are as they were.
    assert (
        project.repository_folder / ".git" / "index"
    ).read_bytes() == index_before
    assert "shall steer quickly" in (project.folder / "doc.sdoc").read_text(
        encoding="utf-8"
    )
    with pytest.raises(GitServiceError):
        service.write_version_tree(str(project.folder), "Z9", cache_folder)
    assert [entry_.name for entry_ in cache_folder.iterdir()] == [folder.name]


def test_017_a_tag_that_is_made_again_on_another_commit_has_another_tree(
    tmp_path: Path,
) -> None:
    project = _create_project(tmp_path)
    client = project.get_client()
    first_commit = project.get_commit("A1")
    client.get(
        "/diff_result",
        params={"left_revision": "A1", "right_revision": "A2"},
    )
    assert (project.get_cache_folder() / first_commit).is_dir()
    # The tag is deleted, then made again on the commit of the last change.
    project.save("Steer")
    project.delete_tag("A1")
    project.tag("A1")
    second_commit = project.get_commit("A1")
    assert second_commit != first_commit

    result = client.get(
        "/diff_result",
        params={"left_revision": "A1", "right_revision": "current"},
    )

    assert result.status_code == 200
    second_tree = project.get_cache_folder() / second_commit / "doc.sdoc"
    assert "shall steer quickly" in second_tree.read_text(encoding="utf-8")
    # The version and the current state are the same now: nothing changed.
    assert result.text.count("modified=") == 0


def test_018_the_attributes_of_the_repository_do_not_change_a_version(
    tmp_path: Path,
) -> None:
    project = _create_project(tmp_path)
    (project.folder / ".gitattributes").write_text(
        "doc.sdoc export-ignore\nstamp.txt export-subst\n", encoding="utf-8"
    )
    (project.folder / "stamp.txt").write_text("$Format:%H$\n", encoding="utf-8")
    project.save("Attributes")
    project.tag("A3")
    service = DesktopGitService(str(project.repository_folder), GitAccess())

    folder = service.write_version_tree(
        str(project.folder), "A3", project.get_cache_folder()
    )

    # The document is in the tree, and the text of the file is not replaced.
    assert (Path(folder) / "doc.sdoc").is_file()
    assert (Path(folder) / "stamp.txt").read_text(
        encoding="utf-8"
    ) == "$Format:%H$\n"
    project.edit("shall steer quickly", "shall steer slowly")
    result = project.get_client().get(
        "/diff_result",
        params={"left_revision": "A3", "right_revision": "current"},
    )
    assert result.status_code == 200
    # The document is on the left too: it is modified, not added.
    assert result.text.count("modified=") >= 1


def test_019_a_link_to_the_outside_does_not_stop_the_comparison(
    tmp_path: Path,
) -> None:
    project = _create_project(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "note.txt").write_text("outside", encoding="utf-8")
    try:
        os.symlink(outside, project.folder / "shared")
        os.symlink(outside / "note.txt", project.folder / "note.txt")
    except OSError:
        pytest.skip("The system does not allow links.")
    project.save("Links")
    project.tag("A3")
    client = project.get_client()

    version_result = client.get(
        "/diff_result",
        params={"left_revision": "A3", "right_revision": "A2"},
    )
    current_result = client.get(
        "/diff_result",
        params={"left_revision": "A3", "right_revision": "current"},
    )

    assert version_result.status_code == 200
    assert current_result.status_code == 200
    assert (
        project.get_cache_folder() / project.get_commit("A3") / "shared"
    ).is_symlink()


def test_020_the_gate_is_free_while_the_current_state_is_analysed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _create_project(tmp_path)
    gate = get_project_gate(str(project.repository_folder))
    seen: Dict[str, Any] = {}
    original = ChangeGenerator.generate

    def generate(lhs_project_config: Any, rhs_project_config: Any) -> Any:
        # A save that comes now takes the gate at once.
        seen["is_free"] = gate.try_acquire()
        if seen["is_free"]:
            gate.release()
        rhs_folder = rhs_project_config.input_paths[0]
        seen["rhs_folder"] = rhs_folder
        seen["has_git_folder"] = os.path.exists(
            os.path.join(rhs_folder, ".git")
        )
        seen["text"] = (Path(rhs_folder) / "doc.sdoc").read_text(
            encoding="utf-8"
        )
        return original(lhs_project_config, rhs_project_config)

    monkeypatch.setattr(ChangeGenerator, "generate", staticmethod(generate))

    result = project.get_client().get(
        "/diff_result",
        params={"left_revision": "A1", "right_revision": "current"},
    )

    assert result.status_code == 200
    assert seen["is_free"] is True
    # The analysis read a copy that has the changes that are not sent, and
    # the name of the folder of the project, but not the data of Git.
    assert seen["rhs_folder"] != str(project.folder)
    assert Path(seen["rhs_folder"]).name == project.folder.name
    assert seen["has_git_folder"] is False
    assert "shall steer quickly" in seen["text"]
    assert not Path(seen["rhs_folder"]).exists()
    assert gate.try_acquire() is True
    gate.release()


def test_021_the_copy_of_the_current_state_is_removed_after_a_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _create_project(tmp_path)
    seen: Dict[str, str] = {}

    def generate(lhs_project_config: Any, rhs_project_config: Any) -> Any:
        del lhs_project_config
        seen["rhs_folder"] = rhs_project_config.input_paths[0]
        raise RuntimeError("The analysis failed.")

    monkeypatch.setattr(ChangeGenerator, "generate", staticmethod(generate))

    result = project.get_client().get(
        "/diff_result",
        params={"left_revision": "A1", "right_revision": "current"},
    )

    assert result.status_code == 422
    assert "The comparison could not be made" in _read_text(result.text)
    assert seen["rhs_folder"] != str(project.folder)
    assert not Path(seen["rhs_folder"]).exists()
    assert project.folder.is_dir()


def test_022_the_wait_for_the_gate_looks_at_it_and_blocks_no_thread() -> None:
    gate = ProjectGate()
    ticks: List[int] = []

    async def count_ticks() -> None:
        while True:
            ticks.append(1)
            await asyncio.sleep(0.005)

    async def wait_for_the_gate() -> None:
        assert gate.try_acquire() is True
        asyncio.get_running_loop().call_later(0.1, gate.release)
        ticker = asyncio.ensure_future(count_ticks())
        await gate.acquire_by_polling()
        ticker.cancel()
        # The gate is ours now.
        assert gate.try_acquire() is False
        gate.release()

    asyncio.run(wait_for_the_gate())

    # The loop went on while the gate was taken by someone else.
    assert len(ticks) >= 3


@pytest.mark.parametrize("fault", ["service_error", "outside", "broken"])
def test_023_versions_that_cannot_be_read_do_not_invite_to_publish(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    project = _create_project(tmp_path)
    if fault == "outside":
        folder = tmp_path / "loose"
        folder.mkdir()
        (folder / "doc.sdoc").write_text(DOCUMENT, encoding="utf-8")
        client = _create_client(folder)
    else:
        client = project.get_client()
        if fault == "service_error":

            def read_tags(self: Any, path: str) -> Any:
                del self, path
                raise GitServiceError("read failed: no answer.")

            monkeypatch.setattr(DesktopGitService, "version_tags_of", read_tags)
        else:
            (project.repository_folder / ".git" / "HEAD").unlink()

    page = client.get("/diff")
    result = client.get("/diff_result")

    for answer_ in (page, result):
        text = _read_text(answer_.text)
        assert answer_.status_code == 503
        assert "The versions of the project cannot be read." in text
        assert "No version has been published" not in text
        assert "Traceback" not in answer_.text
    assert 'turbo-frame id="diff_result" src' not in page.text


def test_024_a_project_without_a_version_has_no_button_to_compare(
    tmp_path: Path,
) -> None:
    without_version = _create_project(tmp_path / "none", with_versions=False)
    with_versions = _create_project(tmp_path / "some")

    page = without_version.get_client().get("/diff")
    other_page = with_versions.get_client().get("/diff")
    # The form of the page sends the right side only, as it has no left list.
    asked = without_version.get_client().get(
        "/diff", params={"right_revision": "current"}
    )
    result = without_version.get_client().get(
        "/diff_result", params={"right_revision": "current", "tab": "diff"}
    )

    assert 'data-testid="form-submit-action"' not in page.text
    assert 'data-testid="form-submit-action"' in other_page.text
    for answer_ in (asked, result):
        assert answer_.status_code == 200
    assert "No version has been published yet" in _read_text(asked.text)
    assert "diff_node_fields" not in result.text


def test_025_the_trees_that_no_version_needs_are_removed(
    tmp_path: Path,
) -> None:
    project = _create_project(tmp_path)
    client = project.get_client()
    cache_folder = project.get_cache_folder()
    first_commit = project.get_commit("A1")
    second_commit = project.get_commit("A2")
    client.get(
        "/diff_result",
        params={"left_revision": "A1", "right_revision": "A2"},
    )
    assert (cache_folder / first_commit).is_dir()
    # A tag that is deleted, a folder that a stop left, an index that a stop
    # left, and a name that is not a commit.
    project.delete_tag("A1")
    (cache_folder / f"{second_commit}.partial").mkdir()
    (cache_folder / f"{second_commit}.partial" / "cut.txt").write_text(
        "cut", encoding="utf-8"
    )
    (cache_folder / f"{second_commit}.index").write_bytes(b"cut")
    (cache_folder / "A9").mkdir()

    result = client.get(
        "/diff_result",
        params={"left_revision": "A2", "right_revision": "current"},
    )

    assert result.status_code == 200
    assert [entry_.name for entry_ in cache_folder.iterdir()] == [second_commit]


def _create_foreign_commit(project: Project) -> str:
    """A commit that the repository has and the project does not come from."""
    repository = project.get_repository()
    first = project.get_commit("A1")
    tree = str(repository.git.rev_parse(f"{first}^{{tree}}")).strip()
    commit = str(
        repository.git.commit_tree(tree, "-p", first, "-m", "Another line")
    ).strip()
    repository.close()
    return commit


def test_028_previous_is_checked_against_what_is_remembered() -> None:
    names = ["A2", "A1"]
    available = PreviousState.AVAILABLE

    chosen = select_versions("previous", None, names, available)
    assert chosen.left_revision == "previous"
    assert chosen.right_revision == CURRENT_STATE
    assert chosen.has_results() is True
    assert select_versions("previous", "A1", names, available).has_results()
    # A project with no published version can still show what changed.
    assert select_versions("previous", "", [], available).has_results()
    # The right side takes a version or the current state, not "previous".
    for right_ in ("previous", "deadbeef", "HEAD", "previous~1"):
        refused = select_versions("previous", right_, names, available)
        assert refused.error_message is not None
        assert refused.has_results() is False
        assert refused.get_status_code() == 422
    assert select_versions("A1", "previous", names, available).error_message
    assert select_versions(None, "previous", [], available).error_message
    # Anything else than the word is a value like the others.
    for left_ in ("previous~1", "previous^", "PREVIOUS", "HEAD", "0" * 40):
        refused = select_versions(left_, None, names, available)
        assert refused.error_message is not None
        assert refused.left_revision == ""
    # No state kept, or no longer in the history: a notice, not an error.
    for state_ in (PreviousState.NOT_RETAINED, PreviousState.GONE):
        noticed = select_versions("previous", None, names, state_)
        assert noticed.notice is not None
        assert noticed.error_message is None
        assert noticed.has_results() is False
        assert noticed.get_status_code() == 200
    not_retained = select_versions("previous", None, names)
    gone = select_versions("previous", None, names, PreviousState.GONE)
    assert not_retained.notice != gone.notice
    # Versions that cannot be read stay a failure of the service.
    unreadable = select_versions("previous", None, None, available)
    assert unreadable.get_status_code() == 503


def test_029_previous_is_compared_with_the_current_state(
    tmp_path: Path,
) -> None:
    project = _create_project(tmp_path)
    client = project.get_client()
    first = project.get_commit("A1")
    remember_update(str(project.folder), first)

    page = client.get("/diff", params={"left_revision": "previous"})
    result = client.get(
        "/diff_result",
        params={"left_revision": "previous", "right_revision": "current"},
    )
    changelog = client.get(
        "/diff_result",
        params={
            "left_revision": "previous",
            "right_revision": "current",
            "tab": "changelog",
        },
    )

    assert page.status_code == 200
    assert "Since you last looked (" in _read_text(page.text)
    assert 'value="previous"' in page.text
    assert result.status_code == 200
    assert "shall brake hard" in _read_text(result.text)
    assert "Since you last looked (" in _read_text(changelog.text)
    for output_ in (page.text, result.text, changelog.text):
        assert first not in output_
    # A version is also accepted on the right.
    versions = client.get(
        "/diff_result",
        params={"left_revision": "previous", "right_revision": "A2"},
    )
    assert versions.status_code == 200
    assert "shall brake hard" in _read_text(versions.text)


def test_030_without_a_record_or_without_its_commit_the_page_says_so(
    tmp_path: Path,
) -> None:
    project = _create_project(tmp_path)
    client = project.get_client()
    params = {"left_revision": "previous"}

    without_record = client.get("/diff", params=params)
    assert without_record.status_code == 200
    assert "No update of the project is recorded" in _read_text(
        without_record.text
    )
    assert 'value="previous"' not in without_record.text
    assert client.get("/diff_result", params=params).status_code == 200

    unknown = "0" * 40
    for commit_ in (unknown, _create_foreign_commit(project)):
        (
            get_project_cache_dir(str(project.folder)) / "last_update.json"
        ).unlink(missing_ok=True)
        remember_update(str(project.folder), commit_)
        page = client.get("/diff", params=params)
        result = client.get("/diff_result", params=params)

        assert page.status_code == 200
        assert "as you last saw it is no longer on this computer" in _read_text(
            page.text
        )
        assert 'value="previous"' not in page.text
        assert "diff_node_fields" not in result.text
        assert result.status_code == 200
        assert commit_ not in page.text
        # The record stays: the next update replaces it.
        record = read_last_update(str(project.folder))
        assert record is not None
        assert record.commit == commit_
        assert record.viewed is False


def test_031_previous_reads_no_other_revision(tmp_path: Path) -> None:
    project = _create_project(tmp_path)
    client = project.get_client()
    first = project.get_commit("A1")
    remember_update(str(project.folder), first)
    requests = [
        {"left_revision": first},
        {"left_revision": "previous~1"},
        {"left_revision": "previous^"},
        {"left_revision": "PREVIOUS"},
        {"left_revision": "A1", "right_revision": "previous"},
        {"left_revision": "previous", "right_revision": "previous"},
        {"left_revision": "previous", "right_revision": first},
    ]

    for path_ in ("/diff", "/diff_result"):
        for params_ in requests:
            response = client.get(path_, params=params_)

            assert response.status_code == 422, (path_, params_)
            assert REFUSED_MESSAGE in response.text
            assert first not in response.text
    record = read_last_update(str(project.folder))
    assert record is not None
    assert record.viewed is False


def test_032_the_tree_of_previous_is_kept_and_written_without_the_network(
    tmp_path: Path,
) -> None:
    project = _create_project(tmp_path, sub_folder="documents/project")
    service = DesktopGitService(str(project.repository_folder), GitAccess())
    cache_folder = project.get_cache_folder()
    first = project.get_commit("A1")
    foreign = _create_foreign_commit(project)

    folder = service.write_commit_tree(str(project.folder), first, cache_folder)

    assert folder == str(cache_folder / first / "documents" / "project")
    text = (Path(folder) / "doc.sdoc").read_text(encoding="utf-8")
    assert "shall brake." in text
    for refused_ in ("HEAD", "A1", "main", "0" * 40, first[:12], ""):
        with pytest.raises(GitServiceError):
            service.write_commit_tree(
                str(project.folder), refused_, cache_folder
            )
    assert [entry_.name for entry_ in cache_folder.iterdir()] == [first]
    # No tag marks the commit: the tree stays only because it is asked for.
    project.delete_tag("A1")
    service.remove_stale_version_trees(
        str(project.folder), cache_folder, kept_commits=(first,)
    )
    assert (cache_folder / first).is_dir()
    service.remove_stale_version_trees(str(project.folder), cache_folder)
    assert not (cache_folder / first).exists()
    assert service.is_in_history(str(project.folder), first) is True
    assert service.is_in_history(str(project.folder), foreign) is False
    assert service.is_in_history(str(project.folder), "0" * 40) is False
    assert service.is_in_history(str(project.folder), "HEAD") is False


def test_033_the_words_of_previous_follow_the_language(tmp_path: Path) -> None:
    project = _create_project(tmp_path)
    client = project.get_client()
    i18n.set_language("fr")

    without_record = client.get("/diff", params={"left_revision": "previous"})
    remember_update(str(project.folder), project.get_commit("A1"))
    page = client.get("/diff", params={"left_revision": "previous"})
    changelog = client.get(
        "/diff_result",
        params={"left_revision": "previous", "tab": "changelog"},
    )
    # The state was looked at, so the next update keeps another one.
    remember_update(str(project.folder), "0" * 40)
    gone = client.get("/diff", params={"left_revision": "previous"})

    assert "Aucune mise à jour du projet n'est encore enregistrée" in (
        _read_text(without_record.text)
    )
    assert "Depuis votre dernière consultation (" in _read_text(page.text)
    assert "Depuis votre dernière consultation (" in _read_text(changelog.text)
    assert "tel que vous l'avez vu la dernière fois n'est plus" in _read_text(
        gone.text
    )


def test_034_the_state_is_marked_as_looked_at_when_its_result_is_shown(
    tmp_path: Path,
) -> None:
    project = _create_project(tmp_path)
    client = project.get_client()
    first = project.get_commit("A1")
    folder = str(project.folder)
    remember_update(folder, first)

    client.get("/diff", params={"left_revision": "previous"})
    refused = client.get(
        "/diff_result",
        params={"left_revision": "previous", "right_revision": "previous"},
    )
    record_before = read_last_update(folder)
    shown = client.get("/diff_result", params={"left_revision": "previous"})
    record_after = read_last_update(folder)
    again = client.get("/diff", params={"left_revision": "previous"})

    assert refused.status_code == 422
    assert record_before is not None
    assert record_before.viewed is False
    assert shown.status_code == 200
    assert record_after is not None
    assert record_after.viewed is True
    assert record_after.commit == first
    assert record_after.date == record_before.date
    assert 'value="previous"' in again.text
    reopened = client.get("/diff_result", params={"left_revision": "previous"})
    assert "shall brake hard" in _read_text(reopened.text)


def test_035_an_update_that_comes_in_while_the_page_is_built_is_not_marked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _create_project(tmp_path)
    client = project.get_client()
    folder = str(project.folder)
    first = project.get_commit("A1")
    before_update = project.get_commit("A2")
    remember_update(folder, first)
    render = project_comparison._render_comparison

    def render_with_an_update(*args: Any, **kwargs: Any) -> str:
        # An update (before_update to the next commit) lands after the files
        # were copied and before the page is answered.
        project.edit("shall brake hard.", "shall brake very hard.")
        project.save("Brake very hard")
        remember_update(folder, before_update)
        return str(render(*args, **kwargs))

    monkeypatch.setattr(
        project_comparison, "_render_comparison", render_with_an_update
    )
    shown = client.get("/diff_result", params={"left_revision": "previous"})
    monkeypatch.setattr(project_comparison, "_render_comparison", render)

    assert shown.status_code == 200
    record = read_last_update(folder)
    assert record is not None
    assert record.commit == first
    assert record.viewed is False
    # The next comparison shows the update, and then it is looked at.
    again = client.get("/diff_result", params={"left_revision": "previous"})
    assert "shall brake very hard" in _read_text(again.text)
    marked = read_last_update(folder)
    assert marked is not None
    assert marked.viewed is True


def test_036_only_the_comparison_with_the_current_state_marks_the_state(
    tmp_path: Path,
) -> None:
    project = _create_project(tmp_path)
    client = project.get_client()
    folder = str(project.folder)
    remember_update(folder, project.get_commit("A1"))

    against_version = client.get(
        "/diff_result",
        params={"left_revision": "previous", "right_revision": "A2"},
    )
    record = read_last_update(folder)

    assert against_version.status_code == 200
    assert record is not None
    assert record.viewed is False


def _create_project_with_editions(
    root: Path, *, with_other: bool = False
) -> Project:
    """
    The project of the document DOC with its versions A1 and A2, then a
    commit with the subject of a merge, tagged DOC/A1 (and OTHER/A1 with a
    second document), then a change of REQ-1 that is not saved in a commit.
    """
    project = _create_project(root, uid="DOC")
    if with_other:
        (project.folder / "other.sdoc").write_text(
            OTHER_DOCUMENT, encoding="utf-8"
        )
    project.save("Merge origin/main into main")
    project.tag("DOC/A1")
    if with_other:
        project.tag("OTHER/A1")
    project.edit("shall brake hard.", "shall brake softly.")
    return project


def _read_select(page: str, name: str) -> str:
    found = re.search(
        rf'<select\s+id="{name}".*?</select>', page, flags=re.DOTALL
    )
    assert found is not None
    return found.group(0)


def _read_values(select: str) -> List[str]:
    return re.findall(r'<option value="([^"]*)"', select)


def _read_groups(select: str) -> Dict[str, List[str]]:
    return {
        label_: _read_values(content_)
        for label_, content_ in re.findall(
            r'<optgroup label="([^"]*)">(.*?)</optgroup>',
            select,
            flags=re.DOTALL,
        )
    }


def _list_references(project: Project) -> str:
    repository = project.get_repository()
    references = str(
        repository.git.for_each_ref("--format=%(refname) %(objectname)")
    )
    repository.close()
    return references


def test_037_the_lists_offer_the_editions_by_document_then_the_old_versions(
    tmp_path: Path,
) -> None:
    project = _create_project_with_editions(tmp_path)
    client = project.get_client()

    page = client.get("/diff")

    assert page.status_code == 200
    left = _read_select(page.text, "left_revision")
    right = _read_select(page.text, "right_revision")
    assert _read_groups(left) == {
        "Doc (DOC)": ["DOC/A1"],
        "Versions of the project (old)": ["A2", "A1"],
    }
    assert _read_groups(right) == _read_groups(left)
    assert re.search(
        r'<option value="DOC/A1" selected>Version A1 \(\d{4}-\d{2}-\d{2}\) - '
        r"Changes of colleagues combined with yours</option>",
        left,
    )
    # The right list starts with the current state, out of any group.
    assert _read_values(right) == ["current", "DOC/A1", "A2", "A1"]
    assert left.index('value="DOC/A1"') < left.index('value="A2"')
    assert right.index("current") < right.index("<optgroup")
    assert (
        '<turbo-frame id="diff_result" src="/diff_result?tab=diff'
        "&left_revision=DOC/A1&right_revision=current"
    ) in page.text


def test_038_without_edition_the_lists_have_no_group(tmp_path: Path) -> None:
    project = _create_project(tmp_path, uid="DOC")
    # The edition of a document that the project does not hold.
    project.tag("OTHER/A1")
    client = project.get_client()

    page = client.get("/diff")

    assert page.status_code == 200
    assert "<optgroup" not in page.text
    assert _read_values(_read_select(page.text, "left_revision")) == [
        "A2",
        "A1",
    ]
    assert re.search(r'<option value="A2" selected>', page.text)
    assert "OTHER" not in page.text


def test_039_the_names_of_editions_are_checked() -> None:
    names = ["DOC/A2", "DOC/A1", "OTHER/A1", "A2", "A1"]

    default = select_versions(None, None, names)
    assert (default.left_revision, default.right_revision) == (
        "DOC/A2",
        CURRENT_STATE,
    )
    assert default.error_message is None
    for left_, right_ in (
        ("A1", "DOC/A1"),
        ("DOC/A1", "DOC/A2"),
        ("OTHER/A1", CURRENT_STATE),
    ):
        accepted = select_versions(left_, right_, names)
        assert (accepted.left_revision, accepted.right_revision) == (
            left_,
            right_,
        )
        assert accepted.error_message is None
    two_documents = select_versions("DOC/A1", "OTHER/A1", names)
    assert two_documents.error_message == SAME_DOCUMENT_MESSAGE
    assert two_documents.get_status_code() == 422
    assert two_documents.has_results() is False
    for left_, right_ in (
        ("doc/A1", None),
        ("DOC/A9", CURRENT_STATE),
        ("refs/tags/A1", CURRENT_STATE),
    ):
        refused = select_versions(left_, right_, names)
        assert refused.error_message is not None
        assert refused.error_message.startswith(REFUSED_MESSAGE)
        assert left_ not in refused.error_message
    previous = select_versions(
        "previous", "DOC/A1", names, PreviousState.AVAILABLE
    )
    assert (previous.left_revision, previous.right_revision) == (
        "previous",
        "DOC/A1",
    )
    assert previous.error_message is None


def test_040_an_edition_is_compared_with_an_old_version_and_the_current_state(
    tmp_path: Path,
) -> None:
    project = _create_project_with_editions(tmp_path, with_other=True)
    client = project.get_client()

    against_current = client.get(
        "/diff_result",
        params={"left_revision": "DOC/A1", "right_revision": "current"},
    )
    against_old = client.get(
        "/diff_result",
        params={
            "left_revision": "A1",
            "right_revision": "DOC/A1",
            "tab": "changelog",
        },
    )
    old_diff = client.get(
        "/diff_result",
        params={"left_revision": "A1", "right_revision": "DOC/A1"},
    )
    two_documents = client.get(
        "/diff_result",
        params={"left_revision": "DOC/A1", "right_revision": "OTHER/A1"},
    )

    assert against_current.status_code == 200
    assert "shall brake softly" in _read_text(against_current.text)
    assert old_diff.status_code == 200
    assert "shall steer quickly" in _read_text(old_diff.text)
    assert against_old.status_code == 200
    journal = _read_text(against_old.text)
    assert "Version A1 of DOC" in journal
    assert "Version A1 of OTHER" not in journal
    changelog = client.get(
        "/diff_result",
        params={
            "left_revision": "DOC/A1",
            "right_revision": "current",
            "tab": "changelog",
        },
    )
    assert "Version A1 of DOC" in _read_text(changelog.text)
    assert "Current state" in _read_text(changelog.text)
    assert two_documents.status_code == 422
    assert SAME_DOCUMENT_MESSAGE in two_documents.text
    assert "OTHER/A1" not in two_documents.text
    assert "DOC/A1" not in two_documents.text


def test_041_a_version_is_read_only_by_the_commit_of_its_tag(
    tmp_path: Path,
) -> None:
    project = _create_project(tmp_path)
    service = DesktopGitService(str(project.repository_folder), GitAccess())
    cache_folder = project.get_cache_folder()
    first_commit = project.get_commit("A1")
    second_commit = project.get_commit("A2")
    repository = project.get_repository()
    # No tag has the name, but a reference that Git would resolve has it.
    repository.git.update_ref("refs/refs/tags/DOC/A1", second_commit)

    with pytest.raises(GitServiceError):
        service.write_version_tree(str(project.folder), "DOC/A1", cache_folder)

    assert not cache_folder.exists() or list(cache_folder.iterdir()) == []
    # A tag has the name, and another reference has a similar one.
    repository.create_tag("DOC/A1", ref=first_commit)
    repository.git.update_ref("refs/DOC/A1", second_commit)
    repository.close()

    folder = service.write_version_tree(
        str(project.folder), "DOC/A1", cache_folder
    )

    assert folder == str(cache_folder / first_commit)
    assert [entry_.name for entry_ in cache_folder.iterdir()] == [first_commit]
    text = (cache_folder / first_commit / "doc.sdoc").read_text(
        encoding="utf-8"
    )
    assert "shall brake." in text
    assert "hard" not in text


def test_042_the_comparison_changes_no_reference(tmp_path: Path) -> None:
    project = _create_project_with_editions(tmp_path)
    client = project.get_client()
    before = _list_references(project)
    assert "refs/tags/DOC/A1" in before

    pages = [
        client.get("/diff"),
        client.get(
            "/diff_result",
            params={"left_revision": "A1", "right_revision": "DOC/A1"},
        ),
        client.get(
            "/diff_result",
            params={"left_revision": "DOC/A1", "right_revision": "current"},
        ),
        client.get(
            "/diff_result",
            params={"left_revision": "A1", "right_revision": "current"},
        ),
    ]

    assert [page_.status_code for page_ in pages] == [200, 200, 200, 200]
    assert _list_references(project) == before


def test_043_the_trees_of_the_editions_are_kept(tmp_path: Path) -> None:
    project = _create_project_with_editions(tmp_path)
    service = DesktopGitService(str(project.repository_folder), GitAccess())
    cache_folder = project.get_cache_folder()
    folder = str(project.folder)
    edition_commit = project.get_commit("DOC/A1")
    assert edition_commit not in (
        project.get_commit("A1"),
        project.get_commit("A2"),
    )
    service.write_commit_tree(folder, edition_commit, cache_folder)
    # The edition of a document that the project does not hold.
    project.edit("shall brake softly.", "shall brake gently.")
    project.save("Soften")
    project.tag("OTHER/A1")
    other_commit = project.get_commit("OTHER/A1")
    service.write_commit_tree(folder, other_commit, cache_folder)
    # A commit that no version marks.
    project.edit("shall brake gently.", "shall brake slowly.")
    project.save("Slow")
    unmarked_commit = str(project.get_repository().head.commit.hexsha)
    service.write_commit_tree(folder, unmarked_commit, cache_folder)

    service.remove_stale_version_trees(folder, cache_folder)

    assert sorted(entry_.name for entry_ in cache_folder.iterdir()) == sorted(
        [edition_commit, other_commit]
    )


def test_044_the_words_of_the_editions_follow_the_language(
    tmp_path: Path,
) -> None:
    project = _create_project_with_editions(tmp_path, with_other=True)
    client = project.get_client()
    i18n.set_language("fr")

    page = client.get("/diff")
    journal = client.get(
        "/diff_result",
        params={
            "left_revision": "DOC/A1",
            "right_revision": "current",
            "tab": "changelog",
        },
    )
    two_documents = client.get(
        "/diff",
        params={"left_revision": "DOC/A1", "right_revision": "OTHER/A1"},
    )

    assert "Versions du projet (anciennes)" in page.text
    assert "Version A1 de DOC" in _read_text(journal.text)
    assert two_documents.status_code == 422
    assert "Choisissez deux versions du même document." in two_documents.text
    for page_ in (page, journal, two_documents):
        text = _read_text(page_.text)
        assert BANNED_WORDS.search(text) is None, BANNED_WORDS.search(text)


def test_045_a_version_that_cannot_be_read_is_named_in_words_of_the_user(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _create_project_with_editions(tmp_path)
    client = project.get_client()

    def refuse(*_: Any, **__: Any) -> str:
        raise GitServiceError("read failed: the version is not there.")

    monkeypatch.setattr(DesktopGitService, "write_version_tree", refuse)
    params = {"left_revision": "DOC/A1", "right_revision": "A2"}

    english = client.get("/diff_result", params=params)
    i18n.set_language("fr")
    french = client.get("/diff_result", params=params)

    assert english.status_code == 422
    assert "Version A1 of DOC: its files cannot be read." in _read_text(
        english.text
    )
    assert "DOC/A1" not in _read_text(english.text)
    assert french.status_code == 422
    assert "Version A1 de DOC : ses fichiers ne peuvent pas être lus." in (
        _read_text(french.text)
    )
