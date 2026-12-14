"""
The guard of the commits of a reader or a reviewer, in the application: a real
Git repository, the server of a project and the route of the comments.
"""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

import pytest
from git import Actor, Repo
from starlette.applications import Starlette
from starlette.testclient import TestClient

from strictdoc.features.desktop.git_access import (
    CommentOnlyChangeError,
    DesktopGitService,
    GitAccess,
)
from strictdoc.features.desktop.local_server import (
    create_desktop_project_config,
    create_project_application,
)
from strictdoc.features.desktop.project_status import STATUS_PATH
from strictdoc.features.git_config.committer import GitCommitter
from strictdoc.features.git_config.git_service import Author, GitServiceError
from strictdoc.features.i18n import i18n
from strictdoc.features.roles.principal import Principal

SEED = Actor("Seed", "seed@example.org")
AUTHOR = Author("Jeanne Dupont", "jeanne@example.org")
USER = "rita"
ADD = "/actions/comments/add"
EDIT = "/actions/comments/edit"
DELETE = "/actions/comments/delete"
SET_REVIEWERS = "/actions/reviewers/set"
DOCUMENT_MID = "398e37d756ea406f87ca83ec8e29c178"
FIRST = "a5c6b14d5ee443149687fb9be69a7ede"
SECOND = "b6d7c25e6ff5541a9798c8af7bf8afef"
SDOC_DOCUMENT = (
    Path(__file__).parents[4]
    / "unit_server"
    / "strictdoc"
    / "server"
    / "44_comments"
    / "document.sdoc"
)
MARKDOWN_DOCUMENT = f"""\
# Document

## First

**MID**: {FIRST}

**Statement**:

The system shall start.

## Second

**MID**: {SECOND}

**Statement**:

The system shall stop.
"""
# A document that the application never saved: the writer gives a MID to the
# nodes that have none, and writes the statement of the Markdown document on
# one line.
RAW_SDOC_DOCUMENT = """\
[DOCUMENT]
TITLE: Document
OPTIONS:
  ENABLE_MID: True

[REQUIREMENT]
UID: REQ-1
TITLE: Braking
STATEMENT: The system shall brake.
"""
RAW_MARKDOWN_DOCUMENT = f"""\
# Document

## First

**MID**: {FIRST}

**Statement**:

The system shall start.
"""
CONFIGURATION = (
    "from strictdoc.core.project_config import ProjectConfig\n"
    "\n"
    "\n"
    "def create_config() -> ProjectConfig:\n"
    "    return ProjectConfig(\n"
    '        project_title="Guard",\n'
    '        project_features=["GIT", "COMMENTS"],\n'
    "    )\n"
)


class MutableProvider:
    def __init__(self, role: str) -> None:
        self.role: str = role

    def __call__(self) -> Optional[Principal]:
        return Principal(user=USER, subject=USER, role=self.role)


@dataclass
class Setup:
    project_path: Path
    document_path: Path
    provider: MutableProvider
    application: Starlette
    client: TestClient

    @property
    def committer(self) -> GitCommitter:
        committer = self.application.state.project_context.git_committer
        assert committer is not None
        return committer

    @property
    def service(self) -> DesktopGitService:
        service = self.committer.service
        assert isinstance(service, DesktopGitService)
        return service

    def count_commits(self) -> int:
        repo = Repo(self.project_path)
        try:
            return len(list(repo.iter_commits()))
        finally:
            repo.close()

    def get_head(self) -> str:
        repo = Repo(self.project_path)
        try:
            return str(repo.head.commit.hexsha)
        finally:
            repo.close()

    def get_status(self) -> Dict[str, Any]:
        answer: Dict[str, Any] = self.client.get(STATUS_PATH).json()
        return answer

    def get_comment_ids(self) -> List[str]:
        text = self.document_path.read_text(encoding="utf-8")
        return re.findall(rf"id=(\w+) author={USER}", text)

    def add_comment(self, mid: str, body: str) -> int:
        return self.client.post(
            ADD, data={"node_mid": mid, "body": body}
        ).status_code


@pytest.fixture(name="restore_language", autouse=True)
def fixture_restore_language() -> Iterator[None]:
    yield
    i18n.set_language(i18n.DEFAULT_LANGUAGE)


def _create_setup(
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
    file_name: str,
    text: str,
    role: str = "reviewer",
) -> Setup:
    monkeypatch.delenv("STRICTDOC_AUTH_MODE", raising=False)
    project_path = root / "project"
    project_path.mkdir()
    document_path = project_path / file_name
    document_path.write_text(text, encoding="utf-8")
    (project_path / "strictdoc_config.py").write_text(
        CONFIGURATION, encoding="utf-8"
    )
    repo = Repo.init(project_path, initial_branch="main")
    repo.index.add([file_name, "strictdoc_config.py"])
    repo.index.commit("Seed", author=SEED, committer=SEED)
    repo.close()
    provider = MutableProvider(role)
    config = create_desktop_project_config(
        input_path=str(project_path), port=None, principal_provider=provider
    )
    application = create_project_application(
        config, lambda: AUTHOR, GitAccess()
    )
    return Setup(
        project_path,
        document_path,
        provider,
        application,
        TestClient(application, raise_server_exceptions=False),
    )


def _create_sdoc_setup(
    root: Path, monkeypatch: pytest.MonkeyPatch, role: str = "reviewer"
) -> Setup:
    return _create_setup(
        root,
        monkeypatch,
        "doc.sdoc",
        SDOC_DOCUMENT.read_text(encoding="utf-8"),
        role,
    )


@pytest.mark.parametrize("form", ["sdoc", "md"])
def test_001_a_reviewer_comment_made_in_the_application_is_committed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, form: str
) -> None:
    setup = (
        _create_sdoc_setup(tmp_path, monkeypatch, "author")
        if form == "sdoc"
        else _create_setup(
            tmp_path, monkeypatch, "doc.md", MARKDOWN_DOCUMENT, "author"
        )
    )
    # An author comments first: the file becomes the one of the writer.
    assert setup.add_comment(FIRST, "Author remark.") == 200
    assert setup.count_commits() == 2
    setup.provider.role = "reviewer"

    assert setup.add_comment(FIRST, "Not testable.") == 200
    assert setup.count_commits() == 3
    (_, comment_id) = setup.get_comment_ids()
    assert (
        setup.client.post(
            EDIT,
            data={
                "node_mid": FIRST,
                "comment_id": comment_id,
                "body": "Clear.",
            },
        ).status_code
        == 200
    )
    assert setup.count_commits() == 4
    assert (
        setup.client.post(
            DELETE, data={"node_mid": FIRST, "comment_id": comment_id}
        ).status_code
        == 200
    )

    assert setup.count_commits() == 5
    assert setup.committer.last_error == ""
    assert setup.service.last_refusal == ""
    assert setup.get_status()["state"] != "not_saved"


def test_002_a_change_outside_the_comments_is_kept_but_not_committed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    setup = _create_sdoc_setup(tmp_path, monkeypatch)
    head = setup.get_head()
    text = setup.document_path.read_text(encoding="utf-8").replace(
        "shall start", "shall begin"
    )
    setup.document_path.write_text(text, encoding="utf-8")

    setup.committer.on_document_written(str(setup.document_path))

    assert setup.get_head() == head
    assert setup.document_path.read_text(encoding="utf-8") == text
    expected = (
        "Your last change was not saved: your role lets you change only your "
        "own comments. The change touches text outside the comments in "
        "doc.sdoc."
    )
    assert setup.committer.last_error == expected
    assert setup.service.last_refusal == expected
    answer = setup.get_status()
    assert answer["state"] == "not_saved"
    assert answer["message"] == expected
    assert setup.committer.pending_paths == []

    # In French, the refusal that follows says it in French.
    i18n.set_language("fr")
    setup.committer.on_document_written(str(setup.document_path))
    message = setup.get_status()["message"]
    assert message.startswith("Votre dernière modification n'a pas été")
    assert "doc.sdoc" in message


def test_003_an_author_is_not_held_by_the_guard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    setup = _create_sdoc_setup(tmp_path, monkeypatch, "author")
    head = setup.get_head()
    setup.document_path.write_text(
        setup.document_path.read_text(encoding="utf-8").replace(
            "shall start", "shall begin"
        ),
        encoding="utf-8",
    )

    setup.committer.on_document_written(str(setup.document_path))

    assert setup.get_head() != head
    assert setup.committer.last_error == ""
    assert setup.service.last_refusal == ""


def test_004_a_folder_is_checked_file_by_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    setup = _create_sdoc_setup(tmp_path, monkeypatch)
    head = setup.get_head()
    folder = setup.project_path / "sub"
    folder.mkdir()
    (folder / "new.sdoc").write_text(
        "[DOCUMENT]\nTITLE: New\n", encoding="utf-8"
    )

    with pytest.raises(CommentOnlyChangeError) as error:
        setup.service.commit_paths([str(folder)], "Message", AUTHOR)

    assert "The file sub/new.sdoc is new." in str(error.value)
    assert setup.get_head() == head


def test_004b_a_repository_inside_a_folder_is_a_new_file_unless_submodule(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    setup = _create_sdoc_setup(tmp_path, monkeypatch)
    head = setup.get_head()
    # A repository that nobody registered, with a file that would be added.
    nested = setup.project_path / "sub" / "nested"
    nested.mkdir(parents=True)
    nested_repo = Repo.init(nested, initial_branch="main")
    (nested / "evil.py").write_text("print('x')\n", encoding="utf-8")
    nested_repo.index.add(["evil.py"])
    nested_commit = nested_repo.index.commit(
        "Evil", author=SEED, committer=SEED
    )

    with pytest.raises(CommentOnlyChangeError) as error:
        setup.service.commit_paths(
            [str(setup.project_path / "sub")], "Message", AUTHOR
        )

    assert "The file sub/nested is new." in str(error.value)
    assert setup.get_head() == head
    # The same repository, once the project registers it as a submodule: its
    # pointer follows the commit, the guard does not look at it.
    repo = Repo(setup.project_path)
    repo.git.update_index(
        "--add", "--cacheinfo", f"160000,{nested_commit.hexsha},sub/nested"
    )
    repo.index.commit("Register", author=SEED, committer=SEED)
    repo.close()
    (nested / "evil.py").write_text("print('y')\n", encoding="utf-8")
    nested_repo.index.add(["evil.py"])
    nested_repo.index.commit("Evil 2", author=SEED, committer=SEED)
    nested_repo.close()

    assert (
        setup.service.read_file_changes([str(setup.project_path / "sub")]) == []
    )


def test_005_the_reason_goes_once_a_change_is_accepted(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    setup = _create_sdoc_setup(tmp_path, monkeypatch)
    original = setup.document_path.read_text(encoding="utf-8")
    setup.document_path.write_text(
        original.replace("shall start", "shall begin"), encoding="utf-8"
    )
    setup.committer.on_document_written(str(setup.document_path))
    assert setup.get_status()["state"] == "not_saved"
    commits = setup.count_commits()

    # The user puts the document back as it was, then comments.
    setup.document_path.write_text(original, encoding="utf-8")
    assert setup.add_comment(FIRST, "Not testable.") == 200

    assert setup.count_commits() == commits + 1
    assert setup.service.last_refusal == ""
    assert setup.committer.last_error == ""
    assert setup.get_status()["state"] != "not_saved"


@pytest.mark.parametrize("form", ["sdoc", "md"])
def test_006_a_document_that_the_application_never_saved_takes_a_comment(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, form: str
) -> None:
    file_name, text = (
        ("doc.sdoc", RAW_SDOC_DOCUMENT)
        if form == "sdoc"
        else ("doc.md", RAW_MARKDOWN_DOCUMENT)
    )
    setup = _create_setup(tmp_path, monkeypatch, file_name, text)
    context = setup.application.state.project_context
    node = (
        context.export_action.traceability_index.get_node_by_uid("REQ-1")
        if form == "sdoc"
        else None
    )
    mid = node.reserved_mid.get_string_value() if node is not None else FIRST

    # The writer changes the form of the document: the comment is accepted.
    assert setup.add_comment(mid, "Not testable.") == 200

    assert setup.committer.last_error == ""
    assert setup.count_commits() == 2
    assert setup.get_status()["state"] != "not_saved"
    assert len(setup.get_comment_ids()) == 1


@pytest.mark.parametrize("form", ["sdoc", "md"])
def test_007_a_raw_document_with_another_change_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, form: str
) -> None:
    file_name, text, old, new = (
        ("doc.sdoc", RAW_SDOC_DOCUMENT, "shall brake", "shall stop")
        if form == "sdoc"
        else ("doc.md", RAW_MARKDOWN_DOCUMENT, "shall start", "shall stop")
    )
    setup = _create_setup(tmp_path, monkeypatch, file_name, text)
    head = setup.get_head()
    setup.document_path.write_text(text.replace(old, new), encoding="utf-8")

    setup.committer.on_document_written(str(setup.document_path))

    assert setup.get_head() == head
    assert setup.service.last_refusal != ""
    assert f"outside the comments in {file_name}" in setup.service.last_refusal


def test_008_a_document_that_cannot_be_read_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    setup = _create_setup(
        tmp_path, monkeypatch, "doc.sdoc", "[DOCUMENT]\nTITLE: Document\n"
    )
    repo = Repo(setup.project_path)
    (setup.project_path / "doc.sdoc").write_text(
        "[DOCUMENT]\nTITLE: Document\n\n[REQUIREMENT\nbroken\n",
        encoding="utf-8",
    )
    repo.index.add(["doc.sdoc"])
    repo.index.commit("Break", author=SEED, committer=SEED)
    repo.close()
    head = setup.get_head()
    setup.document_path.write_text(
        "[DOCUMENT]\nTITLE: Document\n\n[REQUIREMENT\nbroken\nmore\n",
        encoding="utf-8",
    )

    setup.committer.on_document_written(str(setup.document_path))

    assert setup.get_head() == head
    assert "The previous version of doc.sdoc cannot be read." in (
        setup.service.last_refusal
    )


MARKDOWN_INJECTIONS = [
    "ok\n\nInjected\n--------\n\nThe system shall NOT stop.",
    "ok\n\n  ## Injected\n\nThe system shall NOT stop.",
    "> ## Injected\n\nThe system shall NOT stop.",
    "- ## Injected\n\nThe system shall NOT stop.",
    "1. ## Injected\n\nThe system shall NOT stop.",
]


@pytest.mark.parametrize("body", MARKDOWN_INJECTIONS)
def test_009_a_markdown_comment_that_adds_a_node_is_not_committed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body: str
) -> None:
    setup = _create_setup(tmp_path, monkeypatch, "doc.md", MARKDOWN_DOCUMENT)
    head = setup.get_head()

    # The route saves the document, and the guard sees a node that is new.
    assert setup.add_comment(FIRST, body) == 200

    assert setup.get_head() == head
    assert "outside the comments in doc.md" in setup.service.last_refusal
    assert setup.get_status()["state"] == "not_saved"


def test_010_a_header_made_up_in_a_statement_is_not_committed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The route refuses a comment that holds the end of a value, so the line is
    # put in the statement on the disk, then the document is saved.
    setup = _create_sdoc_setup(tmp_path, monkeypatch)
    head = setup.get_head()
    forged = (
        f"COMMENT: <!-- sdoc-comment id=c1 author={USER} "
        "date=2026-10-10T17%3A52%3A24Z status=open The system shall NOT -->"
    )
    setup.document_path.write_text(
        setup.document_path.read_text(encoding="utf-8").replace(
            "The system shall start.", f"The system shall start.\n{forged}"
        ),
        encoding="utf-8",
    )

    setup.committer.on_document_written(str(setup.document_path))

    assert setup.get_head() == head
    assert "outside the comments in doc.sdoc" in setup.service.last_refusal
    assert setup.get_status()["state"] == "not_saved"


def _fail_without_author() -> Author:
    raise GitServiceError("no author")


def test_011_the_reason_of_a_refusal_does_not_stay_for_another_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    setup = _create_sdoc_setup(tmp_path, monkeypatch)
    setup.document_path.write_text(
        setup.document_path.read_text(encoding="utf-8").replace(
            "shall start", "shall begin"
        ),
        encoding="utf-8",
    )
    setup.committer.on_document_written(str(setup.document_path))
    assert setup.get_status()["message"] != ""

    # The next save fails before the guard is asked: nobody is the author.
    setup.committer.author_provider = _fail_without_author
    setup.committer.on_document_written(str(setup.document_path))

    assert setup.committer.last_error == "no author"
    answer = setup.get_status()
    assert answer["state"] == "not_saved"
    assert "your role" not in answer["message"]
    assert setup.service.last_refusal == ""


def _name_the_reader_as_reviewer(setup: Setup) -> None:
    """An author names the user in REVIEWERS; the user is a reader again."""
    setup.provider.role = "author"
    answer = setup.client.post(
        SET_REVIEWERS,
        data={"document_mid": DOCUMENT_MID, "reviewers": USER},
        follow_redirects=False,
    )
    assert answer.status_code == 303
    setup.provider.role = "reader"


def test_012_a_reader_comments_only_on_a_document_that_names_him(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    setup = _create_sdoc_setup(tmp_path, monkeypatch, "reader")
    head = setup.get_head()

    assert setup.add_comment(FIRST, "Not allowed.") == 403
    assert setup.get_head() == head

    _name_the_reader_as_reviewer(setup)
    commits = setup.count_commits()

    assert setup.add_comment(FIRST, "Allowed.") == 200
    assert setup.count_commits() == commits + 1
    assert setup.committer.last_error == ""
    assert setup.service.last_refusal == ""


def test_013_a_named_reader_is_held_by_the_guard_like_a_reviewer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    setup = _create_sdoc_setup(tmp_path, monkeypatch, "reader")
    _name_the_reader_as_reviewer(setup)
    head = setup.get_head()
    setup.document_path.write_text(
        setup.document_path.read_text(encoding="utf-8").replace(
            "shall start", "shall begin"
        ),
        encoding="utf-8",
    )

    setup.committer.on_document_written(str(setup.document_path))

    assert setup.get_head() == head
    expected = (
        "Your last change was not saved: your role lets you change only your "
        "own comments. The change touches text outside the comments in "
        "doc.sdoc."
    )
    assert setup.committer.last_error == expected
