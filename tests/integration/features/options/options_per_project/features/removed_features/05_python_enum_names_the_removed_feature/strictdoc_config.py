from strictdoc.core.project_config import ProjectConfig, ProjectFeature


def create_config() -> ProjectConfig:
    return ProjectConfig(
        project_title="Removed feature as an enum member",
        project_features=[
            ProjectFeature.TABLE_SCREEN,
            ProjectFeature.DEEP_TRACEABILITY_SCREEN,
        ],
    )
