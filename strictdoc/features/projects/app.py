"""
Builds the application of a server with several projects: one application per
project (create_app, as for a single project), the portal, and the dispatcher
in front of them.
"""

import os
import sys
from typing import Callable, List, Optional

from fastapi import FastAPI

from strictdoc.features.projects.directory import KeycloakDirectory
from strictdoc.features.projects.dispatcher import ProjectDispatcher
from strictdoc.features.projects.manager import ProjectManager
from strictdoc.features.projects.portal import create_portal
from strictdoc.features.projects.registry import (
    ProjectSpec,
    validate_specs,
)
from strictdoc.features.projects.store import ProjectStore
from strictdoc.features.roles.middleware import PrincipalMiddleware
from strictdoc.features.roles.role_service import get_platform_role
from strictdoc.helpers.exception import StrictDocException


def create_projects_app(
    *,
    create_app: Callable[..., FastAPI],
    specs: List[ProjectSpec],
    root_host: str,
    output_root: str,
    audit_root: Optional[str] = None,
    data_root: Optional[str] = None,
    store: Optional[ProjectStore] = None,
    directory: Optional[KeycloakDirectory] = None,
) -> ProjectDispatcher:
    validate_specs(specs, data_root)
    manager = ProjectManager(
        create_app=create_app,
        store=store or ProjectStore(os.path.join(output_root, "projects.json")),
        specs=specs,
        output_root=output_root,
        audit_root=audit_root,
        data_root=data_root,
        proxy=_proxy(),
        directory=directory,
    )
    for spec_ in specs:
        manager.build(spec_)
    configs = [
        context_.project_config for context_ in manager.contexts.values()
    ]
    auth_modes = {config_.auth_mode for config_ in configs}
    if len(auth_modes) != 1:
        raise StrictDocException(
            "The projects do not agree on auth_mode: "
            f"{', '.join(sorted(auth_modes))}."
        )
    auth_mode = auth_modes.pop()
    proxy = auth_mode == "proxy"
    manager.proxy = proxy
    first_config = configs[0]
    manager.load_stored_projects()

    stored_members = manager.store.stored_member_count()
    if stored_members > 0:
        print(  # noqa: T201
            f"projects.json holds {stored_members} members of projects: they "
            "give no role; put these users in the Keycloak groups of their "
            "projects.",
            file=sys.stderr,
            flush=True,
        )
    # The portal needs to know who the user is: a user without a group opens
    # it and sees an empty list. Only a platform administrator has a role.
    portal = PrincipalMiddleware(
        create_portal(manager=manager, root_host=root_host),
        auth_mode=auth_mode,
        trusted_proxies=first_config.trusted_proxies,
        roles={},
        group_role=get_platform_role if proxy else None,
    )
    dispatcher = ProjectDispatcher(
        root_host=root_host, portal=portal, projects=manager.apps
    )
    manager.dispatcher = dispatcher
    return dispatcher


def _proxy() -> bool:
    return os.environ.get("STRICTDOC_AUTH_MODE", "none") == "proxy"
