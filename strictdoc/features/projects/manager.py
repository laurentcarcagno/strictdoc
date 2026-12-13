"""
The projects of a running server: the ones of the registry file plus the ones
that administrators create from the portal, and the members of each.

A project that an administrator creates is a folder under the data root with
a small strictdoc.toml; its application is built at once, added to the
dispatcher and its lifespan started, so no restart is needed.

The role of a user comes from the Keycloak groups of the header, decided by
role_service: /strictdoc/<project path>/{readers,...,admins} for a project,
and /strictdoc/_platform/admins for the platform administrators. They may
create projects and are administrator in each one. The members page shows the
members of these groups, read from Keycloak, and writes nothing.
"""

import datetime as dt
import functools
import os
import sys
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from fastapi import FastAPI
from starlette.concurrency import run_in_threadpool

from strictdoc.features.git_config.config import GitConfig
from strictdoc.features.git_config.setup import provision_repository
from strictdoc.features.i18n.i18n import gettext
from strictdoc.features.projects.directory import (
    DirectoryError,
    DirectoryUser,
    KeycloakDirectory,
)
from strictdoc.features.projects.dispatcher import (
    PROJECT_SLUG_GLOBAL,
    ProjectDispatcher,
)
from strictdoc.features.projects.registry import (
    SLUG_PATTERN,
    ProjectSpec,
    build_project_config,
    find_group_path_owner,
)
from strictdoc.features.projects.store import ProjectStore
from strictdoc.features.roles.principal import Principal
from strictdoc.features.roles.role_service import (
    get_platform_admins_group,
    get_platform_role,
    get_project_groups,
    get_registry_project_role,
)
from strictdoc.features.roles.roles import (
    ROLE_ADMINISTRATOR,
    role_rank,
)
from strictdoc.helpers.exception import StrictDocException

DEFAULT_FEATURES = (
    "TABLE_SCREEN",
    "TRACEABILITY_SCREEN",
    "SEARCH",
    "DOCX",
    "COMMENTS",
    "GIT",
)


@dataclass(frozen=True)
class GroupMembers:
    """One group of a project and its members, as the members page shows."""

    role: str
    path: str
    # None: the group does not exist in the login server.
    members: Optional[List[DirectoryUser]]
    # The group of the platform administrators, not of the project.
    platform: bool = False


class ProjectMembers:
    """
    The groups of one project and their members, read-only. The project
    application and its members page see this object as `members_admin`.
    """

    def __init__(
        self,
        project_path: str,
        directory: Optional[KeycloakDirectory] = None,
    ) -> None:
        self.project_path = project_path
        # The users of the login server, when the deployment gives access.
        self.directory = directory

    def group_paths(self) -> List[Tuple[str, str]]:
        """
        (role, group) of the groups of the project, from the highest role to
        the lowest, then the group of the platform administrators.
        """
        groups = get_project_groups(self.project_path)
        paths = [
            (role_, groups[role_])
            for role_ in sorted(groups, key=role_rank, reverse=True)
        ]
        paths.append((ROLE_ADMINISTRATOR, get_platform_admins_group()))
        return paths

    def groups(self) -> List[GroupMembers]:
        """
        The groups with their members. Raises DirectoryError when there is no
        directory or it does not answer.
        """
        if self.directory is None:
            raise DirectoryError("No directory is configured.")
        paths = self.group_paths()
        found: List[GroupMembers] = []
        for index_, (role_, path_) in enumerate(paths):
            found.append(
                GroupMembers(
                    role=role_,
                    path=path_,
                    members=self.directory.group_members(path_),
                    platform=index_ == len(paths) - 1,
                )
            )
        return found

    def listing(self) -> Dict[str, str]:
        """
        Each member of a group of the project or of the platform
        administrators, with the highest role.
        """
        try:
            return self._roles_of_members(self.groups())
        except DirectoryError:
            return {}

    def is_member(self, user: str) -> bool:
        """
        True when the user is in a group of the project or in the group of the
        platform administrators. Without a directory, or when it does not
        answer, the name cannot be checked: True.
        """
        try:
            groups = self.groups()
        except DirectoryError:
            return True
        return user.strip().lower() in self._roles_of_members(groups)

    @staticmethod
    def _roles_of_members(groups: Sequence[GroupMembers]) -> Dict[str, str]:
        best: Dict[str, str] = {}
        for group_ in groups:
            if group_.members is None:
                continue
            for user_ in group_.members:
                if user_.username not in best or role_rank(
                    group_.role
                ) > role_rank(best[user_.username]):
                    best[user_.username] = group_.role
        return dict(sorted(best.items()))


class ProjectManager:
    def __init__(
        self,
        *,
        create_app: Callable[..., FastAPI],
        store: ProjectStore,
        specs: Sequence[ProjectSpec],
        output_root: str,
        audit_root: Optional[str],
        data_root: Optional[str],
        proxy: bool,
        features: Sequence[str] = DEFAULT_FEATURES,
        directory: Optional[KeycloakDirectory] = None,
    ) -> None:
        self._create_app = create_app
        self.store = store
        self.output_root = output_root
        self.audit_root = audit_root
        self.data_root = data_root
        self.proxy = proxy
        self.directory = directory
        self.features = list(features)
        self.specs: Dict[str, ProjectSpec] = {s_.slug: s_ for s_ in specs}
        self.static_slugs = set(self.specs)
        self.apps: Dict[str, FastAPI] = {}
        self.contexts: Dict[str, Any] = {}
        self.dispatcher: Optional[ProjectDispatcher] = None

    # -- roles --------------------------------------------------------------

    def is_platform_admin(self, principal: Principal) -> bool:
        if not self.proxy:
            return True
        return get_platform_role(principal.groups) == ROLE_ADMINISTRATOR

    def role_in(self, slug: str, principal: Principal) -> Optional[str]:
        """The role of a user in a project. None: it is not for them."""
        if not self.proxy:
            return ROLE_ADMINISTRATOR
        spec = self.specs[slug]
        return get_registry_project_role(
            principal.groups, spec.group_path(), spec.archived
        )

    # -- projects -----------------------------------------------------------

    def spec_for_dynamic(self, slug: str, title: str) -> ProjectSpec:
        assert self.data_root is not None
        return ProjectSpec(
            slug=slug,
            title=title,
            path=os.path.join(self.data_root, slug),
            roles={},
            project_path=slug,
        )

    def build(self, spec: ProjectSpec) -> FastAPI:
        """The application of a project, with the roles of its groups."""
        config = build_project_config(
            spec,
            output_root=self.output_root,
            audit_root=self.audit_root,
        )
        config.group_role = functools.partial(
            get_registry_project_role,
            project_path=spec.group_path(),
            archived=spec.archived,
        )
        config.members_admin = ProjectMembers(spec.group_path(), self.directory)
        app = self._create_app(project_config=config)
        # The pages name their project (meta tag of base.jinja.html), so the
        # dispatcher can refuse a write from the page of another project.
        html_templates = app.state.project_context.html_templates
        html_templates.jinja_environment().environment.globals[
            PROJECT_SLUG_GLOBAL
        ] = spec.slug
        self.specs[spec.slug] = spec
        self.apps[spec.slug] = app
        self.contexts[spec.slug] = app.state.project_context
        return app

    def load_stored_projects(self) -> None:
        """
        Builds the projects that administrators created earlier. One whose
        group path is already the one of a project of the registry is not
        loaded, and a warning names the two projects.
        """
        for slug_, info_ in sorted(self.store.projects().items()):
            if slug_ in self.specs:
                continue
            spec = self.spec_for_dynamic(slug_, info_.get("title", slug_))
            if not os.path.isdir(spec.path):
                continue
            # The same check as validate_new: a project that shares the group
            # path of another one would share its groups and its roles.
            owner = find_group_path_owner(
                self.specs.values(), spec.group_path()
            )
            if owner is not None:
                print(  # noqa: T201
                    f"project {slug_} is not loaded: it has the group path "
                    f"'{spec.group_path()}' of the project {owner.slug}, and "
                    "the two would share their groups.",
                    file=sys.stderr,
                    flush=True,
                )
                continue
            self.build(spec)

    def validate_new(self, slug: str, title: str) -> str:
        """The clean title of a new project. Raises StrictDocException."""
        if self.data_root is None:
            raise StrictDocException(
                gettext(
                    "Projects cannot be created: the server has no data root."
                )
            )
        if SLUG_PATTERN.match(slug) is None:
            raise StrictDocException(
                gettext(
                    "Invalid project name '%(name)s': use 1 to 32 characters "
                    "among lower case letters, digits and '-', not starting "
                    "or ending with '-'."
                )
                % {"name": slug}
            )
        if slug in self.specs or os.path.exists(
            os.path.join(self.data_root, slug)
        ):
            raise StrictDocException(
                gettext("The project '%(name)s' already exists.")
                % {"name": slug}
            )
        owner = find_group_path_owner(self.specs.values(), slug)
        if owner is not None:
            raise StrictDocException(
                gettext(
                    "The project '%(name)s' already uses the group path "
                    "'%(path)s': a new project would share its groups."
                )
                % {"name": owner.slug, "path": slug}
            )
        clean_title = " ".join(title.split())
        if len(clean_title) == 0 or len(clean_title) > 120:
            raise StrictDocException(
                gettext("The title of a project has 1 to 120 characters.")
            )
        if '"' in clean_title or "\\" in clean_title:
            raise StrictDocException(
                gettext("The title of a project has no quote or backslash.")
            )
        return clean_title

    async def create_project(
        self, slug: str, title: str, creator: str
    ) -> ProjectSpec:
        """
        Creates the folder and the application of a project and starts it.
        The creator is a platform administrator, so no member is written.
        """
        clean_title = self.validate_new(slug, title)
        assert self.data_root is not None
        folder = os.path.join(self.data_root, slug)
        os.makedirs(folder)
        features = ", ".join(f'"{name_}"' for name_ in self.features)
        with open(
            os.path.join(folder, "strictdoc.toml"), "w", encoding="utf8"
        ) as file_:
            file_.write(
                f'[project]\ntitle = "{clean_title}"\nfeatures = [{features}]\n'
            )
        if "GIT" in self.features:
            # A repository on the GitLab of the platform when the server has a
            # token; the project works without it.
            problem = await run_in_threadpool(
                provision_repository, folder, slug, GitConfig()
            )
            if problem:
                print(  # noqa: T201
                    f"project {slug}: no GitLab repository: {problem}",
                    flush=True,
                )
        spec = self.spec_for_dynamic(slug, clean_title)
        self.store.add_project(
            slug,
            clean_title,
            creator,
            dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        )
        app = await run_in_threadpool(self.build, spec)
        if self.dispatcher is not None:
            await self.dispatcher.add_project(slug, app)
        return spec
