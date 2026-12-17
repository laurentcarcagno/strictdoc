"""
The banner that announces the new editions of the dependencies.

The banner is built from what the project holds on disk: the file of the
dependencies, the file of the proposals of the cache (update_state.py) and the
tree of each offered edition. It never opens a connection. The number of
parent requirements that changed is the number of nodes of the loaded edition
that are the parent of a link of the project and whose reviewed fields differ
in the offered edition.

The banner also carries what is wrong with the dependencies: the errors of an
invalid file of the dependencies, and the dependencies that the index could
not load. This module imports nothing of Git or of the desktop.
"""

import os
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple

from strictdoc.backend.sdoc.models.node import SDocNode
from strictdoc.core.project_config import ProjectConfig
from strictdoc.features.dependencies.dependency_file import (
    Dependency,
    get_shown_value,
    load_dependencies,
)
from strictdoc.features.dependencies.external_documents import (
    read_edition_hashes,
)
from strictdoc.features.dependencies.index_state import (
    DependencyProblemCode,
)
from strictdoc.features.dependencies.locations import (
    find_edition_folder,
    get_dependency_cache_root,
    get_project_root_folder,
)
from strictdoc.features.dependencies.update_state import (
    EditionUpdate,
    read_edition_updates,
)
from strictdoc.features.hierarchy.suspect import (
    changed_parents,
    suspect_fields,
)
from strictdoc.features.i18n.i18n import gettext, ngettext
from strictdoc.features.roles.roles import ROLE_PUBLISHER, role_allows


@dataclass(frozen=True)
class EditionNotice:
    """
    A new edition that a dependency is offered.
    """

    # The entry of the project, that follows the edition before the move.
    dependency: Dependency
    next_edition: str
    # None when the changes cannot be counted.
    changed_count: Optional[int]
    # True when the index loaded the followed edition.
    is_current_loaded: bool

    @property
    def message(self) -> str:
        """
        The text for the user, in the language of the moment.
        """
        values = self._get_values()
        if not self.is_current_loaded:
            return (
                gettext(
                    "New edition %(edition)s of %(document)s (dependency "
                    "%(alias)s): the edition %(current)s is not loaded, its "
                    "links cannot be compared."
                )
                % values
            )
        if self.changed_count is None:
            return (
                gettext(
                    "New edition %(edition)s of %(document)s (dependency "
                    "%(alias)s): the changes cannot be counted."
                )
                % values
            )
        return (
            ngettext(
                "New edition %(edition)s of %(document)s (dependency "
                "%(alias)s): %(count)s parent requirement changed.",
                "New edition %(edition)s of %(document)s (dependency "
                "%(alias)s): %(count)s parent requirements changed.",
                self.changed_count,
            )
            % values
        )

    @property
    def action_label(self) -> str:
        return gettext("Move to edition %(edition)s") % self._get_values()

    def _get_values(self) -> Dict[str, str]:
        return {
            "edition": get_shown_value(self.next_edition),
            "document": get_shown_value(self.dependency.document),
            "alias": get_shown_value(self.dependency.alias),
            "current": get_shown_value(self.dependency.edition),
            "count": str(self.changed_count),
        }


@dataclass(frozen=True)
class EditionBanner:
    notices: Tuple[EditionNotice, ...]
    # The errors of an invalid file of the dependencies, ready to show.
    file_errors: Tuple[str, ...]
    # The dependencies that the index could not load, ready to show.
    problems: Tuple[str, ...]
    # The user may move to a new edition.
    can_switch: bool
    # The move marks the links, because the project follows the suspect links.
    marks_links: bool

    @property
    def is_shown(self) -> bool:
        return (
            len(self.notices) > 0
            or len(self.file_errors) > 0
            or len(self.problems) > 0
        )


def build_edition_banner(
    traceability_index: Any,
    project_config: ProjectConfig,
    role: Optional[str],
) -> EditionBanner:
    """
    The banner of the project, for a user of the given role (None: no roles).

    It reads files and never opens a connection. A proposal whose tree is not
    in the cache is left out: it cannot be counted or followed.
    """
    can_switch = role is None or role_allows(role, ROLE_PUBLISHER)
    marks_links = bool(project_config.suspect_links)
    project_root = get_project_root_folder(project_config)
    problems = tuple(
        problem_.message
        for problem_ in traceability_index.dependency_state.problems
        if problem_.code is not DependencyProblemCode.FILE_INVALID
    )
    if project_root is None:
        return EditionBanner((), (), problems, can_switch, marks_links)
    load = load_dependencies(project_root)
    if load.exists and not load.is_valid:
        return EditionBanner(
            (),
            tuple(error_.message for error_ in load.errors),
            problems,
            can_switch,
            marks_links,
        )
    dependencies = load.dependencies.dependencies
    cache_root = get_dependency_cache_root(
        os.path.abspath(project_config.output_dir)
    )
    notices: List[EditionNotice] = []
    for update_ in read_edition_updates(cache_root, dependencies):
        tree_path = find_edition_folder(cache_root, update_.candidate)
        if tree_path is None:
            continue
        notices.append(
            _build_notice(
                update_, tree_path, traceability_index, project_config
            )
        )
    return EditionBanner(
        tuple(notices),
        (),
        problems,
        can_switch,
        marks_links,
    )


def create_parent_filter(
    traceability_index: Any, alias: str
) -> Callable[[SDocNode], bool]:
    """
    The test of the nodes that come from the dependency of the alias.
    """

    def is_wanted_parent(node: SDocNode) -> bool:
        document = node.get_document()
        if document is None:
            return False
        external = traceability_index.get_external_document(document)
        return external is not None and external.dependency.alias == alias

    return is_wanted_parent


def _build_notice(
    update: EditionUpdate,
    tree_path: str,
    traceability_index: Any,
    project_config: ProjectConfig,
) -> EditionNotice:
    dependency = update.dependency
    is_current_loaded = any(
        external_.dependency == dependency
        for external_ in (
            traceability_index.dependency_state.external_documents.values()
        )
    )
    changed_count: Optional[int] = None
    if is_current_loaded:
        fields = suspect_fields(project_config)
        hashes = read_edition_hashes(
            update.candidate, tree_path, project_config, fields
        )
        if hashes is not None:
            changed_count = len(
                changed_parents(
                    traceability_index,
                    hashes,
                    fields,
                    create_parent_filter(traceability_index, dependency.alias),
                )
            )
    return EditionNotice(
        dependency, update.next_edition, changed_count, is_current_loaded
    )
