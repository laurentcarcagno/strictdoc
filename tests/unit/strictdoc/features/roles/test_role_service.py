import re
from pathlib import Path
from typing import List, Optional

import pytest

import strictdoc.features.roles
from strictdoc.backend.sdoc.models.document import SDocDocument
from strictdoc.features.reviewers.reviewers import can_comment, set_metadata
from strictdoc.features.roles.role_service import (
    ACTION_COMMIT,
    ACTION_EDIT,
    ACTION_PUBLISH,
    ACTION_RESOLVE,
    ACTION_SEND,
    ACTION_UPDATE,
    PROJECT_ACTION_ROLES,
    GroupRoleService,
    RoleService,
    can_do_action,
    can_publish_document,
    document_owners,
    get_action_role,
    get_configured_role,
    get_document_role,
    get_platform_admins_group,
    get_platform_role,
    get_project_groups,
    get_registry_project_role,
)
from strictdoc.features.roles.roles import (
    ROLE_ADMINISTRATOR,
    ROLE_AUTHOR,
    ROLE_PUBLISHER,
    ROLE_READER,
    ROLE_REVIEWER,
    ROLES,
    role_allows,
)

P = "Demonstration/isis-demo"
G = "/strictdoc/Demonstration/isis-demo"


def _document() -> SDocDocument:
    return SDocDocument(
        mid=None,
        title="D",
        config=None,
        view=None,
        grammar=None,
        section_contents=[],
    )


def _document_with_people() -> SDocDocument:
    document = _document()
    set_metadata(document, "REVIEWERS", "carol")
    set_metadata(document, "OWNERS", "eric, Fay")
    return document


def test_001_the_five_roles_are_ordered():
    assert ROLES == (
        "reader",
        "reviewer",
        "author",
        "publisher",
        "administrator",
    )
    assert role_allows("publisher", "author")
    assert role_allows("administrator", "publisher")
    assert not role_allows("author", "publisher")


@pytest.mark.parametrize(
    "groups, expected, project_path",
    [
        ([], None, P),
        ([G + "/readers"], "reader", P),
        ([G + "/reviewers"], "reviewer", P),
        ([G + "/authors"], "author", P),
        ([G + "/publishers"], "publisher", P),
        ([G + "/admins"], "administrator", P),
        ([G + "/readers", G + "/publishers"], "publisher", P),
        ([G + "/authors", "/infra-admins", "/kb-isis"], "author", P),
        (["/infra-admins", "/kb-isis"], None, P),
        (["/strictdoc/Demonstration/autre/admins"], None, P),
        (["strictdoc/Demonstration/isis-demo/authors"], None, P),
        (["/other/Demonstration/isis-demo/authors"], None, P),
        ([G + "/owners"], None, P),
        ([G], None, P),
        (["/strictdoc/authors"], None, P),
        (["/strictdoc/Demonstration/isis-demo/sub/authors"], None, P),
        (["/strictdoc/_platform/admins"], "administrator", P),
        (["/strictdoc/_platform/readers"], None, P),
        (["/strictdoc/Demonstration/isis-demo-2/admins"], None, P),
        (["/strictdoc/Demonstration/admins"], None, P),
        (["/strictdoc/Demonstration/isis-demo/admins"], None, "Demonstration"),
        (["/strictdoc/Demonstration/isis-demo/admins"], None, P + "-2"),
        (["/strictdoc/_Platform/admins"], None, "_Platform"),
        (["/strictdoc/_PLATFORM/x/admins"], None, "_platform/x"),
        (["/strictdoc/_platform/x/admins"], None, "_platform/x"),
    ],
)
def test_002_the_groups_of_a_project_give_its_role(
    groups: List[str], expected: Optional[str], project_path: str
):
    service = GroupRoleService()
    assert service.get_project_role(groups, project_path) == expected


def test_003_the_path_of_the_project_is_compared_without_slashes_and_case():
    service = GroupRoleService()
    groups = [G + "/authors"]
    assert service.get_project_role(groups, "/Demonstration/isis-demo/") == (
        "author"
    )
    assert service.get_project_role(groups, "demonstration/ISIS-demo") == (
        "author"
    )
    assert service.get_project_role(groups, "") is None


def test_004_the_projects_of_the_user_are_the_ones_its_groups_name():
    groups = [
        G + "/readers",
        G + "/authors",
        "/strictdoc/B/admins",
        "/strictdoc/_platform/admins",
        "/kb-isis",
    ]
    assert GroupRoleService().get_project_paths(groups) == [
        "B",
        "Demonstration/isis-demo",
    ]


def test_005_the_platform_administrators():
    service = GroupRoleService()
    assert service.is_platform_administrator(["/strictdoc/_platform/admins"])
    assert not service.is_platform_administrator(
        ["/strictdoc/_platform/readers"]
    )
    assert not service.is_platform_administrator([G + "/admins"])
    assert not service.is_platform_administrator([])


def test_006_another_root():
    groups = ["/sdoc-test/Demonstration/isis-demo/authors"]
    for root_ in ("/sdoc-test", "/sdoc-test/"):
        service = GroupRoleService(root=root_)
        assert service.get_project_role(groups, P) == "author"
        assert service.get_project_role([G + "/authors"], P) is None


def test_007_the_service_follows_the_protocol():
    service: RoleService = GroupRoleService()
    groups = [G + "/authors", "/strictdoc/_platform/admins"]
    assert service.get_project_role(groups, P) == "administrator"
    assert service.get_project_paths(groups) == [P]
    assert service.is_platform_administrator(groups)


def test_008_the_owners_live_in_the_metadata_of_the_document():
    document = _document()
    assert document_owners(document) == []
    set_metadata(document, "OWNERS", "Eric, fay")
    assert document_owners(document) == ["eric", "fay"]


@pytest.mark.parametrize(
    "project_role, user, expected",
    [
        (None, "carol", None),
        (None, "eric", None),
        ("reader", "carol", "reviewer"),
        ("reader", "dan", "reader"),
        ("reader", "eric", "reader"),
        ("reviewer", "eric", "reviewer"),
        ("author", "eric", "publisher"),
        ("author", " FAY ", "publisher"),
        ("author", "dan", "author"),
        ("author", "carol", "author"),
        ("publisher", "dan", "publisher"),
        ("administrator", "eric", "administrator"),
    ],
)
def test_009_the_role_on_a_document(
    project_role: Optional[str], user: str, expected: Optional[str]
):
    document = _document_with_people()
    assert get_document_role(project_role, user, document) == expected


@pytest.mark.parametrize(
    "project_role, user, expected",
    [
        ("author", "eric", True),
        ("publisher", "dan", True),
        ("administrator", "dan", True),
        ("author", "dan", False),
        ("reviewer", "eric", False),
        (None, "eric", False),
    ],
)
def test_010_who_publishes_a_document(
    project_role: Optional[str], user: str, expected: bool
):
    document = _document_with_people()
    assert can_publish_document(project_role, user, document) is expected


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("user", ["carol", "dan", "eric"])
def test_011_the_document_role_agrees_with_can_comment(role: str, user: str):
    document = _document_with_people()
    assert can_comment(role, user, document) == role_allows(
        get_document_role(role, user, document), ROLE_REVIEWER
    )


def test_012_the_page_script_orders_the_roles_like_the_server():
    script = (
        Path(strictdoc.features.roles.__file__).parent
        / "assets"
        / "roles"
        / "role_gating.js"
    ).read_text(encoding="utf8")
    match = re.search(r"const RANK = \{([^}]*)\};", script)
    assert match is not None
    pairs = re.findall(r"(\w+):\s*(\d+)", match.group(1))
    ranks = {name_: int(rank_) for name_, rank_ in pairs}
    assert sorted(ranks, key=lambda name_: ranks[name_]) == list(ROLES)
    assert sorted(ranks.values()) == list(range(len(ROLES)))
    assert script.count("publisher: sdocT(") == 2


def test_013_the_lowest_role_of_each_action_of_a_project() -> None:
    assert PROJECT_ACTION_ROLES == {
        ACTION_UPDATE: ROLE_READER,
        ACTION_COMMIT: ROLE_READER,
        ACTION_SEND: ROLE_READER,
        ACTION_RESOLVE: ROLE_AUTHOR,
        ACTION_PUBLISH: ROLE_PUBLISHER,
        ACTION_EDIT: ROLE_AUTHOR,
    }
    for action_, role_ in PROJECT_ACTION_ROLES.items():
        assert get_action_role(action_) == role_
        assert can_do_action(role_, action_)
    assert not can_do_action(ROLE_AUTHOR, ACTION_PUBLISH)
    assert can_do_action(ROLE_READER, ACTION_SEND)
    assert can_do_action(ROLE_REVIEWER, ACTION_COMMIT)
    assert not can_do_action(ROLE_REVIEWER, ACTION_EDIT)
    with pytest.raises(KeyError):
        get_action_role("delete")


def test_014_the_groups_of_each_role_of_a_project() -> None:
    assert get_project_groups("isis") == {
        "reader": "/strictdoc/isis/readers",
        "reviewer": "/strictdoc/isis/reviewers",
        "author": "/strictdoc/isis/authors",
        "publisher": "/strictdoc/isis/publishers",
        "administrator": "/strictdoc/isis/admins",
    }
    # The path is cleaned like the one of a role lookup.
    assert get_project_groups(" /Demonstration/isis-demo/ ") == (
        get_project_groups("Demonstration/isis-demo")
    )
    assert get_project_groups("isis", root="/other/")["author"] == (
        "/other/isis/authors"
    )
    assert get_platform_admins_group() == "/strictdoc/_platform/admins"
    assert get_platform_admins_group("/other/") == "/other/_platform/admins"


@pytest.mark.parametrize(
    ("groups", "archived", "expected"),
    [
        ([], False, None),
        (["/strictdoc/isis/readers"], False, "reader"),
        (
            ["/strictdoc/isis/authors", "/strictdoc/isis/readers"],
            False,
            "author",
        ),
        (["/strictdoc/isis/publishers"], False, "publisher"),
        (["/strictdoc/isis/admins"], False, "administrator"),
        (["/strictdoc/_platform/admins"], False, "administrator"),
        (["/strictdoc/isis/admins"], True, "reader"),
        (["/strictdoc/_platform/admins"], True, "reader"),
        (["/strictdoc/other/admins"], True, None),
        # The short names of the groups give no role.
        (
            ["strictdoc-admins", "/strictdoc-admins", "isis-readers"],
            False,
            None,
        ),
        (["/strictdoc/ISIS/readers"], False, "reader"),
    ],
)
def test_015_the_role_in_a_project_of_the_web_server(
    groups: List[str], archived: bool, expected: Optional[str]
) -> None:
    assert get_registry_project_role(groups, "isis", archived) == expected


def test_016_the_platform_role() -> None:
    assert get_platform_role(["/strictdoc/_platform/admins"]) == (
        ROLE_ADMINISTRATOR
    )
    assert get_platform_role(["/strictdoc/isis/admins"]) is None
    assert get_platform_role(["strictdoc-admins", "/infra-admins"]) is None
    assert get_platform_role([]) is None


def test_017_a_server_with_one_project_reads_its_roles_option() -> None:
    roles = {"administrator": ["strictdoc-admins"], "reader": ["readers"]}
    assert get_configured_role(["readers"], roles) == "reader"
    assert get_configured_role(["readers", "strictdoc-admins"], roles) == (
        "administrator"
    )
    assert get_configured_role(["/strictdoc/isis/admins"], roles) is None
    assert get_configured_role(["readers"], {}) is None


@pytest.mark.parametrize(
    "project_role, user",
    [
        ("administrator", "dan"),
        ("publisher", "dan"),
        ("author", "eric"),
    ],
)
def test_018_an_autogenerated_document_is_never_published(
    project_role: str, user: str
) -> None:
    document = _document_with_people()
    assert can_publish_document(project_role, user, document) is True
    document.autogen = True
    assert can_publish_document(project_role, user, document) is False
