"""
The registry of the projects that one server process serves.

A Python file, like strictdoc_config.py, defines ``create_projects()``:

    def create_projects():
        return [
            ProjectSpec(
                slug="revalto",
                title="Revalto flight software",
                path="/data/revalto",
            ),
        ]

The roles of a project come from the Keycloak groups
/strictdoc/<project path>/{readers,reviewers,authors,publishers,admins}
(role_service.py). The project path is ``project_path``, or the slug. The
option ``roles`` of an older registry still loads, but it gives no role.

Each project is served at <slug>.<root host>; the root host shows the portal.
"""

import importlib.util
import json
import os
import re
import sys
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional

from strictdoc.commands.server_config import ServerCommandConfig
from strictdoc.core.project_config import (
    ProjectConfig,
    ProjectConfigLoader,
    ProjectFeature,
)
from strictdoc.features.git_config.config import GitConfig
from strictdoc.features.roles.role_service import (
    GROUP_ROLES,
    GROUP_ROOT,
    PLATFORM_PATH,
    get_project_groups,
)
from strictdoc.helpers.exception import StrictDocException

SLUG_PATTERN = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,30}[a-z0-9])?$")


@dataclass
class ProjectSpec:
    slug: str
    title: str
    # The folder of the project (its documents).
    path: str
    # A strictdoc_config.py or strictdoc.toml; default: the one in the folder.
    config: Optional[str] = None
    # Ignored: the groups of a project come from its path. The field stays so
    # that an older registry loads.
    roles: Dict[str, List[str]] = field(default_factory=dict)
    # Read-only for everybody.
    archived: bool = False
    # The path of the project under the root of the groups
    # (/strictdoc/<project path>/...). Default: the slug.
    project_path: Optional[str] = None

    def group_path(self) -> str:
        """The path of the project in the names of its groups."""
        if self.project_path is not None:
            return self.project_path
        return self.slug


def load_registry(
    path: str, data_root: Optional[str] = None
) -> List[ProjectSpec]:
    """The validated specs of a registry file. Raises StrictDocException."""
    if not os.path.isfile(path):
        raise StrictDocException(f"Project registry not found: {path}.")
    specification = importlib.util.spec_from_file_location(
        "strictdoc_projects_registry", path
    )
    if specification is None or specification.loader is None:
        raise StrictDocException(f"Could not load the registry: {path}.")
    module = importlib.util.module_from_spec(specification)
    specification.loader.exec_module(module)
    create_projects = getattr(module, "create_projects", None)
    if create_projects is None:
        raise StrictDocException(
            f"The registry {path} has no create_projects() function."
        )
    specs = list(create_projects())
    base = os.path.dirname(os.path.abspath(path))
    for spec_ in specs:
        if isinstance(spec_, ProjectSpec) and not os.path.isabs(spec_.path):
            spec_.path = os.path.join(base, spec_.path)
    validate_specs(specs, data_root)
    for spec_ in specs:
        if len(spec_.roles) > 0:
            groups = ",".join(GROUP_ROLES)
            print(  # noqa: T201
                f"Project '{spec_.slug}': the option roles is ignored; the "
                f"roles come from the groups "
                f"{GROUP_ROOT}/{_clean_group_path(spec_)}/{{{groups}}}.",
                file=sys.stderr,
                flush=True,
            )
    return specs


def validate_specs(
    specs: List[ProjectSpec], data_root: Optional[str] = None
) -> None:
    if len(specs) == 0:
        raise StrictDocException("The registry lists no project.")
    seen: Dict[str, ProjectSpec] = {}
    paths: Dict[str, str] = {}
    group_paths: Dict[str, str] = {}
    root = os.path.realpath(data_root) if data_root else None
    for spec_ in specs:
        if not isinstance(spec_, ProjectSpec):
            raise StrictDocException(
                f"The registry holds '{spec_}', which is not a ProjectSpec."
            )
        if SLUG_PATTERN.match(spec_.slug) is None:
            raise StrictDocException(
                f"Invalid slug '{spec_.slug}': use 1 to 32 characters among "
                "lower case letters, digits and '-', not starting or ending "
                "with '-'."
            )
        if spec_.slug in seen:
            raise StrictDocException(f"The slug '{spec_.slug}' is used twice.")
        seen[spec_.slug] = spec_
        if not os.path.isdir(spec_.path):
            raise StrictDocException(
                f"Project '{spec_.slug}': the folder does not exist: "
                f"{spec_.path}."
            )
        real_path = os.path.realpath(spec_.path)
        if root is not None and os.path.commonpath([root, real_path]) != root:
            raise StrictDocException(
                f"Project '{spec_.slug}': {spec_.path} is outside the data "
                f"root {data_root}."
            )
        if real_path in paths:
            raise StrictDocException(
                f"Projects '{paths[real_path]}' and '{spec_.slug}' use the "
                "same folder."
            )
        paths[real_path] = spec_.slug
        if spec_.config is not None and not os.path.isfile(spec_.config):
            raise StrictDocException(
                f"Project '{spec_.slug}': the configuration file does not "
                f"exist: {spec_.config}."
            )
        _validate_project_path(spec_)
        group_key = _clean_group_path(spec_).casefold()
        if group_key in group_paths:
            raise StrictDocException(
                f"Projects '{group_paths[group_key]}' and '{spec_.slug}' have "
                f"the same group path '{_clean_group_path(spec_)}': they "
                "would share their groups and their roles."
            )
        group_paths[group_key] = spec_.slug


def find_group_path_owner(
    specs: Iterable[ProjectSpec], group_path: str
) -> Optional[ProjectSpec]:
    """
    The first project whose group path is the given one, compared as
    validate_specs does: cleaned, and without the case.
    """
    key = _clean_path(group_path).casefold()
    for spec_ in specs:
        if _clean_group_path(spec_).casefold() == key:
            return spec_
    return None


def build_project_config(
    spec: ProjectSpec,
    *,
    output_root: str,
    audit_root: Optional[str],
) -> ProjectConfig:
    """
    The configuration of one project. Its output (caches, generated files) and
    its audit log are in folders of its own, and its roles are its own: the
    environment variables of a single-project deployment (STRICTDOC_ROLES,
    STRICTDOC_AUDIT_DIR) do not apply to a project of a registry, except that
    the audit variable names the folder that holds one folder per project.

    The roles of the project are the groups of its path. The configuration
    holds them as its ``roles`` table, which says the real groups and satisfies
    the check of the proxy mode; the server decides the role with the
    function ``group_role`` (set by the manager), not with this table.
    """
    roles = {
        role_: [group_]
        for role_, group_ in get_project_groups(spec.group_path()).items()
    }
    # The configuration reads its roles from this variable first; the groups
    # of the project are the roles, whatever the deployment set.
    saved_roles = os.environ.get("STRICTDOC_ROLES")
    os.environ["STRICTDOC_ROLES"] = json.dumps(roles)
    try:
        config = ProjectConfigLoader.load_using_server_config(
            ServerCommandConfig(
                debug=False,
                command="server",
                input_path=spec.path,
                output_path=os.path.join(output_root, spec.slug),
                config=spec.config,
                reload=False,
                host=None,
                port=None,
            )
        )
    finally:
        if saved_roles is None:
            del os.environ["STRICTDOC_ROLES"]
        else:
            os.environ["STRICTDOC_ROLES"] = saved_roles
    # Word import and export are on in every project, whatever its file says.
    if ProjectFeature.DOCX not in config.project_features:
        config.project_features.append(ProjectFeature.DOCX)
    # The GIT feature of a project that the web interface created has no
    # Python configuration file: it takes the defaults.
    if ProjectFeature.GIT in config.project_features and config.git is None:
        config.git = GitConfig()
    config.project_title = spec.title
    config.roles = roles
    audit_dir = os.path.join(audit_root or output_root, spec.slug)
    os.makedirs(audit_dir, exist_ok=True)
    config.audit_dir = audit_dir
    return config


def _clean_group_path(spec: ProjectSpec) -> str:
    """The path of the groups of a project, as role_service reads it."""
    return _clean_path(spec.group_path())


def _clean_path(path: str) -> str:
    return path.strip().strip("/")


def _validate_project_path(spec: ProjectSpec) -> None:
    if spec.project_path is None:
        return
    path = spec.project_path.strip().strip("/")
    parts = path.split("/")
    if len(path) == 0 or ".." in parts:
        raise StrictDocException(
            f"Project '{spec.slug}': the project path '{spec.project_path}' "
            "is empty or contains '..'."
        )
    if parts[0].casefold() == PLATFORM_PATH:
        raise StrictDocException(
            f"Project '{spec.slug}': the project path '{spec.project_path}' "
            f"cannot start with '{PLATFORM_PATH}'."
        )
