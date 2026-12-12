from strictdoc.core.project_config import ProjectConfig


def create_config() -> ProjectConfig:
    return ProjectConfig(
        project_title="Removed option in Python",
        exclude_source_paths=["src2/**"],
    )
