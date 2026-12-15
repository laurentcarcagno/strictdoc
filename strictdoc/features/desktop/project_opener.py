"""
The opening of a project chosen in the catalog: the clone of its repository
into the folder of the user, the memory of that folder, and the web server of
the project (project_servers.py).

The work takes seconds, so a job does it in a thread and the screen polls the
state of the job.
"""

import threading
import uuid
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Dict, Optional

from strictdoc.features.desktop.git_access import GitAccess
from strictdoc.features.desktop.project_servers import ProjectServerManager
from strictdoc.features.desktop.settings import load_settings, save_settings
from strictdoc.features.desktop.workspace import (
    WorkspaceError,
    clone_project,
)
from strictdoc.features.i18n.i18n import gettext
from strictdoc.features.project_catalog.catalog import CatalogProject


class JobState(str, Enum):
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class JobStep(str, Enum):
    CLONING = "cloning"
    OPENING = "opening"


@dataclass
class OpenJob:
    job_id: str
    project_title: str
    state: JobState = JobState.RUNNING
    step: JobStep = JobStep.OPENING
    # The message of a failed job, for the user.
    message: str = ""
    # The address that shows the project, once the job is done.
    url: str = ""
    # The project that the job opens, to know that it is being opened.
    identifier: str = ""


class ProjectOpener:
    """The jobs that clone a project, remember its folder and open it."""

    def __init__(
        self,
        *,
        manager: ProjectServerManager,
        settings_path: Optional[Path] = None,
        git_access: Optional[GitAccess] = None,
    ) -> None:
        self.manager: ProjectServerManager = manager
        self._git_access: Optional[GitAccess] = git_access
        self._settings_path: Optional[Path] = settings_path
        self._jobs: Dict[str, OpenJob] = {}
        self._lock: threading.Lock = threading.Lock()

    def start_job(
        self, project: CatalogProject, folder: str, *, is_clone_needed: bool
    ) -> OpenJob:
        job = OpenJob(
            job_id=uuid.uuid4().hex,
            project_title=project.title,
            identifier=project.identifier,
            step=JobStep.CLONING if is_clone_needed else JobStep.OPENING,
        )
        # The job is known first: `is_job_running` is true from here on.
        with self._lock:
            self._jobs[job.job_id] = job
        if not is_clone_needed:
            # The folder is already there: the settings keep it before the
            # caller tells the send queue about the change. The queue checks
            # that a folder is still kept before it looks at it, and again
            # once it holds the gate of the project, so it does not send from
            # the old folder.
            try:
                self.remember_folder(project.identifier, folder)
            except OSError as exception_:
                job.message = gettext(
                    "The project cannot be opened: %(reason)s"
                ) % {"reason": exception_}
                job.state = JobState.FAILED
                return job
        thread = threading.Thread(
            target=self._run_job,
            args=(job, project, folder, is_clone_needed),
            name="strictdoc-open-project",
            daemon=True,
        )
        thread.start()
        return job

    def get_job(self, job_id: str) -> Optional[OpenJob]:
        with self._lock:
            return self._jobs.get(job_id)

    def is_job_running(self, identifier: str) -> bool:
        """True while a job of this project clones it or starts its server."""
        with self._lock:
            return any(
                job_.identifier == identifier and job_.state is JobState.RUNNING
                for job_ in self._jobs.values()
            )

    def forget_folder(self, identifier: str, folder: str) -> bool:
        """
        Stop keeping the folder of a project. It returns False, and writes
        nothing, when the settings keep another folder (or none) for it: the
        caller was looking at an old state. The folder itself is not touched.
        """
        with self._lock:
            settings = load_settings(self._settings_path)
            if settings.project_folders.get(identifier) != folder:
                return False
            del settings.project_folders[identifier]
            save_settings(settings, self._settings_path)
            return True

    def remember_folder(self, identifier: str, folder: str) -> None:
        """Keep the folder of the project in the settings."""
        with self._lock:
            settings = load_settings(self._settings_path)
            settings.project_folders[identifier] = folder
            save_settings(settings, self._settings_path)

    def _run_job(
        self,
        job: OpenJob,
        project: CatalogProject,
        folder: str,
        is_clone_needed: bool,
    ) -> None:
        try:
            if is_clone_needed:
                clone_project(
                    project.clone_url, folder, git_access=self._git_access
                )
                job.step = JobStep.OPENING
                self.remember_folder(project.identifier, folder)
            # A project that was just cloned is up to date.
            job.url = self.manager.open(
                project.identifier,
                folder,
                is_update_needed=not is_clone_needed,
            )
        except WorkspaceError as exception_:
            job.message = str(exception_)
            job.state = JobState.FAILED
        except (Exception, SystemExit) as exception_:  # noqa: BLE001
            # A project that cannot be read is a message in the screen, not a
            # lost thread.
            job.message = gettext(
                "The project cannot be opened: %(reason)s"
            ) % {"reason": exception_}
            job.state = JobState.FAILED
        else:
            job.state = JobState.DONE
