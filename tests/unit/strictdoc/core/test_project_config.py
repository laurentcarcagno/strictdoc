import os
import tempfile

import pytest

from strictdoc.backend.sdoc.sdoc_format import SDocFormat
from strictdoc.core.project_config import (
    REMOVED_PROJECT_FEATURES,
    ProjectConfig,
    ProjectConfigLoader,
    ProjectFeature,
)
from strictdoc.features.html2pdf.html2pdf_format import HTML2PDFFormat


def test_01_default_config():
    project_config = ProjectConfig.default_config()
    assert not hasattr(project_config, "include_source_paths")


#
# Project features.
#
def test_10__project_features__accepts_strings_or_enums():
    project_config = ProjectConfig(
        project_features=[
            ProjectFeature.DIFF,
            ProjectFeature.HTML2PDF.value,
            "REQIF",
        ]
    )
    assert project_config.is_activated_diff()
    assert project_config.is_activated_html2pdf()
    assert project_config.is_activated_reqif()


def test_30_include_doc_paths_bad_mask():
    with pytest.raises(ValueError):
        _ = ProjectConfig(include_doc_paths=[" "])


def test_31_exclude_doc_paths_bad_mask():
    with pytest.raises(ValueError):
        _ = ProjectConfig(exclude_doc_paths=[" "])


#
# Editable document extensions.
#
def test_40_editable_document_extensions_only_sdoc():
    # SDocFormat is the base/always-available format, used here to test
    # the get_editable_document_extensions() mechanism itself (iterate
    # formats -> keep supports_edit() ones -> collect
    # supported_extensions()), independent of which formats a real
    # project happens to have configured.
    project_config = ProjectConfig(formats=[SDocFormat()])
    assert project_config.get_editable_document_extensions() == [".sdoc"]


def test_41_editable_document_extensions_excludes_non_editable_format():
    # HTML2PDFFormat is used (instead of a fake/stub Format) because it is
    # a real, permanently non-editable format: PDF output is exported
    # only, never edited through the UI, and supports_edit() is
    # guaranteed to stay False. This keeps the test meaningful without
    # inventing a throwaway Format subclass.
    project_config = ProjectConfig(formats=[SDocFormat(), HTML2PDFFormat()])
    extensions = project_config.get_editable_document_extensions()
    assert extensions == [".sdoc"]
    assert ".pdf" not in extensions


def test_60_valid_host_and_port():
    project_config = ProjectConfig(
        server_host="localhost123",
        server_port=5555,
    )
    assert project_config.server_host == "localhost123"
    assert project_config.server_port == 5555


def test_61_validate_invalid_host():
    with pytest.raises(AssertionError):
        _ = ProjectConfig(server_host="bad$host")


def test_62_validate_invalid_port():
    with pytest.raises(AssertionError):
        _ = ProjectConfig(server_port=1000000)


#
# Config loading from Python files.
#
def test_70_load_python_config_with_canonical_filename():
    config_content = """\
from strictdoc.core.project_config import ProjectConfig

def create_config():
    return ProjectConfig(project_title="Canonical")
"""
    with tempfile.NamedTemporaryFile(
        suffix="_strictdoc_config.py", mode="w", delete=False
    ) as f:
        f.write(config_content)
        path = f.name
    try:
        config = ProjectConfigLoader.load_from_path_or_get_default(
            path_to_config=path
        )
        assert config.project_title == "Canonical"
    finally:
        os.unlink(path)


def test_71_load_python_config_with_non_canonical_filename():
    config_content = """\
from strictdoc.core.project_config import ProjectConfig

def create_config():
    return ProjectConfig(project_title="NonCanonical")
"""
    with tempfile.NamedTemporaryFile(
        suffix="_my_custom_config.py", mode="w", delete=False
    ) as f:
        f.write(config_content)
        path = f.name
    try:
        config = ProjectConfigLoader.load_from_path_or_get_default(
            path_to_config=path
        )
        assert config.project_title == "NonCanonical"
    finally:
        os.unlink(path)


def test_80_lazy_document_loading_threshold_from_config(tmp_path):
    path_to_config = tmp_path / "strictdoc_config.py"
    path_to_config.write_text(
        """\
from strictdoc.core.project_config import ProjectConfig


def create_config():
    return ProjectConfig(lazy_document_loading_threshold=50)
"""
    )
    project_config = ProjectConfigLoader.load_from_path_or_get_default(
        path_to_config=str(path_to_config)
    )
    assert project_config.lazy_document_loading_threshold == 50


def test_81_lazy_document_loading_threshold_default_when_absent(tmp_path):
    path_to_config = tmp_path / "strictdoc_config.py"
    path_to_config.write_text(
        """\
from strictdoc.core.project_config import ProjectConfig


def create_config():
    return ProjectConfig(project_title="No threshold set")
"""
    )
    project_config = ProjectConfigLoader.load_from_path_or_get_default(
        path_to_config=str(path_to_config)
    )
    assert project_config.lazy_document_loading_threshold == 200


def test_82_lazy_document_loading_threshold_zero_disables():
    project_config = ProjectConfig(lazy_document_loading_threshold=0)
    assert project_config.lazy_document_loading_threshold == 0


def test_83_lazy_document_loading_threshold_negative_rejected():
    with pytest.raises(AssertionError):
        _ = ProjectConfig(lazy_document_loading_threshold=-1)


@pytest.mark.parametrize(
    "feature", ["DEEP_TRACEABILITY_SCREEN", "TREE_MAP_SCREEN", "NESTOR"]
)
def test_90_removed_screen_feature_is_ignored_with_a_warning(feature, capsys):
    project_config = ProjectConfig(
        project_features=["TABLE_SCREEN", feature, feature]
    )

    assert feature not in project_config.project_features
    assert "TABLE_SCREEN" in project_config.project_features
    assert capsys.readouterr().err == (
        f"warning: config: project_features: the feature '{feature}' has "
        "been removed from StrictDoc and is ignored. Remove it from the "
        "project configuration.\n"
    )


def test_91_launcher_logo_path_is_ignored_with_a_warning(capsys):
    project_config = ProjectConfig(launcher_logo_path="logo.png")

    assert not hasattr(project_config, "launcher_logo_path")
    assert capsys.readouterr().err == (
        "warning: config: the option 'launcher_logo_path' has been removed "
        "from StrictDoc and is ignored. Remove it from the project "
        "configuration.\n"
    )


_REMOVED_OPTION_WARNING = (
    "warning: config: the option '{option}' has been removed from "
    "StrictDoc and is ignored. Remove it from the project configuration."
)
_REMOVED_FEATURE_WARNING = (
    "warning: config: project_features: the feature '{feature}' has been "
    "removed from StrictDoc and is ignored. Remove it from the project "
    "configuration."
)


@pytest.mark.parametrize(
    "option, value",
    [
        ("source_root_path", "src"),
        ("include_source_paths", ["/src/**"]),
        ("exclude_source_paths", ["/build/"]),
        ("test_report_root_dict", {"reports/tests.junit.xml": "tests"}),
        ("source_nodes", []),
    ],
)
def test_92_removed_source_option_is_ignored_with_a_warning(
    option, value, capsys
):
    project_config = ProjectConfig(**{option: value})

    assert not hasattr(project_config, option)
    assert (
        capsys.readouterr().err
        == _REMOVED_OPTION_WARNING.format(option=option) + "\n"
    )


@pytest.mark.parametrize(
    "feature",
    ["REQUIREMENT_TO_SOURCE_TRACEABILITY", "SOURCE_FILE_LANGUAGE_PARSERS"],
)
def test_93_removed_source_feature_is_ignored_with_a_warning(feature, capsys):
    project_config = ProjectConfig(
        project_features=["TABLE_SCREEN", feature, feature]
    )

    assert feature not in project_config.project_features
    assert "TABLE_SCREEN" in project_config.project_features
    assert (
        capsys.readouterr().err
        == _REMOVED_FEATURE_WARNING.format(feature=feature) + "\n"
    )


def test_94_removed_source_options_in_toml_are_ignored_with_a_warning(
    tmp_path, capsys
):
    path_to_config = tmp_path / "strictdoc.toml"
    path_to_config.write_text(
        """\
[project]
title = "Removed options in TOML"
features = ["TABLE_SCREEN", "REQUIREMENT_TO_SOURCE_TRACEABILITY"]
source_root_path = "src"
include_source_paths = ["/src/**"]
exclude_source_paths = ["/build/"]
test_report_root_dict = [{ "reports/tests.junit.xml" = "tests" }]
source_nodes = []
"""
    )

    project_config = ProjectConfigLoader.load_from_path_or_get_default(
        path_to_config=str(path_to_config)
    )

    error_output = capsys.readouterr().err
    expected_lines = [
        _REMOVED_FEATURE_WARNING.format(
            feature="REQUIREMENT_TO_SOURCE_TRACEABILITY"
        )
    ] + [
        _REMOVED_OPTION_WARNING.format(option=option_)
        for option_ in (
            "source_root_path",
            "include_source_paths",
            "exclude_source_paths",
            "test_report_root_dict",
            "source_nodes",
        )
    ]
    for line_ in expected_lines:
        assert error_output.count(line_) == 1
    assert (
        "REQUIREMENT_TO_SOURCE_TRACEABILITY"
        not in project_config.project_features
    )


def test_11__project_features__all_excludes_removed_features():
    all_features = ProjectFeature.all()
    for removed_feature_ in REMOVED_PROJECT_FEATURES:
        assert ProjectFeature(removed_feature_).value == removed_feature_
        assert removed_feature_ not in all_features
