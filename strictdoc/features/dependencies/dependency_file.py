"""
The dependencies of a project on documents of other projects.

A project declares them in strictdoc_dependencies.json, at its root, next to
trace_baseline.json. The application writes the file and Git tracks it. It
holds one object with exactly two keys:

    {
      "version": 1,
      "dependencies": [
        {"alias": "PLT", "project": "Satellites/Platform",
         "document": "PLT-SRS", "edition": "A"}
      ]
    }

- version: the integer 1 (not true, not 1.0, not "1").
- dependencies: a list of 100 entries at most, each an object with exactly
  the four keys alias, project, document and edition, all texts. No other key
  is read: the file holds no address, host, local path, token or Python
  configuration.
- alias: 1 to 16 capital letters, digits or underscores, starting with a
  letter. The UIDs of the upstream document are used as ALIAS:UID.
- project: the GitLab path of the project under the root of the projects, 1
  to 5 names separated by "/", none of them the name of a group of the roles.
- document: the UID of the upstream document, a name that can start a tag.
- edition: the exact edition that is followed (A1, A, B1, ZA1...), 16
  characters at most. The tag of the upstream document is
  <document>/<edition>.

An absent or an invalid file never stops a project from opening: an absent
file gives no dependency and no error, an invalid file gives no dependency
(all or nothing) and the list of its errors, for the screens to show.
load_dependencies reads the file again on each call and never raises for its
content.
"""

import json
import logging
import os
import re
import stat
import tempfile
from dataclasses import dataclass, replace
from typing import (
    Any,
    Collection,
    Dict,
    List,
    Optional,
    Sequence,
    Set,
    Tuple,
)

from strictdoc.features.git_config.versioning import (
    TAG_PATTERN,
    InvalidDocumentPrefix,
    document_prefix,
    document_tag,
)
from strictdoc.features.i18n.i18n import gettext
from strictdoc.helpers.file_system import file_open_read_utf8

logger = logging.getLogger(__name__)

DEPENDENCIES_FILE_NAME = "strictdoc_dependencies.json"
FORMAT_VERSION = 1
MAXIMUM_FILE_BYTES = 64 * 1024
MAXIMUM_DEPENDENCIES = 100
MAXIMUM_DOCUMENT_LENGTH = 128
MAXIMUM_EDITION_LENGTH = 16
ALIAS_PATTERN = re.compile(r"^[A-Z][A-Z0-9_]{0,15}$")
# The letters of an edition that the application can name: A to Z, then ZA to
# ZZ, then ZZA... (see next_letters of versioning.py). HEAD is not one.
EDITION_LETTERS_PATTERN = re.compile(r"^Z*[A-Z]$")
# Copy of the rules of features/desktop/project_creation.py: this module must
# not import the desktop. A test checks that the copies stay equal.
PATH_SEGMENT_PATTERN = re.compile(
    r"^[A-Za-z0-9](?:[A-Za-z0-9_-]{0,62}[A-Za-z0-9])?$"
)
MAXIMUM_PATH_SEGMENTS = 5
# Copy of the keys of GROUP_ROLES of features/roles/role_service.py.
RESERVED_PATH_NAMES = (
    "readers",
    "reviewers",
    "authors",
    "publishers",
    "admins",
)
QUALIFIED_UID_SEPARATOR = ":"
ENTRY_KEYS = ("alias", "project", "document", "edition")

TOP_LEVEL_KEYS = ("version", "dependencies")
MAXIMUM_SHOWN_LENGTH = 80


class DependencyError(ValueError):
    """
    One refused value of the file.

    The code names the message, the parameters fill it. The text is translated
    when it is read, not when the error is raised: the language of the
    computer can change in between.
    """

    def __init__(
        self, code: str, parameters: Optional[Dict[str, str]] = None
    ) -> None:
        super().__init__(code)
        self.code: str = code
        self.parameters: Dict[str, str] = (
            parameters if parameters is not None else {}
        )

    @property
    def message(self) -> str:
        values = {"name": DEPENDENCIES_FILE_NAME}
        values.update(self.parameters)
        return _get_template(self.code) % values

    def __str__(self) -> str:
        return self.message


class DependencyFileError(ValueError):
    """
    A refused file: at least one error, in the order of the file.
    """

    def __init__(self, errors: Tuple[DependencyError, ...]) -> None:
        super().__init__(errors)
        self.errors: Tuple[DependencyError, ...] = errors

    def __str__(self) -> str:
        return "\n".join(error_.message for error_ in self.errors)


@dataclass(frozen=True)
class Dependency:
    alias: str
    project: str
    document: str
    edition: str

    @property
    def tag(self) -> str:
        """
        The tag of the followed edition in the upstream: SYS-SPEC/B1.
        """
        return document_tag(self.document, self.edition)

    def qualify(self, uid: str) -> str:
        """
        The UID of an upstream node as this project writes it.
        """
        return f"{self.alias}{QUALIFIED_UID_SEPARATOR}{uid}"


@dataclass(frozen=True)
class DependencyFile:
    dependencies: Tuple[Dependency, ...] = ()

    def __post_init__(self) -> None:
        # A file that the reading would refuse cannot exist, so it cannot be
        # written either.
        errors = _validate_dependencies(self.dependencies, None)
        if len(errors) > 0:
            raise DependencyFileError(tuple(errors))
        object.__setattr__(
            self,
            "dependencies",
            tuple(
                sorted(
                    self.dependencies,
                    key=lambda dependency_: dependency_.alias,
                )
            ),
        )

    def aliases(self) -> Tuple[str, ...]:
        return tuple(dependency_.alias for dependency_ in self.dependencies)

    def find(self, alias: str) -> Optional[Dependency]:
        for dependency_ in self.dependencies:
            if dependency_.alias == alias:
                return dependency_
        return None

    def to_text(self) -> str:
        """
        The text that the application writes.

        It is sorted by alias, with one line per dependency, so that a new
        edition changes one line and a Git merge stays local.
        """
        if len(self.dependencies) == 0:
            lines = '  "dependencies": []\n'
        else:
            entries = ",\n".join(
                "    " + _entry_text(dependency_)
                for dependency_ in self.dependencies
            )
            lines = f'  "dependencies": [\n{entries}\n  ]\n'
        return '{\n  "version": ' + str(FORMAT_VERSION) + ",\n" + lines + "}\n"

    def set_edition(self, alias: str, edition: str) -> "DependencyFile":
        """
        The file where the dependency of the alias follows the edition.
        """
        dependency = self.find(alias)
        if dependency is None:
            raise DependencyFileError(
                (
                    DependencyError(
                        "unknown_alias", {"alias": get_shown_value(alias)}
                    ),
                )
            )
        changed = replace(dependency, edition=edition)
        return _build_file(
            tuple(
                changed if dependency_ is dependency else dependency_
                for dependency_ in self.dependencies
            ),
            None,
        )

    def with_dependency(
        self, dependency: Dependency, *, own_project: Optional[str] = None
    ) -> "DependencyFile":
        """
        The file with one more dependency, validated as a whole.
        """
        return _build_file(self.dependencies + (dependency,), own_project)

    def without_dependency(self, alias: str) -> "DependencyFile":
        """
        The file without the dependency of the alias.
        """
        if self.find(alias) is None:
            raise DependencyFileError(
                (
                    DependencyError(
                        "unknown_alias", {"alias": get_shown_value(alias)}
                    ),
                )
            )
        return _build_file(
            tuple(
                dependency_
                for dependency_ in self.dependencies
                if dependency_.alias != alias
            ),
            None,
        )


@dataclass(frozen=True)
class DependencyLoad:
    path: str
    exists: bool
    # Empty when the file is absent or invalid.
    dependencies: DependencyFile
    errors: Tuple[DependencyError, ...]

    @property
    def is_valid(self) -> bool:
        return len(self.errors) == 0


def get_dependencies_path(project_root: str) -> str:
    return os.path.join(project_root, DEPENDENCIES_FILE_NAME)


def parse_dependencies(
    text: str, *, own_project: Optional[str] = None
) -> DependencyFile:
    """
    The dependencies that a text declares.

    Raises DependencyFileError: the first error of the structure, or all the
    errors of the entries.
    """
    if text.startswith("\ufeff"):
        text = text[1:]
    data = _parse_json(text)
    if not isinstance(data, dict) or set(data) != set(TOP_LEVEL_KEYS):
        raise DependencyFileError((DependencyError("structure"),))
    version = data["version"]
    if type(version) is not int or version != FORMAT_VERSION:
        raise DependencyFileError(
            (
                DependencyError(
                    "version", {"version": get_shown_value(json.dumps(version))}
                ),
            )
        )
    entries = data["dependencies"]
    if type(entries) is not list or len(entries) > MAXIMUM_DEPENDENCIES:
        raise DependencyFileError(
            (DependencyError("list", {"count": str(MAXIMUM_DEPENDENCIES)}),)
        )
    checker = _EntryChecker(own_project)
    errors: List[DependencyError] = []
    dependencies: List[Dependency] = []
    for number_, entry_ in enumerate(entries, start=1):
        if (
            type(entry_) is not dict
            or set(entry_) != set(ENTRY_KEYS)
            or any(type(value_) is not str for value_ in entry_.values())
        ):
            errors.append(
                DependencyError("entry_keys", {"number": str(number_)})
            )
            continue
        dependency = Dependency(
            alias=entry_["alias"],
            project=entry_["project"],
            document=entry_["document"],
            edition=entry_["edition"],
        )
        errors.extend(checker.check(number_, dependency))
        dependencies.append(dependency)
    if len(errors) > 0:
        raise DependencyFileError(tuple(errors))
    return DependencyFile(tuple(dependencies))


def load_dependencies(
    project_root: str, *, own_project: Optional[str] = None
) -> DependencyLoad:
    """
    The dependencies of the project.

    Never raises for the content of the file: an absent file gives no
    dependency and no error, an invalid file gives no dependency and its
    errors (logged as warnings). The file is read again on each call.
    """
    path = get_dependencies_path(project_root)
    if not os.path.lexists(path):
        return DependencyLoad(path, False, DependencyFile(), ())
    dependency_file, errors = _read_file(path, own_project)
    for error_ in errors:
        logger.warning("%s: %s", path, error_.message)
    return DependencyLoad(path, True, dependency_file, errors)


def save_dependencies(
    project_root: str, dependency_file: DependencyFile
) -> str:
    """
    Replaces the file, all at once, and returns its path.

    The text goes to a temporary file in the same folder, then a rename puts
    it in place.
    """
    path = get_dependencies_path(project_root)
    directory = os.path.dirname(os.path.abspath(path))
    file_descriptor, temporary = tempfile.mkstemp(
        dir=directory, prefix=".strictdoc_dependencies", suffix=".tmp"
    )
    try:
        with os.fdopen(
            file_descriptor, "w", encoding="utf-8", newline="\n"
        ) as file_:
            file_.write(dependency_file.to_text())
        os.replace(temporary, path)
    except BaseException:
        if os.path.exists(temporary):
            os.unlink(temporary)
        raise
    return path


def check_alias(alias: str, number: int) -> Optional[DependencyError]:
    if ALIAS_PATTERN.fullmatch(alias) is None:
        return DependencyError(
            "alias", {"number": str(number), "alias": get_shown_value(alias)}
        )
    return None


def check_project(
    project: str, number: int, *, own_project: Optional[str] = None
) -> Optional[DependencyError]:
    segments = project.split("/")
    if len(segments) > MAXIMUM_PATH_SEGMENTS or any(
        PATH_SEGMENT_PATTERN.fullmatch(segment_) is None
        for segment_ in segments
    ):
        return DependencyError(
            "project",
            {"number": str(number), "project": get_shown_value(project)},
        )
    for segment_ in segments:
        if segment_.casefold() in RESERVED_PATH_NAMES:
            return DependencyError(
                "project_reserved",
                {"number": str(number), "name": get_shown_value(segment_)},
            )
    if (
        own_project is not None
        and project.casefold() == own_project.strip("/").casefold()
    ):
        return DependencyError(
            "own_project",
            {"number": str(number), "project": get_shown_value(project)},
        )
    return None


def check_document(document: str, number: int) -> Optional[DependencyError]:
    if len(document) == 0:
        return DependencyError("document_missing", {"number": str(number)})
    try:
        if len(document) <= MAXIMUM_DOCUMENT_LENGTH:
            document_prefix(document)
            return None
    except InvalidDocumentPrefix:
        pass
    return DependencyError(
        "document", {"number": str(number), "uid": get_shown_value(document)}
    )


def check_edition(edition: str, number: int) -> Optional[DependencyError]:
    match = TAG_PATTERN.fullmatch(edition)
    if (
        len(edition) > MAXIMUM_EDITION_LENGTH
        or match is None
        or EDITION_LETTERS_PATTERN.fullmatch(match.group(1)) is None
    ):
        return DependencyError(
            "edition",
            {"number": str(number), "edition": get_shown_value(edition)},
        )
    return None


def split_qualified_uid(
    uid: str, aliases: Collection[str]
) -> Optional[Tuple[str, str]]:
    """
    The alias and the upstream UID of a UID written ALIAS:UID.

    The result is None when the head is not a declared alias or the rest is
    empty. The cut is at the first ":" so that SYS:A:1 gives ("SYS", "A:1").
    """
    head, separator, rest = uid.partition(QUALIFIED_UID_SEPARATOR)
    if len(separator) == 0 or len(rest) == 0 or head not in aliases:
        return None
    return head, rest


def get_shown_value(value: str) -> str:
    """
    A value of the file for a message: short and without control marks.
    """
    if len(value) > MAXIMUM_SHOWN_LENGTH:
        value = value[: MAXIMUM_SHOWN_LENGTH - 1] + "…"
    return "".join(
        character_ if character_.isprintable() else "?" for character_ in value
    )


def _get_template(code: str) -> str:
    if code == "not_a_file":
        return gettext(
            "The file %(name)s is not a file of the project folder: it is "
            "not read."
        )
    if code == "too_large":
        return gettext(
            "The file %(name)s is larger than %(size)s kilobytes: it is not "
            "read."
        )
    if code == "unreadable":
        return gettext("The file %(name)s cannot be read as UTF-8 text.")
    if code == "json":
        return gettext(
            "The file %(name)s is not valid JSON text at line %(line)s: it "
            "is not read."
        )
    if code == "duplicate_key":
        return gettext("The file %(name)s repeats the key %(key)s.")
    if code == "structure":
        return gettext(
            "The file %(name)s must hold one object with the keys version "
            "and dependencies, and no other key."
        )
    if code == "version":
        return gettext(
            "The file %(name)s has the format %(version)s; this application "
            "reads the format 1. Update the application."
        )
    if code == "list":
        return gettext(
            "The key dependencies must be a list of at most %(count)s "
            "dependencies."
        )
    if code == "entry_keys":
        return gettext(
            "Dependency %(number)s must be an object with the keys alias, "
            "project, document and edition, each a text, and no other key."
        )
    if code == "alias":
        return gettext(
            "Dependency %(number)s: the alias %(alias)s is not valid: use 1 "
            "to 16 capital letters, digits or underscores, starting with a "
            "letter."
        )
    if code == "duplicate_alias":
        return gettext(
            "Dependency %(number)s: another dependency already has the "
            "alias %(alias)s."
        )
    if code == "project":
        return gettext(
            "Dependency %(number)s: the project path %(project)s is not "
            'valid: use 1 to 5 names separated by "/", each of 1 to 64 '
            'letters, digits, "-" or "_", starting and ending with a letter '
            "or a digit."
        )
    if code == "project_reserved":
        return gettext(
            "Dependency %(number)s: the name %(name)s is kept for the "
            "groups of the roles and cannot be part of a project path."
        )
    if code == "own_project":
        return gettext(
            "Dependency %(number)s: the project %(project)s is this "
            "project; a project cannot depend on itself."
        )
    if code == "document_missing":
        return gettext(
            "Dependency %(number)s has no document identifier (UID)."
        )
    if code == "document":
        return gettext(
            "Dependency %(number)s: the document identifier %(uid)s cannot "
            "name a version: use at most 128 letters without accents, "
            "digits, dots, dashes and underscores, and begin with a letter "
            "or a digit."
        )
    if code == "edition":
        return gettext(
            "Dependency %(number)s: %(edition)s is not an edition: write it "
            "as A1, A, B1 or B."
        )
    if code == "duplicate_document":
        return gettext(
            "Dependency %(number)s: the document %(uid)s of the project "
            "%(project)s is already the dependency %(alias)s."
        )
    if code == "unknown_alias":
        return gettext("No dependency has the alias %(alias)s.")
    if code == "server_url":
        return gettext(
            "The server address in the settings cannot fetch a dependency: "
            "give an https or http address without a user name, password, "
            "query or fragment."
        )
    if code == "projects_root":
        return gettext(
            "The root of the projects in the settings is not valid: %(root)s."
        )
    raise AssertionError(f"Unknown dependency error code: {code}")


def _entry_text(dependency: Dependency) -> str:
    return (
        "{"
        f'"alias": {json.dumps(dependency.alias)}, '
        f'"project": {json.dumps(dependency.project)}, '
        f'"document": {json.dumps(dependency.document)}, '
        f'"edition": {json.dumps(dependency.edition)}'
        "}"
    )


def _build_file(
    dependencies: Sequence[Dependency], own_project: Optional[str]
) -> DependencyFile:
    # The constructor checks the rules of the reading. Only the project of this
    # project is a rule of the caller.
    if own_project is not None:
        errors = _validate_dependencies(dependencies, own_project)
        if len(errors) > 0:
            raise DependencyFileError(tuple(errors))
    return DependencyFile(tuple(dependencies))


def _validate_dependencies(
    dependencies: Sequence[Dependency], own_project: Optional[str]
) -> List[DependencyError]:
    """
    The errors of a whole file, with the rules of the reading.
    """
    if not isinstance(dependencies, (tuple, list)):
        # Not a list of entries: the first entry is the one that is wrong.
        return [DependencyError("entry_keys", {"number": "1"})]
    if len(dependencies) > MAXIMUM_DEPENDENCIES:
        return [DependencyError("list", {"count": str(MAXIMUM_DEPENDENCIES)})]
    checker = _EntryChecker(own_project)
    errors: List[DependencyError] = []
    for number_, dependency_ in enumerate(dependencies, start=1):
        if not isinstance(dependency_, Dependency) or any(
            type(value_) is not str
            for value_ in (
                dependency_.alias,
                dependency_.project,
                dependency_.document,
                dependency_.edition,
            )
        ):
            errors.append(
                DependencyError("entry_keys", {"number": str(number_)})
            )
            continue
        errors.extend(checker.check(number_, dependency_))
    return errors


class _RepeatedKey(ValueError):
    def __init__(self, key: str) -> None:
        super().__init__(key)
        self.key: str = key


def _reject_repeated_keys(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    for key_, value_ in pairs:
        if key_ in result:
            raise _RepeatedKey(key_)
        result[key_] = value_
    return result


def _reject_constant(name: str) -> Any:
    # NaN and Infinity are not JSON.
    raise ValueError(name)


def _parse_json(text: str) -> Any:
    try:
        return json.loads(
            text,
            object_pairs_hook=_reject_repeated_keys,
            parse_constant=_reject_constant,
        )
    except _RepeatedKey as exception_:
        raise DependencyFileError(
            (
                DependencyError(
                    "duplicate_key", {"key": get_shown_value(exception_.key)}
                ),
            )
        ) from None
    except json.JSONDecodeError as exception_:
        line = exception_.lineno
    except (ValueError, RecursionError):
        line = 1
    raise DependencyFileError((DependencyError("json", {"line": str(line)}),))


def _read_file(
    path: str, own_project: Optional[str]
) -> Tuple[DependencyFile, Tuple[DependencyError, ...]]:
    """
    Reads an existing file.

    The result is the dependencies and no error, or no dependency and the
    errors that refuse the file.
    """
    empty = DependencyFile()
    if os.path.islink(path) or not os.path.isfile(path):
        return empty, (DependencyError("not_a_file"),)
    too_large = DependencyError(
        "too_large", {"size": str(MAXIMUM_FILE_BYTES // 1024)}
    )
    try:
        if os.path.getsize(path) > MAXIMUM_FILE_BYTES:
            return empty, (too_large,)
        with file_open_read_utf8(path) as file_:
            # If a link replaced the file after the check above, the opening
            # followed it: the opened file must be the one that the path
            # names.
            if not _is_same_file(path, file_.fileno()):
                return empty, (DependencyError("not_a_file"),)
            text = file_.read(MAXIMUM_FILE_BYTES + 1)
    except (OSError, UnicodeDecodeError):
        return empty, (DependencyError("unreadable"),)
    if len(text) > MAXIMUM_FILE_BYTES:
        return empty, (too_large,)
    try:
        return parse_dependencies(text, own_project=own_project), ()
    except DependencyFileError as exception_:
        return empty, exception_.errors


def _is_same_file(path: str, file_descriptor: int) -> bool:
    status = os.lstat(path)
    return not stat.S_ISLNK(status.st_mode) and os.path.samestat(
        status, os.fstat(file_descriptor)
    )


class _EntryChecker:
    """
    The rules of the entries, one by one, with the duplicates.
    """

    def __init__(self, own_project: Optional[str]) -> None:
        self._own_project = own_project
        self._aliases: Set[str] = set()
        self._documents: Dict[Tuple[str, str], str] = {}

    def check(
        self, number: int, dependency: Dependency
    ) -> List[DependencyError]:
        errors: List[DependencyError] = []
        alias_error = check_alias(dependency.alias, number)
        project_error = check_project(
            dependency.project, number, own_project=self._own_project
        )
        document_error = check_document(dependency.document, number)
        edition_error = check_edition(dependency.edition, number)
        for error_ in (
            alias_error,
            project_error,
            document_error,
            edition_error,
        ):
            if error_ is not None:
                errors.append(error_)
        if alias_error is None:
            if dependency.alias in self._aliases:
                errors.append(
                    DependencyError(
                        "duplicate_alias",
                        {
                            "number": str(number),
                            "alias": get_shown_value(dependency.alias),
                        },
                    )
                )
            else:
                self._aliases.add(dependency.alias)
        if project_error is None and document_error is None:
            key = (dependency.project.casefold(), dependency.document)
            first_alias = self._documents.get(key)
            if first_alias is not None:
                errors.append(
                    DependencyError(
                        "duplicate_document",
                        {
                            "number": str(number),
                            "uid": get_shown_value(dependency.document),
                            "project": get_shown_value(dependency.project),
                            "alias": get_shown_value(first_alias),
                        },
                    )
                )
            else:
                self._documents[key] = dependency.alias
        return errors
