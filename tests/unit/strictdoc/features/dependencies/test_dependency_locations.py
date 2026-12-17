import os
import re

import pytest

from strictdoc.features.dependencies.dependency_file import (
    Dependency,
    DependencyError,
)
from strictdoc.features.dependencies.locations import (
    get_edition_path,
    get_mirror_path,
    get_upstream_url,
)

ROOT = "HERMES/DOCUMENTATION/PROJETS"


def test_101_the_upstream_url_uses_the_configured_server_only():
    assert (
        get_upstream_url("https://gitlab.example/", ROOT, "Sat/ISIS")
        == "https://gitlab.example/HERMES/DOCUMENTATION/PROJETS/Sat/ISIS.git"
    )
    assert (
        get_upstream_url("https://h:8443/gitlab", "/" + ROOT + "/", "Sat/ISIS")
        == "https://h:8443/gitlab/HERMES/DOCUMENTATION/PROJETS/Sat/ISIS.git"
    )
    assert (
        get_upstream_url("http://h", "", "Sat/ISIS") == "http://h/Sat/ISIS.git"
    )


@pytest.mark.parametrize(
    "server_url",
    [
        "ftp://h",
        "file:///etc",
        "https://user:secret@h",
        "https://secret@h",
        "https://h/?q=1",
        "https://h/#f",
        "https://h/?",
        "gitlab.example",
        "",
        "https://h:99999999",
        "https://h/a b",
        "https://h/../x",
        "https://h h",
        "https://h\\x",
        "https://:443",
    ],
)
def test_102_bad_server_addresses_are_refused_without_being_repeated(
    server_url,
):
    with pytest.raises(DependencyError) as error:
        get_upstream_url(server_url, ROOT, "Sat/ISIS")

    assert error.value.code == "server_url"
    assert "secret" not in error.value.message
    assert "secret" not in str(error.value.parameters)


def test_103_a_bad_root_or_project_is_refused():
    for root_ in ("../x", "a//b", "a/./b", "a b"):
        with pytest.raises(DependencyError) as error:
            get_upstream_url("https://h", root_, "Sat/ISIS")
        assert error.value.code == "projects_root", root_
    with pytest.raises(DependencyError) as error:
        get_upstream_url("https://h", ROOT, "../x", number=4)
    assert error.value.code == "project"
    assert error.value.parameters["number"] == "4"


def test_104_cache_paths_stay_in_the_cache_and_hold_no_name_from_the_file(
    tmp_path,
):
    cache_root = str(tmp_path / "cache")
    first = Dependency("SYS", "Sat/ISIS", "SYS-SPEC", "B1")
    second = Dependency("SYS", "Sat/ISIS", "SYS-SPEC", "B2")
    same_project = Dependency("OTH", "sat/isis", "SYS-SPEC", "B1")

    mirror = get_mirror_path(cache_root, "Sat/ISIS")
    edition = get_edition_path(cache_root, first)

    prefix = os.path.join(cache_root, "dependencies") + os.sep
    assert mirror.startswith(prefix)
    assert edition.startswith(prefix)
    assert re.fullmatch(r"[0-9a-f]{24}\.git", os.path.basename(mirror))
    assert re.fullmatch(r"[0-9a-f]{24}", os.path.basename(edition))
    for text_ in ("Sat", "ISIS", "SYS-SPEC", "B1", "isis"):
        assert text_ not in mirror[len(cache_root) :]
        assert text_ not in edition[len(cache_root) :]
    assert get_mirror_path(cache_root, "sat/isis") == mirror
    assert get_edition_path(cache_root, same_project) == edition
    assert get_edition_path(cache_root, second) != edition
    assert not os.path.exists(cache_root)
