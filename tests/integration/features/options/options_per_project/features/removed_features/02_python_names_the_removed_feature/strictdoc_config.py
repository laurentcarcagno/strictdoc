from strictdoc.core.project_config import ProjectConfig


def create_config() -> ProjectConfig:
    return ProjectConfig(
        project_title="Removed feature in Python",
        project_features=["TABLE_SCREEN", "DEEP_TRACEABILITY_SCREEN"],
    )
