"""
A project of the registry gives the same roles with the Keycloak groups of its
path as it gave with the flat groups of its option roles.

OLD_ROLES copies the roles of the registry that is deployed
(~/strictdoc-projects/projects.py, project isis). OLD_PLATFORM is the set of
the groups that were administrators of every project, so platform
administrators (the default of STRICTDOC_PLATFORM_ADMINS, which deploy.sh does
not set). MIGRATION is the table of the migration: the group of today and the
groups that get its members.
"""

import re
from pathlib import Path
from typing import Dict, List, Optional

import pytest

from strictdoc.features.projects.app import create_projects_app
from strictdoc.features.projects.dispatcher import ProjectDispatcher
from strictdoc.features.projects.registry import ProjectSpec
from strictdoc.features.roles.roles import resolve_role
from strictdoc.server.app import create_app
from tests.support.projects_fixture import (
    PLATFORM_ADMINS,
    ROOT,
    as_user,
    client_for,
    group,
    project_document,
)

OLD_ROLES = {
    "administrator": ["strictdoc-admins", "infra-admins"],
    "author": ["strictdoc-authors"],
    "reader": ["strictdoc-readers"],
    "reviewer": ["strictdoc-reviewers"],
}
OLD_PLATFORM = {"strictdoc-admins", "infra-admins"}
MIGRATION = {
    "strictdoc-readers": [group("isis", "readers")],
    "strictdoc-reviewers": [group("isis", "reviewers")],
    "strictdoc-authors": [group("isis", "authors")],
    "strictdoc-admins": [PLATFORM_ADMINS],
    "infra-admins": [PLATFORM_ADMINS],
}
ISIS_DOCUMENT = "c" * 32
ISIS_REQUIREMENT = "c1" * 16


def _new_groups(old_groups: List[str]) -> List[str]:
    """The groups that the same person has after the migration."""
    new: List[str] = []
    for old_ in old_groups:
        # A group that is not in the table keeps its name, as a root group.
        new.extend(MIGRATION.get(old_, ["/" + old_]))
    return new


def _dispatcher(
    root: Path, monkeypatch: pytest.MonkeyPatch, spec_kwargs: Dict[str, object]
) -> ProjectDispatcher:
    monkeypatch.setenv("STRICTDOC_AUTH_MODE", "proxy")
    monkeypatch.setenv("STRICTDOC_TRUSTED_PROXIES", "10.89.2.0/24")
    folder = root / "data" / str(spec_kwargs["slug"])
    folder.mkdir(parents=True)
    (folder / "isis_doc.sdoc").write_text(
        project_document(
            "Isis spec", ISIS_DOCUMENT, ISIS_REQUIREMENT, "ISIS-1"
        ),
        encoding="utf8",
    )
    return create_projects_app(
        create_app=create_app,
        specs=[ProjectSpec(title="ISIS", path=str(folder), **spec_kwargs)],  # type: ignore[arg-type]
        root_host=ROOT,
        output_root=str(root / "output"),
        audit_root=str(root / "audit"),
        data_root=str(root / "data"),
    )


def _isis(root: Path, monkeypatch: pytest.MonkeyPatch) -> ProjectDispatcher:
    # The option roles stays in the registry, as in the deployed one.
    return _dispatcher(root, monkeypatch, {"slug": "isis", "roles": OLD_ROLES})


def _role_in_project(
    dispatcher: ProjectDispatcher, slug: str, groups: List[str]
) -> Optional[str]:
    client = client_for(dispatcher, f"{slug}.{ROOT}")
    response = client.get("/whoami", headers=as_user(*groups, user="pat"))
    if response.status_code == 403:
        return None
    assert response.status_code == 200
    role: str = response.json()["role"]
    return role


@pytest.mark.parametrize(
    "old_groups",
    [
        [],
        ["strictdoc-admins"],
        ["infra-admins"],
        ["strictdoc-authors"],
        ["strictdoc-readers"],
        ["strictdoc-reviewers"],
        ["kb-isis"],
        ["strictdoc-readers", "strictdoc-authors"],
        ["infra-admins", "strictdoc-readers"],
    ],
)
def test_001_a_registry_project_gives_the_same_roles_with_the_new_groups(
    tmp_path, monkeypatch, old_groups
):
    expected = resolve_role(old_groups, OLD_ROLES)
    new_groups = _new_groups(old_groups)
    dispatcher = _isis(tmp_path, monkeypatch)

    assert _role_in_project(dispatcher, "isis", new_groups) == expected

    portal = client_for(dispatcher, ROOT)
    page = portal.get("/_projects", headers=as_user(*new_groups, user="pat"))
    assert page.status_code == 200
    listed = re.findall(r'data-slug="([^"]+)"', page.text)
    assert (listed == ["isis"]) is (expected is not None)
    assert ("portal-create" in page.text) is any(
        old_ in OLD_PLATFORM for old_ in old_groups
    )


@pytest.mark.parametrize(
    "flat_groups",
    [
        ["strictdoc-admins", "infra-admins"],
        ["/strictdoc-admins", "/infra-admins", "/strictdoc-authors"],
        ["strictdoc-authors", "strictdoc-readers", "isis-admins"],
        ["/isis/admins"],
    ],
)
def test_002_flat_group_names_give_no_role(tmp_path, monkeypatch, flat_groups):
    dispatcher = _isis(tmp_path, monkeypatch)
    assert _role_in_project(dispatcher, "isis", flat_groups) is None
    portal = client_for(dispatcher, ROOT)
    page = portal.get("/_projects", headers=as_user(*flat_groups, user="pat"))
    assert page.status_code == 200
    assert 'data-slug="' not in page.text
    assert "portal-create" not in page.text


def test_003_the_project_path_names_the_groups(tmp_path, monkeypatch):
    dispatcher = _dispatcher(
        tmp_path,
        monkeypatch,
        {"slug": "isis", "project_path": "Demonstration/isis-demo"},
    )
    path_group = "/strictdoc/Demonstration/isis-demo/authors"
    assert _role_in_project(dispatcher, "isis", [path_group]) == "author"
    # The role service compares the path without regard to the case.
    lower = "/strictdoc/demonstration/ISIS-DEMO/authors"
    assert _role_in_project(dispatcher, "isis", [lower]) == "author"
    # The groups of the slug are not the groups of this project.
    assert _role_in_project(dispatcher, "isis", [group("isis", "authors")]) is (
        None
    )
    assert _role_in_project(dispatcher, "isis", [PLATFORM_ADMINS]) == (
        "administrator"
    )
    # The members page names the groups of the path.
    isis = client_for(dispatcher, f"isis.{ROOT}")
    page = isis.get(
        "/members", headers=as_user(PLATFORM_ADMINS, user="pat")
    ).text
    assert "/strictdoc/Demonstration/isis-demo/readers" in page
    assert "/strictdoc/isis/" not in page
