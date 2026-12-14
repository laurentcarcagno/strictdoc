"""
Number of open comments of each document, for the project tree.

The number is computed on the index in memory: no file is read or parsed. The
cache keeps, for each document file, the number, a weak reference to the
document object and the stat of the file (modification time and size). A
document is counted again when its object changed (the index was rebuilt),
when the stat of its file changed (any route that writes the document) or when
a route of the comments called forget().

Known limit: two writes of the same size in the same tick of the clock of the
file system leave the stat unchanged. The routes of the comments do not depend
on it, they call forget().
"""

import os
import threading
import weakref
from dataclasses import dataclass
from typing import Callable, Dict, Iterable, Optional, Tuple

from strictdoc.backend.sdoc.models.document import SDocDocument
from strictdoc.backend.sdoc.models.node import SDocNode
from strictdoc.core.document_iterator import SDocDocumentIterator
from strictdoc.features.comments.service import comments_of
from strictdoc.features.i18n.i18n import ngettext

FileStamp = Tuple[str, int, int]


def count_open_comments(document: SDocDocument) -> int:
    """A legacy comment, which has no header, is open."""
    total = 0
    iterator = SDocDocumentIterator(document=document, node_filter=None)
    for node_, _ in iterator.all_content(print_fragments=False):
        if not isinstance(node_, SDocNode):
            continue
        for comment_ in comments_of(node_):
            if not comment_.is_resolved:
                total += 1
    return total


def document_file_stamp(document: SDocDocument) -> Optional[FileStamp]:
    """The stat of the file of the document. The file is not read."""
    if document.meta is None:
        return None
    path = document.meta.input_doc_full_path
    try:
        stat_result = os.stat(path)
    except OSError:
        return None
    return (path, stat_result.st_mtime_ns, stat_result.st_size)


def open_comments_label(count: int) -> str:
    return ngettext(
        "%(count)s open comment", "%(count)s open comments", count
    ) % {"count": count}


class OpenCommentCounts:
    def __init__(
        self,
        stamp: Callable[
            [SDocDocument], Optional[FileStamp]
        ] = document_file_stamp,
    ) -> None:
        self._stamp = stamp
        # The read routes run in parallel under the global read lock.
        self._lock = threading.Lock()
        self._entries: Dict[str, _Entry] = {}

    def counts(self, documents: Iterable[SDocDocument]) -> Dict[str, int]:
        """
        The open comments by document MID. Documents without open comments
        are left out.
        """
        result: Dict[str, int] = {}
        with self._lock:
            seen = set()
            for document_ in documents:
                stamp = self._stamp(document_)
                if stamp is None:
                    count = count_open_comments(document_)
                else:
                    seen.add(stamp[0])
                    entry = self._entries.get(stamp[0])
                    if (
                        entry is not None
                        and entry.document() is document_
                        and entry.stamp == stamp
                    ):
                        count = entry.count
                    else:
                        count = count_open_comments(document_)
                        self._entries[stamp[0]] = _Entry(
                            weakref.ref(document_), stamp, count
                        )
                if count > 0:
                    result[document_.reserved_mid.get_string_value()] = count
            for path_ in list(self._entries):
                if path_ not in seen:
                    del self._entries[path_]
        return result

    def forget(self, document: SDocDocument) -> None:
        if document.meta is None:
            return
        with self._lock:
            self._entries.pop(document.meta.input_doc_full_path, None)


@dataclass
class _Entry:
    # The document is weakly referenced: a rebuilt index gives new objects.
    document: "weakref.ref[SDocDocument]"
    stamp: FileStamp
    count: int
