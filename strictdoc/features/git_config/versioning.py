"""
Version tags: A1, A2 (drafts), A (major), B1, ...

An edition is letters followed by an optional number. One letter goes from A
to Z; after Z come ZA ... ZZ, then ZZA ..., so an edition never repeats and
the order is (length of the letters, letters, number). A major edition (no
number) is above the drafts of its letter.

A tag has one of two forms. Both are read; only the first is old.

- The project tag is the edition alone (A1, B1): one suite for the whole
  repository. It is read only: no function creates the next one.
- The document tag is <prefix>/<edition> (HERMES-SRS/B1): the prefix is the
  UID of the document, as it is, and each document has its own suite that
  starts at <prefix>/A1, whatever the project tags and the other documents.

The functions without a prefix see only the project tags (a "/" does not
pass TAG_PATTERN). With prefix=<prefix> they see only the editions of that
document and give full names (HERMES-SRS/A2). A tag belongs to the document
P if and only if it starts with "P/" and the rest is an edition: A1/B1 is
not an edition of A, A/A1 is not one of A1.

The UID is required and must be a name that Git and the disk keep as a tag:
ASCII letters, digits, ".", "_" and "-", starting with a letter or a digit,
without "..", not ending with "." or ".lock". Case counts (doc/A1 is not an
edition of DOC). prefix_conflict tells when Git or a case-insensitive disk
cannot hold the new tag next to the existing ones. Any other tag is ignored.
"""

import re
from dataclasses import dataclass
from typing import Iterable, List, Optional, Tuple

TAG_PATTERN = re.compile(r"^([A-Z]+)([1-9][0-9]*)?$")

DOCUMENT_TAG_SEPARATOR = "/"
DOCUMENT_PREFIX_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")

REASON_MISSING = "missing"
REASON_CHARACTERS = "characters"


class InvalidVersionTag(ValueError):
    pass


class NoMajorVersionToTag(ValueError):
    pass


class InvalidDocumentPrefix(ValueError):
    """
    A document UID that cannot be the prefix of a tag. The reason is
    REASON_MISSING (no UID) or REASON_CHARACTERS (a name that Git or the
    disk cannot keep).
    """

    def __init__(self, message: str, reason: str) -> None:
        super().__init__(message)
        self.reason = reason


@dataclass(frozen=True)
class VersionTag:
    letters: str
    number: Optional[int]

    @property
    def name(self) -> str:
        if self.number is None:
            return self.letters
        return f"{self.letters}{self.number}"

    @property
    def sort_key(self) -> Tuple[int, str, int]:
        # A major is above its drafts.
        number = self.number if self.number is not None else 10**9
        return (len(self.letters), self.letters, number)


def parse_version_tag(tag: str) -> VersionTag:
    match = TAG_PATTERN.match(tag)
    if match is None:
        raise InvalidVersionTag(f"Not a version tag: {tag!r}")
    number = match.group(2)
    return VersionTag(match.group(1), int(number) if number else None)


def next_letters(letters: str) -> str:
    """A -> B, Y -> Z, Z -> ZA, ZY -> ZZ, ZZ -> ZZA."""
    if letters[-1] == "Z":
        return letters + "A"
    return letters[:-1] + chr(ord(letters[-1]) + 1)


def document_prefix(document_uid: Optional[str]) -> str:
    """The tag prefix of a document: its UID, if a tag can hold it."""
    if document_uid is None or len(document_uid) == 0:
        raise InvalidDocumentPrefix(
            "A document without UID has no version tag.", REASON_MISSING
        )
    if (
        DOCUMENT_PREFIX_PATTERN.fullmatch(document_uid) is None
        or ".." in document_uid
        or document_uid.endswith(".")
        or document_uid.endswith(".lock")
    ):
        raise InvalidDocumentPrefix(
            f"The UID {document_uid!r} cannot be the prefix of a tag.",
            REASON_CHARACTERS,
        )
    return document_uid


def document_tag(prefix: str, edition: str) -> str:
    """The full tag of an edition of a document: DOC and B1 give DOC/B1."""
    valid_prefix = document_prefix(prefix)
    valid_edition = parse_version_tag(edition)
    return f"{valid_prefix}{DOCUMENT_TAG_SEPARATOR}{valid_edition.name}"


def split_document_tag(tag: str) -> Optional[Tuple[str, VersionTag]]:
    """
    The prefix and the edition of a document tag, or None for a project tag
    and for any name that is neither.
    """
    prefix, separator, rest = tag.partition(DOCUMENT_TAG_SEPARATOR)
    if len(separator) == 0:
        return None
    try:
        return document_prefix(prefix), parse_version_tag(rest)
    except (InvalidDocumentPrefix, InvalidVersionTag):
        return None


def is_project_tag(tag: str) -> bool:
    """The tag is an edition alone (A1, B1), the old form."""
    try:
        parse_version_tag(tag)
    except InvalidVersionTag:
        return False
    return True


def edition_of(tag: str) -> str:
    """The edition of a tag of either form: DOC/B1 and B1 give B1."""
    document_parts = split_document_tag(tag)
    if document_parts is not None:
        return document_parts[1].name
    return parse_version_tag(tag).name


def prefix_conflict(prefix: str, tags: Iterable[str]) -> Optional[str]:
    """
    The tag that Git or the disk would not keep next to the tags of a new
    document prefix, or None. Git cannot hold refs/tags/SRS and
    refs/tags/SRS/A1, and a disk that ignores the case maps Doc/A1 and DOC/A1
    to the same file.
    """
    for tag_ in tags:
        head_, separator_, _ = tag_.partition(DOCUMENT_TAG_SEPARATOR)
        if head_.lower() != prefix.lower():
            continue
        if len(separator_) == 0 or head_ != prefix:
            return tag_
    return None


def sorted_version_tags(
    tags: Iterable[str],
    reverse: bool = False,
    *,
    prefix: Optional[str] = None,
) -> List[str]:
    """
    The version tags in the order of their versions (others are dropped).
    With a prefix, the editions of that document, by their full names.
    """
    ordered = sorted(
        _editions(tags, prefix), key=lambda tag_: tag_.sort_key, reverse=reverse
    )
    return [_full_name(tag_, prefix) for tag_ in ordered]


def next_intermediate_tag(
    tags: Iterable[str], *, prefix: Optional[str] = None
) -> str:
    latest = _latest(tags, prefix)
    if latest is None:
        return _full_name(VersionTag("A", 1), prefix)
    if latest.number is None:
        return _full_name(VersionTag(next_letters(latest.letters), 1), prefix)
    return _full_name(VersionTag(latest.letters, latest.number + 1), prefix)


def next_major_tag(tags: Iterable[str], *, prefix: Optional[str] = None) -> str:
    latest = _latest(tags, prefix)
    if latest is None or latest.number is None:
        raise NoMajorVersionToTag(
            "A major version needs an intermediate version to freeze."
        )
    return _full_name(VersionTag(latest.letters, None), prefix)


def latest_valid_tag(
    tags: Iterable[str], *, prefix: Optional[str] = None
) -> str:
    """The latest version tag, or an empty string if there is none."""
    latest = _latest(tags, prefix)
    return "" if latest is None else _full_name(latest, prefix)


def _editions(tags: Iterable[str], prefix: Optional[str]) -> List[VersionTag]:
    """The editions to look at: the project tags, or those of a document."""
    if prefix is None:
        return _valid_tags(tags)
    document_head = document_prefix(prefix) + DOCUMENT_TAG_SEPARATOR
    return _valid_tags(
        tag_[len(document_head) :]
        for tag_ in tags
        if tag_.startswith(document_head)
    )


def _full_name(edition: VersionTag, prefix: Optional[str]) -> str:
    if prefix is None:
        return edition.name
    return f"{prefix}{DOCUMENT_TAG_SEPARATOR}{edition.name}"


def _valid_tags(tags: Iterable[str]) -> List[VersionTag]:
    valid = []
    for tag_ in tags:
        try:
            valid.append(parse_version_tag(tag_))
        except InvalidVersionTag:
            continue
    return valid


def _latest(tags: Iterable[str], prefix: Optional[str]) -> Optional[VersionTag]:
    valid = _editions(tags, prefix)
    if len(valid) == 0:
        return None
    return max(valid, key=lambda tag_: tag_.sort_key)
