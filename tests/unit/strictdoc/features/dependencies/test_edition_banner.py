import json
import os
import socket
from dataclasses import replace
from pathlib import Path
from typing import Any, Dict, Optional

import pytest

from strictdoc.core.project_config import ProjectConfig
from strictdoc.core.traceability_index import TraceabilityIndex
from strictdoc.core.traceability_index_builder import TraceabilityIndexBuilder
from strictdoc.features.dependencies import edition_fetch, edition_updates
from strictdoc.features.dependencies.dependency_file import (
    DEPENDENCIES_FILE_NAME,
    Dependency,
)
from strictdoc.features.dependencies.edition_banner import (
    build_edition_banner,
    create_parent_filter,
)
from strictdoc.features.dependencies.external_documents import (
    read_edition_hashes,
)
from strictdoc.features.dependencies.locations import (
    CACHE_FOLDER_NAME,
    CURRENT_FILE_NAME,
    find_edition_folder,
    get_dependency_cache_root,
    get_edition_path,
)
from strictdoc.features.dependencies.update_state import (
    EditionUpdate,
    write_edition_updates,
)
from strictdoc.features.hierarchy.suspect import (
    Baseline,
    changed_parents,
    content_hash,
    iter_links,
    link_key,
    record_links,
    suspect_fields,
    uid_of,
)
from strictdoc.features.roles.roles import (
    ROLE_ADMINISTRATOR,
    ROLE_AUTHOR,
    ROLE_PUBLISHER,
    ROLE_READER,
    ROLE_REVIEWER,
)
from strictdoc.helpers.parallelizer import NullParallelizer

SYSTEM = Dependency(
    alias="SYS",
    project="Satellites/SYS",
    document="SYS-SPEC",
    edition="B",
)
CANDIDATE = replace(SYSTEM, edition="C")
FIRST_COMMIT = "a" * 40
SECOND_COMMIT = "b" * 40

UPSTREAM_B = """[DOCUMENT]
TITLE: System specification
UID: SYS-SPEC

[REQUIREMENT]
UID: REQ-001
TITLE: First
STATEMENT: The system shall work.

[REQUIREMENT]
UID: REQ-002
TITLE: Second
STATEMENT: The system shall stay.

[REQUIREMENT]
UID: REQ-003
TITLE: Third
STATEMENT: The system shall end.
"""

# C changes the statement of REQ-001, removes REQ-003.
UPSTREAM_C = """[DOCUMENT]
TITLE: System specification
UID: SYS-SPEC

[REQUIREMENT]
UID: REQ-001
TITLE: First
STATEMENT: The system shall work well.

[REQUIREMENT]
UID: REQ-002
TITLE: Second
STATEMENT: The system shall stay.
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
UID: SW-2
TITLE: Two
STATEMENT: Two.
RELATIONS:
- TYPE: Parent
  VALUE: SYS:REQ-002

[REQUIREMENT]
UID: SW-3
TITLE: Three
STATEMENT: Three.
RELATIONS:
- TYPE: Parent
  VALUE: SYS:REQ-003

[REQUIREMENT]
UID: LOCAL-1
TITLE: Local
STATEMENT: Local.
RELATIONS:
- TYPE: Parent
  VALUE: SW-1
"""


class _Project:
    def __init__(self, root: Path) -> None:
        self.root: Path = root
        self.input_path: Path = root / "input"
        self.output_path: Path = root / "output"
        self.input_path.mkdir()
        self.config: ProjectConfig = ProjectConfig.default_config()
        self.config.input_paths = [str(self.input_path)]
        self.config.output_dir = str(self.output_path)
        self.config.export_output_html_root = str(self.output_path / "html")
        self.config.export_formats = ["html"]
        self.config.dir_for_sdoc_cache = str(root / "sdoc_cache")
        self.config.suspect_links = True
        self.cache_root: str = get_dependency_cache_root(
            os.path.abspath(str(self.output_path))
        )

    def write(self, name: str, text: str) -> Path:
        path = self.input_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf8")
        return path

    def declare(self, *dependencies: Dependency) -> None:
        self.write(
            DEPENDENCIES_FILE_NAME,
            json.dumps(
                {
                    "version": 1,
                    "dependencies": [
                        {
                            "alias": dependency_.alias,
                            "project": dependency_.project,
                            "document": dependency_.document,
                            "edition": dependency_.edition,
                        }
                        for dependency_ in dependencies
                    ],
                }
            ),
        )

    def fetch(
        self, files: Dict[str, str], dependency: Dependency, commit: str
    ) -> Path:
        """Puts an edition in the cache, as the fetch leaves it."""
        edition_path = Path(get_edition_path(self.cache_root, dependency))
        tree_path = edition_path / commit
        for name_, text_ in files.items():
            path_ = tree_path / name_
            path_.parent.mkdir(parents=True, exist_ok=True)
            path_.write_text(text_, encoding="utf8")
        tree_path.mkdir(parents=True, exist_ok=True)
        (edition_path / CURRENT_FILE_NAME).write_text(commit, encoding="utf8")
        return tree_path

    def propose(self) -> None:
        write_edition_updates(
            self.cache_root, [EditionUpdate(SYSTEM, CANDIDATE.edition)]
        )

    def build(self) -> TraceabilityIndex:
        return TraceabilityIndexBuilder.create(
            project_config=self.config, parallelizer=NullParallelizer()
        )


@pytest.fixture(name="project")
def fixture_project(tmp_path: Path) -> _Project:
    project = _Project(tmp_path)
    project.write("software.sdoc", SOFTWARE)
    project.declare(SYSTEM)
    project.fetch({"system.sdoc": UPSTREAM_B}, SYSTEM, FIRST_COMMIT)
    project.fetch({"system.sdoc": UPSTREAM_C}, CANDIDATE, SECOND_COMMIT)
    project.propose()
    return project


def test_621_the_hashes_of_an_edition_are_the_ones_of_the_index(
    project: _Project,
) -> None:
    index = project.build()
    fields = suspect_fields(project.config)
    tree_path = find_edition_folder(project.cache_root, SYSTEM)
    assert tree_path is not None

    hashes = read_edition_hashes(SYSTEM, tree_path, project.config, fields)

    assert hashes is not None
    assert sorted(hashes) == ["SYS:REQ-001", "SYS:REQ-002", "SYS:REQ-003"]
    for _, parent_ in iter_links(index):
        if uid_of(parent_).startswith("SYS:"):
            assert hashes[uid_of(parent_)] == content_hash(parent_, fields)
    assert (
        changed_parents(
            index, hashes, fields, create_parent_filter(index, "SYS")
        )
        == []
    )


def test_622_the_changed_and_the_removed_parents_are_counted(
    project: _Project,
) -> None:
    index = project.build()
    fields = suspect_fields(project.config)
    tree_path = find_edition_folder(project.cache_root, CANDIDATE)
    assert tree_path is not None
    hashes = read_edition_hashes(CANDIDATE, tree_path, project.config, fields)
    assert hashes is not None

    changed = changed_parents(
        index, hashes, fields, create_parent_filter(index, "SYS")
    )

    assert changed == ["SYS:REQ-001", "SYS:REQ-003"]
    # The local parent is not from the dependency: the filter leaves it out.
    assert (
        changed_parents(index, {}, fields, create_parent_filter(index, "OTH"))
        == []
    )


def test_623_the_links_without_an_entry_get_one_for_the_wanted_parents(
    project: _Project,
) -> None:
    index = project.build()
    fields = suspect_fields(project.config)
    baseline = Baseline({link_key("SW-2", "SYS:REQ-002"): "old"})

    count = record_links(
        index, baseline, fields, create_parent_filter(index, "SYS")
    )

    assert count == 2
    assert baseline.entries[link_key("SW-2", "SYS:REQ-002")] == "old"
    parents = {
        uid_of(parent_): parent_
        for _, parent_ in iter_links(index)
        if uid_of(parent_).startswith("SYS:")
    }
    assert baseline.entries[link_key("SW-1", "SYS:REQ-001")] == content_hash(
        parents["SYS:REQ-001"], fields
    )
    assert baseline.entries[link_key("SW-3", "SYS:REQ-003")] == content_hash(
        parents["SYS:REQ-003"], fields
    )
    assert link_key("LOCAL-1", "SW-1") not in baseline.entries
    assert len(baseline.entries) == 3


def test_624_the_banner_counts_the_changed_parents(project: _Project) -> None:
    index = project.build()

    banner = build_edition_banner(index, project.config, ROLE_PUBLISHER)

    assert banner.is_shown is True
    (notice,) = banner.notices
    assert notice.dependency == SYSTEM
    assert notice.next_edition == "C"
    assert notice.is_current_loaded is True
    assert notice.changed_count == 2
    assert notice.message == (
        "New edition C of SYS-SPEC (dependency SYS): 2 parent requirements "
        "changed."
    )
    assert notice.action_label == "Move to edition C"
    assert banner.file_errors == ()
    assert banner.marks_links is True


def test_624_one_changed_parent_is_said_in_the_singular(
    project: _Project,
) -> None:
    project.fetch(
        {
            "system.sdoc": UPSTREAM_B.replace(
                "The system shall stay.", "The system shall stay put."
            )
        },
        CANDIDATE,
        SECOND_COMMIT,
    )
    index = project.build()

    (notice,) = build_edition_banner(index, project.config, ROLE_READER).notices

    assert notice.changed_count == 1
    assert notice.message == (
        "New edition C of SYS-SPEC (dependency SYS): 1 parent requirement "
        "changed."
    )


def test_624_nothing_is_said_without_a_proposal_or_a_tree(
    project: _Project,
) -> None:
    index = project.build()

    # The tree of the offered edition is not in the cache.
    (
        Path(get_edition_path(project.cache_root, CANDIDATE))
        / CURRENT_FILE_NAME
    ).unlink()
    assert find_edition_folder(project.cache_root, CANDIDATE) is None
    banner = build_edition_banner(index, project.config, ROLE_PUBLISHER)
    assert banner.notices == ()
    assert banner.is_shown is False

    # No proposal.
    write_edition_updates(project.cache_root, [])
    assert not os.path.exists(
        os.path.join(
            project.cache_root, CACHE_FOLDER_NAME, "edition_updates.json"
        )
    )
    banner = build_edition_banner(index, project.config, ROLE_PUBLISHER)
    assert banner.notices == ()
    assert banner.is_shown is False


def test_624_a_followed_edition_that_is_not_loaded_is_said(
    project: _Project,
) -> None:
    (
        Path(get_edition_path(project.cache_root, SYSTEM)) / CURRENT_FILE_NAME
    ).unlink()
    index = project.build()

    banner = build_edition_banner(index, project.config, ROLE_PUBLISHER)

    (notice,) = banner.notices
    assert notice.is_current_loaded is False
    assert notice.changed_count is None
    assert notice.message == (
        "New edition C of SYS-SPEC (dependency SYS): the edition B is not "
        "loaded, its links cannot be compared."
    )
    assert len(banner.problems) > 0


def test_625_an_invalid_file_gives_its_errors_and_no_notice(
    project: _Project,
) -> None:
    index = project.build()
    project.write(DEPENDENCIES_FILE_NAME, '{"version": 1, "dependencies": [')

    banner = build_edition_banner(index, project.config, ROLE_ADMINISTRATOR)

    assert banner.notices == ()
    assert len(banner.file_errors) > 0
    assert banner.is_shown is True

    project.write(
        DEPENDENCIES_FILE_NAME,
        json.dumps(
            {
                "version": 1,
                "dependencies": [
                    {
                        "alias": "<b>x</b>",
                        "project": "Satellites/SYS",
                        "document": "SYS-SPEC",
                        "edition": "B",
                    }
                ],
            }
        ),
    )
    banner = build_edition_banner(index, project.config, ROLE_ADMINISTRATOR)
    assert banner.notices == ()
    assert len(banner.file_errors) > 0


@pytest.mark.parametrize(
    ("role", "can_switch"),
    [
        (ROLE_READER, False),
        (ROLE_REVIEWER, False),
        (ROLE_AUTHOR, False),
        (ROLE_PUBLISHER, True),
        (ROLE_ADMINISTRATOR, True),
        (None, True),
    ],
)
def test_626_the_move_is_for_a_publisher_or_an_administrator(
    project: _Project, role: Optional[str], can_switch: bool
) -> None:
    index = project.build()

    banner = build_edition_banner(index, project.config, role)

    assert banner.can_switch is can_switch
    assert len(banner.notices) == 1


def test_627_the_banner_opens_no_connection(
    project: _Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    index = project.build()

    def refuse(*_arguments: Any, **_keywords: Any) -> None:
        raise AssertionError("The banner opened a connection.")

    monkeypatch.setattr(edition_fetch, "list_remote_editions", refuse)
    monkeypatch.setattr(edition_fetch, "fetch_edition", refuse)
    monkeypatch.setattr(edition_updates, "list_remote_editions", refuse)
    monkeypatch.setattr(edition_updates, "fetch_edition", refuse)
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)

    banner = build_edition_banner(index, project.config, ROLE_PUBLISHER)

    assert len(banner.notices) == 1


def test_628_an_edition_that_cannot_be_read_gives_no_count(
    project: _Project,
) -> None:
    index = project.build()
    project.fetch(
        {"system.sdoc": "[DOCUMENT\nthis is not a document"},
        CANDIDATE,
        SECOND_COMMIT,
    )

    banner = build_edition_banner(index, project.config, ROLE_PUBLISHER)

    (notice,) = banner.notices
    assert notice.is_current_loaded is True
    assert notice.changed_count is None
    assert notice.message == (
        "New edition C of SYS-SPEC (dependency SYS): the changes cannot be "
        "counted."
    )
