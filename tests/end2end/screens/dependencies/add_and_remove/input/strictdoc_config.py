import os

from strictdoc.core.project_config import ProjectConfig
from strictdoc.features.git_config.config import GitConfig


def create_config() -> ProjectConfig:
    return ProjectConfig(
        project_title="Dependencies Test",
        project_features=["GIT"],
        git=GitConfig(
            gitlab_url=os.environ["E2E_DEPENDENCY_SERVER"],
            group_path="grp",
            token_env="E2E_DEPENDENCY_TOKEN",
            push_on_tag=False,
        ),
    )
