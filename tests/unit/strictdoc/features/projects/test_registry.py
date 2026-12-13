import json
import os
from pathlib import Path
from typing import Any, List
from unittest.mock import MagicMock

import pytest

from strictdoc.features.i18n import i18n
from strictdoc.features.projects.manager import ProjectManager
from strictdoc.features.projects.registry import (
    ProjectSpec,
    build_project_config,
    load_registry,
    validate_specs,
)
from strictdoc.features.projects.store import ProjectStore
from strictdoc.features.roles.role_service import get_project_groups
from strictdoc.helpers.exception import StrictDocException


def _folder(root: Path, name: str) -> str:
    path = root / name
    path.mkdir(parents=True)
    (path / "document.sdoc").write_text(
        "[DOCUMENT]\nTITLE: Doc\n\n[TEXT]\nSTATEMENT: x\n", encoding="utf8"
    )
    return str(path)


def _spec(root: Path, slug: str, **kwargs) -> ProjectSpec:
    return ProjectSpec(
        slug=slug,
        title=slug.title(),
        path=_folder(root, slug),
        **kwargs,
    )


def test_001_valid_specs_are_accepted(tmp_path):
    validate_specs([_spec(tmp_path, "alpha"), _spec(tmp_path, "beta-2")])


@pytest.mark.parametrize(
    "slug", ["", "Alpha", "-a", "a-", "a_b", "a.b", "a b", "x" * 33, "é"]
)
def test_002_an_invalid_slug_is_refused(tmp_path, slug):
    spec = ProjectSpec(slug=slug, title="T", path=str(tmp_path))
    with pytest.raises(StrictDocException, match="Invalid slug"):
        validate_specs([spec])


def test_003_a_duplicate_slug_is_refused(tmp_path):
    first = _spec(tmp_path, "alpha")
    second = ProjectSpec(
        slug="alpha", title="Other", path=_folder(tmp_path, "other")
    )
    with pytest.raises(StrictDocException, match="used twice"):
        validate_specs([first, second])


def test_004_a_missing_folder_or_config_is_refused(tmp_path):
    with pytest.raises(StrictDocException, match="folder does not exist"):
        validate_specs(
            [ProjectSpec(slug="a", title="A", path=str(tmp_path / "none"))]
        )
    spec = _spec(tmp_path, "b")
    spec.config = str(tmp_path / "none.py")
    with pytest.raises(StrictDocException, match="configuration file"):
        validate_specs([spec])


def test_005_a_folder_outside_the_data_root_is_refused(tmp_path):
    inside = _spec(tmp_path / "data", "alpha")
    outside = _spec(tmp_path / "elsewhere", "beta")
    validate_specs([inside], str(tmp_path / "data"))
    with pytest.raises(StrictDocException, match="outside the data root"):
        validate_specs([inside, outside], str(tmp_path / "data"))


def test_006_a_link_that_leaves_the_data_root_is_refused(tmp_path):
    (tmp_path / "data").mkdir()
    target = _folder(tmp_path / "elsewhere", "secret")
    os.symlink(target, tmp_path / "data" / "alpha")
    spec = ProjectSpec(
        slug="alpha", title="A", path=str(tmp_path / "data" / "alpha")
    )
    with pytest.raises(StrictDocException, match="outside the data root"):
        validate_specs([spec], str(tmp_path / "data"))


def test_007_two_projects_cannot_share_a_folder(tmp_path):
    first = _spec(tmp_path, "alpha")
    second = ProjectSpec(slug="beta", title="B", path=first.path)
    with pytest.raises(StrictDocException, match="same folder"):
        validate_specs([first, second])


def test_008_the_roles_option_is_ignored_with_a_warning(tmp_path, capsys):
    _folder(tmp_path, "alpha")
    _folder(tmp_path, "beta")
    registry = tmp_path / "projects.py"
    registry.write_text(
        "from strictdoc.features.projects.registry import ProjectSpec\n"
        "def create_projects():\n"
        "    return [\n"
        "        ProjectSpec(slug='alpha', title='A', path='alpha',\n"
        "                    roles={'reader': ['x'], 'author': ['x']}),\n"
        "        ProjectSpec(slug='beta', title='B', path='beta'),\n"
        "    ]\n",
        encoding="utf8",
    )
    specs = load_registry(str(registry), str(tmp_path))
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.count("the option roles is ignored") == 1
    assert (
        "Project 'alpha': the option roles is ignored; the roles come from "
        "the groups /strictdoc/alpha/"
        "{readers,reviewers,authors,publishers,admins}." in captured.err
    )
    assert "beta" not in captured.err
    # The option roles is not validated: its content does not matter.
    assert [spec_.slug for spec_ in specs] == ["alpha", "beta"]


def test_009_an_empty_registry_is_refused():
    with pytest.raises(StrictDocException, match="no project"):
        validate_specs([])


def test_010_a_registry_file_is_loaded_with_relative_paths(tmp_path):
    _folder(tmp_path, "alpha")
    registry = tmp_path / "projects.py"
    registry.write_text(
        "from strictdoc.features.projects.registry import ProjectSpec\n"
        "def create_projects():\n"
        "    return [ProjectSpec(slug='alpha', title='Alpha', path='alpha')]\n",
        encoding="utf8",
    )
    specs = load_registry(str(registry), str(tmp_path))
    assert [s.slug for s in specs] == ["alpha"]
    assert specs[0].path == str(tmp_path / "alpha")


def test_011_a_registry_without_the_function_is_reported(tmp_path):
    registry = tmp_path / "projects.py"
    registry.write_text("X = 1\n", encoding="utf8")
    with pytest.raises(StrictDocException, match="create_projects"):
        load_registry(str(registry))
    with pytest.raises(StrictDocException, match="not found"):
        load_registry(str(tmp_path / "none.py"))


def test_012_each_project_gets_its_own_output_audit_and_roles(
    tmp_path, monkeypatch
):
    # A single-project deployment sets these; a registry project ignores them.
    monkeypatch.setenv("STRICTDOC_ROLES", json.dumps({"reader": ["global"]}))
    alpha = _spec(tmp_path, "alpha")
    beta = _spec(tmp_path, "beta", project_path="Demo/beta")
    out = tmp_path / "out"
    config_a = build_project_config(
        alpha, output_root=str(out), audit_root=None
    )
    config_b = build_project_config(
        beta,
        output_root=str(out),
        audit_root=str(tmp_path / "audit"),
    )
    assert config_a.output_dir == str(out / "alpha")
    assert config_b.output_dir == str(out / "beta")
    assert config_a.get_path_to_cache_dir() != config_b.get_path_to_cache_dir()
    assert config_a.audit_dir == str(out / "alpha")
    assert config_b.audit_dir == str(tmp_path / "audit" / "beta")
    assert config_a.roles == {
        role_: [group_] for role_, group_ in get_project_groups("alpha").items()
    }
    assert config_b.roles["author"] == ["/strictdoc/Demo/beta/authors"]
    assert config_a.project_title == "Alpha"
    # The environment of the process is as it was.
    assert os.environ["STRICTDOC_ROLES"] == json.dumps({"reader": ["global"]})


def test_013_an_archived_project_is_read_only_for_everybody(tmp_path):
    spec = _spec(tmp_path, "alpha", archived=True)
    configs: List[Any] = []

    def create_app(project_config: Any) -> MagicMock:
        configs.append(project_config)
        return MagicMock()

    manager = ProjectManager(
        create_app=create_app,
        store=ProjectStore(str(tmp_path / "projects.json")),
        specs=[spec],
        output_root=str(tmp_path / "o"),
        audit_root=None,
        data_root=None,
        proxy=True,
    )
    manager.build(spec)
    group_role = configs[0].group_role
    assert group_role(["/strictdoc/alpha/admins"]) == "reader"
    assert group_role(["/strictdoc/_platform/admins"]) == "reader"
    assert group_role(["/strictdoc/beta/admins"]) is None
    assert configs[0].members_admin is not None


def test_014_behind_a_proxy_a_project_needs_no_roles_option(tmp_path):
    spec = _spec(tmp_path, "alpha")
    assert spec.roles == {}
    config = build_project_config(
        spec, output_root=str(tmp_path / "o"), audit_root=None
    )
    assert config.roles["administrator"] == ["/strictdoc/alpha/admins"]


@pytest.mark.parametrize(
    "project_path", ["", "/", " / ", "a/../b", "..", "_platform/x", "_Platform"]
)
def test_015_a_bad_project_path_is_refused(tmp_path, project_path):
    spec = _spec(tmp_path, "alpha", project_path=project_path)
    with pytest.raises(StrictDocException, match="Project 'alpha'"):
        validate_specs([spec])


def test_016_the_project_path_defaults_to_the_slug(tmp_path):
    assert _spec(tmp_path, "alpha").group_path() == "alpha"
    spec = _spec(tmp_path, "beta", project_path="Demo/beta")
    assert spec.group_path() == "Demo/beta"
    validate_specs([spec])


def test_017_the_warning_names_the_clean_project_path(tmp_path, capsys):
    _folder(tmp_path, "alpha")
    registry = tmp_path / "projects.py"
    registry.write_text(
        "from strictdoc.features.projects.registry import ProjectSpec\n"
        "def create_projects():\n"
        "    return [ProjectSpec(slug='alpha', title='A', path='alpha',\n"
        "                        roles={'reader': ['x']},\n"
        "                        project_path=' /Demo/alpha/ ')]\n",
        encoding="utf8",
    )
    load_registry(str(registry), str(tmp_path))
    assert "the groups /strictdoc/Demo/alpha/{readers," in (
        capsys.readouterr().err
    )


@pytest.mark.parametrize("path_of_beta", ["alpha", "Alpha", " /ALPHA/ "])
def test_018_two_projects_cannot_share_their_group_path(tmp_path, path_of_beta):
    first = _spec(tmp_path, "alpha")
    second = _spec(tmp_path, "beta", project_path=path_of_beta)
    with pytest.raises(StrictDocException) as error:
        validate_specs([first, second])
    message = str(error.value)
    assert "'alpha'" in message
    assert "'beta'" in message
    assert "group path" in message


def test_019_projects_with_different_group_paths_are_accepted(tmp_path):
    first = _spec(tmp_path, "alpha", project_path="Demo/a")
    second = _spec(tmp_path, "beta", project_path="Demo/b")
    validate_specs([first, second])


@pytest.mark.parametrize("path_of_beta", ["alpha", "Alpha", " /ALPHA/ "])
def test_020_a_new_portal_project_cannot_share_the_group_path_of_a_project(
    tmp_path, path_of_beta
):
    data_root = tmp_path / "data"
    data_root.mkdir()
    beta = _spec(tmp_path, "beta", project_path=path_of_beta)
    manager = ProjectManager(
        create_app=MagicMock(),
        store=ProjectStore(str(tmp_path / "projects.json")),
        specs=[beta],
        output_root=str(tmp_path / "o"),
        audit_root=None,
        data_root=str(data_root),
        proxy=True,
    )
    # A project of the portal takes its slug as its group path.
    assert manager.validate_new("gamma", "Gamma") == "Gamma"
    try:
        i18n.set_language("en")
        with pytest.raises(StrictDocException) as error:
            manager.validate_new("alpha", "Alpha")
        assert str(error.value) == (
            "The project 'beta' already uses the group path 'alpha': a new "
            "project would share its groups."
        )
        i18n.set_language("fr")
        with pytest.raises(StrictDocException) as error:
            manager.validate_new("alpha", "Alpha")
        assert str(error.value) == (
            "Le projet 'beta' utilise déjà le chemin de groupes 'alpha' : un "
            "nouveau projet partagerait ses groupes."
        )
    finally:
        i18n.set_language(i18n.DEFAULT_LANGUAGE)
    # Another project of the portal has the group path of its slug.
    manager.specs["delta"] = manager.spec_for_dynamic("delta", "Delta")
    with pytest.raises(StrictDocException, match="already exists"):
        manager.validate_new("delta", "Delta")


def test_021_a_stored_project_with_the_group_path_of_a_project_is_not_loaded(
    tmp_path, capsys
):
    data_root = tmp_path / "data"
    data_root.mkdir()
    for slug_ in ("alpha", "gamma"):
        _folder(data_root, slug_)
    store = ProjectStore(str(tmp_path / "projects.json"))
    for slug_ in ("alpha", "gamma"):
        store.add_project(slug_, slug_.title(), "jdoe", "2026-12-01T10:00:00")
    # The project of the registry has the group path "alpha".
    beta = _spec(tmp_path, "beta", project_path="Alpha")
    built: List[str] = []

    def create_app(project_config: Any) -> MagicMock:
        built.append(project_config.project_title)
        return MagicMock()

    manager = ProjectManager(
        create_app=create_app,
        store=store,
        specs=[beta],
        output_root=str(tmp_path / "o"),
        audit_root=None,
        data_root=str(data_root),
        proxy=True,
    )

    manager.load_stored_projects()

    assert built == ["Gamma"]
    assert sorted(manager.specs) == ["beta", "gamma"]
    error = capsys.readouterr().err
    assert "project alpha is not loaded" in error
    assert "group path 'alpha'" in error
    assert "of the project beta" in error
