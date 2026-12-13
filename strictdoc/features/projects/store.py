"""
What the administrators change while the server runs: the projects they have
created. One JSON file, written atomically, next to the registry file (the
registry file lists the projects that a deployment defines; this file lists
the others).

    {"projects": {"revalto": {"title": "...", "created_by": "ann", "created": "..."}}}

The members of a project come from the Keycloak groups, not from this file.
An older file may hold a key "members": it is never read for a role, and the
next write keeps it as it was. stored_member_count tells how many it holds.
"""

import json
import os
import tempfile
import threading
from typing import Dict

from strictdoc.helpers.exception import StrictDocException


class ProjectStore:
    def __init__(self, path: str) -> None:
        self.path = path
        self._lock = threading.RLock()

    # -- reading ------------------------------------------------------------

    def _load(self) -> Dict[str, Dict[str, Dict[str, object]]]:
        try:
            with open(self.path, encoding="utf8") as file_:
                data = json.load(file_)
        except FileNotFoundError:
            data = {}
        except (OSError, ValueError) as exception_:
            raise StrictDocException(
                f"The project store {self.path} cannot be read: {exception_}."
            ) from exception_
        data.setdefault("projects", {})
        return data  # type: ignore[no-any-return]

    def projects(self) -> Dict[str, Dict[str, str]]:
        with self._lock:
            return dict(self._load()["projects"])  # type: ignore[arg-type]

    def stored_member_count(self) -> int:
        """
        The members that an older file holds. They give no role: this is only
        to warn about them.
        """
        with self._lock:
            members = self._load().get("members", {})
            return sum(len(users_) for users_ in members.values())

    # -- writing ------------------------------------------------------------

    def _save(self, data: Dict[str, Dict[str, Dict[str, object]]]) -> None:
        folder = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(folder, exist_ok=True)
        handle, temporary = tempfile.mkstemp(dir=folder, suffix=".tmp")
        try:
            with os.fdopen(handle, "w", encoding="utf8") as file_:
                json.dump(data, file_, indent=2, sort_keys=True)
            os.replace(temporary, self.path)
        except BaseException:
            if os.path.exists(temporary):
                os.unlink(temporary)
            raise

    def add_project(
        self, slug: str, title: str, created_by: str, created: str
    ) -> None:
        with self._lock:
            data = self._load()
            data["projects"][slug] = {
                "title": title,
                "created_by": created_by,
                "created": created,
            }
            self._save(data)
