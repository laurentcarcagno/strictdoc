import subprocess
from pathlib import Path
from typing import Any

import pytest
from git import GitCommandError, GitCommandNotFound, TagReference

from strictdoc.features.git_config.document_version import (
    find_latest_version,
    latest_version_of_file,
)


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def _git_output(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


def _repository_with_document(path: Path) -> Path:
    path.mkdir(parents=True)
    _git(path, "init", "-q", "-b", "master")
    _git(path, "config", "user.name", "Init")
    _git(path, "config", "user.email", "init@example.com")
    document = path / "specs" / "doc.sdoc"
    document.parent.mkdir()
    document.write_text("[DOCUMENT]\nTITLE: A\n")
    _git(path, "add", ".")
    _git(path, "commit", "-q", "-m", "doc")
    return document


def test_01_no_repository_has_no_version(tmp_path: Path) -> None:
    document = tmp_path / "doc.sdoc"
    document.write_text("[DOCUMENT]\nTITLE: A\n")

    assert latest_version_of_file(str(document)) is None


def test_02_repository_without_version_tag_has_no_version(
    tmp_path: Path,
) -> None:
    document = _repository_with_document(tmp_path / "repository")
    _git(tmp_path / "repository", "tag", "release-1")

    assert latest_version_of_file(str(document)) is None


def test_03_latest_version_tag_is_the_version(tmp_path: Path) -> None:
    document = _repository_with_document(tmp_path / "repository")
    for tag_ in ("A1", "A2", "A", "B1", "not-a-version"):
        _git(tmp_path / "repository", "tag", tag_)

    assert latest_version_of_file(str(document)) == "B1"


def test_04_major_tag_is_above_its_drafts(tmp_path: Path) -> None:
    document = _repository_with_document(tmp_path / "repository")
    for tag_ in ("A1", "A2", "A"):
        _git(tmp_path / "repository", "tag", tag_)

    assert latest_version_of_file(str(document)) == "A"


def test_05_the_latest_edition_of_the_document_is_its_version(
    tmp_path: Path,
) -> None:
    document = _repository_with_document(tmp_path / "repository")
    for tag_ in ("A1", "A", "DOC/A1", "DOC/A2"):
        _git(tmp_path / "repository", "tag", tag_)

    assert latest_version_of_file(str(document), document_uid="DOC") == "A2"


def test_06_without_edition_the_project_tag_stays(tmp_path: Path) -> None:
    document = _repository_with_document(tmp_path / "repository")
    for tag_ in ("A1", "A", "OTHER/B1"):
        _git(tmp_path / "repository", "tag", tag_)

    assert latest_version_of_file(str(document), document_uid="DOC") == "A"
    assert latest_version_of_file(str(document)) == "A"


def test_07_the_editions_of_another_document_are_not_its_version(
    tmp_path: Path,
) -> None:
    document = _repository_with_document(tmp_path / "repository")
    _git(tmp_path / "repository", "tag", "DOC1/A1")

    assert latest_version_of_file(str(document), document_uid="DOC") is None


def test_08_an_invalid_uid_reads_the_project_tags(tmp_path: Path) -> None:
    document = _repository_with_document(tmp_path / "repository")
    _git(tmp_path / "repository", "tag", "B1")

    assert latest_version_of_file(str(document), document_uid="SYS:REQ") == "B1"


def test_09_the_latest_version_tells_its_kind_and_its_commit(
    tmp_path: Path,
) -> None:
    repository = tmp_path / "repository"
    document = _repository_with_document(repository)
    _git(repository, "tag", "A1")
    document.write_text("[DOCUMENT]\nTITLE: B\n")
    _git(repository, "commit", "-q", "-am", "second")
    _git(repository, "tag", "-a", "DOC/A1", "-m", "Edition A1")

    edition = find_latest_version(str(document), document_uid="DOC")
    project = find_latest_version(str(document))

    assert edition is not None
    assert edition.tag == "DOC/A1"
    assert edition.edition == "A1"
    assert edition.is_document_edition is True
    assert edition.commit == _git_output(
        repository, "rev-parse", "DOC/A1^{commit}"
    )
    assert project is not None
    assert (project.tag, project.edition) == ("A1", "A1")
    assert project.is_document_edition is False
    assert project.commit == _git_output(repository, "rev-parse", "A1^{commit}")
    assert project.commit != edition.commit


def test_10_a_reference_named_like_a_tag_does_not_change_the_commit(
    tmp_path: Path,
) -> None:
    repository = tmp_path / "repository"
    document = _repository_with_document(repository)
    _git(repository, "tag", "B1")
    first_commit = _git_output(repository, "rev-parse", "HEAD")
    document.write_text("[DOCUMENT]\nTITLE: B\n")
    _git(repository, "commit", "-q", "-am", "second")
    _git(repository, "update-ref", "refs/B1", "HEAD")

    version = find_latest_version(str(document))

    assert version is not None
    assert version.commit == first_commit


@pytest.mark.parametrize(
    "error",
    [
        GitCommandNotFound("git", FileNotFoundError()),
        GitCommandError("cat-file", 128),
    ],
    ids=["no-git-program", "git-fails"],
)
def test_11_a_commit_that_git_cannot_read_leaves_the_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, error: Exception
) -> None:
    repository = tmp_path / "repository"
    document = _repository_with_document(repository)
    _git(repository, "tag", "DOC/A1")

    def fail(_: Any) -> None:
        raise error

    monkeypatch.setattr(TagReference, "commit", property(fail))

    version = find_latest_version(str(document), document_uid="DOC")

    assert version is not None
    assert (version.tag, version.edition) == ("DOC/A1", "A1")
    assert version.commit is None
    assert latest_version_of_file(str(document), "DOC") == "A1"
