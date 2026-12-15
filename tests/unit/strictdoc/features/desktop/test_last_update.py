"""
The application keeps in the profile of the user the state of the project
before the first update that the user has not looked at yet, one record for
each folder. A record that cannot be read is no record, and a record that
cannot be written does not stop an update.
"""

import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict

import pytest

from strictdoc.features.desktop import last_update
from strictdoc.features.desktop.last_update import (
    LAST_UPDATE_FILE_NAME,
    get_last_update_path,
    mark_viewed,
    read_last_update,
    remember_update,
)
from strictdoc.features.desktop.paths import get_project_cache_dir

FIRST = "a" * 40
SECOND = "b" * 40
THIRD = "c" * 64


def _create_folder(tmp_path: Path, name: str = "project") -> str:
    folder = tmp_path / name
    folder.mkdir()
    return str(folder)


def _write_record(folder: str, content: Any) -> None:
    path = get_last_update_path(folder)
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, str):
        path.write_text(content, encoding="utf-8")
    else:
        path.write_text(json.dumps(content), encoding="utf-8")


def _valid_content(**changes: Any) -> Dict[str, Any]:
    content: Dict[str, Any] = {
        "schema": 1,
        "commit": FIRST,
        "date": "2026-12-15T10:32:00+01:00",
        "viewed": False,
    }
    content.update(changes)
    return content


def test_001_an_update_is_remembered_with_its_date(tmp_path: Path) -> None:
    folder = _create_folder(tmp_path)
    moment = datetime(
        2026, 12, 15, 10, 32, 5, tzinfo=timezone(timedelta(hours=1))
    )

    remember_update(folder, FIRST, now=moment)

    record = read_last_update(folder)
    assert record is not None
    assert record.commit == FIRST
    assert record.date == "2026-12-15T10:32:05+01:00"
    assert record.viewed is False
    expected = moment.astimezone().strftime("%Y-%m-%d %H:%M")
    assert record.get_date_text() == expected
    path = get_project_cache_dir(folder) / LAST_UPDATE_FILE_NAME
    assert get_last_update_path(folder) == path
    assert json.loads(path.read_text(encoding="utf-8")) == {
        "schema": 1,
        "commit": FIRST,
        "date": "2026-12-15T10:32:05+01:00",
        "viewed": False,
    }
    # No temporary file stays next to the record.
    assert [entry_.name for entry_ in path.parent.iterdir()] == [path.name]
    if hasattr(os, "symlink"):
        link = tmp_path / "link"
        link.symlink_to(folder, target_is_directory=True)
        assert read_last_update(str(link)) == record


@pytest.mark.parametrize(
    "content",
    [
        "{not json",
        "[]",
        '"text"',
        _valid_content(commit="HEAD"),
        _valid_content(commit="previous~1"),
        _valid_content(commit="a" * 39),
        _valid_content(commit="a" * 65),
        _valid_content(commit="A" * 40),
        _valid_content(commit=None),
        _valid_content(date="yesterday"),
        _valid_content(date=12),
        _valid_content(viewed="no"),
        _valid_content(schema=2),
    ],
)
def test_002_a_record_that_cannot_be_read_is_none(
    tmp_path: Path, content: Any
) -> None:
    folder = _create_folder(tmp_path)
    assert read_last_update(folder) is None

    _write_record(folder, content)

    assert read_last_update(folder) is None


def test_003_a_commit_out_of_the_pattern_is_not_written(
    tmp_path: Path,
) -> None:
    folder = _create_folder(tmp_path)

    for commit_ in ("HEAD", "previous~1", "a" * 39, "A" * 40, FIRST + "\n", ""):
        remember_update(folder, commit_)

    assert not get_last_update_path(folder).exists()
    remember_update(folder, FIRST)
    remember_update(folder, "HEAD")
    record = read_last_update(folder)
    assert record is not None
    assert record.commit == FIRST


def test_004_a_profile_that_cannot_be_written_does_not_raise(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    folder = _create_folder(tmp_path)
    remember_update(folder, FIRST)

    def refuse(*arguments: Any) -> None:
        del arguments
        raise OSError("no space left")

    monkeypatch.setattr(last_update.os, "replace", refuse)
    mark_viewed(folder, FIRST)
    remember_update(_create_folder(tmp_path, "other"), SECOND)

    assert "was not kept" in caplog.text
    record = read_last_update(folder)
    assert record is not None
    assert record.viewed is False
    assert read_last_update(str(tmp_path / "other")) is None
    # The temporary files are removed.
    folder_of_record = get_last_update_path(folder).parent
    assert [entry_.name for entry_ in folder_of_record.iterdir()] == [
        LAST_UPDATE_FILE_NAME
    ]


def test_005_each_folder_has_its_own_record(tmp_path: Path) -> None:
    first_folder = _create_folder(tmp_path, "first")
    second_folder = _create_folder(tmp_path, "second")

    remember_update(first_folder, FIRST)
    remember_update(second_folder, SECOND)

    first = read_last_update(first_folder)
    second = read_last_update(second_folder)
    assert first is not None and first.commit == FIRST
    assert second is not None and second.commit == SECOND
    # A folder that was moved has nothing: nothing is moved with it.
    moved = tmp_path / "moved"
    (tmp_path / "first").rename(moved)
    assert read_last_update(str(moved)) is None
    (tmp_path / "moved").rename(tmp_path / "first")
    assert read_last_update(first_folder) == first


def test_006_an_update_that_was_not_looked_at_stays_until_it_is(
    tmp_path: Path,
) -> None:
    folder = _create_folder(tmp_path)
    remember_update(folder, FIRST)
    first = read_last_update(folder)
    assert first is not None

    remember_update(folder, SECOND)
    assert read_last_update(folder) == first

    mark_viewed(folder, FIRST)
    viewed = read_last_update(folder)
    assert viewed is not None
    assert viewed.viewed is True
    assert (viewed.commit, viewed.date) == (FIRST, first.date)
    # Looking again changes nothing, and the record stays as it was.
    mark_viewed(folder, FIRST)
    assert read_last_update(folder) == viewed

    remember_update(folder, THIRD)
    replaced = read_last_update(folder)
    assert replaced is not None
    assert replaced.commit == THIRD
    assert replaced.viewed is False


def test_007_a_state_that_is_gone_or_not_the_one_looked_at_is_not_marked(
    tmp_path: Path,
) -> None:
    folder = _create_folder(tmp_path)
    mark_viewed(folder, FIRST)
    assert read_last_update(folder) is None
    remember_update(folder, FIRST)

    # An update replaced the record while the page was built.
    mark_viewed(folder, SECOND)
    unchanged = read_last_update(folder)
    assert unchanged is not None
    assert unchanged.viewed is False

    # A state that the project does not hold any more is replaced.
    remember_update(folder, SECOND, is_in_history=lambda _: False)
    replaced = read_last_update(folder)
    assert replaced is not None
    assert replaced.commit == SECOND
    remember_update(folder, THIRD, is_in_history=lambda _: True)
    kept = read_last_update(folder)
    assert kept is not None
    assert kept.commit == SECOND


def test_008_a_record_that_is_not_text_is_none(tmp_path: Path) -> None:
    folder = _create_folder(tmp_path)
    path = get_last_update_path(folder)
    path.parent.mkdir(parents=True)
    path.write_bytes(b"\xff\xfe\x00")

    assert read_last_update(folder) is None
    # A folder in the place of the file is not a record either.
    path.unlink()
    path.mkdir()
    assert read_last_update(folder) is None


def test_009_a_state_is_not_marked_when_the_project_moved_on(
    tmp_path: Path,
) -> None:
    folder = _create_folder(tmp_path)
    remember_update(folder, FIRST)

    # The project is at another commit than the one the page shows.
    mark_viewed(folder, FIRST, is_head_unchanged=lambda: False)
    unchanged = read_last_update(folder)
    assert unchanged is not None
    assert unchanged.viewed is False

    # Git cannot say: the page cannot tell what it showed.
    def fail() -> bool:
        raise RuntimeError("Git is gone")

    mark_viewed(folder, FIRST, is_head_unchanged=fail)
    assert read_last_update(folder) == unchanged

    mark_viewed(folder, FIRST, is_head_unchanged=lambda: True)
    marked = read_last_update(folder)
    assert marked is not None
    assert marked.viewed is True
