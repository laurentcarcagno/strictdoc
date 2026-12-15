import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pytest
from git import Repo

from strictdoc.features.document_versions.service import (
    commit_of_tag,
    read_document_editions,
    read_document_versions,
    read_version_commits,
)
from strictdoc.features.git_config.git_service import (
    Author,
    GitService,
    GitServiceError,
)


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def _repository(root: Path) -> Tuple[Path, GitService]:
    root.mkdir(parents=True)
    _git(root, "init", "-q", "-b", "master")
    _git(root, "config", "user.name", "Init")
    _git(root, "config", "user.email", "init@example.com")
    document = root / "doc.sdoc"
    document.write_text("[DOCUMENT]\nTITLE: A\n", encoding="utf8")
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "first")
    return document, GitService(str(root))


class _RecordingService(GitService):
    """A service that keeps the Git environment of each repository it opens."""

    def __init__(self, project_root: str) -> None:
        super().__init__(project_root)
        self.environments: List[Dict[str, str]] = []

    def _repo(self, root: str, author: Optional[Author] = None) -> Repo:
        repo = super()._repo(root, author)
        self.environments.append(dict(repo.git.environment()))
        return repo


def _commit(root: Path, document: Path, subject: str) -> None:
    document.write_text(document.read_text(encoding="utf8") + "\n")
    _git(root, "commit", "-q", "-am", subject)


def test_01_without_edition_the_project_versions_are_those_of_git_service(
    tmp_path: Path,
) -> None:
    document, service = _repository(tmp_path / "repository")
    _git(tmp_path / "repository", "tag", "A1")
    _git(tmp_path / "repository", "tag", "A")

    versions = read_document_versions(service, str(document), "DOC")

    assert versions.editions == []
    assert versions.project_versions == service.version_tags_of(str(document))
    assert [version_.name for version_ in versions.project_versions] == [
        "A",
        "A1",
    ]


def test_02_the_editions_come_latest_first_with_date_and_subject(
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    document, service = _repository(root)
    _git(root, "tag", "DOC/A1")
    _commit(root, document, "second")
    _git(root, "tag", "DOC/A2")
    _commit(root, document, "third")
    _git(root, "tag", "-a", "DOC/A", "-m", "the major edition")

    versions = read_document_versions(service, str(document), "DOC")

    assert [edition_.tag for edition_ in versions.editions] == [
        "DOC/A",
        "DOC/A2",
        "DOC/A1",
    ]
    assert [edition_.edition for edition_ in versions.editions] == [
        "A",
        "A2",
        "A1",
    ]
    assert [edition_.subject for edition_ in versions.editions] == [
        "third",
        "second",
        "first",
    ]
    assert all(len(edition_.date) == 10 for edition_ in versions.editions)


def test_03_the_tags_of_other_documents_are_left_out(tmp_path: Path) -> None:
    root = tmp_path / "repository"
    document, service = _repository(root)
    for tag_ in ("OTHER/A1", "DOC1/A1", "doc/A1", "DOC/B1"):
        _git(root, "tag", tag_)

    versions = read_document_versions(service, str(document), "DOC")

    assert [edition_.tag for edition_ in versions.editions] == ["DOC/B1"]
    assert versions.project_versions == []


def test_04_a_document_without_uid_has_no_edition(tmp_path: Path) -> None:
    root = tmp_path / "repository"
    document, service = _repository(root)
    _git(root, "tag", "DOC/A1")

    assert read_document_versions(service, str(document), None).editions == []
    assert read_document_versions(service, str(document), "").editions == []
    assert read_document_versions(service, str(document), "A B").editions == []


def test_06_a_path_outside_a_repository_raises_git_service_error(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    document = project / "doc.sdoc"
    document.write_text("[DOCUMENT]\nTITLE: A\n", encoding="utf8")

    with pytest.raises(GitServiceError):
        read_document_versions(GitService(str(project)), str(document), "DOC")


def test_07_the_editions_of_several_documents_are_read_at_once(
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    document, service = _repository(root)
    _git(root, "tag", "DOC/A1")
    _git(root, "tag", "OTHER/B1")
    _commit(root, document, "second")
    _git(root, "tag", "DOC/A2")
    _git(root, "tag", "A1")

    editions = read_document_editions(
        service, str(document), ["DOC", None, "A B", "OTHER", "DOC", "NONE"]
    )

    assert list(editions) == ["DOC", "OTHER", "NONE"]
    assert [edition_.tag for edition_ in editions["DOC"]] == [
        "DOC/A2",
        "DOC/A1",
    ]
    assert [edition_.subject for edition_ in editions["DOC"]] == [
        "second",
        "first",
    ]
    assert [edition_.tag for edition_ in editions["OTHER"]] == ["OTHER/B1"]
    assert editions["NONE"] == []
    assert read_document_editions(service, str(document), [None, ""]) == {}


def test_08_the_commits_of_the_version_tags(tmp_path: Path) -> None:
    root = tmp_path / "repository"
    document, service = _repository(root)
    _git(root, "tag", "A1")
    _git(root, "tag", "release-1")
    _commit(root, document, "second")
    _git(root, "tag", "-a", "DOC/A1", "-m", "the first edition")
    _git(root, "tag", "doc/b1")
    first = subprocess.run(
        ["git", "rev-parse", "A1^{commit}"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    second = subprocess.run(
        ["git", "rev-parse", "DOC/A1^{commit}"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()

    commits = read_version_commits(service, str(document))

    assert commits == {"A1": first, "DOC/A1": second}
    assert first != second


def test_09_the_tags_are_read_with_the_git_environment_of_the_service(
    tmp_path: Path,
) -> None:
    root = tmp_path / "repository"
    document, _ = _repository(root)
    _git(root, "tag", "DOC/A1")
    service = _RecordingService(str(root))

    read_document_editions(service, str(document), ["DOC"])
    read_version_commits(service, str(document))
    assert commit_of_tag(service, str(document), "DOC/A1") is not None

    assert len(service.environments) == 3
    assert all(
        environment_.get("GIT_TERMINAL_PROMPT") == "0"
        for environment_ in service.environments
    )
