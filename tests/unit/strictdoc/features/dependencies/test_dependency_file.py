import json
import os
from typing import Any, Dict, List, Optional

import pytest

from strictdoc.core.project_config import ProjectConfigLoader
from strictdoc.features.dependencies import dependency_file
from strictdoc.features.dependencies.dependency_file import (
    DEPENDENCIES_FILE_NAME,
    Dependency,
    DependencyError,
    DependencyFile,
    DependencyFileError,
    check_alias,
    check_document,
    check_edition,
    check_project,
    get_dependencies_path,
    get_shown_value,
    load_dependencies,
    parse_dependencies,
    save_dependencies,
    split_qualified_uid,
)
from strictdoc.features.i18n import i18n

PLATFORM: Dict[str, str] = {
    "alias": "PLT",
    "project": "Satellites/Platform",
    "document": "PLT-SRS",
    "edition": "A",
}
SYSTEM: Dict[str, str] = {
    "alias": "SYS",
    "project": "Satellites/ISIS-SYS",
    "document": "SYS-SPEC",
    "edition": "B1",
}


def test_001_a_valid_file_gives_its_dependencies_sorted_by_alias(tmp_path):
    path = tmp_path / DEPENDENCIES_FILE_NAME
    # A Windows editor may add a byte order mark.
    path.write_text("\ufeff" + _text([SYSTEM, PLATFORM]), encoding="utf-8")

    load = load_dependencies(str(tmp_path))

    assert load.exists
    assert load.is_valid
    assert load.path == get_dependencies_path(str(tmp_path))
    assert load.errors == ()
    assert load.dependencies.aliases() == ("PLT", "SYS")
    assert load.dependencies.find("SYS") == Dependency(**SYSTEM)
    assert load.dependencies.find("XYZ") is None


def test_002_an_absent_file_gives_no_dependency_and_no_error(tmp_path):
    load = load_dependencies(str(tmp_path))

    assert not load.exists
    assert load.is_valid
    assert load.dependencies.dependencies == ()
    assert load.errors == ()


@pytest.mark.parametrize(
    "entry",
    [
        {k_: v_ for k_, v_ in PLATFORM.items() if k_ != "alias"},
        dict(PLATFORM, url="https://evil.example/x.git"),
        dict(PLATFORM, path="/etc"),
        dict(PLATFORM, edition=1),
        "PLT",
        # The four keys, but not an object.
        ["alias", "project", "document", "edition"],
    ],
)
def test_003_every_entry_key_is_required_and_no_other_key_is_accepted(entry):
    assert _codes(_text([entry])) == ["entry_keys"]


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("[]", "structure"),
        (
            json.dumps({"version": 1, "dependencies": [], "server": "x"}),
            "structure",
        ),
        (json.dumps({"version": 1}), "structure"),
        ('{"version": 2, "dependencies": []}', "version"),
        ('{"version": true, "dependencies": []}', "version"),
        ('{"version": 1.0, "dependencies": []}', "version"),
        ('{"version": "1", "dependencies": []}', "version"),
        (json.dumps({"version": 1, "dependencies": {}}), "list"),
    ],
)
def test_004_the_top_level_needs_format_1_and_a_list(text, code):
    assert _codes(text) == [code]


def test_005_aliases():
    for alias_ in ("SYS", "A", "PLT_2", "A" * 16):
        assert check_alias(alias_, 1) is None, alias_
    for alias_ in ("sys", "1SYS", "SYS:", "S-Y", "A" * 17, "", "../X", "A\n"):
        error = check_alias(alias_, 3)
        assert error is not None, alias_
        assert error.code == "alias"
        assert error.parameters["number"] == "3"


def test_006_project_paths():
    accepted = ["ISIS", "Satellites/ISIS-SYS", "a/b/c/d/e"]
    for project_ in accepted:
        assert check_project(project_, 1) is None, project_
    refused = [
        "../x",
        "/abs",
        "a/",
        "a//b",
        "a/./b",
        "a/b/c/d/e/f",
        "https://evil.example/x",
        "a\\b",
        "x.git",
        "-x",
        "",
        "a\n",
    ]
    for project_ in refused:
        error = check_project(project_, 1)
        assert error is not None, project_
        assert error.code == "project", project_
    error = check_project("Sat/Readers", 1)
    assert error is not None
    assert error.code == "project_reserved"


def test_007_document_uids():
    for document_ in ("HERMES-SRS", "SRS.1"):
        assert check_document(document_, 1) is None, document_
    error = check_document("", 1)
    assert error is not None
    assert error.code == "document_missing"
    refused = ["A/B", "..x", "X.lock", "-rf", "É", "A" * 129]
    for document_ in refused:
        error = check_document(document_, 1)
        assert error is not None, document_
        assert error.code == "document", document_
    assert check_document("A" * 128, 1) is None


def test_008_editions():
    for edition_ in ("A1", "A", "B1", "ZA1", "ZZA"):
        assert check_edition(edition_, 1) is None, edition_
    refused = ["a1", "A0", "1", "B/1", "HEAD", "", "A" * 17, "A1\n"]
    # Letters and digits that the pattern of the tags accepts: only the
    # length refuses the second.
    assert check_edition("A" + "1" * 15, 1) is None
    refused.append("A" + "1" * 16)
    for edition_ in refused:
        error = check_edition(edition_, 1)
        assert error is not None, edition_
        assert error.code == "edition", edition_


def test_009_duplicate_aliases_and_documents_are_refused():
    assert _codes(_text([PLATFORM, _entry(document="OTHER")])) == [
        "duplicate_alias"
    ]
    same_document = [
        _entry(alias="ONE", project="Sat/ISIS"),
        _entry(alias="TWO", project="sat/isis"),
    ]
    assert _codes(_text(same_document)) == ["duplicate_document"]


def test_010_the_own_project_is_refused():
    text = _text([_entry(project="sat/isis")])

    assert _codes(text, own_project="Sat/ISIS") == ["own_project"]
    assert parse_dependencies(text).aliases() == ("PLT",)


def test_011_all_entry_errors_are_listed_and_no_dependency_is_used(tmp_path):
    entries = [
        _entry(alias="bad"),
        SYSTEM,
        _entry(alias="OTH", document="OTHER", edition="x"),
    ]
    text = _text(entries)
    with pytest.raises(DependencyFileError) as error:
        parse_dependencies(text)
    assert [error_.code for error_ in error.value.errors] == [
        "alias",
        "edition",
    ]
    assert [error_.parameters["number"] for error_ in error.value.errors] == [
        "1",
        "3",
    ]
    (tmp_path / DEPENDENCIES_FILE_NAME).write_text(text, encoding="utf-8")

    load = load_dependencies(str(tmp_path))

    assert load.exists
    assert not load.is_valid
    assert load.dependencies.dependencies == ()
    assert len(load.errors) == 2


def test_012_invalid_json_conflict_markers_and_repeated_keys(tmp_path):
    path = tmp_path / DEPENDENCIES_FILE_NAME
    path.write_text(
        '{\n  "version": 1,\n<<<<<<< HEAD\n  "dependencies": []\n}\n',
        encoding="utf-8",
    )
    load = load_dependencies(str(tmp_path))
    assert [error_.code for error_ in load.errors] == ["json"]
    assert load.errors[0].parameters["line"] == "3"
    assert load.dependencies.dependencies == ()

    path.write_text(
        '{"version": 1, "dependencies": [{"alias": "A", "alias": "B", '
        '"project": "p", "document": "D", "edition": "A"}]}',
        encoding="utf-8",
    )
    load = load_dependencies(str(tmp_path))
    assert [error_.code for error_ in load.errors] == ["duplicate_key"]

    path.write_bytes(b'{"version": 1, "dependencies": [] \xff}')
    load = load_dependencies(str(tmp_path))
    assert [error_.code for error_ in load.errors] == ["unreadable"]

    path.write_text('{"version": NaN, "dependencies": []}', encoding="utf-8")
    assert [
        error_.code for error_ in load_dependencies(str(tmp_path)).errors
    ] == ["json"]

    path.write_text("[" * 50000, encoding="utf-8")
    assert [
        error_.code for error_ in load_dependencies(str(tmp_path)).errors
    ] == ["json"]


def test_013_a_link_or_a_folder_is_not_read(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    outside = tmp_path / "outside.json"
    outside.write_text(_text([PLATFORM]), encoding="utf-8")
    inside = project / "other.json"
    inside.write_text(_text([PLATFORM]), encoding="utf-8")
    link = project / DEPENDENCIES_FILE_NAME
    try:
        os.symlink(outside, link)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links are not available")

    for target_ in (outside, inside):
        if link.is_symlink():
            link.unlink()
        os.symlink(target_, link)
        load = load_dependencies(str(project))
        assert load.exists
        assert [error_.code for error_ in load.errors] == ["not_a_file"]
        assert load.dependencies.dependencies == ()

    link.unlink()
    link.mkdir()
    load = load_dependencies(str(project))
    assert [error_.code for error_ in load.errors] == ["not_a_file"]


def test_014_a_file_too_large_or_too_many_dependencies_is_refused(tmp_path):
    path = tmp_path / DEPENDENCIES_FILE_NAME
    path.write_bytes(b" " * 65537)
    load = load_dependencies(str(tmp_path))
    assert [error_.code for error_ in load.errors] == ["too_large"]
    assert load.errors[0].parameters["size"] == "64"

    entries = [
        _entry(alias=f"A{number_}", document=f"D{number_}")
        for number_ in range(101)
    ]
    assert _codes(_text(entries)) == ["list"]
    assert len(parse_dependencies(_text(entries[:100])).dependencies) == 100


def test_015_the_text_is_sorted_one_line_per_dependency_and_reads_back():
    dependency_file_ = parse_dependencies(_text([SYSTEM, PLATFORM]))

    expected = (
        "{\n"
        '  "version": 1,\n'
        '  "dependencies": [\n'
        '    {"alias": "PLT", "project": "Satellites/Platform", '
        '"document": "PLT-SRS", "edition": "A"},\n'
        '    {"alias": "SYS", "project": "Satellites/ISIS-SYS", '
        '"document": "SYS-SPEC", "edition": "B1"}\n'
        "  ]\n"
        "}\n"
    )
    assert dependency_file_.to_text() == expected
    assert parse_dependencies(expected) == dependency_file_
    empty = DependencyFile()
    assert empty.to_text() == ('{\n  "version": 1,\n  "dependencies": []\n}\n')
    assert parse_dependencies(empty.to_text()) == empty


def test_016_save_replaces_the_file_and_leaves_no_temporary_file(tmp_path):
    path = tmp_path / DEPENDENCIES_FILE_NAME
    path.write_text("old", encoding="utf-8")
    dependency_file_ = parse_dependencies(_text([SYSTEM, PLATFORM]))

    saved = save_dependencies(str(tmp_path), dependency_file_)

    assert saved == str(path)
    assert path.read_bytes() == dependency_file_.to_text().encode("utf-8")
    assert os.listdir(tmp_path) == [DEPENDENCIES_FILE_NAME]
    assert load_dependencies(str(tmp_path)).dependencies == dependency_file_

    with pytest.raises(OSError):
        save_dependencies(str(tmp_path / "missing"), dependency_file_)
    assert os.listdir(tmp_path) == [DEPENDENCIES_FILE_NAME]


def test_017_set_edition_changes_one_line():
    before = parse_dependencies(_text([SYSTEM, PLATFORM]))

    after = before.set_edition("SYS", "B2")

    changed = [
        (old_, new_)
        for old_, new_ in zip(
            before.to_text().splitlines(), after.to_text().splitlines()
        )
        if old_ != new_
    ]
    assert len(before.to_text().splitlines()) == len(
        after.to_text().splitlines()
    )
    assert len(changed) == 1
    assert '"edition": "B1"' in changed[0][0]
    assert '"edition": "B2"' in changed[0][1]
    assert after.find("SYS") == Dependency(**dict(SYSTEM, edition="B2"))

    with pytest.raises(DependencyFileError) as error:
        before.set_edition("XYZ", "A1")
    assert [error_.code for error_ in error.value.errors] == ["unknown_alias"]
    with pytest.raises(DependencyFileError) as error:
        before.set_edition("SYS", "b2")
    assert [error_.code for error_ in error.value.errors] == ["edition"]


def test_018_adding_and_removing_a_dependency_revalidate_the_file():
    file_ = DependencyFile()

    file_ = file_.with_dependency(Dependency(**SYSTEM))
    file_ = file_.with_dependency(Dependency(**PLATFORM))
    assert file_.aliases() == ("PLT", "SYS")

    with pytest.raises(DependencyFileError) as error:
        file_.with_dependency(Dependency(**dict(SYSTEM, edition="x")))
    assert [error_.code for error_ in error.value.errors] == [
        "edition",
        "duplicate_alias",
        "duplicate_document",
    ]
    with pytest.raises(DependencyFileError) as error:
        file_.with_dependency(
            Dependency(**dict(PLATFORM, alias="OTH")),
        )
    assert [error_.code for error_ in error.value.errors] == [
        "duplicate_document"
    ]
    with pytest.raises(DependencyFileError) as error:
        DependencyFile().with_dependency(
            Dependency(**SYSTEM), own_project="satellites/isis-sys"
        )
    assert [error_.code for error_ in error.value.errors] == ["own_project"]

    file_ = file_.without_dependency("PLT")
    assert file_.aliases() == ("SYS",)
    with pytest.raises(DependencyFileError) as error:
        file_.without_dependency("PLT")
    assert [error_.code for error_ in error.value.errors] == ["unknown_alias"]


def test_019_qualified_uids():
    dependency = Dependency(**SYSTEM)
    assert dependency.qualify("REQ-001") == "SYS:REQ-001"

    aliases = ("PLT", "SYS")
    assert split_qualified_uid("SYS:REQ-001", aliases) == ("SYS", "REQ-001")
    assert split_qualified_uid("XYZ:REQ-1", aliases) is None
    assert split_qualified_uid("SYS:", aliases) is None
    assert split_qualified_uid("SYS:A:1", aliases) == ("SYS", "A:1")
    assert split_qualified_uid("REQ-001", aliases) is None


def test_020_the_messages_are_in_french():
    try:
        i18n.set_language("fr")
        alias_error = check_alias("sys", 2)
        assert alias_error is not None
        assert alias_error.message == (
            "Dépendance 2 : l'alias sys n'est pas valide : utilisez de 1 à "
            "16 lettres majuscules, chiffres ou tirets bas, en commençant "
            "par une lettre."
        )
        assert str(DependencyError("not_a_file")) == (
            "Le fichier strictdoc_dependencies.json n'est pas un fichier du "
            "dossier du projet : il n'est pas lu."
        )
        i18n.set_language("en")
        assert str(DependencyError("not_a_file")) == (
            "The file strictdoc_dependencies.json is not a file of the "
            "project folder: it is not read."
        )
    finally:
        i18n.set_language(i18n.DEFAULT_LANGUAGE)


def test_021_the_project_opens_with_an_invalid_dependencies_file(tmp_path):
    (tmp_path / DEPENDENCIES_FILE_NAME).write_text(
        "<<<<<<< HEAD\n{}\n=======\n{}\n>>>>>>> branch\n", encoding="utf-8"
    )

    project_config = ProjectConfigLoader.load(str(tmp_path))

    assert project_config.get_project_root_path() == str(tmp_path)
    load = load_dependencies(project_config.get_project_root_path())
    assert not load.is_valid
    assert load.dependencies.dependencies == ()
    assert [error_.code for error_ in load.errors] == ["json"]


def test_022_the_upstream_tag_of_a_dependency():
    assert Dependency(**SYSTEM).tag == "SYS-SPEC/B1"


def test_023_the_copied_rules_match_the_desktop_and_the_roles():
    from strictdoc.features.desktop import project_creation  # noqa: PLC0415
    from strictdoc.features.roles.role_service import (  # noqa: PLC0415
        GROUP_ROLES,
    )

    assert (
        dependency_file.PATH_SEGMENT_PATTERN.pattern
        == project_creation.PATH_SEGMENT_PATTERN.pattern
    )
    assert (
        dependency_file.MAXIMUM_PATH_SEGMENTS
        == project_creation.MAXIMUM_PATH_SEGMENTS
    )
    assert dependency_file.RESERVED_PATH_NAMES == tuple(GROUP_ROLES)


def test_024_an_entry_that_is_not_an_object_is_an_error_not_a_crash(tmp_path):
    entry = ["alias", "project", "document", "edition"]
    (tmp_path / DEPENDENCIES_FILE_NAME).write_text(
        _text([entry]), encoding="utf-8"
    )

    load = load_dependencies(str(tmp_path))

    assert [error_.code for error_ in load.errors] == ["entry_keys"]
    assert load.dependencies.dependencies == ()


def test_025_the_values_in_the_messages_are_short_and_printable():
    assert get_shown_value("A" * 80) == "A" * 80
    assert get_shown_value("A" * 81) == "A" * 79 + "\u2026"
    assert get_shown_value("a\nb\u202ec\x00") == "a?b?c?"

    error = check_alias("a" * 500, 1)

    assert error is not None
    assert error.parameters["alias"] == "a" * 79 + "\u2026"
    error = check_project("a\nb\u202e", 1)
    assert error is not None
    assert error.parameters["project"] == "a?b?"


def test_026_an_invalid_file_is_never_written(tmp_path):
    path = tmp_path / DEPENDENCIES_FILE_NAME
    valid = parse_dependencies(_text([SYSTEM, PLATFORM]))
    save_dependencies(str(tmp_path), valid)
    before = path.read_bytes()
    bad = Dependency("bad", "../x", "-rf", "HEAD")

    with pytest.raises(DependencyFileError) as error:
        save_dependencies(str(tmp_path), DependencyFile((bad,)))
    assert [error_.code for error_ in error.value.errors] == [
        "alias",
        "project",
        "document",
        "edition",
    ]
    with pytest.raises(DependencyFileError):
        valid.with_dependency(bad)
    too_many = tuple(
        Dependency(f"A{number_}", "Sat/ISIS", f"D{number_}", "A")
        for number_ in range(101)
    )
    with pytest.raises(DependencyFileError) as error:
        DependencyFile(too_many)
    assert [error_.code for error_ in error.value.errors] == ["list"]
    not_texts = Dependency(
        "SYS",
        "Sat/ISIS",
        "SYS-SPEC",
        1,  # type: ignore[arg-type]
    )
    with pytest.raises(DependencyFileError) as error:
        DependencyFile((not_texts,))
    assert [error_.code for error_ in error.value.errors] == ["entry_keys"]
    # Something that is no list of entries is an error of the file, never a
    # TypeError.
    for not_a_list_ in (None, iter(()), "SYS"):
        with pytest.raises(DependencyFileError) as error:
            DependencyFile(not_a_list_)  # type: ignore[arg-type]
        assert [error_.code for error_ in error.value.errors] == ["entry_keys"]

    assert path.read_bytes() == before
    assert os.listdir(tmp_path) == [DEPENDENCIES_FILE_NAME]
    assert load_dependencies(str(tmp_path)).dependencies == valid


def test_027_the_temporary_file_is_removed_when_the_replacement_fails(
    tmp_path, monkeypatch
):
    path = tmp_path / DEPENDENCIES_FILE_NAME
    path.write_text("old", encoding="utf-8")

    def fail_to_replace(*arguments: str) -> None:  # noqa: ARG001
        raise OSError("disk full")

    monkeypatch.setattr(dependency_file.os, "replace", fail_to_replace)

    with pytest.raises(OSError, match="disk full"):
        save_dependencies(str(tmp_path), DependencyFile())

    assert os.listdir(tmp_path) == [DEPENDENCIES_FILE_NAME]
    assert path.read_text(encoding="utf-8") == "old"


def test_028_a_link_put_in_place_after_the_first_check_is_not_followed(
    tmp_path, monkeypatch
):
    target = tmp_path / "other.json"
    target.write_text(_text([PLATFORM]), encoding="utf-8")
    try:
        os.symlink(target, tmp_path / DEPENDENCIES_FILE_NAME)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links are not available")

    # The link appears after islink has answered: the opened file must still
    # be refused.
    def not_a_link(*arguments: str) -> bool:  # noqa: ARG001
        return False

    monkeypatch.setattr(os.path, "islink", not_a_link)

    load = load_dependencies(str(tmp_path))

    assert [error_.code for error_ in load.errors] == ["not_a_file"]
    assert load.dependencies.dependencies == ()


def _text(entries: List[Any], version: Any = 1) -> str:
    return json.dumps({"version": version, "dependencies": entries})


def _entry(**changes: Any) -> Dict[str, Any]:
    entry: Dict[str, Any] = dict(PLATFORM)
    entry.update(changes)
    return entry


def _codes(text: str, own_project: Optional[str] = None) -> List[str]:
    with pytest.raises(DependencyFileError) as error:
        parse_dependencies(text, own_project=own_project)
    return [error_.code for error_ in error.value.errors]
