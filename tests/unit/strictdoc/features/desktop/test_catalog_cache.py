import json
from pathlib import Path
from typing import Any, Dict, List

from strictdoc.features.desktop.catalog_cache import (
    CATALOG_CACHE_FILE_NAME,
    CachedCatalog,
    CatalogCache,
)
from strictdoc.features.desktop.paths import get_cache_dir
from strictdoc.features.project_catalog.catalog import (
    CatalogProject,
    CatalogRole,
)
from strictdoc.helpers.file_system import file_open_read_utf8

SAVED_AT = 1_000_000.0


class Clock:
    def __init__(self, now: float) -> None:
        self.now: float = now

    def __call__(self) -> float:
        return self.now


def _create_entry() -> CachedCatalog:
    return CachedCatalog(
        gitlab_url="https://gitlab.example.org",
        projects_root="demo",
        username="jdupont",
        display_name="Jeanne Dupont",
        email="jeanne@example.org",
        saved_at=SAVED_AT,
        projects=(
            CatalogProject(
                identifier="1",
                title="ISIS",
                display_path="satellites/ISIS",
                description="The instrument",
                clone_url="https://gitlab.example.org/demo/isis.git",
                role=CatalogRole.AUTHOR,
            ),
            CatalogProject(
                identifier="2",
                title="Orion",
                display_path="Orion",
                description="",
                clone_url="https://gitlab.example.org/demo/orion.git",
                role=CatalogRole.READER,
            ),
        ),
    )


def _read_content(path: Path) -> Dict[str, Any]:
    with file_open_read_utf8(str(path)) as file_:
        content: Dict[str, Any] = json.load(file_)
    return content


def _list_files(path: Path) -> List[str]:
    return sorted(file_.name for file_ in path.parent.iterdir())


def test_001_the_cache_keeps_the_projects_the_user_and_the_date(
    tmp_path: Path,
) -> None:
    cache = CatalogCache(tmp_path / "cache" / "catalog.json")
    entry = _create_entry()

    cache.save(entry)

    assert cache.load() == entry
    content = _read_content(cache.path)
    assert content["version"] == 2
    assert {
        key_: content[key_]
        for key_ in (
            "gitlab_url",
            "projects_root",
            "username",
            "display_name",
            "email",
            "saved_at",
        )
    } == {
        "gitlab_url": "https://gitlab.example.org",
        "projects_root": "demo",
        "username": "jdupont",
        "display_name": "Jeanne Dupont",
        "email": "jeanne@example.org",
        "saved_at": SAVED_AT,
    }
    assert content["projects"][0] == {
        "identifier": "1",
        "title": "ISIS",
        "display_path": "satellites/ISIS",
        "description": "The instrument",
        "clone_url": "https://gitlab.example.org/demo/isis.git",
        "role": "author",
    }
    text = json.dumps(content)
    assert "access_token" not in text
    assert "refresh_token" not in text


def test_002_a_damaged_or_foreign_file_is_no_cache(tmp_path: Path) -> None:
    cache = CatalogCache(tmp_path / "catalog.json")
    cache.save(_create_entry())
    valid = _read_content(cache.path)
    unknown_role = json.loads(json.dumps(valid))
    unknown_role["projects"][0]["role"] = "emperor"
    missing_field = json.loads(json.dumps(valid))
    del missing_field["username"]
    other_version = dict(valid, version=3)

    for text_ in (
        "{not json",
        "[]",
        json.dumps(other_version),
        json.dumps(unknown_role),
        json.dumps(missing_field),
    ):
        cache.path.write_text(text_, encoding="utf-8")

        assert cache.load() is None

    assert CatalogCache(tmp_path / "missing" / "catalog.json").load() is None


def test_003_the_cache_is_fresh_for_five_minutes(tmp_path: Path) -> None:
    clock = Clock(SAVED_AT)
    cache = CatalogCache(tmp_path / "catalog.json", clock=clock)
    entry = _create_entry()

    clock.now = SAVED_AT + 299
    assert cache.is_fresh(entry)
    clock.now = SAVED_AT + 300
    assert not cache.is_fresh(entry)
    # The clock went back: the date is in the future.
    clock.now = SAVED_AT - 1
    assert not cache.is_fresh(entry)
    clock.now = SAVED_AT
    assert cache.is_fresh(entry)
    cache.expire()
    assert not cache.is_fresh(entry)
    cache.save(entry)
    assert cache.is_fresh(entry)


def test_004_clear_removes_the_file(tmp_path: Path) -> None:
    cache = CatalogCache(tmp_path / "catalog.json")
    cache.save(_create_entry())
    assert cache.path.exists()

    cache.clear()

    assert not cache.path.exists()
    assert cache.load() is None
    cache.clear()


def test_005_the_cache_is_in_the_cache_folder_of_the_user(
    tmp_path: Path,
) -> None:
    assert CatalogCache().path == get_cache_dir() / CATALOG_CACHE_FILE_NAME
    assert CATALOG_CACHE_FILE_NAME == "catalog.json"
    cache = CatalogCache(tmp_path / "cache" / "catalog.json")

    cache.save(_create_entry())
    cache.save(_create_entry())

    assert _list_files(cache.path) == ["catalog.json"]


def test_006_a_reading_begun_before_a_change_does_not_write(
    tmp_path: Path,
) -> None:
    clock = Clock(SAVED_AT)
    cache = CatalogCache(tmp_path / "cache" / "catalog.json", clock=clock)
    entry = _create_entry()
    cache.save(entry)
    generation = cache.generation

    cache.expire()
    cache.save(entry, generation=generation)

    assert not cache.is_fresh(entry)
    assert cache.generation != generation

    generation = cache.generation
    cache.clear()
    cache.save(entry, generation=generation)

    assert not cache.path.exists()

    cache.save(entry, generation=cache.generation)

    assert cache.load() == entry
    assert cache.is_fresh(entry)
