import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import unquote

import pytest
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient
from httpx import Response

from strictdoc.commands.server_config import ServerCommandConfig
from strictdoc.core.project_config import (
    ProjectConfig,
    ProjectConfigLoader,
    ProjectFeature,
)
from strictdoc.features.comments.service import comments_of
from strictdoc.features.dependencies.dependency_file import (
    DEPENDENCIES_FILE_NAME,
    Dependency,
)
from strictdoc.features.dependencies.locations import (
    CURRENT_FILE_NAME,
    get_dependency_cache_root,
    get_edition_path,
)
from strictdoc.features.desktop.local_server import give_principal_provider
from strictdoc.features.llm.assist.envelope import (
    OP_ADD_COMMENT,
    OP_INSERT_TEXT,
    Action,
    AssistResult,
)
from strictdoc.features.llm.assist.service import AssistService
from strictdoc.features.llm.assist.store import ResultStore, Stored
from strictdoc.features.roles.principal import Principal
from strictdoc.helpers.exception import StrictDocException
from strictdoc.server.app import create_app
from strictdoc.server.project_context import ProjectContext
from tests.support.hierarchy_fixture import (
    ADMIN,
    PROXY,
    ROLE_GROUPS,
    edit_form,
    form_values,
)
from tests.support.llm_fixture import make_llm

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
STATEMENT: The system shall work.

[REQUIREMENT]
MID: {SECOND_MID}
UID: REQ-002
TITLE: Second
STATEMENT: The second statement.
RELATIONS:
- TYPE: Parent
  VALUE: REQ-001
"""
# The write routes of the tests of the hierarchy (46_hierarchy), with the
# parameter that names the document or the node.
WRITE_ROUTES = [
    ("/actions/document/create_requirement", "document_mid"),
    ("/actions/document/update_requirement", "requirement_mid"),
    ("/actions/table/delete_node", "node_id"),
    ("/actions/table/add_node", "node_mid"),
    ("/actions/table/update_node_field", "node_mid"),
    ("/actions/table/update_document_config_field", "document_mid"),
    ("/actions/table/update_document_custom_meta", "document_mid"),
    ("/actions/table/update_node_field_multiline", "node_mid"),
    ("/actions/table/update_node_comments", "node_mid"),
    ("/actions/table/update_node_relations", "node_mid"),
    ("/actions/document/delete_requirement", "node_id"),
    ("/actions/document/upload_asset", "document_mid"),
    ("/actions/document/move_node", "moved_node_mid"),
    ("/actions/document/move_node_across_documents", "moved_node_mid"),
    ("/actions/document/delete_document", "document_mid"),
    ("/actions/document/save_config", "document_mid"),
    ("/actions/document/save_included_document", "document_mid"),
    ("/actions/document/save_grammar", "document_mid"),
    ("/actions/document/save_grammar_element", "document_mid"),
    ("/actions/reviewers/set", "document_mid"),
]
LOCAL_MID = "f0" * 16
LOCAL_NODE_MID = "f1" * 16
LOCAL_DOCUMENT = f"""[DOCUMENT]
MID: {LOCAL_MID}
TITLE: Software
OPTIONS:
  ENABLE_MID: True

[REQUIREMENT]
MID: {LOCAL_NODE_MID}
UID: SW-001
TITLE: Software one
STATEMENT: A local statement.
RELATIONS:
- TYPE: Parent
  VALUE: SYS:REQ-001
"""
HARDWARE_MID = "f2" * 16
HARDWARE_NODE_MID = "f3" * 16
HARDWARE_DOCUMENT = f"""[DOCUMENT]
MID: {HARDWARE_MID}
TITLE: Hardware
OPTIONS:
  ENABLE_MID: True

[REQUIREMENT]
MID: {HARDWARE_NODE_MID}
UID: HW-001
TITLE: Hardware one
STATEMENT: A hardware statement.
"""
LOCAL_DOCUMENT_WITH_HARDWARE_LINK = LOCAL_DOCUMENT.replace(
    "VALUE: SYS:REQ-001", "VALUE: HW-001"
)
LOCAL_DOCUMENT_WITH_ROLES = f"""[DOCUMENT]
MID: {LOCAL_MID}
TITLE: Software
OPTIONS:
  ENABLE_MID: True

[GRAMMAR]
ELEMENTS:
- TAG: REQUIREMENT
  FIELDS:
  - TITLE: MID
    TYPE: String
    REQUIRED: False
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
    ROLE: Refines
  - TYPE: Parent
    ROLE: Verifies

[REQUIREMENT]
MID: {LOCAL_NODE_MID}
UID: SW-001
TITLE: Software one
STATEMENT: A local statement.
RELATIONS:
- TYPE: Parent
  VALUE: SYS:REQ-001
  ROLE: Refines
"""
LOCAL_DOCUMENT_WITH_CHILD_ROLES = LOCAL_DOCUMENT_WITH_ROLES.replace(
    "- TYPE: Parent", "- TYPE: Child"
)
COMMENT_ROUTES = [
    "/actions/comments/add",
    "/actions/comments/edit",
    "/actions/comments/delete",
    "/actions/comments/resolve",
    "/actions/comments/reopen",
]


def _derive(mid: str) -> str:
    """The MID that an upstream node has here (see external_documents)."""
    seed = f"{SYSTEM.alias}\n{mid}"
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:32]


UPSTREAM_DOCUMENT_MID = _derive(DOCUMENT_MID)
UPSTREAM_NODE_MID = _derive(FIRST_MID)
UPSTREAM_SECOND_MID = _derive(SECOND_MID)


def _setup(
    root: Path,
    *,
    fetched: bool = True,
    desktop: bool = False,
    local_document: str = LOCAL_DOCUMENT,
    assistant: bool = False,
    dependencies_text: Optional[str] = None,
    other_documents: Optional[Dict[str, str]] = None,
) -> Tuple[TestClient, Path, Path]:
    """
    A project that depends on an edition of SYS-SPEC. Returns the client, the
    folder of the project and the tree of the edition.
    """
    input_path = root / "input"
    input_path.mkdir(parents=True)
    (input_path / "software.sdoc").write_text(local_document, encoding="utf8")
    for name_, text_ in (
        other_documents if other_documents is not None else {}
    ).items():
        (input_path / name_).write_text(text_, encoding="utf8")
    (input_path / DEPENDENCIES_FILE_NAME).write_text(
        dependencies_text
        if dependencies_text is not None
        else json.dumps(
            {
                "version": 1,
                "dependencies": [
                    {
                        "alias": SYSTEM.alias,
                        "project": SYSTEM.project,
                        "document": SYSTEM.document,
                        "edition": SYSTEM.edition,
                    }
                ],
            }
        ),
        encoding="utf8",
    )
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
    cache_root = get_dependency_cache_root(os.path.abspath(config.output_dir))
    edition_path = Path(get_edition_path(cache_root, SYSTEM))
    tree_path = edition_path / COMMIT
    if fetched:
        tree_path.mkdir(parents=True)
        (tree_path / "system.sdoc").write_text(
            UPSTREAM_DOCUMENT, encoding="utf8"
        )
        (edition_path / CURRENT_FILE_NAME).write_text(COMMIT, encoding="utf8")
    config.input_documents_editable = True
    if assistant:
        config.llm = make_llm()
        config.project_features.append(ProjectFeature.LLM)
    config.project_features.extend(
        [
            ProjectFeature.COMMENTS,
            ProjectFeature.TRACEABILITY_MATRIX_SCREEN,
        ]
    )
    if desktop:
        config.enable_desktop_mode(
            lambda: Principal(
                user="adam",
                subject="adam",
                email="adam@example.org",
                role="administrator",
            )
        )
    else:
        config.auth_mode = "proxy"
        config.trusted_proxies = ["10.89.2.0/24"]
        config.roles = ROLE_GROUPS
    application = create_app(project_config=config)
    if desktop:
        assert config.principal_provider is not None
        give_principal_provider(application, config.principal_provider)
    client = TestClient(
        application,
        client=PROXY,
        raise_server_exceptions=False,
    )
    return client, input_path, tree_path


def _post(
    client: TestClient,
    path: str,
    parameter: str,
    mid: str,
    headers: Optional[Dict[str, str]],
):
    if path in (
        "/actions/table/delete_node",
        "/actions/document/delete_requirement",
        "/actions/document/delete_document",
    ):
        return client.delete(path, params={parameter: mid}, headers=headers)
    return client.post(path, data={parameter: mid}, headers=headers)


def _routes() -> List[Tuple[str, str]]:
    return [
        *WRITE_ROUTES,
        *((path_, "node_mid") for path_ in COMMENT_ROUTES),
        ("/actions/git/version_document", "for_mid"),
    ]


def _get_context(client: TestClient) -> ProjectContext:
    state: Any = client.app.state  # type: ignore[attr-defined]
    return state.project_context  # type: ignore[no-any-return]


def _snapshot(tree_path: Path) -> Dict[str, bytes]:
    return {
        str(path_): path_.read_bytes()
        for path_ in sorted(tree_path.rglob("*"))
        if path_.is_file()
    }


@pytest.mark.parametrize(("path", "parameter"), _routes())
def test_451_every_write_route_refuses_an_upstream_node(
    tmp_path: Path, path: str, parameter: str
) -> None:
    client, _, _ = _setup(tmp_path)

    for mid_ in (UPSTREAM_DOCUMENT_MID, UPSTREAM_NODE_MID):
        response = _post(client, path, parameter, mid_, ADMIN)

        assert response.status_code == 403, (path, mid_, response.text)
        assert "another project" in response.text


def test_452_the_upstream_files_are_unchanged_after_the_refusals(
    tmp_path: Path,
) -> None:
    client, input_path, tree_path = _setup(tmp_path)
    before = _snapshot(tree_path)
    assert len(before) > 0

    for path_, parameter_ in _routes():
        for mid_ in (UPSTREAM_DOCUMENT_MID, UPSTREAM_NODE_MID):
            _post(client, path_, parameter_, mid_, ADMIN)

    assert _snapshot(tree_path) == before
    assert (input_path / "software.sdoc").read_text(
        encoding="utf8"
    ) == LOCAL_DOCUMENT


def test_453_the_upstream_page_has_no_edit_comment_or_move_control(
    tmp_path: Path,
) -> None:
    client, _, _ = _setup(tmp_path)

    page = client.get("/_dependencies/SYS/SYS-SPEC.html", headers=ADMIN)

    assert page.status_code == 200, page.text
    assert "Spécification système [SYS, SYS-SPEC/B]" in page.text
    assert "SYS:REQ-001" in page.text
    for mid_ in (UPSTREAM_NODE_MID, UPSTREAM_SECOND_MID):
        assert re.findall(rf"/actions/[^\"'\s>]*{mid_}", page.text) == []
    # The menu of the document has no write entry (test 467), and the node
    # controls of the document have no reviewers button.
    assert (
        re.findall(rf"/actions/[^\"'\s>]*{UPSTREAM_DOCUMENT_MID}", page.text)
        == []
    )
    # The page of a local document does have such controls: the check above
    # looks at something that exists.
    local_page = client.get("/input/software.html", headers=ADMIN)
    assert local_page.status_code == 200
    assert re.findall(rf"/actions/[^\"'\s>]*{LOCAL_NODE_MID}", local_page.text)
    assert (
        f"/actions/reviewers/form?document_mid={LOCAL_MID}" in local_page.text
    )


def test_454_the_local_document_links_to_the_frozen_edition(
    tmp_path: Path,
) -> None:
    client, _, _ = _setup(tmp_path)

    page = client.get("/input/software.html", headers=ADMIN)

    assert page.status_code == 200, page.text
    assert re.search(r'href="[^"]*_dependencies/SYS/SYS-SPEC\.html#', page.text)
    assert "SYS:REQ-001" in page.text


def test_455_search_opens_the_upstream_item(tmp_path: Path) -> None:
    client, _, _ = _setup(tmp_path)

    response = client.get(
        "/search?q=SYS:REQ-001", headers=ADMIN, follow_redirects=False
    )

    assert response.status_code == 302
    assert unquote(response.headers["location"]) == "/item/SYS:REQ-001"
    item = client.get(response.headers["location"], headers=ADMIN)
    assert item.status_code == 200, item.text
    assert "SYS:REQ-001" in item.text
    assert "/actions/comments/add" not in item.text


def test_456_the_matrix_screen_shows_the_link_between_projects(
    tmp_path: Path,
) -> None:
    client, _, _ = _setup(tmp_path)

    page = client.get("/traceability_matrix.html", headers=ADMIN)

    assert page.status_code == 200, page.text
    assert "SW-001" in page.text
    assert 'data-uid="SYS:REQ-001"' in page.text or "SYS:REQ-001" in page.text
    assert "Spécification système [SYS, SYS-SPEC/B]" in page.text


def test_457_the_desktop_mode_refuses_the_same_writes(tmp_path: Path) -> None:
    client, _, tree_path = _setup(tmp_path, desktop=True)
    before = _snapshot(tree_path)

    for path_, parameter_ in _routes():
        for mid_ in (UPSTREAM_DOCUMENT_MID, UPSTREAM_NODE_MID):
            response = _post(client, path_, parameter_, mid_, None)
            assert response.status_code == 403, (path_, mid_, response.text)
            assert "another project" in response.text

    assert _snapshot(tree_path) == before


def test_458_a_project_whose_edition_is_missing_opens(tmp_path: Path) -> None:
    client, _, _ = _setup(tmp_path, fetched=False)

    home = client.get("/", headers=ADMIN)
    page = client.get("/input/software.html", headers=ADMIN)

    assert home.status_code == 200, home.text
    assert page.status_code == 200, page.text
    assert "SW-001" in page.text
    assert client.get(
        "/_dependencies/SYS/SYS-SPEC.html", headers=ADMIN
    ).status_code in (404,)


def test_459_a_relation_that_no_node_answers_can_be_removed(
    tmp_path: Path,
) -> None:
    client, input_path, _ = _setup(tmp_path, fetched=False)
    form = edit_form(client, LOCAL_NODE_MID, LOCAL_MID)
    values = form_values(form)
    relation_keys = [
        key_
        for key_, value_ in values.items()
        if "[relations]" in key_ and value_ == "SYS:REQ-001"
    ]
    assert len(relation_keys) == 1
    base = relation_keys[0][: relation_keys[0].index("[value]")]
    for key_ in [key_ for key_ in values if key_.startswith(base)]:
        values.pop(key_)

    response = client.post(
        "/actions/document/update_requirement", data=values, headers=ADMIN
    )

    assert response.status_code == 200, response.text
    text = (input_path / "software.sdoc").read_text(encoding="utf8")
    assert "SYS:REQ-001" not in text
    assert "UID: SW-001" in text


def test_460_the_project_never_writes_a_document_of_a_dependency(
    tmp_path: Path,
) -> None:
    client, input_path, tree_path = _setup(tmp_path)
    context = _get_context(client)
    index = context.export_action.traceability_index
    upstream = index.get_node_by_uid("SYS:REQ-001").get_document()
    local = index.get_node_by_uid("SW-001").get_document()
    before = _snapshot(tree_path)

    with pytest.raises(StrictDocException, match="read-only"):
        context.write_document_to_file(upstream)

    assert _snapshot(tree_path) == before
    context.write_document_to_file(local)
    assert "SYS:REQ-001" in (input_path / "software.sdoc").read_text(
        encoding="utf8"
    )


def test_461_a_link_to_a_missing_upstream_target_is_shown_as_unavailable(
    tmp_path: Path,
) -> None:
    text = LOCAL_DOCUMENT.replace(
        "STATEMENT: A local statement.",
        "STATEMENT: >>>\nSee [LINK: SYS:REQ-001] for the context.\n<<<",
    )
    client, _, _ = _setup(tmp_path, fetched=False, local_document=text)

    page = client.get("/input/software.html", headers=ADMIN)

    assert page.status_code == 200, page.text
    assert (
        '<span class="sdoc-link-unavailable">SYS:REQ-001 (target unavailable)'
        "</span>"
    ) in page.text


OLD_NANOSECONDS = 1_000_000_000 * 1_000_000_000
STATEMENT_WITH_LINK = (
    "STATEMENT: >>>\nSee [LINK: SYS:REQ-001] for the context.\n<<<"
)


def _form_values(form: BeautifulSoup) -> Dict[str, str]:
    """The values that a browser sends: the chosen option of each select."""
    values = form_values(form)
    for select_ in form.find_all("select"):
        if not select_.get("name"):
            continue
        chosen = select_.find("option", selected=True) or select_.find("option")
        if chosen is not None:
            values[select_["name"]] = chosen.get("value", "")
    return values


def _get_key(values: Dict[str, str], value: str) -> str:
    keys = [key_ for key_, value_ in values.items() if value_ == value]
    assert len(keys) == 1, (value, keys)
    return keys[0]


def _set_field(values: Dict[str, str], name: str, text: str) -> None:
    """Sets the value of a field of the form of a new node, by its name."""
    key = _get_key(values, name)
    values[key.replace("[name]", "[value]")] = text


def _remove_relation(values: Dict[str, str], target: str) -> None:
    key = _get_key(values, target)
    base = key[: key.index("[value]")]
    for key_ in [key_ for key_ in values if key_.startswith(base)]:
        values.pop(key_)


def _add_relation(values: Dict[str, str], target: str) -> None:
    values["requirement[relations][new1][value]"] = target
    values["requirement[relations][new1][typerole]"] = "Parent"
    values["requirement[relations][new1][is_new]"] = "true"


def _save(client: TestClient, values: Dict[str, str]) -> Any:
    return client.post(
        "/actions/document/update_requirement", data=values, headers=ADMIN
    )


def test_462_the_index_and_the_pages_never_change_the_upstream_file_date(
    tmp_path: Path,
) -> None:
    client, _, tree_path = _setup(tmp_path)
    upstream_file = tree_path / "system.sdoc"
    os.utime(upstream_file, ns=(OLD_NANOSECONDS, OLD_NANOSECONDS))

    page = client.get("/_dependencies/SYS/SYS-SPEC.html", headers=ADMIN)
    assert page.status_code == 200, page.text
    assert upstream_file.stat().st_mtime_ns == OLD_NANOSECONDS

    values = _form_values(edit_form(client, LOCAL_NODE_MID, LOCAL_MID))
    _add_relation(values, "SYS:REQ-002")
    assert _save(client, values).status_code == 200
    assert upstream_file.stat().st_mtime_ns == OLD_NANOSECONDS

    values = _form_values(edit_form(client, LOCAL_NODE_MID, LOCAL_MID))
    _remove_relation(values, "SYS:REQ-001")
    assert _save(client, values).status_code == 200
    assert upstream_file.stat().st_mtime_ns == OLD_NANOSECONDS
    assert upstream_file.read_text(encoding="utf8") == UPSTREAM_DOCUMENT


def test_462_b_creating_a_node_never_changes_the_upstream_file_date(
    tmp_path: Path,
) -> None:
    client, _, tree_path = _setup(tmp_path)
    upstream_file = tree_path / "system.sdoc"
    os.utime(upstream_file, ns=(OLD_NANOSECONDS, OLD_NANOSECONDS))
    form = BeautifulSoup(
        client.get(
            "/actions/document/new_requirement",
            params={
                "reference_mid": LOCAL_NODE_MID,
                "whereto": "after",
                "element_type": "REQUIREMENT",
                "context_document_mid": LOCAL_MID,
            },
            headers=ADMIN,
        ).text,
        "html.parser",
    )
    values = _form_values(form)
    _set_field(values, "TITLE", "A new node")
    _set_field(values, "STATEMENT", "A new statement.")
    response = client.post(
        "/actions/document/create_requirement", data=values, headers=ADMIN
    )

    assert response.status_code == 200, response.text
    assert "A new node" in (tmp_path / "input" / "software.sdoc").read_text(
        encoding="utf8"
    )
    assert upstream_file.stat().st_mtime_ns == OLD_NANOSECONDS


def test_463_a_node_that_keeps_a_relation_to_a_missing_edition_is_savable(
    tmp_path: Path,
) -> None:
    client, input_path, _ = _setup(tmp_path, fetched=False)
    values = _form_values(edit_form(client, LOCAL_NODE_MID, LOCAL_MID))
    values[_get_key(values, "Software one")] = "Software two"

    response = _save(client, values)

    assert response.status_code == 200, response.text
    text = (input_path / "software.sdoc").read_text(encoding="utf8")
    assert "TITLE: Software two" in text
    assert "VALUE: SYS:REQ-001" in text


def test_463_g_the_role_of_a_kept_relation_to_a_missing_edition_changes(
    tmp_path: Path,
) -> None:
    client, input_path, _ = _setup(
        tmp_path, fetched=False, local_document=LOCAL_DOCUMENT_WITH_ROLES
    )
    values = _form_values(edit_form(client, LOCAL_NODE_MID, LOCAL_MID))
    role_key = _get_key(values, "Parent,Refines")
    values[role_key] = "Parent,Verifies"

    response = _save(client, values)

    assert response.status_code == 200, response.text
    text = (input_path / "software.sdoc").read_text(encoding="utf8")
    assert "VALUE: SYS:REQ-001\n  ROLE: Verifies" in text
    assert "Refines" not in text.split("[REQUIREMENT]")[1]


def test_463_h_the_role_of_a_kept_child_relation_to_a_missing_edition_changes(
    tmp_path: Path,
) -> None:
    client, input_path, _ = _setup(
        tmp_path,
        fetched=False,
        local_document=LOCAL_DOCUMENT_WITH_CHILD_ROLES,
    )
    values = _form_values(edit_form(client, LOCAL_NODE_MID, LOCAL_MID))
    role_key = _get_key(values, "Child,Refines")
    values[role_key] = "Child,Verifies"

    response = _save(client, values)

    assert response.status_code == 200, response.text
    text = (input_path / "software.sdoc").read_text(encoding="utf8")
    assert "- TYPE: Child\n  VALUE: SYS:REQ-001\n  ROLE: Verifies" in text
    assert "Refines" not in text.split("[REQUIREMENT]")[1]


@pytest.mark.parametrize(
    "target", ["SYS:REQ-999", "NOPE-1", "OTHER:REQ-1"], ids=str
)
def test_463_b_a_new_relation_to_a_node_that_does_not_exist_is_refused(
    tmp_path: Path, target: str
) -> None:
    client, input_path, _ = _setup(tmp_path, fetched=False)
    values = _form_values(edit_form(client, LOCAL_NODE_MID, LOCAL_MID))
    _add_relation(values, target)

    response = _save(client, values)

    assert response.status_code == 422, response.text
    assert "does not exist" in response.text
    assert target not in (input_path / "software.sdoc").read_text(
        encoding="utf8"
    )


def test_463_c_a_kept_relation_to_an_undeclared_alias_is_refused(
    tmp_path: Path,
) -> None:
    client, input_path, _ = _setup(
        tmp_path,
        fetched=False,
        local_document=LOCAL_DOCUMENT.replace("SYS:REQ-001", "OTHER:REQ-1"),
    )
    values = _form_values(edit_form(client, LOCAL_NODE_MID, LOCAL_MID))

    response = _save(client, values)

    assert response.status_code == 422, response.text
    assert "does not exist" in response.text


def test_463_d_a_kept_relation_is_not_accepted_twice(tmp_path: Path) -> None:
    client, input_path, _ = _setup(tmp_path, fetched=False)
    values = _form_values(edit_form(client, LOCAL_NODE_MID, LOCAL_MID))
    _add_relation(values, "SYS:REQ-001")

    response = _save(client, values)

    assert response.status_code == 422, response.text
    assert "referenced more than once" in response.text
    assert (input_path / "software.sdoc").read_text(
        encoding="utf8"
    ) == LOCAL_DOCUMENT


INVALID_DEPENDENCIES = json.dumps({"version": 1, "dependencies": "oops"})


def test_463_e_an_invalid_dependency_file_is_named_when_a_relation_is_kept(
    tmp_path: Path,
) -> None:
    client, input_path, _ = _setup(
        tmp_path, fetched=False, dependencies_text=INVALID_DEPENDENCIES
    )
    values = _form_values(edit_form(client, LOCAL_NODE_MID, LOCAL_MID))
    values[_get_key(values, "Software one")] = "Software two"

    response = _save(client, values)

    assert response.status_code == 422, response.text
    assert "file of the dependencies is not valid" in response.text
    assert "does not exist" not in response.text
    assert (input_path / "software.sdoc").read_text(
        encoding="utf8"
    ) == LOCAL_DOCUMENT


def test_463_f_an_invalid_dependency_file_is_named_for_a_new_link(
    tmp_path: Path,
) -> None:
    client, input_path, _ = _setup(
        tmp_path,
        fetched=False,
        dependencies_text=INVALID_DEPENDENCIES,
        local_document=LOCAL_DOCUMENT.replace(
            "RELATIONS:\n- TYPE: Parent\n  VALUE: SYS:REQ-001\n", ""
        ),
    )
    values = _form_values(edit_form(client, LOCAL_NODE_MID, LOCAL_MID))
    values[_get_key(values, "A local statement.")] = "See [LINK: SYS:REQ-001]."

    response = _save(client, values)

    assert response.status_code == 422, response.text
    assert "file of the dependencies is not valid" in response.text
    assert "does not exist" not in response.text
    assert "SYS:REQ-001" not in (input_path / "software.sdoc").read_text(
        encoding="utf8"
    )


@pytest.mark.parametrize("fetched", [False, True])
def test_464_a_node_that_links_to_a_dependency_is_savable_and_commentable(
    tmp_path: Path, fetched: bool
) -> None:
    client, input_path, _ = _setup(
        tmp_path,
        fetched=fetched,
        local_document=LOCAL_DOCUMENT.replace(
            "STATEMENT: A local statement.", STATEMENT_WITH_LINK
        ),
    )
    values = _form_values(edit_form(client, LOCAL_NODE_MID, LOCAL_MID))
    values[_get_key(values, "Software one")] = "Software two"
    assert _save(client, values).status_code == 200

    response = client.post(
        "/actions/comments/add",
        data={"node_mid": LOCAL_NODE_MID, "body": "A remark."},
        headers=ADMIN,
    )

    assert response.status_code == 200, response.text
    text = (input_path / "software.sdoc").read_text(encoding="utf8")
    assert "TITLE: Software two" in text
    assert "A remark." in text
    assert "[LINK: SYS:REQ-001]" in text
    assert "VALUE: SYS:REQ-001" in text


@pytest.mark.parametrize("fetched", [False, True])
def test_465_a_link_to_an_undeclared_alias_is_an_error_in_the_text_of_a_node(
    tmp_path: Path, fetched: bool
) -> None:
    client, input_path, _ = _setup(tmp_path, fetched=fetched)
    values = _form_values(edit_form(client, LOCAL_NODE_MID, LOCAL_MID))
    values[_get_key(values, "A local statement.")] = "See [LINK: REQ:001]."

    response = _save(client, values)

    assert response.status_code == 422, response.text
    assert "does not exist" in response.text
    assert "REQ:001" not in (input_path / "software.sdoc").read_text(
        encoding="utf8"
    )


def _stored_comment(node_mid: str) -> Tuple[Stored, Action]:
    action = Action(
        op=OP_ADD_COMMENT,
        label="A remark",
        data={"node": node_mid, "body": "A remark.", "anchor": {}},
    )
    stored = Stored(
        user="adam",
        result=AssistResult(command="comment", actions=[action]),
        provider="local",
        model="test-model",
        template="comment",
    )
    return stored, action


def test_466_the_assistant_applies_nothing_to_an_upstream_node(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, input_path, tree_path = _setup(tmp_path, assistant=True)
    context = _get_context(client)
    node = context.export_action.traceability_index.get_node_by_uid(
        "SYS:REQ-001"
    )
    before = _snapshot(tree_path)
    stored, action = _stored_comment(UPSTREAM_NODE_MID)
    monkeypatch.setattr(ResultStore, "get", lambda *_: stored)

    response = client.post(
        "/actions/llm/apply",
        json={"call_id": "any", "action_ids": [action.id]},
        headers=ADMIN,
    )

    assert response.status_code == 403, response.text
    assert "another project" in response.text
    assert comments_of(node) == []
    assert _snapshot(tree_path) == before


def test_466_a_the_assistant_inserts_no_text_after_an_upstream_node(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, tree_path = _setup(tmp_path, assistant=True)
    before = _snapshot(tree_path)
    action = Action(
        op=OP_INSERT_TEXT,
        label="A paragraph",
        data={"position": {"ref": UPSTREAM_NODE_MID}, "text": "A text."},
    )
    stored = Stored(
        user="adam",
        result=AssistResult(command="glossary", actions=[action]),
        provider="local",
        model="test-model",
        template="glossary",
    )
    monkeypatch.setattr(ResultStore, "get", lambda *_: stored)

    response = client.post(
        "/actions/llm/apply",
        json={"call_id": "any", "action_ids": [action.id]},
        headers=ADMIN,
    )

    # The refusal is the one of the whole request, before any operation.
    assert response.status_code == 403, response.text
    assert "another project" in response.text
    assert _snapshot(tree_path) == before


def test_466_b_the_assistant_comment_checks_the_node_itself(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _, tree_path = _setup(tmp_path, assistant=True)
    context = _get_context(client)
    node = context.export_action.traceability_index.get_node_by_uid(
        "SYS:REQ-001"
    )
    stored, action = _stored_comment(UPSTREAM_NODE_MID)
    monkeypatch.setattr(ResultStore, "get", lambda *_: stored)
    # Without the check before the operations, the comment still refuses.
    monkeypatch.setattr(
        AssistService, "_refuse_external_documents", lambda *_: None
    )

    response = client.post(
        "/actions/llm/apply",
        json={"call_id": "any", "action_ids": [action.id]},
        headers=ADMIN,
    )

    assert response.status_code == 200, response.text
    assert response.json()["applied"] == []
    assert len(response.json()["errors"]) == 1
    assert comments_of(node) == []


def test_467_the_menu_of_an_upstream_document_has_no_write_entry(
    tmp_path: Path,
) -> None:
    client, _, _ = _setup(tmp_path)

    upstream = client.get("/_dependencies/SYS/SYS-SPEC.html", headers=ADMIN)
    local = client.get("/input/software.html", headers=ADMIN)

    assert upstream.status_code == 200, upstream.text
    for test_id_ in ("document-edit-grammar-action", "document-delete-action"):
        assert test_id_ not in upstream.text
        assert test_id_ in local.text
    refused = client.get(
        "/actions/document/edit_grammar",
        params={"document_mid": UPSTREAM_DOCUMENT_MID},
        headers=ADMIN,
    )
    assert refused.status_code == 403
    assert "another project" in refused.text
    opened = client.get(
        "/actions/document/edit_grammar",
        params={"document_mid": LOCAL_MID},
        headers=ADMIN,
    )
    assert opened.status_code == 200, opened.text


def test_468_the_reqif_export_of_a_document_skips_a_relation_to_an_upstream_node(
    tmp_path: Path,
) -> None:
    client, _, _ = _setup(tmp_path, fetched=True)

    response = client.get(f"/reqif/export_document/{LOCAL_MID}", headers=ADMIN)

    assert response.status_code == 200, response.text
    assert "SW-001" in response.text
    assert "<SPEC-RELATION IDENTIFIER" not in response.text


def test_468_a_the_reqif_export_of_a_document_skips_a_relation_to_another_one(
    tmp_path: Path,
) -> None:
    client, _, _ = _setup(
        tmp_path,
        local_document=LOCAL_DOCUMENT_WITH_HARDWARE_LINK,
        other_documents={"hardware.sdoc": HARDWARE_DOCUMENT},
    )

    response = client.get(f"/reqif/export_document/{LOCAL_MID}", headers=ADMIN)

    assert response.status_code == 200, response.text
    assert "SW-001" in response.text
    assert "HW-001" not in response.text
    assert "<SPEC-RELATION IDENTIFIER" not in response.text


def test_468_b_the_reqif_export_of_the_tree_works_without_the_edition(
    tmp_path: Path,
) -> None:
    client, _, _ = _setup(tmp_path, fetched=False)

    response = client.get("/reqif/export_tree", headers=ADMIN)

    assert response.status_code == 200, response.text
    assert "SW-001" in response.text
    assert "<SPEC-RELATION IDENTIFIER" not in response.text


def test_468_c_the_reqif_export_of_the_tree_leaves_out_the_upstream_documents(
    tmp_path: Path,
) -> None:
    client, _, _ = _setup(tmp_path, fetched=True)

    response = client.get("/reqif/export_tree", headers=ADMIN)

    assert response.status_code == 200, response.text
    assert "SW-001" in response.text
    assert "SYS:REQ-001" not in response.text
    assert "The system shall work." not in response.text
    assert "<SPEC-RELATION IDENTIFIER" not in response.text


def test_469_document_settings_with_a_link_to_a_missing_upstream_target_are_saved(
    tmp_path: Path,
) -> None:
    client, input_path, _ = _setup(tmp_path, fetched=False)

    response = _save_config_with_link(client, "SYS:REQ-001")

    assert response.status_code == 200, response.text
    assert "does not exist" not in response.text
    assert "REFERENCE: See [LINK: SYS:REQ-001]." in (
        input_path / "software.sdoc"
    ).read_text(encoding="utf8")


def test_469_b_a_metadata_link_to_an_undeclared_alias_is_still_refused(
    tmp_path: Path,
) -> None:
    client, input_path, _ = _setup(tmp_path, fetched=False)

    response = _save_config_with_link(client, "XYZ:REQ-001")

    assert response.status_code == 422, response.text
    assert "METADATA value references a UID that does not exist" in (
        response.text
    )
    assert (input_path / "software.sdoc").read_text(
        encoding="utf8"
    ) == LOCAL_DOCUMENT


def test_469_c_an_invalid_dependency_file_is_named_for_a_metadata_link(
    tmp_path: Path,
) -> None:
    client, input_path, _ = _setup(
        tmp_path, fetched=False, dependencies_text=INVALID_DEPENDENCIES
    )

    response = _save_config_with_link(client, "SYS:REQ-001")

    assert response.status_code == 422, response.text
    assert "file of the dependencies is not valid" in response.text
    assert "does not exist" not in response.text
    assert (input_path / "software.sdoc").read_text(
        encoding="utf8"
    ) == LOCAL_DOCUMENT


def test_469_d_a_metadata_link_to_a_loaded_upstream_node_is_registered(
    tmp_path: Path,
) -> None:
    client, input_path, _ = _setup(tmp_path, fetched=True)
    index = _get_context(client).export_action.traceability_index
    upstream_node = index.get_node_by_uid("SYS:REQ-001")
    assert index.get_incoming_links(upstream_node) is None

    response = _save_config_with_link(client, "SYS:REQ-001")

    assert response.status_code == 200, response.text
    assert "REFERENCE: See [LINK: SYS:REQ-001]." in (
        input_path / "software.sdoc"
    ).read_text(encoding="utf8")
    links = index.get_incoming_links(upstream_node)
    assert links is not None
    assert [link_.link for link_ in links] == ["SYS:REQ-001"]


def _save_config_with_link(client: TestClient, target: str) -> Response:
    """Saves the settings of the local document with one metadata link."""
    return client.post(
        "/actions/document/save_config",
        data={
            "document_mid": LOCAL_MID,
            "document[TITLE]": "Software",
            "metadata[new1][name]": "REFERENCE",
            "metadata[new1][value]": f"See [LINK: {target}].",
        },
        headers=ADMIN,
    )
