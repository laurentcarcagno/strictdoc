from strictdoc.core.project_config import ProjectConfig


def create_config() -> ProjectConfig:
    return ProjectConfig(
        project_title="Removed source feature in Python",
        project_features=["TABLE_SCREEN", "SOURCE_FILE_LANGUAGE_PARSERS"],
    )
