import json
import os
import socket
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

import pytest

from strictdoc.backend.sdoc.models.anchor import Anchor
from strictdoc.backend.sdoc.models.document import SDocDocument
from strictdoc.backend.sdoc.models.inline_link import InlineLink
from strictdoc.backend.sdoc.models.node import SDocNode
from strictdoc.core.document_iterator import SDocDocumentIterator
from strictdoc.core.project_config import ProjectConfig
from strictdoc.core.traceability_index import TraceabilityIndex
from strictdoc.core.traceability_index_builder import TraceabilityIndexBuilder
from strictdoc.features.dependencies import external_documents
from strictdoc.features.dependencies.dependency_file import (
    DEPENDENCIES_FILE_NAME,
    Dependency,
)
from strictdoc.features.dependencies.index_state import (
    RELATION_LINK,
    DependencyProblemCode,
    UnresolvedReason,
)
from strictdoc.features.dependencies.locations import (
    CACHE_FOLDER_NAME,
    CURRENT_FILE_NAME,
    get_dependency_cache_root,
    get_edition_path,
)
from strictdoc.features.hierarchy.levels import is_input_document
from strictdoc.features.i18n.languages import set_language
from strictdoc.features.roles.principal import CURRENT_ROLE
from strictdoc.features.roles.roles import ROLE_ADMINISTRATOR
from strictdoc.helpers.exception import StrictDocException
from strictdoc.helpers.parallelizer import NullParallelizer

SYSTEM = Dependency(
    alias="SYS",
    project="Satellites/SYS",
    document="SYS-SPEC",
    edition="B",
)
COMMIT = "a" * 40
DOCUMENT_MID = "d0" * 16
FIRST_MID = "e1" * 16
SECOND_MID = "e2" * 16

UPSTREAM_DOCUMENT = f"""[DOCUMENT]
MID: {DOCUMENT_MID}
TITLE: Spécification système
UID: SYS-SPEC
OPTIONS:
  ENABLE_MID: True

[REQUIREMENT]
MID: {FIRST_MID}
UID: REQ-001
TITLE: First
STATEMENT: >>>
The system shall work, see [LINK: REQ-002] and [LINK: OTHER-DOC-1].

[ANCHOR: SYS-ANCHOR, Anchor title]
<<<

[REQUIREMENT]
MID: {SECOND_MID}
UID: REQ-002
TITLE: Second
STATEMENT: The second statement.
RELATIONS:
- TYPE: Parent
  VALUE: REQ-001
- TYPE: Parent
  VALUE: OTHER-DOC-1
"""

LOCAL_NODE = """[REQUIREMENT]
UID: {uid}
TITLE: {uid}
STATEMENT: A local statement.
RELATIONS:
- TYPE: {type}
  VALUE: {target}
"""


CHILD_GRAMMAR = """[GRAMMAR]
ELEMENTS:
- TAG: REQUIREMENT
  FIELDS:
  - TITLE: UID
    TYPE: String
    REQUIRED: True
  - TITLE: TITLE
    TYPE: String
    REQUIRED: False
  - TITLE: STATEMENT
    TYPE: String
    REQUIRED: True
  RELATIONS:
  - TYPE: Parent
  - TYPE: Child
"""


def _document(title: str = "Software", nodes: str = "") -> str:
    return f"[DOCUMENT]\nTITLE: {title}\n\n{nodes}"


def _local_node(uid: str, target: str, relation_type: str = "Parent") -> str:
    return LOCAL_NODE.format(uid=uid, type=relation_type, target=target)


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
        self,
        files: Dict[str, str],
        dependency: Dependency = SYSTEM,
        commit: str = COMMIT,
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

    def build(self) -> TraceabilityIndex:
        return TraceabilityIndexBuilder.create(
            project_config=self.config, parallelizer=NullParallelizer()
        )


@pytest.fixture(name="project")
def fixture_project(tmp_path: Path) -> _Project:
    return _Project(tmp_path)


def _get_document(index: TraceabilityIndex, uid: str) -> SDocDocument:
    for document_ in index.document_tree.document_list:
        if document_.uid == uid:
            return document_
    raise AssertionError(f"No document {uid}.")


def _get_document_by_title(
    index: TraceabilityIndex, title: str
) -> SDocDocument:
    for document_ in index.document_tree.document_list:
        if document_.title == title:
            return document_
    raise AssertionError(f"No document {title}.")


def _get_nodes(document: SDocDocument) -> Dict[str, SDocNode]:
    nodes: Dict[str, SDocNode] = {}
    for node_, _ in SDocDocumentIterator(document).all_content(
        print_fragments=False
    ):
        if isinstance(node_, SDocNode) and node_.reserved_uid is not None:
            nodes[node_.reserved_uid] = node_
    return nodes


def _warnings(capsys: pytest.CaptureFixture[str]) -> List[str]:
    return [
        line_
        for line_ in capsys.readouterr().out.splitlines()
        if line_.startswith("warning: ")
    ]


def _get_codes(index: TraceabilityIndex) -> List[DependencyProblemCode]:
    return [problem_.code for problem_ in index.dependency_state.problems]


def _snapshot(path: str) -> List[Tuple[str, int, int]]:
    entries: List[Tuple[str, int, int]] = []
    for folder_, _, file_names_ in os.walk(path):
        for file_name_ in file_names_:
            file_path_ = os.path.join(folder_, file_name_)
            file_stat = os.lstat(file_path_)
            entries.append(
                (file_path_, file_stat.st_size, file_stat.st_mtime_ns)
            )
    return sorted(entries)


def _local_project(project: _Project, *nodes: str) -> None:
    project.write("software.sdoc", _document(nodes="\n".join(nodes)))


def test_401_an_edition_in_the_cache_is_loaded_with_prefixed_uids(
    project: _Project, capsys: pytest.CaptureFixture[str]
) -> None:
    project.declare(SYSTEM)
    project.fetch({"docs/system.sdoc": UPSTREAM_DOCUMENT})
    _local_project(project, _local_node("SW-001", "SYS:REQ-001"))

    index = project.build()

    assert _warnings(capsys) == []
    document = _get_document(index, "SYS:SYS-SPEC")
    assert document.title == "Spécification système [SYS, SYS-SPEC/B]"
    assert document.autogen is True
    assert is_input_document(document)
    assert index.is_external_document(document)
    external = index.get_external_document(document)
    assert external is not None
    assert external.dependency == SYSTEM
    assert document.meta is not None
    assert (
        document.meta.output_document_dir_rel_path.relative_path_posix
        == "_dependencies/SYS"
    )
    assert document.meta.document_filename_base == "SYS-SPEC"
    assert "_dependencies/SYS/SYS-SPEC.html" in (
        index.document_tree.map_docs_by_rel_paths
    )
    nodes = _get_nodes(document)
    assert sorted(nodes) == ["SYS:REQ-001", "SYS:REQ-002"]
    parts = nodes["SYS:REQ-001"].get_content_field().parts
    links = [part_ for part_ in parts if isinstance(part_, InlineLink)]
    assert [link_.link for link_ in links] == ["SYS:REQ-002"]
    anchors = [part_.value for part_ in parts if isinstance(part_, Anchor)]
    assert anchors == ["SYS:SYS-ANCHOR"]
    assert index.get_node_by_uid("SYS:SYS-ANCHOR") is not None
    software_document = _get_document_by_title(index, "Software")
    assert not index.is_external_document(software_document)


def test_402_the_index_opens_no_connection_and_writes_nothing_in_the_cache(
    project: _Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    project.declare(SYSTEM)
    project.fetch({"system.sdoc": UPSTREAM_DOCUMENT})
    _local_project(project, _local_node("SW-001", "SYS:REQ-001"))
    dependencies_path = os.path.join(project.cache_root, CACHE_FOLDER_NAME)
    before = _snapshot(dependencies_path)
    assert len(before) > 0

    def refuse(*_arguments: Any, **_keywords: Any) -> None:
        raise AssertionError("The index must not connect or run a command.")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(subprocess, "Popen", refuse)

    index = project.build()

    assert index.is_external_document(_get_document(index, "SYS:SYS-SPEC"))
    assert _snapshot(dependencies_path) == before


def test_403_the_loading_imports_no_fetch_module() -> None:
    root = Path(__file__).resolve().parents[5]
    code = (
        "import sys\n"
        "import strictdoc.core.traceability_index_builder\n"
        "import strictdoc.features.dependencies.external_documents\n"
        "found = [name for name in sys.modules if "
        "name.endswith(('edition_fetch', 'desktop_fetch')) or "
        "name.startswith('strictdoc.features.desktop') or "
        "name.split('.')[0] in ('git', 'platformdirs')]\n"
        "print(','.join(sorted(found)))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=root,
        env={**os.environ, "PYTHONPATH": str(root)},
        capture_output=True,
        text=True,
        check=True,
        timeout=120,
    )

    assert result.stdout.strip() == ""


def test_404_the_upstream_configuration_is_never_run(
    project: _Project, tmp_path: Path
) -> None:
    witness = tmp_path / "witness.txt"
    project.declare(SYSTEM)
    tree_path = project.fetch(
        {
            "system.sdoc": UPSTREAM_DOCUMENT,
            "strictdoc_config.py": (
                "from pathlib import Path\n"
                f"Path({str(witness)!r}).write_text('ran')\n"
                "def create_config():\n"
                "    raise RuntimeError('the upstream configuration ran')\n"
            ),
            "strictdoc.toml": "[project\ninvalid = = =\n",
        }
    )
    _local_project(project, _local_node("SW-001", "SYS:REQ-001"))

    index = project.build()

    assert index.is_external_document(_get_document(index, "SYS:SYS-SPEC"))
    assert not witness.exists()
    assert (tree_path / "strictdoc_config.py").is_file()


def test_405_a_parent_relation_to_an_upstream_uid_is_resolved(
    project: _Project, capsys: pytest.CaptureFixture[str]
) -> None:
    project.declare(SYSTEM)
    project.fetch({"system.sdoc": UPSTREAM_DOCUMENT})
    _local_project(project, _local_node("SW-001", "SYS:REQ-001"))
    project.write(
        "child.sdoc",
        "[DOCUMENT]\nTITLE: Child\n\n"
        + CHILD_GRAMMAR
        + "\n"
        + _local_node("SW-002", "SYS:REQ-002", "Child"),
    )

    index = project.build()

    assert _warnings(capsys) == []
    parent = index.get_node_by_uid("SYS:REQ-001")
    software = index.get_node_by_uid("SW-001")
    assert index.get_parent_requirements(software) == [parent]
    assert software in index.get_children_requirements(parent)
    second = index.get_node_by_uid("SYS:REQ-002")
    other = index.get_node_by_uid("SW-002")
    assert other in index.get_parent_requirements(second)
    assert second in index.get_children_requirements(other)
    assert index.dependency_state.unresolved_relations == []


def test_405_b_a_child_relation_to_a_missing_edition_gives_a_message(
    project: _Project, capsys: pytest.CaptureFixture[str]
) -> None:
    project.declare(SYSTEM)
    project.write(
        "child.sdoc",
        "[DOCUMENT]\nTITLE: Child\n\n"
        + CHILD_GRAMMAR
        + "\n"
        + _local_node("SW-002", "SYS:REQ-002", "Child"),
    )

    index = project.build()

    relations = index.dependency_state.unresolved_relations
    assert [
        (relation_.relation_type, relation_.reason) for relation_ in relations
    ] == [("Child", UnresolvedReason.NOT_AVAILABLE)]
    assert len(_warnings(capsys)) == 2
    assert index.get_node_by_uid("SW-002") is not None


def test_406_upstream_relations_and_links_outside_the_document_are_dropped(
    project: _Project,
) -> None:
    project.declare(SYSTEM)
    project.fetch({"system.sdoc": UPSTREAM_DOCUMENT})
    _local_project(project, _local_node("SW-001", "SYS:REQ-001"))

    index = project.build()

    nodes = _get_nodes(_get_document(index, "SYS:SYS-SPEC"))
    relations = nodes["SYS:REQ-002"].relations
    assert [relation_.ref_uid for relation_ in relations] == ["SYS:REQ-001"]
    parts = nodes["SYS:REQ-001"].get_content_field().parts
    assert "SYS:OTHER-DOC-1" in "".join(
        part_ for part_ in parts if isinstance(part_, str)
    )
    assert all(
        part_.link != "SYS:OTHER-DOC-1"
        for part_ in parts
        if isinstance(part_, InlineLink)
    )


def test_407_an_edition_not_fetched_gives_a_message_and_the_project_opens(
    project: _Project, capsys: pytest.CaptureFixture[str]
) -> None:
    project.declare(SYSTEM)
    _local_project(project, _local_node("SW-001", "SYS:REQ-001"))

    index = project.build()

    assert _get_codes(index) == [DependencyProblemCode.NOT_FETCHED]
    relations = index.dependency_state.unresolved_relations
    assert [relation_.reason for relation_ in relations] == [
        UnresolvedReason.NOT_AVAILABLE
    ]
    warnings = _warnings(capsys)
    assert len(warnings) == 2
    assert "SYS" in warnings[0] and "SYS-SPEC/B" in warnings[0]
    assert "SW-001" in warnings[1] and "SYS:REQ-001" in warnings[1]
    software = index.get_node_by_uid("SW-001")
    assert index.get_parent_requirements(software) == []
    assert [relation_.ref_uid for relation_ in software.relations] == [
        "SYS:REQ-001"
    ]


def test_408_an_unknown_uid_in_the_edition_gives_a_message(
    project: _Project, capsys: pytest.CaptureFixture[str]
) -> None:
    project.declare(SYSTEM)
    project.fetch({"system.sdoc": UPSTREAM_DOCUMENT})
    _local_project(project, _local_node("SW-001", "SYS:REQ-999"))

    index = project.build()

    assert _get_codes(index) == []
    relations = index.dependency_state.unresolved_relations
    assert [relation_.reason for relation_ in relations] == [
        UnresolvedReason.UNKNOWN_UID
    ]
    assert relations[0].parameters["upstream"] == "REQ-999"
    assert "REQ-999" in _warnings(capsys)[0]


def test_409_an_undeclared_alias_gives_a_message(
    project: _Project, capsys: pytest.CaptureFixture[str]
) -> None:
    project.declare(SYSTEM)
    project.fetch({"system.sdoc": UPSTREAM_DOCUMENT})
    _local_project(project, _local_node("SW-001", "OTHER:REQ-001"))

    index = project.build()

    relations = index.dependency_state.unresolved_relations
    assert [relation_.reason for relation_ in relations] == [
        UnresolvedReason.UNKNOWN_ALIAS
    ]
    assert len(_warnings(capsys)) == 1

    # A UID that no alias could have written stays an error.
    for target_ in ("REQ-001-TYPO", "sys:REQ-001", "TOOLONGALIASNAME1:X"):
        _local_project(project, _local_node("SW-001", target_))
        with pytest.raises(StrictDocException):
            project.build()


def test_409_b_a_project_without_the_file_keeps_the_error_for_a_missing_uid(
    project: _Project, capsys: pytest.CaptureFixture[str]
) -> None:
    # The UIDs of the project hold a colon (SRS:001), and a relation goes to
    # one that does not exist: with no file of dependencies, no alias wrote it.
    for target_ in ("SRS:010", "SYS:REQ-001"):
        _local_project(
            project,
            _local_node("SRS:001", "SRS:002"),
            _local_node("SRS:002", target_),
        )
        for format_ in (["html"], ["json"]):
            project.config.export_formats = format_
            with pytest.raises(StrictDocException):
                project.build()

    # The alias that the file declares, with an edition that is not there.
    project.config.export_formats = ["html"]
    project.declare(SYSTEM)
    _local_project(project, _local_node("SW-001", "SYS:REQ-001"))
    index = project.build()
    assert [
        relation_.reason
        for relation_ in index.dependency_state.unresolved_relations
    ] == [UnresolvedReason.NOT_AVAILABLE]
    assert len(_warnings(capsys)) == 2

    # A file that declares no dependency any more: the relations stay.
    project.declare()
    index = project.build()
    assert [
        relation_.reason
        for relation_ in index.dependency_state.unresolved_relations
    ] == [UnresolvedReason.UNKNOWN_ALIAS]
    assert len(_warnings(capsys)) == 1


def test_410_an_invalid_dependency_file_gives_a_message(
    project: _Project, capsys: pytest.CaptureFixture[str]
) -> None:
    project.write(
        DEPENDENCIES_FILE_NAME, "<<<<<<< HEAD\n{}\n=======\n{}\n>>>>>>> x\n"
    )
    project.fetch({"system.sdoc": UPSTREAM_DOCUMENT})
    _local_project(project, _local_node("SW-001", "SYS:REQ-001"))

    index = project.build()

    assert _get_codes(index) == [DependencyProblemCode.FILE_INVALID]
    relations = index.dependency_state.unresolved_relations
    assert [relation_.reason for relation_ in relations] == [
        UnresolvedReason.FILE_INVALID
    ]
    assert len(_warnings(capsys)) == 2
    assert index.document_tree.document_list[0].title == "Software"
    assert len(index.document_tree.document_list) == 1


def test_411_a_missing_or_doubled_document_gives_a_message(
    project: _Project,
) -> None:
    project.declare(SYSTEM)
    tree_path = project.fetch({"other.sdoc": _document("Other")})
    _local_project(project, _local_node("SW-001", "SYS:REQ-001"))

    assert _get_codes(project.build()) == [
        DependencyProblemCode.DOCUMENT_MISSING
    ]

    (tree_path / "one.sdoc").write_text(UPSTREAM_DOCUMENT, encoding="utf8")
    (tree_path / "two.sdoc").write_text(UPSTREAM_DOCUMENT, encoding="utf8")
    external_documents._REMEMBERED_SEARCHES.clear()

    index = project.build()

    assert _get_codes(index) == [DependencyProblemCode.DOCUMENT_AMBIGUOUS]
    assert len(index.document_tree.document_list) == 1


def test_412_an_upstream_document_that_does_not_validate_is_set_aside(
    project: _Project, capsys: pytest.CaptureFixture[str]
) -> None:
    project.declare(SYSTEM)
    _local_project(project, _local_node("SW-001", "SYS:REQ-001"))

    # A syntax that does not read.
    tree_path = project.fetch(
        {"system.sdoc": "[DOCUMENT]\nTITLE: System\nUID: SYS-SPEC\n[[[\n"}
    )
    index = project.build()
    assert _get_codes(index) == [DependencyProblemCode.DOCUMENT_UNREADABLE]
    assert str(project.root) not in index.dependency_state.problems[0].message

    # Two nodes with the same UID.
    doubled = UPSTREAM_DOCUMENT.replace("UID: REQ-002", "UID: REQ-001").replace(
        "- TYPE: Parent\n  VALUE: REQ-001\n", ""
    )
    (tree_path / "system.sdoc").write_text(doubled, encoding="utf8")
    external_documents._REMEMBERED_SEARCHES.clear()
    index = project.build()
    assert _get_codes(index) == [DependencyProblemCode.DOCUMENT_UNREADABLE]
    assert "REQ-001" in index.dependency_state.problems[0].message
    assert len(index.document_tree.document_list) == 1

    # A grammar of the edition that does not validate.
    (tree_path / "system.sdoc").write_text(
        UPSTREAM_DOCUMENT.replace(
            "OPTIONS:\n  ENABLE_MID: True\n",
            "OPTIONS:\n  ENABLE_MID: True\n\n"
            "[GRAMMAR]\nIMPORT_FROM_FILE: grammar.sgra\n",
        ),
        encoding="utf8",
    )
    (tree_path / "grammar.sgra").write_text(
        "[GRAMMAR]\nELEMENTS:\n- TAG: REQUIREMENT\n  FIELDS:\n"
        "  - TITLE: STATEMENT\n    TYPE: String\n    REQUIRED: True\n"
        "  - TITLE: STATEMENT\n    TYPE: String\n    REQUIRED: True\n",
        encoding="utf8",
    )
    external_documents._REMEMBERED_SEARCHES.clear()
    index = project.build()
    assert _get_codes(index) == [DependencyProblemCode.DOCUMENT_UNREADABLE]
    assert len(_warnings(capsys)) >= 3


def test_413_includes_and_project_grammars_are_not_loaded(
    project: _Project,
) -> None:
    project.declare(SYSTEM)
    _local_project(project, _local_node("SW-001", "SYS:REQ-001"))
    tree_path = project.fetch(
        {
            "system.sdoc": (
                "[DOCUMENT]\nTITLE: System\nUID: SYS-SPEC\n\n"
                "[DOCUMENT_FROM_FILE]\nFILE: included.sdoc\n"
            ),
            "included.sdoc": (
                "[FRAGMENT]\n\n[REQUIREMENT]\nUID: REQ-001\nTITLE: A\n"
                "STATEMENT: B\n"
            ),
        }
    )

    index = project.build()
    assert _get_codes(index) == [DependencyProblemCode.UNSUPPORTED]
    assert len(index.document_tree.document_list) == 1

    (tree_path / "system.sdoc").write_text(
        "[DOCUMENT]\nTITLE: System\nUID: SYS-SPEC\n\n"
        "[GRAMMAR]\nIMPORT_FROM_FILE: @project\n",
        encoding="utf8",
    )
    external_documents._REMEMBERED_SEARCHES.clear()
    index = project.build()
    assert _get_codes(index) == [DependencyProblemCode.UNSUPPORTED]


def test_414_a_local_uid_with_the_alias_prefix_blocks_the_dependency(
    project: _Project, capsys: pytest.CaptureFixture[str]
) -> None:
    project.declare(SYSTEM)
    project.fetch({"system.sdoc": UPSTREAM_DOCUMENT})
    _local_project(
        project,
        "[REQUIREMENT]\nUID: SYS:LOCAL-1\nTITLE: One\nSTATEMENT: One.\n",
        _local_node("SW-001", "SYS:LOCAL-1"),
    )

    index = project.build()

    assert _get_codes(index) == [DependencyProblemCode.ALIAS_COLLISION]
    assert "SYS:LOCAL-1" in index.dependency_state.problems[0].message
    assert len(index.document_tree.document_list) == 1
    software = index.get_node_by_uid("SW-001")
    parents = index.get_parent_requirements(software)
    assert [parent_.reserved_uid for parent_ in parents] == ["SYS:LOCAL-1"]
    assert index.dependency_state.unresolved_relations == []
    assert len(_warnings(capsys)) == 1


def test_415_a_local_dependencies_folder_blocks_the_dependencies(
    project: _Project,
) -> None:
    project.declare(SYSTEM)
    project.fetch({"system.sdoc": UPSTREAM_DOCUMENT})
    project.write(
        "_dependencies/own.sdoc",
        _document("Own", _local_node("OWN-1", "SYS:REQ-001")),
    )

    index = project.build()

    assert _get_codes(index) == [DependencyProblemCode.FOLDER_COLLISION]
    assert len(index.document_tree.document_list) == 1
    assert [
        relation_.reason
        for relation_ in index.dependency_state.unresolved_relations
    ] == [UnresolvedReason.NOT_AVAILABLE]


def test_416_no_link_is_followed_and_no_path_leaves_the_edition(
    project: _Project, tmp_path: Path
) -> None:
    project.declare(SYSTEM)
    _local_project(project, _local_node("SW-001", "SYS:REQ-001"))
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.sdoc").write_text(UPSTREAM_DOCUMENT, encoding="utf8")
    tree_path = project.fetch({"readme.txt": "Nothing."})
    os.symlink(outside / "secret.sdoc", tree_path / "linked.sdoc")
    os.symlink(outside, tree_path / "linked_folder")

    index = project.build()
    assert _get_codes(index) == [DependencyProblemCode.DOCUMENT_MISSING]

    # A grammar that leaves the edition, by a relative or an absolute path.
    document_text = UPSTREAM_DOCUMENT.replace(
        "OPTIONS:\n  ENABLE_MID: True\n",
        "OPTIONS:\n  ENABLE_MID: True\n\n[GRAMMAR]\nIMPORT_FROM_FILE: {path}\n",
    )
    grammar_text = "[GRAMMAR]\nELEMENTS:\n- TAG: REQUIREMENT\n  FIELDS:\n"
    (outside / "x.sgra").write_text(grammar_text, encoding="utf8")
    for path_ in ("../../x.sgra", str(outside / "x.sgra")):
        (tree_path / "linked.sdoc").unlink()
        (tree_path / "docs").mkdir(exist_ok=True)
        (tree_path / "docs" / "system.sdoc").write_text(
            document_text.format(path=path_), encoding="utf8"
        )
        external_documents._REMEMBERED_SEARCHES.clear()
        index = project.build()
        assert _get_codes(index) == [DependencyProblemCode.DOCUMENT_UNREADABLE]
        os.symlink(outside / "secret.sdoc", tree_path / "linked.sdoc")

    # A file that is too large is not read.
    (tree_path / "docs" / "system.sdoc").write_text(
        UPSTREAM_DOCUMENT, encoding="utf8"
    )
    external_documents._REMEMBERED_SEARCHES.clear()
    assert _get_codes(project.build()) == []
    with open(tree_path / "docs" / "system.sdoc", "ab") as file_:
        file_.write(b"\n" * external_documents.MAXIMUM_DOCUMENT_BYTES)
    external_documents._REMEMBERED_SEARCHES.clear()
    assert _get_codes(project.build()) == [
        DependencyProblemCode.DOCUMENT_MISSING
    ]


def test_416_a_the_reason_of_a_grammar_is_translated_when_it_is_read(
    project: _Project, tmp_path: Path
) -> None:
    project.declare(SYSTEM)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "x.sgra").write_text(
        "[GRAMMAR]\nELEMENTS:\n- TAG: REQUIREMENT\n  FIELDS:\n",
        encoding="utf8",
    )
    tree_path = project.fetch(
        {
            "system.sdoc": UPSTREAM_DOCUMENT.replace(
                "OPTIONS:\n  ENABLE_MID: True\n",
                "OPTIONS:\n  ENABLE_MID: True\n\n[GRAMMAR]\n"
                "IMPORT_FROM_FILE: grammar.sgra\n",
            )
        }
    )
    # A grammar that is a link is no file of the edition.
    os.symlink(outside / "x.sgra", tree_path / "grammar.sgra")
    _local_project(project, _local_node("SW-001", "SYS:REQ-001"))

    # The index is built in English and read in French.
    index = project.build()
    try:
        set_language("fr")
        messages = index.dependency_state.messages()
    finally:
        set_language("en")

    assert _get_codes(index) == [DependencyProblemCode.GRAMMAR_OUTSIDE_EDITION]
    assert messages[0] == (
        "Dépendance SYS : le document de l'édition SYS-SPEC/B est "
        "illisible : la grammaire n'est pas un fichier de l'édition"
    )


def test_416_b_too_many_files_stop_the_search(
    project: _Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    project.declare(SYSTEM)
    project.fetch({f"file_{number_}.txt": "x" for number_ in range(5)})
    _local_project(project, _local_node("SW-001", "SYS:REQ-001"))
    monkeypatch.setattr(external_documents, "MAXIMUM_SCANNED_FILES", 3)

    assert _get_codes(project.build()) == [DependencyProblemCode.TOO_MANY_FILES]


def test_417_only_html_exports_and_the_server_load_the_dependencies(
    project: _Project,
) -> None:
    project.declare(SYSTEM)
    project.fetch({"system.sdoc": UPSTREAM_DOCUMENT})
    _local_project(project, _local_node("SW-001", "SYS:REQ-001"))

    for formats_ in (["sdoc"], None, ["html", "sdoc"], []):
        project.config.export_formats = formats_
        assert external_documents.loads_dependencies(project.config) is False
        index = project.build()
        assert index.dependency_state.is_loaded is False
        assert len(index.document_tree.document_list) == 1
        assert [
            relation_.reason
            for relation_ in index.dependency_state.unresolved_relations
        ] == [UnresolvedReason.NOT_LOADED]

    for formats_ in (["html"], ["html", "html2pdf"]):
        project.config.export_formats = formats_
        assert external_documents.loads_dependencies(project.config) is True
        index = project.build()
        assert index.dependency_state.is_loaded is True
        assert len(index.document_tree.document_list) == 2


def test_418_the_upstream_mids_are_stable_and_never_collide(
    project: _Project,
) -> None:
    project.declare(SYSTEM)
    project.fetch({"system.sdoc": UPSTREAM_DOCUMENT})
    _local_project(project, _local_node("SW-001", "SYS:REQ-001"))

    def mids() -> List[str]:
        document = _get_document(project.build(), "SYS:SYS-SPEC")
        return [str(document.reserved_mid)] + [
            str(node_.reserved_mid) for node_ in _get_nodes(document).values()
        ]

    first = mids()
    assert first == mids()
    assert DOCUMENT_MID not in first
    assert FIRST_MID not in first

    # The same document copied in the project, with its MID.
    copied = (
        UPSTREAM_DOCUMENT.replace("SYS-SPEC", "COPY")
        .replace(" and [LINK: OTHER-DOC-1]", "")
        .replace("- TYPE: Parent\n  VALUE: OTHER-DOC-1\n", "")
    )
    project.write("copy.sdoc", copied)
    index = project.build()
    assert len(index.document_tree.document_list) == 3
    assert _get_codes(index) == []

    # A document without MID in the file: the UID gives a stable MID.
    plain = UPSTREAM_DOCUMENT.replace("  ENABLE_MID: True\n", "")
    for mid_ in (DOCUMENT_MID, FIRST_MID, SECOND_MID):
        plain = plain.replace(f"MID: {mid_}\n", "")
    project.fetch({"system.sdoc": plain})
    external_documents._REMEMBERED_SEARCHES.clear()
    assert mids() == mids()


def test_419_an_upstream_markdown_document_is_loaded(
    project: _Project,
) -> None:
    project.declare(SYSTEM)
    project.fetch(
        {
            "system.md": (
                "# System\n\n**UID**: SYS-SPEC\n\n"
                "## First\n\n**UID**: REQ-001\n\n"
                "**Statement**: The system shall work.\n"
            )
        }
    )
    _local_project(project, _local_node("SW-001", "SYS:REQ-001"))

    index = project.build()

    assert _get_codes(index) == []
    parent = index.get_node_by_uid("SYS:REQ-001")
    assert index.get_parent_requirements(index.get_node_by_uid("SW-001")) == [
        parent
    ]


def test_420_the_search_for_the_document_is_remembered(
    project: _Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    project.declare(SYSTEM)
    project.fetch({"docs/system.sdoc": UPSTREAM_DOCUMENT})
    _local_project(project, _local_node("SW-001", "SYS:REQ-001"))
    external_documents._REMEMBERED_SEARCHES.clear()
    project.build()
    walk = os.walk
    calls: List[str] = []

    def counting_walk(path: str, *arguments: Any, **keywords: Any) -> Any:
        calls.append(path)
        return walk(path, *arguments, **keywords)

    monkeypatch.setattr(os, "walk", counting_walk)

    index = project.build()

    assert index.is_external_document(_get_document(index, "SYS:SYS-SPEC"))
    assert [
        path_ for path_ in calls if path_.startswith(project.cache_root)
    ] == []


def test_421_upstream_nodes_are_read_only_even_for_an_administrator(
    project: _Project,
) -> None:
    project.declare(SYSTEM)
    project.fetch({"system.sdoc": UPSTREAM_DOCUMENT})
    _local_project(project, _local_node("SW-001", "SYS:REQ-001"))
    project.config.input_documents_editable = True

    index = project.build()
    index.input_documents_editable = True
    token = CURRENT_ROLE.set(ROLE_ADMINISTRATOR)
    try:
        document = _get_document(index, "SYS:SYS-SPEC")
        node = index.get_node_by_uid("SYS:REQ-001")
        for target_ in (document, node):
            assert index.can_comment_node(target_) is False
            assert index.can_delete_node(target_) is False
            assert index.can_add_node(target_) is False
            assert index.can_move_node(target_) is False
            assert index.can_edit_node(target_) is False
        assert index.can_edit_document(document) is False
        assert index.input_allows_edit(document) is False
        assert index.can_insert_next_to_node(node) is False
        for whereto_ in ("child", "before", "after"):
            assert index.can_create_node_at(node, whereto_) is False
        # The same switches open a local node for an administrator.
        local = index.get_node_by_uid("SW-001")
        assert index.can_edit_node(local) is True
    finally:
        CURRENT_ROLE.reset(token)


def test_422_the_messages_are_in_french(project: _Project) -> None:
    project.declare(SYSTEM)
    _local_project(project, _local_node("SW-001", "SYS:REQ-001"))
    try:
        set_language("fr")
        index = project.build()
        messages = index.dependency_state.messages()
    finally:
        set_language("en")

    assert messages == [
        ("Dépendance SYS : l'édition SYS-SPEC/B n'a pas encore été récupérée."),
        (
            "SW-001 : la relation vers SYS:REQ-001 n'est pas résolue, car la "
            "dépendance SYS n'est pas chargée."
        ),
    ]


def test_423_a_link_to_a_missing_upstream_document_is_noted(
    project: _Project,
) -> None:
    project.declare(SYSTEM)
    _local_project(
        project,
        "[REQUIREMENT]\nUID: SW-001\nTITLE: One\n"
        "STATEMENT: >>>\nSee [LINK: SYS:REQ-001] and also.\n<<<\n",
    )

    index = project.build()

    relations = index.dependency_state.unresolved_relations
    assert [relation_.relation_type for relation_ in relations] == ["Link"]
    assert relations[0].node_uid == "SW-001"
    assert "link to SYS:REQ-001" in relations[0].message

    # A typing mistake in a link, with no alias, stays an error.
    _local_project(
        project,
        "[REQUIREMENT]\nUID: SW-001\nTITLE: One\n"
        "STATEMENT: >>>\nSee [LINK: REQ-TYPO].\n<<<\n",
    )
    with pytest.raises(StrictDocException):
        project.build()


def test_424_a_message_never_shows_the_folders_of_the_computer(
    tmp_path: Path,
) -> None:
    root = tmp_path / "John Doe" / "My Projects"
    root.mkdir(parents=True)
    project = _Project(root)
    project.declare(SYSTEM)
    _local_project(project, _local_node("SW-001", "SYS:REQ-001"))

    def messages() -> List[str]:
        external_documents._REMEMBERED_SEARCHES.clear()
        return [
            problem_.message
            for problem_ in project.build().dependency_state.problems
        ]

    # A document that does not read.
    tree_path = project.fetch(
        {"system.sdoc": "[DOCUMENT]\nTITLE: System\nUID: SYS-SPEC\n[[[\n"}
    )
    shown = messages()
    assert len(shown) == 1
    assert "cannot be read" in shown[0]

    # A grammar of the edition that does not validate.
    (tree_path / "system.sdoc").write_text(
        UPSTREAM_DOCUMENT.replace(
            "OPTIONS:\n  ENABLE_MID: True\n",
            "OPTIONS:\n  ENABLE_MID: True\n\n"
            "[GRAMMAR]\nIMPORT_FROM_FILE: grammar.sgra\n",
        ),
        encoding="utf8",
    )
    (tree_path / "grammar.sgra").write_text(
        "[GRAMMAR]\nELEMENTS:\n- TAG: REQUIREMENT\n  FIELDS:\n"
        "  - TITLE: STATEMENT\n    TYPE: String\n    REQUIRED: True\n"
        "  - TITLE: STATEMENT\n    TYPE: String\n    REQUIRED: True\n",
        encoding="utf8",
    )
    shown.extend(messages())

    # A document that reads but that does not validate.
    (tree_path / "system.sdoc").write_text(
        UPSTREAM_DOCUMENT.replace("UID: REQ-002", "UID: REQ-001"),
        encoding="utf8",
    )
    (tree_path / "grammar.sgra").unlink()
    shown.extend(messages())

    assert len(shown) == 3
    for message_ in shown:
        for private_ in ("John", "Doe", "Projects", str(tmp_path), "output"):
            assert private_ not in message_, message_


def test_425_the_index_never_changes_the_date_of_an_upstream_file(
    project: _Project,
) -> None:
    project.declare(SYSTEM)
    tree_path = project.fetch({"system.sdoc": UPSTREAM_DOCUMENT})
    upstream_file = tree_path / "system.sdoc"
    old = 1_000_000_000 * 1_000_000_000
    os.utime(upstream_file, ns=(old, old))
    project.write(
        "software.sdoc",
        _document(
            nodes=_local_node("SW-001", "SYS:REQ-001")
            + "\n"
            + _local_node("SW-002", "SYS:REQ-002", "Child")
        ).replace(
            "[DOCUMENT]\nTITLE: Software\n",
            "[DOCUMENT]\nTITLE: Software\n\n" + CHILD_GRAMMAR,
        ),
    )
    index = project.build()
    first = index.get_node_by_uid("SW-001")
    second = index.get_node_by_uid("SW-002")

    index.remove_requirement_parent_uid(first, "SYS:REQ-001", None)
    assert upstream_file.stat().st_mtime_ns == old
    index.update_requirement_parent_uid(first, "SYS:REQ-002", None)
    assert upstream_file.stat().st_mtime_ns == old
    index.remove_requirement_child_uid(second, "SYS:REQ-002", None)
    assert upstream_file.stat().st_mtime_ns == old
    index.update_requirement_child_uid(second, "SYS:REQ-001", None)
    assert upstream_file.stat().st_mtime_ns == old
    # A local document is still marked for generation.
    local_file = project.input_path / "software.sdoc"
    os.utime(local_file, ns=(old, old))
    index.update_requirement_parent_uid(first, "SYS:REQ-001", None)
    assert local_file.stat().st_mtime_ns != old


def test_426_a_link_to_an_undeclared_alias_stays_an_error(
    project: _Project,
) -> None:
    link = (
        "[REQUIREMENT]\nUID: SW-001\nTITLE: One\n"
        "STATEMENT: >>>\nSee [LINK: {}].\n<<<\n"
    )

    # No file of dependencies: the head is no declared alias.
    _local_project(project, link.format("REQ:001"))
    with pytest.raises(StrictDocException):
        project.build()

    # An alias that the file does not declare.
    project.declare(SYSTEM)
    with pytest.raises(StrictDocException):
        project.build()

    # The alias that the file declares: the link is noted.
    _local_project(project, link.format("SYS:REQ-001"))
    assert len(project.build().dependency_state.unresolved_relations) == 1

    # A file that is not valid declares nothing.
    project.write(DEPENDENCIES_FILE_NAME, "<<<<<<< HEAD\n")
    with pytest.raises(StrictDocException):
        project.build()


def test_426_b_a_command_that_does_not_load_notes_a_link_of_a_declared_alias(
    project: _Project, capsys: pytest.CaptureFixture[str]
) -> None:
    link = (
        "[REQUIREMENT]\nUID: SW-001\nTITLE: One\n"
        "STATEMENT: >>>\nSee [LINK: {}].\n<<<\n"
    )
    project.declare(SYSTEM)
    for format_ in ("json", "reqif-sdoc", "excel", "docx", "sdoc"):
        project.config.export_formats = [format_]
        _local_project(project, link.format("SYS:REQ-001"))

        index = project.build()

        relations = index.dependency_state.unresolved_relations
        assert [relation_.reason for relation_ in relations] == [
            UnresolvedReason.NOT_LOADED
        ]
        assert relations[0].relation_type == RELATION_LINK
        assert len(_warnings(capsys)) == 1

    # A typing mistake whose head is no declared alias stays an error.
    project.config.export_formats = ["json"]
    _local_project(project, link.format("REQ:001"))
    with pytest.raises(StrictDocException):
        project.build()

    # So does a link when the file that the command read is not valid.
    _local_project(project, link.format("SYS:REQ-001"))
    project.write(DEPENDENCIES_FILE_NAME, "<<<<<<< HEAD\n")
    with pytest.raises(StrictDocException):
        project.build()


def test_427_two_upstream_nodes_with_the_same_mid_set_the_document_aside(
    project: _Project,
) -> None:
    project.declare(SYSTEM)
    project.fetch(
        {"system.sdoc": UPSTREAM_DOCUMENT.replace(SECOND_MID, FIRST_MID)}
    )
    _local_project(project, _local_node("SW-001", "SYS:REQ-001"))

    index = project.build()

    assert _get_codes(index) == [DependencyProblemCode.DOCUMENT_UNREADABLE]
    assert "same MID" in index.dependency_state.problems[0].message
    assert len(index.document_tree.document_list) == 1


def test_428_removing_what_no_node_answers_does_not_raise(
    project: _Project,
) -> None:
    project.declare(SYSTEM)
    project.write(
        "software.sdoc",
        "[DOCUMENT]\nTITLE: Software\n\n"
        + CHILD_GRAMMAR
        + "\n"
        + _local_node("SW-002", "SYS:REQ-002", "Child")
        + "\n[REQUIREMENT]\nUID: SW-003\nTITLE: Three\n"
        "STATEMENT: >>>\nSee [LINK: SYS:REQ-001].\n<<<\n",
    )
    index = project.build()
    child = index.get_node_by_uid("SW-002")
    linking = index.get_node_by_uid("SW-003")
    link = next(
        part_
        for part_ in linking.get_content_field().parts
        if isinstance(part_, InlineLink)
    )

    index.remove_requirement_child_uid(child, "SYS:REQ-002", None)
    index.remove_inline_link(link)
