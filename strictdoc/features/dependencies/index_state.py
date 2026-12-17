"""
What the traceability index knows about the dependencies of a project.

The state lists the documents that came from the dependencies, the problems
that stopped a dependency from loading, and the relations and links to an
ALIAS:UID that no node answers. The screens read it to say what is wrong; the
builder prints it. This module imports nothing of the core, so that the index
can hold the state without a cycle.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

from strictdoc.features.dependencies.dependency_file import (
    ALIAS_PATTERN,
    QUALIFIED_UID_SEPARATOR,
    Dependency,
    DependencyLoad,
    get_shown_value,
)
from strictdoc.features.i18n.i18n import gettext

RELATION_LINK = "Link"


class DependencyProblemCode(Enum):
    FILE_INVALID = "file_invalid"
    NOT_FETCHED = "not_fetched"
    DOCUMENT_MISSING = "document_missing"
    DOCUMENT_AMBIGUOUS = "document_ambiguous"
    DOCUMENT_UNREADABLE = "document_unreadable"
    GRAMMAR_OUTSIDE_EDITION = "grammar_outside_edition"
    UNSUPPORTED = "unsupported"
    ALIAS_COLLISION = "alias_collision"
    FOLDER_COLLISION = "folder_collision"
    TOO_MANY_FILES = "too_many_files"


class UnresolvedReason(Enum):
    NOT_LOADED = "not_loaded"
    FILE_INVALID = "file_invalid"
    UNKNOWN_ALIAS = "unknown_alias"
    NOT_AVAILABLE = "not_available"
    UNKNOWN_UID = "unknown_uid"


@dataclass(frozen=True)
class DependencyProblem:
    """
    A dependency that is not loaded, or the whole file when the alias is None.

    The parameters fill the text; the text is translated when it is read.
    """

    code: DependencyProblemCode
    alias: Optional[str] = None
    parameters: Dict[str, str] = field(default_factory=dict)

    @property
    def message(self) -> str:
        values: Dict[str, str] = {
            "alias": self.alias if self.alias is not None else ""
        }
        values.update(self.parameters)
        return _get_problem_template(self.code) % values


@dataclass(frozen=True)
class UnresolvedRelation:
    """
    A Parent or Child relation, or a link, to an ALIAS:UID that is not there.
    """

    node_uid: str
    target_uid: str
    relation_type: str
    reason: UnresolvedReason
    parameters: Dict[str, str] = field(default_factory=dict)

    @property
    def message(self) -> str:
        values: Dict[str, str] = {
            "uid": get_shown_value(self.node_uid),
            "target": get_shown_value(self.target_uid),
        }
        values.update(self.parameters)
        if self.relation_type == RELATION_LINK:
            return _get_link_template() % values
        return _get_relation_template(self.reason) % values


@dataclass(frozen=True)
class ExternalDocument:
    """
    A document of a dependency, loaded from its edition in the cache.

    The tree path is the folder of the edition, the file path the file of the
    document in it.
    """

    dependency: Dependency
    document_mid: str
    tree_path: str
    file_path: str
    # The key of the grammar that the document imports, in the document tree.
    grammar_key: Optional[str] = None


@dataclass
class DependencyState:
    is_loaded: bool = False
    load: Optional[DependencyLoad] = None
    # By the MID of the document.
    external_documents: Dict[str, ExternalDocument] = field(
        default_factory=dict
    )
    problems: List[DependencyProblem] = field(default_factory=list)
    unresolved_relations: List[UnresolvedRelation] = field(default_factory=list)

    @staticmethod
    def not_loaded(load: Optional[DependencyLoad] = None) -> "DependencyState":
        """
        The state of a command that does not load the dependencies. The file
        that it read, if any, tells a project that declares none from one that
        does.
        """
        return DependencyState(is_loaded=False, load=load)

    def is_external(self, document: Any) -> bool:
        return self.get_external(document) is not None

    def get_external(self, document: Any) -> Optional[ExternalDocument]:
        """The entry of a document that comes from a dependency, or None."""
        if len(self.external_documents) == 0:
            return None
        return self.external_documents.get(str(document.reserved_mid))

    def classify_unresolved(
        self, target_uid: str
    ) -> Optional[Tuple[UnresolvedReason, Dict[str, str]]]:
        """
        Why an ALIAS:UID is not answered, or None for a UID that no alias
        could have written: a typing mistake stays an error.

        The head is cut at the first ":", as split_qualified_uid does, but it
        is not required to be a declared alias: it only has to look like one.
        A project without a file of dependencies cannot name an upstream UID,
        so an SRS:010 that no node answers is a mistake there. A file that
        declares no such alias is another case: the dependency may have been
        removed, and its relations stay.
        """
        head, separator, rest = target_uid.partition(QUALIFIED_UID_SEPARATOR)
        if (
            len(separator) == 0
            or len(rest) == 0
            or ALIAS_PATTERN.fullmatch(head) is None
        ):
            return None
        if self.load is not None and not self.load.exists:
            return None
        parameters: Dict[str, str] = {"alias": head}
        if not self.is_loaded or self.load is None:
            return UnresolvedReason.NOT_LOADED, parameters
        if not self.load.is_valid:
            return UnresolvedReason.FILE_INVALID, parameters
        dependency = self.load.dependencies.find(head)
        if dependency is None:
            return UnresolvedReason.UNKNOWN_ALIAS, parameters
        if any(
            external_.dependency.alias == head
            for external_ in self.external_documents.values()
        ):
            parameters["tag"] = dependency.tag
            parameters["upstream"] = get_shown_value(rest)
            return UnresolvedReason.UNKNOWN_UID, parameters
        return UnresolvedReason.NOT_AVAILABLE, parameters

    def classify_unavailable(
        self, target_uid: str
    ) -> Optional[Tuple[UnresolvedReason, Dict[str, str]]]:
        """
        Like classify_unresolved, but only for the UID of a dependency that the
        file declares: the edition is not there, or has no such UID. A command
        that does not load the dependencies counts too, once the file that it
        read declares the alias.

        A link in a text uses this one: a typing mistake whose head is no
        declared alias stays an error, as it was before the dependencies.
        """
        classified = self.classify_unresolved(target_uid)
        if classified is None:
            return None
        if classified[0] in (
            UnresolvedReason.NOT_AVAILABLE,
            UnresolvedReason.UNKNOWN_UID,
        ):
            return classified
        if (
            classified[0] is UnresolvedReason.NOT_LOADED
            and self.load is not None
            and self.load.is_valid
            and self.load.dependencies.find(classified[1]["alias"]) is not None
        ):
            return classified
        return None

    def get_invalid_file_message(self, target_uid: str) -> Optional[str]:
        """
        The text that says why an ALIAS:UID cannot be checked when the file of
        the dependencies is not valid, else None.

        The UID is then reported as missing, which would send the user to the
        wrong place: the file is what needs repair.
        """
        classified = self.classify_unresolved(target_uid)
        if (
            classified is None
            or classified[0] is not UnresolvedReason.FILE_INVALID
        ):
            return None
        return DependencyProblem(DependencyProblemCode.FILE_INVALID).message

    def messages(self) -> List[str]:
        """The texts of the problems, then those of the relations."""
        return [problem_.message for problem_ in self.problems] + [
            relation_.message for relation_ in self.unresolved_relations
        ]


def _get_problem_template(code: DependencyProblemCode) -> str:
    if code is DependencyProblemCode.FILE_INVALID:
        return gettext(
            "The file of the dependencies is not valid: no dependency is "
            "loaded."
        )
    if code is DependencyProblemCode.NOT_FETCHED:
        return gettext(
            "Dependency %(alias)s: the edition %(tag)s has not been fetched "
            "yet."
        )
    if code is DependencyProblemCode.DOCUMENT_MISSING:
        return gettext(
            "Dependency %(alias)s: the edition %(tag)s holds no document "
            "with the UID %(document)s."
        )
    if code is DependencyProblemCode.DOCUMENT_AMBIGUOUS:
        return gettext(
            "Dependency %(alias)s: the edition %(tag)s holds more than one "
            "document with the UID %(document)s."
        )
    if code is DependencyProblemCode.DOCUMENT_UNREADABLE:
        return gettext(
            "Dependency %(alias)s: the document of the edition %(tag)s "
            "cannot be read: %(reason)s"
        )
    if code is DependencyProblemCode.GRAMMAR_OUTSIDE_EDITION:
        return gettext(
            "Dependency %(alias)s: the document of the edition %(tag)s cannot "
            "be read: the grammar is not a file of the edition"
        )
    if code is DependencyProblemCode.UNSUPPORTED:
        return gettext(
            "Dependency %(alias)s: the document of the edition %(tag)s "
            "includes other files or a grammar of its project, which a "
            "dependency cannot load."
        )
    if code is DependencyProblemCode.ALIAS_COLLISION:
        return gettext(
            "Dependency %(alias)s is not loaded: the project already has the "
            "UID %(uid)s."
        )
    if code is DependencyProblemCode.FOLDER_COLLISION:
        return gettext(
            "No dependency is loaded: the project already has files in the "
            "folder %(folder)s."
        )
    if code is DependencyProblemCode.TOO_MANY_FILES:
        return gettext(
            "Dependency %(alias)s: the edition %(tag)s has too many files to "
            "search for the document."
        )
    raise AssertionError(f"Unknown dependency problem code: {code}")


def _get_relation_template(reason: UnresolvedReason) -> str:
    if reason is UnresolvedReason.NOT_LOADED:
        return gettext(
            "%(uid)s: the relation to %(target)s is not resolved, because "
            "this command does not load the dependencies."
        )
    if reason is UnresolvedReason.FILE_INVALID:
        return gettext(
            "%(uid)s: the relation to %(target)s is not resolved, because "
            "the file of the dependencies is not valid."
        )
    if reason is UnresolvedReason.UNKNOWN_ALIAS:
        return gettext(
            "%(uid)s: the relation to %(target)s is not resolved, because "
            "the project declares no dependency %(alias)s."
        )
    if reason is UnresolvedReason.NOT_AVAILABLE:
        return gettext(
            "%(uid)s: the relation to %(target)s is not resolved, because "
            "the dependency %(alias)s is not loaded."
        )
    if reason is UnresolvedReason.UNKNOWN_UID:
        return gettext(
            "%(uid)s: the relation to %(target)s is not resolved, because "
            "the edition %(tag)s has no UID %(upstream)s."
        )
    raise AssertionError(f"Unknown reason: {reason}")


def _get_link_template() -> str:
    return gettext(
        "%(uid)s: the link to %(target)s points to a document of another "
        "project that is not available."
    )
