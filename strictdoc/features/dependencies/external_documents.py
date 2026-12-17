"""
The documents of the dependencies, loaded into the document tree.

The traceability index calls this module when it is built. For each dependency
of the project it reads the document of the followed edition, from the local
cache only: the module never opens a connection, never starts Git and never
writes in the cache of the dependencies (the fetch of an edition is another
module, which this one does not import). The document comes in read-only, with
every UID written ALIAS:UID, so that a Parent relation of the project can name
it. The files of the edition are not trusted: no link is followed, no file
outside the tree of the edition is read, the configuration of the upstream
project is never read and every failure of a file gives a message, never an
exception.
"""

import hashlib
import os
import posixpath
import re
import stat
import threading
from collections import OrderedDict
from typing import (
    Any,
    Dict,
    Iterable,
    Iterator,
    List,
    Optional,
    Sequence,
    Set,
    Tuple,
)

from strictdoc.backend.sdoc.error_handling import StrictDocSemanticError
from strictdoc.backend.sdoc.models.anchor import Anchor
from strictdoc.backend.sdoc.models.document import SDocDocument
from strictdoc.backend.sdoc.models.document_config import (
    DocumentCustomMetadata,
    DocumentCustomMetadataKeyValuePair,
)
from strictdoc.backend.sdoc.models.document_grammar import DocumentGrammar
from strictdoc.backend.sdoc.models.grammar_element import ReferenceType
from strictdoc.backend.sdoc.models.inline_link import InlineLink
from strictdoc.backend.sdoc.models.node import SDocNode
from strictdoc.backend.sdoc.validations.sdoc_validator import SDocValidator
from strictdoc.core.document_iterator import SDocDocumentIterator
from strictdoc.core.document_meta import DocumentMeta
from strictdoc.core.document_tree import DocumentTree
from strictdoc.core.file_system.file_tree import File
from strictdoc.core.format import Format
from strictdoc.core.project_config import ProjectConfig
from strictdoc.features.dependencies.dependency_file import (
    QUALIFIED_UID_SEPARATOR,
    Dependency,
    get_shown_value,
    load_dependencies,
)
from strictdoc.features.dependencies.index_state import (
    DependencyProblem,
    DependencyProblemCode,
    DependencyState,
    ExternalDocument,
)
from strictdoc.features.dependencies.locations import (
    find_edition_folder,
    get_dependency_cache_root,
    get_project_root_folder,
)
from strictdoc.features.hierarchy.levels import INPUT_KIND, KIND_KEY
from strictdoc.features.hierarchy.suspect import content_hash
from strictdoc.helpers.exception import StrictDocException
from strictdoc.helpers.file_system import file_open_read_bytes
from strictdoc.helpers.mid import MID
from strictdoc.helpers.paths import SDocRelativePath
from strictdoc.helpers.textx import drop_textx_meta

# The exports that read the dependencies. The web server and the desktop have
# the export format html. The other commands never write a document of a
# dependency, so they do not load it.
DEPENDENCY_EXPORT_FORMATS = ("html", "html2pdf")
DEPENDENCIES_FOLDER = "_dependencies"
MAXIMUM_DOCUMENT_BYTES = 16 * 1024 * 1024
# The same number as MAXIMUM_EDITION_FILES of edition_fetch.py, copied so that
# this module does not import the fetch (and so GitPython).
MAXIMUM_SCANNED_FILES = 20_000
DOCUMENT_EXTENSIONS = (".sdoc", ".md", ".markdown")
GRAMMAR_MARKDOWN_EXTENSION = ".gra.md"
DEPENDENCY_METADATA_KEYS = ("DEPENDENCY", "PROJECT", "EDITION")
MAXIMUM_REMEMBERED_SEARCHES = 32
EDITION_LEVEL = 2
# A path with at least one folder: the group is its last name.
PATH_PATTERN = re.compile(
    r"(?:[A-Za-z]:)?[\\/](?:[^\s\\/:]+[\\/])+([^\s\\/:]+)"
)

# The folder of an edition and the UID of the document, to the file that held
# the document. The folder is named by the commit, so its content never
# changes: the answer stays true while the file exists.
_REMEMBERED_SEARCHES: "OrderedDict[Tuple[str, str], str]" = OrderedDict()
_REMEMBERED_LOCK = threading.Lock()
# The hashes of the nodes of an edition, by the tree, the alias, the UID of the
# document and the fields. The tree never changes either.
_HashesKey = Tuple[str, str, str, Tuple[str, ...]]
_REMEMBERED_HASHES: "OrderedDict[_HashesKey, Dict[str, str]]" = OrderedDict()


class _Refusal(Exception):
    """A dependency that cannot be loaded, and the message that tells why."""

    def __init__(
        self,
        code: DependencyProblemCode,
        parameters: Optional[Dict[str, str]] = None,
    ) -> None:
        super().__init__(code.value)
        self.code: DependencyProblemCode = code
        self.parameters: Dict[str, str] = (
            parameters if parameters is not None else {}
        )


def loads_dependencies(project_config: ProjectConfig) -> bool:
    """
    True for the exports that show the documents of the dependencies: the HTML
    export, the PDF export, the web server and the desktop.
    """
    export_formats = project_config.export_formats
    return (
        export_formats is not None
        and len(export_formats) > 0
        and all(
            format_ in DEPENDENCY_EXPORT_FORMATS for format_ in export_formats
        )
    )


def read_unloaded_state(project_config: ProjectConfig) -> DependencyState:
    """
    The state of a command that does not load the dependencies. It reads the
    file of the dependencies only, to know whether the project has one and
    which aliases it declares. Without a file, an ALIAS:UID that no node
    answers is a mistake.
    """
    project_root = get_project_root_folder(project_config)
    if project_root is None:
        return DependencyState.not_loaded()
    return DependencyState.not_loaded(load_dependencies(project_root))


def load_external_documents(
    project_config: ProjectConfig, document_tree: DocumentTree
) -> DependencyState:
    """
    Adds the document of each dependency to the document tree.

    A dependency that cannot be loaded gives a problem in the state, never an
    exception. The edition is read from the cache of the project, whatever it
    holds; nothing is fetched and nothing is written there.
    """
    project_root = get_project_root_folder(project_config)
    if project_root is None:
        return DependencyState.not_loaded()
    load = load_dependencies(project_root)
    state = DependencyState(is_loaded=True, load=load)
    if not load.exists:
        return state
    if not load.is_valid:
        state.problems.append(
            DependencyProblem(DependencyProblemCode.FILE_INVALID)
        )
        return state
    dependencies = load.dependencies.dependencies
    if len(dependencies) == 0:
        return state
    if _has_folder_collision(document_tree):
        state.problems.append(
            DependencyProblem(
                DependencyProblemCode.FOLDER_COLLISION,
                parameters={"folder": DEPENDENCIES_FOLDER},
            )
        )
        return state
    collisions = _find_alias_collisions(
        document_tree, [dependency_.alias for dependency_ in dependencies]
    )
    cache_root = get_dependency_cache_root(
        os.path.abspath(project_config.output_dir)
    )
    upstream_config = _create_upstream_config(project_config)
    for dependency_ in dependencies:
        if dependency_.alias in collisions:
            state.problems.append(
                DependencyProblem(
                    DependencyProblemCode.ALIAS_COLLISION,
                    dependency_.alias,
                    {"uid": get_shown_value(collisions[dependency_.alias])},
                )
            )
            continue
        _load_dependency(
            dependency_,
            cache_root,
            project_config,
            upstream_config,
            document_tree,
            state,
        )
    return state


def remove_external_document(
    document_tree: DocumentTree,
    state: DependencyState,
    document: SDocDocument,
    problem: DependencyProblem,
) -> None:
    """
    Sets a document of a dependency aside, with the problem that says why.
    """
    assert document.meta is not None
    document_tree.document_list[:] = [
        document_
        for document_ in document_tree.document_list
        if document_ is not document
    ]
    document_tree.map_docs_by_paths.pop(document.meta.input_doc_full_path, None)
    document_tree.map_docs_by_rel_paths.pop(
        _get_output_rel_path(document.meta), None
    )
    external = state.external_documents.pop(str(document.reserved_mid), None)
    if external is not None and external.grammar_key is not None:
        document_tree.map_grammars_by_filenames.pop(external.grammar_key, None)
    state.problems.append(problem)


def get_failure_reason(
    exception: BaseException, private_roots: Sequence[str] = ()
) -> str:
    """
    The reason of a failure for a message: no path, no long text.

    The private roots are the folders that the message must not show (the
    edition, the cache, the project). They are removed first, whole, so a
    folder name with spaces leaves nothing behind. Any other path keeps only
    its file name.
    """
    if isinstance(exception, StrictDocSemanticError):
        return get_shown_value(_strip_paths(exception.title, private_roots))
    if isinstance(exception, StrictDocException):
        return get_shown_value(_strip_paths(str(exception), private_roots))
    if isinstance(exception, OSError) and exception.strerror is not None:
        return get_shown_value(exception.strerror)
    text = str(exception).strip().splitlines()
    name = type(exception).__name__
    return get_shown_value(
        _strip_paths(
            f"{name}: {text[0]}" if len(text) > 0 else name, private_roots
        )
    )


def get_private_roots(
    project_config: ProjectConfig, tree_path: str
) -> List[str]:
    """
    The folders that a message must not show: the edition, the cache of the
    dependencies, the project and its output and cache folders, each in its
    written and its resolved form.
    """
    output_dir = os.path.abspath(project_config.output_dir)
    paths: List[str] = [
        tree_path,
        get_dependency_cache_root(output_dir),
        output_dir,
        project_config.dir_for_sdoc_cache,
    ]
    project_root = get_project_root_folder(project_config)
    if project_root is not None:
        paths.append(project_root)
    roots: List[str] = []
    for path_ in paths:
        for written_ in (
            path_,
            os.path.abspath(path_),
            os.path.realpath(path_),
        ):
            root = written_.rstrip("\\/")
            for form_ in (root, root.replace("\\", "/")):
                if len(form_) > 0 and form_ not in roots:
                    roots.append(form_)
    return roots


def read_edition_hashes(
    dependency: Dependency,
    tree_path: str,
    project_config: ProjectConfig,
    fields: Sequence[str],
) -> Optional[Dict[str, str]]:
    """
    The hash of the reviewed fields of every node of an edition, by UID.

    It reads the document of the tree as the index does: the default
    configuration of the upstream, the same prefix of the alias on the UIDs
    and the texts, so that a node that did not change has the same hash as the
    node of the index (the hash of the links to the suspect links, see
    features/hierarchy/suspect.py). The result is None when the document
    cannot be read, has fragments from files, or anything goes wrong: never an
    exception. The tree of an edition does not change, so the answer is kept
    in a short memory.
    """
    tree_real_path = os.path.realpath(tree_path)
    key = (tree_real_path, dependency.alias, dependency.document, tuple(fields))
    with _REMEMBERED_LOCK:
        remembered = _REMEMBERED_HASHES.get(key)
        if remembered is not None:
            _REMEMBERED_HASHES.move_to_end(key)
            return dict(remembered)
    try:
        upstream_config = _create_upstream_config(project_config)
        document = _find_document(
            dependency,
            tree_real_path,
            upstream_config,
            get_private_roots(project_config, tree_path),
        )[0]
        if len(document.fragments_from_files) > 0:
            return None
        _prefix_document(document, dependency, set(_iterate_uids(document)))
        hashes: Dict[str, str] = {}
        for node_, _ in SDocDocumentIterator(document).all_content(
            print_fragments=False
        ):
            if isinstance(node_, SDocNode) and node_.reserved_uid is not None:
                hashes[node_.reserved_uid] = content_hash(node_, fields)
    except Exception:  # noqa: BLE001
        # The files of an edition are not trusted: whatever they do gives no
        # answer, and the caller says that the changes cannot be counted.
        return None
    with _REMEMBERED_LOCK:
        _REMEMBERED_HASHES[key] = dict(hashes)
        _REMEMBERED_HASHES.move_to_end(key)
        while len(_REMEMBERED_HASHES) > MAXIMUM_REMEMBERED_SEARCHES:
            _REMEMBERED_HASHES.popitem(last=False)
    return hashes


def find_alias_collision(traceability_index: Any, alias: str) -> Optional[str]:
    """
    The first UID of the documents of the project itself (not the ones of a
    dependency) that begins with ALIAS:, or None.

    A project that has such a UID keeps its meaning: the dependency of that
    alias is not loaded.
    """
    documents = [
        document_
        for document_ in traceability_index.document_tree.document_list
        if traceability_index.get_external_document(document_) is None
    ]
    return _find_alias_collisions_in(documents, [alias]).get(alias)


def _strip_paths(text: str, private_roots: Sequence[str]) -> str:
    """
    Removes the private roots, then keeps the file name of every other path.
    """
    for root_ in sorted(private_roots, key=len, reverse=True):
        if len(root_) == 0:
            continue
        for separator_ in ("/", "\\"):
            text = text.replace(root_ + separator_, "")
        text = text.replace(root_, "")
    return PATH_PATTERN.sub(r"\1", text)


def _create_upstream_config(project_config: ProjectConfig) -> ProjectConfig:
    """
    The configuration that reads the files of an edition.

    It is the default one: the strictdoc.toml and the strictdoc_config.py of
    the upstream project are never read. Only the environment and the folder of
    the cache of the documents come from the project.
    """
    upstream_config = ProjectConfig.default_config()
    upstream_config.environment = project_config.environment
    upstream_config.dir_for_sdoc_cache = project_config.dir_for_sdoc_cache
    return upstream_config


def _has_folder_collision(document_tree: DocumentTree) -> bool:
    paths: List[str] = list(document_tree.map_docs_by_rel_paths)
    paths.extend(document_tree.map_grammars_by_filenames)
    for document_ in document_tree.document_list:
        if document_.meta is not None:
            paths.append(document_.meta.input_doc_rel_path.relative_path_posix)
    return any(
        path_.replace("\\", "/").split("/")[0] == DEPENDENCIES_FOLDER
        for path_ in paths
    )


def _find_alias_collisions(
    document_tree: DocumentTree, aliases: List[str]
) -> Dict[str, str]:
    """
    The aliases that a UID of the project already uses as a prefix, with the
    first UID of each. The project keeps the meaning of its own UID.
    """
    return _find_alias_collisions_in(document_tree.document_list, aliases)


def _find_alias_collisions_in(
    documents: Iterable[SDocDocument], aliases: List[str]
) -> Dict[str, str]:
    """
    Like _find_alias_collisions, for a list of documents.
    """
    collisions: Dict[str, str] = {}
    for document_ in documents:
        for uid_ in _iterate_uids(document_):
            head, separator, _ = uid_.partition(QUALIFIED_UID_SEPARATOR)
            if (
                len(separator) > 0
                and head in aliases
                and head not in collisions
            ):
                collisions[head] = uid_
    return collisions


def _iterate_uids(document: SDocDocument) -> Iterator[str]:
    """The UID of a document, of its nodes and the values of its anchors."""
    if document.uid is not None:
        yield document.uid
    for node_, _ in SDocDocumentIterator(document).all_content(
        print_fragments=False
    ):
        if not isinstance(node_, SDocNode):
            continue
        uid = node_.reserved_uid
        if uid is not None:
            yield uid
        for field_ in node_.enumerate_fields():
            for part_ in field_.parts:
                if isinstance(part_, Anchor):
                    yield part_.value


def _load_dependency(
    dependency: Dependency,
    cache_root: str,
    project_config: ProjectConfig,
    upstream_config: ProjectConfig,
    document_tree: DocumentTree,
    state: DependencyState,
) -> None:
    parameters = {
        "alias": dependency.alias,
        "tag": dependency.tag,
        "document": get_shown_value(dependency.document),
    }
    tree_path = find_edition_folder(cache_root, dependency)
    if tree_path is None:
        state.problems.append(
            DependencyProblem(
                DependencyProblemCode.NOT_FETCHED, dependency.alias, parameters
            )
        )
        return
    private_roots = get_private_roots(project_config, tree_path)
    try:
        document, file_path, grammar_key = _read_edition(
            dependency,
            tree_path,
            project_config,
            upstream_config,
            document_tree,
            private_roots,
        )
    except _Refusal as refusal_:
        state.problems.append(
            DependencyProblem(
                refusal_.code,
                dependency.alias,
                {**parameters, **refusal_.parameters},
            )
        )
        return
    except OSError as error_:
        # A tree that disappears while it is read: it is read again at the
        # next build.
        state.problems.append(
            DependencyProblem(
                DependencyProblemCode.DOCUMENT_UNREADABLE,
                dependency.alias,
                {
                    **parameters,
                    "reason": get_failure_reason(error_, private_roots),
                },
            )
        )
        return
    state.external_documents[str(document.reserved_mid)] = ExternalDocument(
        dependency=dependency,
        document_mid=str(document.reserved_mid),
        tree_path=tree_path,
        file_path=file_path,
        grammar_key=grammar_key,
    )


def _read_edition(
    dependency: Dependency,
    tree_path: str,
    project_config: ProjectConfig,
    upstream_config: ProjectConfig,
    document_tree: DocumentTree,
    private_roots: Sequence[str],
) -> Tuple[SDocDocument, str, Optional[str]]:
    """
    Reads the document of the edition and puts it in the document tree.
    """
    tree_real_path = os.path.realpath(tree_path)
    document, file_path = _find_document(
        dependency, tree_real_path, upstream_config, private_roots
    )
    if len(document.fragments_from_files) > 0:
        raise _Refusal(DependencyProblemCode.UNSUPPORTED)
    file_rel_path = os.path.relpath(file_path, tree_real_path).replace(
        os.sep, "/"
    )
    meta_rel_path = f"{DEPENDENCIES_FOLDER}/{dependency.alias}/{file_rel_path}"
    grammar_key: Optional[str] = None
    try:
        grammar_key = _read_grammar(
            document,
            tree_real_path,
            file_rel_path,
            meta_rel_path,
            upstream_config,
            document_tree,
            private_roots,
        )
        _adopt_document(
            document,
            dependency,
            file_path,
            meta_rel_path,
            project_config,
        )
    except _Refusal:
        raise
    except Exception as exception_:  # noqa: BLE001
        # The files of an edition are not trusted: whatever they do to the
        # reading gives a message and the project opens.
        if grammar_key is not None:
            document_tree.map_grammars_by_filenames.pop(grammar_key, None)
        raise _Refusal(
            DependencyProblemCode.DOCUMENT_UNREADABLE,
            {"reason": get_failure_reason(exception_, private_roots)},
        ) from exception_
    assert document.meta is not None
    document_tree.document_list.append(document)
    document_tree.map_docs_by_paths[file_path] = document
    document_tree.map_docs_by_rel_paths[_get_output_rel_path(document.meta)] = (
        document
    )
    return document, file_path, grammar_key


def _find_document(
    dependency: Dependency,
    tree_path: str,
    upstream_config: ProjectConfig,
    private_roots: Sequence[str],
) -> Tuple[SDocDocument, str]:
    remembered = _recall(tree_path, dependency.document)
    if remembered is not None:
        try:
            document = _read_document(remembered, tree_path, upstream_config)
        except Exception:  # noqa: BLE001
            _forget(tree_path, dependency.document)
        else:
            if document.uid == dependency.document:
                return document, remembered
            _forget(tree_path, dependency.document)
    needle = dependency.document.encode("utf-8")
    matches: List[Tuple[SDocDocument, str]] = []
    failure: Optional[str] = None
    for file_path_ in _search_files(tree_path, needle):
        try:
            document = _read_document(file_path_, tree_path, upstream_config)
        except Exception as exception_:  # noqa: BLE001
            # A file of the edition that does not read may be the document,
            # or any file that names it: only a missing document tells.
            if failure is None:
                failure = get_failure_reason(exception_, private_roots)
            continue
        if document.uid == dependency.document:
            matches.append((document, file_path_))
    if len(matches) > 1:
        raise _Refusal(DependencyProblemCode.DOCUMENT_AMBIGUOUS)
    if len(matches) == 0:
        if failure is not None:
            raise _Refusal(
                DependencyProblemCode.DOCUMENT_UNREADABLE, {"reason": failure}
            )
        raise _Refusal(DependencyProblemCode.DOCUMENT_MISSING)
    _remember(tree_path, dependency.document, matches[0][1])
    return matches[0]


def _search_files(tree_path: str, needle: bytes) -> Iterator[str]:
    """
    The files of the tree that may hold a document, and name the UID.

    Hidden folders and links are not entered, a file that is not a plain file
    of the tree or that is too large is skipped.
    """
    scanned = 0
    for folder_, folder_names_, file_names_ in os.walk(
        tree_path, followlinks=False
    ):
        folder_names_[:] = sorted(
            name_ for name_ in folder_names_ if not name_.startswith(".")
        )
        for file_name_ in sorted(file_names_):
            scanned += 1
            if scanned > MAXIMUM_SCANNED_FILES:
                raise _Refusal(DependencyProblemCode.TOO_MANY_FILES)
            if not file_name_.endswith(
                DOCUMENT_EXTENSIONS
            ) or file_name_.endswith(GRAMMAR_MARKDOWN_EXTENSION):
                continue
            file_path = os.path.join(folder_, file_name_)
            if not _is_plain_file(tree_path, file_path):
                continue
            with file_open_read_bytes(file_path) as file_:
                if needle in file_.read(MAXIMUM_DOCUMENT_BYTES + 1):
                    yield file_path


def _read_document(
    file_path: str, tree_path: str, upstream_config: ProjectConfig
) -> SDocDocument:
    if not _is_plain_file(tree_path, file_path):
        raise ValueError("not a plain file of the edition")
    format_ = _get_format(upstream_config, file_path, is_grammar=False)
    if format_ is None:
        raise ValueError("no format reads this file")
    document = format_.read_from_file(
        File(
            0,
            file_path,
            SDocRelativePath(os.path.relpath(file_path, tree_path)),
        ),
        upstream_config,
    )
    drop_textx_meta(document)
    if not isinstance(document, SDocDocument) or document.grammar is None:
        raise ValueError("the file holds no document")
    return document


def _read_grammar(
    document: SDocDocument,
    tree_path: str,
    file_rel_path: str,
    meta_rel_path: str,
    upstream_config: ProjectConfig,
    document_tree: DocumentTree,
    private_roots: Sequence[str],
) -> Optional[str]:
    """
    Reads the grammar file that the document imports, if there is one, and
    gives the key under which the index finds it.

    Only a file of the edition, named by a relative path, is read. A grammar of
    the configuration of the upstream project ("@name") is not available.
    """
    assert document.grammar is not None
    imported = document.grammar.import_from_file
    if imported is None:
        return None
    if imported.startswith("@"):
        raise _Refusal(DependencyProblemCode.UNSUPPORTED)
    normalized = posixpath.normpath(
        posixpath.join(posixpath.dirname(file_rel_path), imported)
    )
    if (
        "\\" in imported
        or posixpath.isabs(imported)
        or os.path.isabs(imported)
        or normalized == ".."
        or normalized.startswith("../")
    ):
        raise _Refusal(DependencyProblemCode.GRAMMAR_OUTSIDE_EDITION)
    grammar_path = os.path.join(tree_path, *normalized.split("/"))
    format_ = _get_format(upstream_config, grammar_path, is_grammar=True)
    if format_ is None or not _is_plain_file(tree_path, grammar_path):
        raise _Refusal(DependencyProblemCode.GRAMMAR_OUTSIDE_EDITION)
    try:
        grammar: DocumentGrammar = format_.read_grammar(
            File(0, grammar_path, SDocRelativePath(normalized)),
            upstream_config,
        )
        SDocValidator.validate_grammar_from_file(grammar_path, grammar)
    except StrictDocSemanticError as error_:
        raise _Refusal(
            DependencyProblemCode.DOCUMENT_UNREADABLE,
            {"reason": get_failure_reason(error_, private_roots)},
        ) from error_
    # The key that the index builds: the folder of the document, then the
    # path as the document wrote it.
    key = posixpath.join(posixpath.dirname(meta_rel_path), imported)
    document_tree.map_grammars_by_filenames[key] = grammar
    return key


def _adopt_document(
    document: SDocDocument,
    dependency: Dependency,
    file_path: str,
    meta_rel_path: str,
    project_config: ProjectConfig,
) -> None:
    """
    Makes the document read-only, gives its UIDs the prefix of the alias and
    its place in the exported site. Only the copy in memory changes.
    """
    internal_uids = set(_iterate_uids(document))
    _prefix_document(document, dependency, internal_uids)
    document.autogen = True
    document.title = _get_shown_title(document.title, dependency)
    document.reserved_title = document.title
    _set_metadata(document, dependency, internal_uids)
    assert project_config.export_output_html_root is not None
    meta_dir_rel_path = posixpath.dirname(meta_rel_path)
    output_dir_rel_path = f"{DEPENDENCIES_FOLDER}/{dependency.alias}"
    document.assign_meta(
        DocumentMeta(
            level=EDITION_LEVEL,
            file_tree_mount_folder=DEPENDENCIES_FOLDER,
            document_filename=os.path.basename(file_path),
            document_filename_base=dependency.document,
            input_doc_full_path=file_path,
            input_doc_rel_path=SDocRelativePath(meta_rel_path),
            input_doc_dir_rel_path=SDocRelativePath(meta_dir_rel_path),
            input_doc_assets_dir_rel_path=SDocRelativePath(
                f"{output_dir_rel_path}/_assets"
            ),
            output_document_dir_full_path=os.path.join(
                project_config.export_output_html_root,
                DEPENDENCIES_FOLDER,
                dependency.alias,
            ),
            output_document_dir_rel_path=SDocRelativePath(output_dir_rel_path),
        )
    )
    document.build_search_index()


def _prefix_document(
    document: SDocDocument, dependency: Dependency, internal_uids: Set[str]
) -> None:
    alias = dependency.alias
    qualify = dependency.qualify
    assert document.config.uid is not None
    document.reserved_mid = _derive_mid(
        alias,
        document.reserved_mid,
        document.mid_permanent,
        "document",
        document.config.uid,
    )
    document.config.uid = qualify(document.config.uid)
    for node_, _ in SDocDocumentIterator(document).all_content(
        print_fragments=False
    ):
        if not isinstance(node_, SDocNode):
            continue
        uid = node_.reserved_uid
        node_.reserved_mid = _derive_mid(
            alias, node_.reserved_mid, node_.mid_permanent, "uid", uid
        )
        if uid is not None:
            _set_uid(node_, qualify(uid))
        for field_ in node_.enumerate_fields():
            _prefix_parts(field_.parts, dependency, internal_uids)
        node_.relations[:] = _prefix_relations(
            node_.relations, dependency, internal_uids
        )


def _derive_mid(
    alias: str, mid: MID, is_permanent: bool, kind: str, uid: Optional[str]
) -> MID:
    """
    A MID that depends on the alias, so that it never meets a MID of the
    project, and on the original MID or UID, so that it is the same at each
    build. A node without MID in the file and without UID keeps its MID.
    """
    if is_permanent:
        seed = f"{alias}\n{mid}"
    elif uid is not None:
        seed = f"{alias}\n{kind}\n{uid}"
    else:
        return mid
    return MID(hashlib.sha256(seed.encode("utf-8")).hexdigest()[:32])


def _set_uid(node: SDocNode, uid: str) -> None:
    # The field itself, not set_field_value: the grammar of a document that
    # imports one is not complete before the index prepares the document.
    document = node.get_document()
    assert document is not None
    field_name = document.config.get_relation_field()
    node.ordered_fields_lookup[field_name][0].parts = [uid]


def _prefix_parts(
    parts: List[Any], dependency: Dependency, internal_uids: Set[str]
) -> None:
    for index_, part_ in enumerate(parts):
        if isinstance(part_, Anchor):
            part_.value = dependency.qualify(part_.value)
            if not part_.has_title:
                part_.title = part_.value
        elif isinstance(part_, InlineLink):
            if part_.link in internal_uids:
                part_.link = dependency.qualify(part_.link)
            else:
                # A link to another document of the upstream project: the
                # text of the UID stays, the link is gone.
                parts[index_] = dependency.qualify(part_.link)


def _prefix_relations(
    relations: List[Any], dependency: Dependency, internal_uids: Set[str]
) -> List[Any]:
    kept: List[Any] = []
    for relation_ in relations:
        if relation_.ref_type in (ReferenceType.PARENT, ReferenceType.CHILD):
            # A relation to another document of the upstream project has no
            # target here.
            if relation_.ref_uid not in internal_uids:
                continue
            relation_.ref_uid = dependency.qualify(relation_.ref_uid)
        kept.append(relation_)
    return kept


def _set_metadata(
    document: SDocDocument, dependency: Dependency, internal_uids: Set[str]
) -> None:
    """
    The entries of the metadata that say where the document comes from, and
    that it is an input document (KIND: input).
    """
    config = document.config
    if config.custom_metadata is None:
        config.custom_metadata = DocumentCustomMetadata(
            parent=config, entries=[]
        )
    metadata = config.custom_metadata
    replaced = (KIND_KEY, *DEPENDENCY_METADATA_KEYS)
    entries = [
        entry_
        for entry_ in metadata.entries
        if entry_.key is None or entry_.key.upper() not in replaced
    ]
    for entry_ in entries:
        _prefix_parts(entry_.parts, dependency, internal_uids)
    for key_, value_ in (
        (KIND_KEY, INPUT_KIND),
        ("DEPENDENCY", dependency.alias),
        ("PROJECT", dependency.project),
        ("EDITION", dependency.tag),
    ):
        entries.append(
            DocumentCustomMetadataKeyValuePair(
                parent=metadata, key=key_, parts=[value_]
            )
        )
    metadata.entries[:] = entries


def _get_shown_title(title: str, dependency: Dependency) -> str:
    return f"{title} [{dependency.alias}, {dependency.tag}]"


def _get_output_rel_path(meta: DocumentMeta) -> str:
    return (
        f"{meta.output_document_dir_rel_path.relative_path_posix}/"
        f"{meta.document_filename_base}.html"
    )


def _get_format(
    upstream_config: ProjectConfig, file_path: str, *, is_grammar: bool
) -> Optional[Format]:
    """
    The default format that reads the file, by its extension. A format of the
    configuration of the project is never used: it can hold user code.
    """
    for format_ in upstream_config.formats:
        if is_grammar:
            if format_.supports_grammar() and file_path.endswith(
                tuple(format_.grammar_extensions())
            ):
                return format_
        elif (
            format_.supports_read()
            and file_path.endswith(DOCUMENT_EXTENSIONS)
            and file_path.endswith(tuple(format_.read_extensions()))
            and not file_path.endswith(GRAMMAR_MARKDOWN_EXTENSION)
        ):
            return format_
    return None


def _is_plain_file(tree_path: str, file_path: str) -> bool:
    """
    True for a plain file that is under the tree, by a path without a link,
    and that is not too large.
    """
    try:
        file_stat = os.lstat(file_path)
        if (
            not stat.S_ISREG(file_stat.st_mode)
            or file_stat.st_size > MAXIMUM_DOCUMENT_BYTES
        ):
            return False
        real_path = os.path.realpath(file_path)
        return real_path == os.path.normpath(file_path) and (
            os.path.commonpath([tree_path, real_path]) == tree_path
        )
    except (OSError, ValueError):
        return False


def _recall(tree_path: str, uid: str) -> Optional[str]:
    with _REMEMBERED_LOCK:
        file_path = _REMEMBERED_SEARCHES.get((tree_path, uid))
        if file_path is None:
            return None
        _REMEMBERED_SEARCHES.move_to_end((tree_path, uid))
    return file_path if os.path.isfile(file_path) else None


def _remember(tree_path: str, uid: str, file_path: str) -> None:
    with _REMEMBERED_LOCK:
        _REMEMBERED_SEARCHES[(tree_path, uid)] = file_path
        _REMEMBERED_SEARCHES.move_to_end((tree_path, uid))
        while len(_REMEMBERED_SEARCHES) > MAXIMUM_REMEMBERED_SEARCHES:
            _REMEMBERED_SEARCHES.popitem(last=False)


def _forget(tree_path: str, uid: str) -> None:
    with _REMEMBERED_LOCK:
        _REMEMBERED_SEARCHES.pop((tree_path, uid), None)
