"""
The move of a dependency to the edition that its upstream project offers.

The move is all or nothing. It records the reviewed state of the links of the
dependency (trace_baseline.json) as it is with the edition that is followed
now, writes the new edition in strictdoc_dependencies.json and makes one
commit of the files that it wrote. The links whose parent differs in the new
edition are then suspect, by the mechanism of features/hierarchy/suspect.py.

The move never opens a connection: the new edition must already be in the
cache (edition_updates.py fetched it). A file of the dependencies that is not
valid is never written (its entries would be lost). The traceability index is
built again before the commit. If the new edition makes the project
unreadable, the files are put back and the history keeps its last commit.
"""

import logging
import os
import tempfile
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from strictdoc.core.project_config import ProjectConfig
from strictdoc.features.dependencies.dependency_file import (
    Dependency,
    DependencyFileError,
    DependencyLoad,
    get_shown_value,
    load_dependencies,
    save_dependencies,
)
from strictdoc.features.dependencies.edition_banner import (
    create_parent_filter,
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
from strictdoc.features.git_config.committer import GitCommitter
from strictdoc.features.hierarchy.suspect import (
    Baseline,
    BaselineError,
    baseline_all,
    baseline_path,
    record_links,
    suspect_fields,
)
from strictdoc.features.i18n.i18n import gettext
from strictdoc.helpers.exception import StrictDocException
from strictdoc.helpers.file_system import file_open_read_bytes

logger = logging.getLogger(__name__)

HTTP_NOT_FOUND = 404
HTTP_CONFLICT = 409
HTTP_INTERNAL_ERROR = 500


class SwitchRefusal(Exception):
    """
    The move was refused and nothing was changed.

    The messages are ready to show, in the language of the moment.
    """

    def __init__(self, status_code: int, messages: Sequence[str]) -> None:
        super().__init__(status_code)
        self.status_code: int = status_code
        self.messages: Tuple[str, ...] = tuple(messages)


def switch_edition(
    *,
    project_config: ProjectConfig,
    traceability_index: Any,
    committer: Optional[GitCommitter],
    rebuild: Callable[[], None],
    alias: str,
    edition: str,
) -> Dependency:
    """
    Make the dependency of the alias follow the edition that it is offered.

    The index is built again with rebuild before the commit. Raises
    SwitchRefusal; then the files are as they were. Returns the new entry of
    the file.
    """
    project_root = get_project_root_folder(project_config)
    if project_root is None:
        raise SwitchRefusal(
            HTTP_INTERNAL_ERROR,
            [gettext("The dependencies cannot be managed here.")],
        )
    load = load_dependencies(project_root)
    if load.exists and not load.is_valid:
        raise SwitchRefusal(
            HTTP_CONFLICT,
            [
                gettext(
                    "The file of the dependencies is invalid: it is not "
                    "changed."
                ),
                *(error_.message for error_ in load.errors),
            ],
        )
    dependency = load.dependencies.find(alias)
    if dependency is None:
        raise SwitchRefusal(HTTP_NOT_FOUND, [_get_unknown_text(alias)])
    update = _find_update(project_config, load, dependency, edition)
    baseline_file = baseline_path(project_config)
    baseline, is_baseline_changed = prepare_baseline(
        project_config, traceability_index, baseline_file, alias
    )
    try:
        new_file = load.dependencies.set_edition(alias, edition)
    except DependencyFileError as error:
        raise SwitchRefusal(
            HTTP_CONFLICT, [error_.message for error_ in error.errors]
        ) from error
    paths = [load.path]
    if baseline is not None and is_baseline_changed:
        paths.append(baseline_file)
    before = {path_: read_file_bytes(path_) for path_ in paths}
    try:
        if baseline is not None and is_baseline_changed:
            baseline.save(baseline_file)
        save_dependencies(project_root, new_file)
    except Exception as error:  # noqa: BLE001
        # Whatever stopped the writing, the files are put back.
        restore_files(before)
        logger.warning("The edition was not changed: %s.", error)
        raise SwitchRefusal(
            HTTP_INTERNAL_ERROR,
            [gettext("The change cannot be saved: nothing is changed.")],
        ) from error
    rebuild_or_restore(rebuild, before)
    committed = _commit(
        committer, paths, update.candidate, alias, before, rebuild
    )
    if (
        committed
        and committer is not None
        and committer.after_commit is not None
    ):
        try:
            committer.after_commit()
        except Exception:
            logger.exception("git: the function after a commit failed.")
    changed = new_file.find(alias)
    assert changed is not None
    return changed


def prepare_baseline(
    project_config: ProjectConfig,
    traceability_index: Any,
    path: str,
    alias: str,
) -> Tuple[Optional[Baseline], bool]:
    """
    The reviewed state with the links of the dependency, as they are with the
    edition that is followed now, and whether it changed. None when the
    project does not follow the suspect links.
    """
    if not project_config.suspect_links:
        return None, False
    fields = suspect_fields(project_config)
    try:
        baseline = Baseline.load(path)
    except BaselineError as error:
        raise SwitchRefusal(
            HTTP_CONFLICT,
            [
                gettext(
                    "The reviewed state of the links cannot be read: the "
                    "edition is not changed."
                )
            ],
        ) from error
    if not os.path.isfile(path):
        # Nobody reviewed the links yet: they are all taken as they are now.
        baseline_all(traceability_index, baseline, fields)
        return baseline, True
    count = record_links(
        traceability_index,
        baseline,
        fields,
        create_parent_filter(traceability_index, alias),
    )
    return baseline, count > 0


def rebuild_or_restore(
    rebuild: Callable[[], None], before: Dict[str, Optional[bytes]]
) -> None:
    """
    Build the index again after a change of the dependencies was written: a
    move to another edition, or the addition or the removal of a dependency.
    When the build fails, the files are put back, the index is built again
    from them and the change is refused (500), so the project stays as it was.

    A failure that comes from elsewhere (the export, the disk) puts the files
    back as well. Only the text of the project's own error is shown.
    """
    try:
        rebuild()
    except Exception as error:  # noqa: BLE001
        restore_files(before)
        rebuild_after_restore(rebuild)
        logger.warning("The dependencies were not changed: %s.", error)
        raise SwitchRefusal(
            HTTP_INTERNAL_ERROR,
            [
                gettext(
                    "The project cannot be read with this change: nothing is "
                    "changed."
                ),
                *(
                    [str(error)]
                    if isinstance(error, StrictDocException)
                    else []
                ),
            ],
        ) from error


def rebuild_after_restore(rebuild: Callable[[], None]) -> None:
    """Read the project again after the files were put back."""
    try:
        rebuild()
    except Exception:
        logger.exception("The project could not be read again.")


def unstage_files(committer: GitCommitter, paths: Sequence[str]) -> None:
    """
    Take the files out of the staging area of Git, after a commit that failed
    once they were added. Best effort: the files are already as they were.
    """
    try:
        repository = committer.service.open_repository(paths[0])
        try:
            root = str(repository.working_tree_dir)
            repository.git.reset(
                "--quiet",
                "--",
                *[os.path.relpath(path_, root) for path_ in paths],
            )
        finally:
            repository.close()
    except Exception as error:  # noqa: BLE001
        logger.warning("The files were not taken out of the commit: %s.", error)


def read_file_bytes(path: str) -> Optional[bytes]:
    """The bytes of a file, or None when it does not exist."""
    if not os.path.isfile(path):
        return None
    with file_open_read_bytes(path) as file_:
        return file_.read()


def restore_files(before: Dict[str, Optional[bytes]]) -> None:
    """Put the files back as read_file_bytes found them."""
    for path_, data_ in before.items():
        _restore(path_, data_)


def _get_unknown_text(alias: str) -> str:
    return gettext("The project has no dependency %(alias)s.") % {
        "alias": get_shown_value(alias)
    }


def _find_update(
    project_config: ProjectConfig,
    load: DependencyLoad,
    dependency: Dependency,
    edition: str,
) -> EditionUpdate:
    """
    The proposal that the move follows: it must be noted and its tree must be
    in the cache. The tree is read again with find_edition_folder.
    """
    cache_root = get_dependency_cache_root(
        os.path.abspath(project_config.output_dir)
    )
    values = {
        "edition": get_shown_value(edition),
        "alias": get_shown_value(dependency.alias),
    }
    for update_ in read_edition_updates(
        cache_root, load.dependencies.dependencies
    ):
        if update_.dependency == dependency and update_.next_edition == edition:
            if find_edition_folder(cache_root, update_.candidate) is None:
                raise SwitchRefusal(
                    HTTP_CONFLICT,
                    [
                        gettext(
                            "The edition %(edition)s of %(alias)s has not "
                            "been fetched yet. Update the project, then try "
                            "again."
                        )
                        % values
                    ],
                )
            return update_
    raise SwitchRefusal(
        HTTP_CONFLICT,
        [
            gettext(
                "The edition %(edition)s of %(alias)s is no longer proposed. "
                "Reload the page."
            )
            % values
        ],
    )


def _commit(
    committer: Optional[GitCommitter],
    paths: List[str],
    candidate: Dependency,
    alias: str,
    before: Dict[str, Optional[bytes]],
    rebuild: Callable[[], None],
) -> bool:
    if committer is None:
        return False
    message = f"feat(doc): follow {candidate.tag} for {alias}"
    try:
        return committer.service.commit_paths(
            paths, message, committer.author_provider()
        )
    except Exception as error:  # noqa: BLE001
        restore_files(before)
        unstage_files(committer, paths)
        rebuild_after_restore(rebuild)
        logger.warning("The edition was not committed: %s.", error)
        raise SwitchRefusal(
            HTTP_INTERNAL_ERROR,
            [
                gettext(
                    "The change cannot be recorded in the history of the "
                    "project: nothing is changed."
                )
            ],
        ) from error


def _restore(path: str, data: Optional[bytes]) -> None:
    """
    Put a file back as it was: its bytes, or no file when it did not exist.
    """
    try:
        if data is None:
            if os.path.lexists(path):
                os.unlink(path)
            return
        file_descriptor, temporary = tempfile.mkstemp(
            dir=os.path.dirname(os.path.abspath(path)),
            prefix=".restore",
            suffix=".tmp",
        )
        try:
            with os.fdopen(file_descriptor, "wb") as file_:
                file_.write(data)
            os.replace(temporary, path)
        except BaseException:
            if os.path.exists(temporary):
                os.unlink(temporary)
            raise
    except OSError as error:
        logger.warning("A file was not put back: %s.", error)
