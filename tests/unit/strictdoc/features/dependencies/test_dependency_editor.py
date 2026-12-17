"""
The changes of the dependencies that the screen makes: the editions that an
upstream project offers, the rules of a new dependency, the three changes
(add, remove, follow another edition) with their single commit, and what is
put back when a step fails. The upstream project is a real repository served
on the loopback address.
"""

import json
import logging
import os
import re
import socket
import subprocess
from dataclasses import replace
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

import pytest

from strictdoc.core.project_config import ProjectConfig
from strictdoc.core.traceability_index import TraceabilityIndex
from strictdoc.core.traceability_index_builder import TraceabilityIndexBuilder
from strictdoc.features.dependencies import dependency_editor, edition_fetch
from strictdoc.features.dependencies.dependency_editor import (
    add_dependency,
    check_new_dependency,
    clean_cache,
    fetch_for,
    find_local_references,
    follow_edition,
    get_done_text,
    get_link_refusal_text,
    list_editions,
    propose_alias,
    remove_dependency,
)
from strictdoc.features.dependencies.dependency_file import (
    ALIAS_PATTERN,
    DEPENDENCIES_FILE_NAME,
    Dependency,
    DependencyFile,
    load_dependencies,
    save_dependencies,
)
from strictdoc.features.dependencies.edition_fetch import (
    WebMirrorBackend,
)
from strictdoc.features.dependencies.edition_switch import SwitchRefusal
from strictdoc.features.dependencies.external_documents import (
    find_alias_collision,
)
from strictdoc.features.dependencies.index_state import UnresolvedReason
from strictdoc.features.dependencies.locations import (
    CURRENT_FILE_NAME,
    find_edition_folder,
    get_dependency_cache_root,
    get_edition_path,
    get_mirror_path,
)
from strictdoc.features.dependencies.upstream_source import UpstreamSource
from strictdoc.features.git_config.committer import GitCommitter
from strictdoc.features.git_config.config import GitConfig
from strictdoc.features.git_config.git_service import (
    Author,
    GitService,
    GitServiceError,
)
from strictdoc.features.hierarchy.suspect import (
    Baseline,
    suspect_fields,
    suspect_links,
)
from strictdoc.features.i18n.languages import set_language
from strictdoc.helpers.exception import StrictDocException
from strictdoc.helpers.parallelizer import NullParallelizer
from tests.unit.strictdoc.features.dependencies.conftest import (
    TOKEN,
    WRONG_TOKEN,
    Upstream,
)
from tests.unit.strictdoc.features.desktop.git_http_server import (
    GitHttpServer,
)

SYSTEM = Dependency("SYS", "Sat/ISIS", "SYS-SPEC", "B")
OTHER = Dependency("OTH", "Sat/ISIS", "OTH-SPEC", "A")
BANNED_WORDS = re.compile(
    r"\b(git|gitlab|commit|commits|committed|push|pushed|pull|pulled|merge|"
    r"merged|branch|origin|repository|rebase|tag|tags|sha)\b",
    re.IGNORECASE,
)
UPSTREAM_A = """[DOCUMENT]
TITLE: System specification
UID: SYS-SPEC

[REQUIREMENT]
UID: REQ-001
TITLE: First
STATEMENT: The system shall work.
"""
# B changes the statement of REQ-001 and nothing else.
UPSTREAM_B = UPSTREAM_A.replace("shall work.", "shall work well.")
UPSTREAM_OTHER = """[DOCUMENT]
TITLE: Other specification
UID: OTH-SPEC

[REQUIREMENT]
UID: OTH-001
TITLE: Other
STATEMENT: The other shall work.
"""
SOFTWARE = """[DOCUMENT]
TITLE: Software

[REQUIREMENT]
UID: SW-001
TITLE: One
STATEMENT: One.
RELATIONS:
- TYPE: Parent
  VALUE: SYS:REQ-001
"""
OLD_BASELINE = {"SW-001 < OLD": "0" * 40}


class _CountingBackend:
    """A mirror backend that counts the times the network is asked for."""

    def __init__(self, wrapped: WebMirrorBackend) -> None:
        self._wrapped = wrapped
        self.network_call_count: int = 0

    def create_service(self, mirror_path: str) -> Any:
        return self._wrapped.create_service(mirror_path)

    def get_local_environment(self) -> Dict[str, str]:
        return self._wrapped.get_local_environment()

    def get_network_environment(self) -> Optional[Dict[str, Optional[str]]]:
        self.network_call_count += 1
        return self._wrapped.get_network_environment()


class _Env:
    """
    A project in a Git repository, the upstream project of its dependencies
    and what the editor needs: an index that is built again on demand, the
    committer and the source.
    """

    def __init__(
        self,
        tmp_path: Path,
        upstream: Upstream,
        server: GitHttpServer,
        monkeypatch: pytest.MonkeyPatch,
        *,
        suspect: bool = False,
        software: str = SOFTWARE,
        baseline: Optional[Dict[str, str]] = None,
        is_built: bool = True,
    ) -> None:
        monkeypatch.setenv("DEP_TOKEN", TOKEN)
        self.upstream = upstream
        self.server = server
        self.root: Path = tmp_path / "project"
        self.root.mkdir()
        (self.root / "software.sdoc").write_text(software, encoding="utf8")
        # The texts hold relations to an alias: a project without a file of
        # dependencies would not open, so the project declares none yet.
        save_dependencies(str(self.root), DependencyFile(()))
        self.empty_file: bytes = (
            self.root / DEPENDENCIES_FILE_NAME
        ).read_bytes()
        if baseline is not None:
            Baseline(baseline).save(str(self.root / "trace_baseline.json"))
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "init")
        self.config: ProjectConfig = ProjectConfig.default_config()
        self.config.input_paths = [str(self.root)]
        self.config.output_dir = str(tmp_path / "output")
        self.config.export_output_html_root = str(tmp_path / "output" / "html")
        self.config.export_formats = ["html"]
        self.config.dir_for_sdoc_cache = str(tmp_path / "sdoc_cache")
        self.config.suspect_links = suspect
        self.cache_root: str = get_dependency_cache_root(
            os.path.abspath(self.config.output_dir)
        )
        self.backend = _CountingBackend(
            WebMirrorBackend(
                GitConfig(gitlab_url=server.url, token_env="DEP_TOKEN"),
                self.cache_root,
            )
        )
        self.source = UpstreamSource(
            backend=self.backend,
            server_url=server.url,
            projects_root="grp",
            cache_root=self.cache_root,
            own_project=None,
            known_projects=None,
        )
        self.sent: List[bool] = []
        self.committer = GitCommitter(
            GitService(str(self.root)),
            lambda: Author("Test Author", "author@example.org"),
        )
        self.committer.after_commit = lambda: self.sent.append(True)
        self.rebuild_count: int = 0
        self.publish_count: int = 0
        # A project whose texts link to a dependency cannot be opened before
        # the dependency is declared: it is built by rebuild() then.
        self.index: TraceabilityIndex
        if is_built:
            self.index = self._build()

    @property
    def dependencies_file(self) -> Path:
        return self.root / DEPENDENCIES_FILE_NAME

    @property
    def baseline_file(self) -> Path:
        return self.root / "trace_baseline.json"

    def git(self, *arguments: str) -> str:
        return subprocess.run(
            ["git", "-c", "user.name=T", "-c", "user.email=t@t", *arguments],
            cwd=self.root,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def count_commits(self) -> int:
        return int(self.git("rev-list", "--count", "HEAD"))

    def get_index(self) -> TraceabilityIndex:
        return self.index

    def rebuild(self) -> None:
        self.rebuild_count += 1
        self.index = self._build()

    def publish(self, files: Dict[str, str], *tags: str) -> None:
        # Each commit differs from the last one, so that it can be made.
        self.publish_count += 1
        self.upstream.commit({**files, "stamp.txt": str(self.publish_count)})
        for tag_ in tags:
            self.upstream.tag(tag_)
        self.upstream.push()

    def fetch(self, dependency: Dependency = SYSTEM) -> None:
        outcome = fetch_for(self.source, dependency)
        assert outcome.is_ready is True, outcome.message

    def add(
        self,
        dependency: Dependency = SYSTEM,
        *,
        rebuild: Optional[Callable[[], None]] = None,
    ) -> Dependency:
        return add_dependency(
            project_config=self.config,
            get_index=self.get_index,
            rebuild=rebuild if rebuild is not None else self.rebuild,
            committer=self.committer,
            source=self.source,
            dependency=dependency,
        )

    def declare(self, dependency: Dependency = SYSTEM) -> None:
        """Write the file of the dependencies and commit it, with no check."""
        self.fetch(dependency)
        save_dependencies(str(self.root), DependencyFile((dependency,)))
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "declare")
        self.rebuild()

    def fetch_and_add(self, dependency: Dependency = SYSTEM) -> Dependency:
        self.fetch(dependency)
        return self.add(dependency)

    def remove(self, expected: Dependency = SYSTEM) -> None:
        remove_dependency(
            project_config=self.config,
            get_index=self.get_index,
            rebuild=self.rebuild,
            committer=self.committer,
            expected=expected,
        )

    def follow(
        self,
        edition: str,
        current: str,
        alias: str = "SYS",
        *,
        rebuild: Optional[Callable[[], None]] = None,
    ) -> Dependency:
        return follow_edition(
            project_config=self.config,
            get_index=self.get_index,
            rebuild=rebuild if rebuild is not None else self.rebuild,
            committer=self.committer,
            alias=alias,
            edition=edition,
            current=current,
        )

    def is_loaded(self, alias: str) -> bool:
        return any(
            external_.dependency.alias == alias
            for external_ in self.index.dependency_state.external_documents.values()
        )

    def count_suspect_links(self) -> int:
        return len(
            suspect_links(
                self.index,
                Baseline.load(str(self.baseline_file)),
                suspect_fields(self.config),
            )
        )

    def _build(self) -> TraceabilityIndex:
        return TraceabilityIndexBuilder.create(
            project_config=self.config, parallelizer=NullParallelizer()
        )


@pytest.fixture(name="make_env")
def fixture_make_env(
    tmp_path: Path,
    upstream: Upstream,
    server: GitHttpServer,
    monkeypatch: pytest.MonkeyPatch,
) -> Callable[..., _Env]:
    def make_env(**options: Any) -> _Env:
        return _Env(tmp_path, upstream, server, monkeypatch, **options)

    return make_env


def _publish_two_editions(env: _Env) -> None:
    env.publish({"system.sdoc": UPSTREAM_A}, "SYS-SPEC/A")
    env.publish({"system.sdoc": UPSTREAM_B}, "SYS-SPEC/B")


def _refusal_of(call: Callable[[], Any]) -> SwitchRefusal:
    with pytest.raises(SwitchRefusal) as raised:
        call()
    return raised.value


def test_701_the_editions_are_the_exact_tags_of_the_document_sorted(
    make_env: Callable[..., _Env], upstream: Upstream
) -> None:
    env = make_env()
    env.publish({"system.sdoc": UPSTREAM_A}, "SYS-SPEC/A")
    env.publish({"system.sdoc": UPSTREAM_B}, "SYS-SPEC/B1")
    env.publish({"system.sdoc": UPSTREAM_B}, "SYS-SPEC/B")
    for name_ in ("OTHER/C", "SYS-SPEC-X/D", "sys-spec/E", "A"):
        upstream.tag(name_)
    upstream.branch("SYS-SPEC/F")
    upstream.push()

    editions = list_editions(env.source, "Sat/ISIS", "SYS-SPEC", "SYS")

    assert editions.message == ""
    assert [choice_.edition for choice_ in editions.choices] == ["B", "B1", "A"]
    assert [choice_.is_draft for choice_ in editions.choices] == [
        False,
        True,
        False,
    ]
    assert editions.preferred == "B"
    followed = list_editions(
        env.source, "Sat/ISIS", "SYS-SPEC", "SYS", followed="A"
    )
    assert [
        (choice_.edition, choice_.is_followed) for choice_ in followed.choices
    ] == [("B", False), ("B1", False), ("A", True)]
    assert followed.preferred == "B"


def test_701_a_draft_is_preferred_only_when_nothing_better_is_offered(
    make_env: Callable[..., _Env],
) -> None:
    env = make_env()
    env.publish({"system.sdoc": UPSTREAM_A}, "SYS-SPEC/A1")
    env.publish({"system.sdoc": UPSTREAM_B}, "SYS-SPEC/A2")
    env.publish({"other.sdoc": UPSTREAM_OTHER}, "OTH-SPEC/A")

    editions = list_editions(env.source, "Sat/ISIS", "SYS-SPEC", "SYS")
    followed = list_editions(
        env.source, "Sat/ISIS", "SYS-SPEC", "SYS", followed="A2"
    )
    single = list_editions(
        env.source, "Sat/ISIS", "OTH-SPEC", "OTH", followed="A"
    )

    assert [choice_.edition for choice_ in editions.choices] == ["A2", "A1"]
    assert editions.preferred == "A2"
    assert followed.preferred == "A1"
    assert [choice_.edition for choice_ in single.choices] == ["A"]
    assert single.choices[0].is_followed is True
    assert single.preferred is None


def test_702_a_list_that_cannot_be_read_gives_a_message_and_no_form(
    make_env: Callable[..., _Env],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    env = make_env()
    _publish_two_editions(env)
    closed_port = _find_closed_port()
    caplog.set_level(logging.DEBUG)

    def read(source: UpstreamSource, project: str = "Sat/ISIS") -> str:
        editions = list_editions(source, project, "SYS-SPEC", "SYS")
        assert editions.choices == ()
        assert editions.preferred is None
        return editions.message

    assert read(replace(env.source, server_url="")) == (
        "No valid address of the server of the projects is set."
    )
    assert read(
        replace(env.source, server_url=f"http://127.0.0.1:{closed_port}")
    ) == (
        "The server of the projects does not answer. Try again when the "
        "network is back."
    )
    assert read(env.source, "Sat/Nothing") == (
        "The project Sat/Nothing cannot be found, or you have no access to it."
    )
    assert list_editions(
        env.source, "Sat/ISIS", "NONE-SPEC", "SYS"
    ).message == (
        "The project Sat/ISIS has no published edition of the document "
        "NONE-SPEC."
    )
    monkeypatch.setenv("DEP_TOKEN", WRONG_TOKEN)
    assert read(env.source) == (
        "The server of the projects refused the access. Sign in again."
    )
    monkeypatch.delenv("DEP_TOKEN")
    assert read(env.source) == (
        "No access to the server of the projects is set up: sign in again, "
        "or ask the administrator of the server."
    )
    # The library of Git logs the command lines at the debug level, with the
    # address: only what the application logs is looked at for the address.
    assert TOKEN not in caplog.text
    assert WRONG_TOKEN not in caplog.text
    application_log = "\n".join(
        record_.getMessage()
        for record_ in caplog.records
        if not record_.name.startswith("git.")
    )
    assert env.server.url not in application_log
    assert len(application_log) > 0


def test_703_the_alias_is_proposed_from_the_document_and_is_free() -> None:
    assert propose_alias("SYS-SPEC", _is_in(set())) == "SYS"
    assert propose_alias("hermes.srs", _is_in(set())) == "HERMES"
    assert propose_alias("42-DOC", _is_in(set())) == "D42"
    assert propose_alias("sys_spec_2", _is_in(set())) == "SYS"
    assert propose_alias("-X", _is_in(set())) == "D"
    assert propose_alias("é.doc", _is_in(set())) == "D"
    long_uid = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-DOC"
    assert (
        propose_alias(long_uid, _is_in(set()))
        == "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"[:14]
    )
    assert propose_alias("SYS-SPEC", _is_in({"SYS"})) == "SYS2"
    assert (
        propose_alias(
            long_uid, _is_in({"ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"[:14]})
        )
        == "ABCDEFGHIJKLMN2"
    )
    taken = {"SYS"} | {f"SYS{number_}" for number_ in range(2, 99)}
    assert propose_alias("SYS-SPEC", _is_in(taken)) == "SYS99"
    assert propose_alias("SYS-SPEC", _is_in(taken | {"SYS99"})) == ""
    for document_ in ("SYS-SPEC", "hermes.srs", "42-DOC", long_uid, "-", "é"):
        first = propose_alias(document_, _is_in(set()))
        for taken_ in (set(), {first}, {first, first + "2"}):
            proposal = propose_alias(document_, _is_in(taken_))
            assert ALIAS_PATTERN.fullmatch(proposal) is not None
            assert proposal not in taken_


def test_706_an_alias_that_a_local_uid_uses_is_refused(
    make_env: Callable[..., _Env],
) -> None:
    env = make_env(software=SOFTWARE.replace("UID: SW-001", "UID: SYS:LOCAL-1"))
    _publish_two_editions(env)
    env.fetch()
    commits = env.count_commits()

    refusal = _refusal_of(env.add)

    assert refusal.status_code == 422
    assert "SYS:LOCAL-1" in refusal.messages[0]
    assert "Choose another alias." in refusal.messages[0]
    assert env.dependencies_file.read_bytes() == env.empty_file
    assert env.count_commits() == commits


def test_706_an_upstream_uid_that_is_loaded_does_not_count_for_an_alias(
    make_env: Callable[..., _Env],
) -> None:
    env = make_env()
    _publish_two_editions(env)
    env.fetch_and_add()
    assert env.is_loaded("SYS") is True

    assert find_alias_collision(env.index, "SYS") is None
    assert find_alias_collision(env.index, "SW") is None
    new_file = check_new_dependency(
        load_dependencies(str(env.root)),
        Dependency("TWO", "Sat/ISIS", "OTH-SPEC", "A"),
        own_project=None,
        known_projects=None,
        traceability_index=env.index,
    )
    assert new_file.find("TWO") is not None


def test_704_an_added_dependency_is_written_committed_once_and_sent(
    make_env: Callable[..., _Env],
) -> None:
    env = make_env()
    _publish_two_editions(env)
    assert env.dependencies_file.read_bytes() == env.empty_file
    assert env.is_loaded("SYS") is False
    before_commits = env.count_commits()
    env.fetch()
    calls_before = env.backend.network_call_count

    added = env.add()

    assert added == SYSTEM
    assert load_dependencies(str(env.root)).dependencies.find("SYS") == SYSTEM
    assert env.count_commits() == before_commits + 1
    assert env.git("log", "-1", "--format=%s") == (
        "feat(doc): depend on SYS-SPEC/B as SYS"
    )
    assert env.git("show", "--name-only", "--format=", "HEAD") == (
        DEPENDENCIES_FILE_NAME
    )
    assert env.sent == [True]
    assert env.git("status", "--porcelain") == ""
    assert env.is_loaded("SYS") is True
    assert env.backend.network_call_count == calls_before


@pytest.mark.parametrize(
    ("case", "dependency", "known", "own", "status", "is_existing"),
    [
        ("alias", replace(SYSTEM, alias="sys"), None, None, 422, False),
        ("own project", SYSTEM, None, "Sat/ISIS", 422, False),
        (
            "address",
            replace(SYSTEM, project="https://h/x"),
            None,
            None,
            422,
            False,
        ),
        ("dots", replace(SYSTEM, project="a/../b"), None, None, 422, False),
        (
            "role group",
            replace(SYSTEM, project="grp/admins"),
            None,
            None,
            422,
            False,
        ),
        ("HEAD", replace(SYSTEM, edition="HEAD"), None, None, 422, False),
        (
            "document",
            replace(SYSTEM, document="not a uid"),
            None,
            None,
            422,
            False,
        ),
        ("not in the list", SYSTEM, ("Sat/Other",), None, 422, False),
        (
            "alias taken",
            replace(SYSTEM, project="Sat/Other", document="X"),
            None,
            None,
            409,
            True,
        ),
        (
            "document followed",
            replace(SYSTEM, alias="SYS2"),
            None,
            None,
            409,
            True,
        ),
    ],
)
def test_705_a_new_dependency_follows_the_rules_of_the_file(
    make_env: Callable[..., _Env],
    case: str,
    dependency: Dependency,
    known: Optional[Tuple[str, ...]],
    own: Optional[str],
    status: int,
    is_existing: bool,
) -> None:
    env = make_env()
    _publish_two_editions(env)
    if is_existing:
        env.fetch_and_add()
    before = (
        env.dependencies_file.read_bytes()
        if env.dependencies_file.exists()
        else None
    )
    commits = env.count_commits()
    calls = env.backend.network_call_count
    source = replace(env.source, known_projects=known, own_project=own)

    refusal = _refusal_of(
        lambda: add_dependency(
            project_config=env.config,
            get_index=env.get_index,
            rebuild=env.rebuild,
            committer=env.committer,
            source=source,
            dependency=dependency,
        )
    )

    assert refusal.status_code == status, case
    assert len(refusal.messages) > 0
    if before is None:
        assert env.dependencies_file.read_bytes() == env.empty_file
    else:
        assert env.dependencies_file.read_bytes() == before
    assert env.count_commits() == commits
    assert env.backend.network_call_count == calls


def test_707_an_edition_is_added_only_when_find_edition_folder_finds_it(
    make_env: Callable[..., _Env],
) -> None:
    env = make_env()
    _publish_two_editions(env)
    env.fetch()
    (
        Path(get_edition_path(env.cache_root, SYSTEM)) / CURRENT_FILE_NAME
    ).unlink()
    assert find_edition_folder(env.cache_root, SYSTEM) is None
    before_commits = env.count_commits()

    refusal = _refusal_of(env.add)

    assert refusal.status_code == 409
    assert refusal.messages == (
        (
            "The edition B of SYS-SPEC is no longer on this computer. Get it "
            "again."
        ),
    )
    assert env.dependencies_file.read_bytes() == env.empty_file
    assert env.count_commits() == before_commits
    assert env.sent == []


def test_708_an_invalid_file_is_never_written(
    make_env: Callable[..., _Env],
) -> None:
    env = make_env()
    _publish_two_editions(env)
    env.fetch_and_add()
    env.fetch(replace(SYSTEM, edition="A"))
    commits = env.count_commits()
    for text_ in (
        "{",
        '{"version": 2, "dependencies": []}',
        "<<<<<<< HEAD\n{}\n=======\n{}\n>>>>>>> other\n",
    ):
        env.dependencies_file.write_text(text_, encoding="utf8")
        before = env.dependencies_file.read_bytes()
        calls_before = env.backend.network_call_count

        refusals = [
            _refusal_of(lambda: env.add(replace(SYSTEM, alias="TWO"))),
            _refusal_of(env.remove),
            _refusal_of(lambda: env.follow("A", "B")),
        ]
        refusals.append(
            _refusal_of(lambda: _check_new(env, replace(SYSTEM, alias="TWO")))
        )

        for refusal_ in refusals:
            assert refusal_.status_code == 409
            assert refusal_.messages[0].startswith(
                "The file of the dependencies is invalid"
            )
            assert len(refusal_.messages) > 1
        assert env.dependencies_file.read_bytes() == before
        assert env.count_commits() == commits
        assert env.backend.network_call_count == calls_before


def test_709_the_removal_keeps_the_documents_and_cleans_the_cache(
    make_env: Callable[..., _Env],
) -> None:
    env = make_env()
    _publish_two_editions(env)
    env.publish({"other.sdoc": UPSTREAM_OTHER}, "OTH-SPEC/A")
    env.fetch_and_add(SYSTEM)
    env.fetch_and_add(OTHER)
    documents_before = (env.root / "software.sdoc").read_bytes()
    commits = env.count_commits()
    mirror = get_mirror_path(env.cache_root, "Sat/ISIS")
    assert os.path.isdir(mirror)

    env.remove(SYSTEM)
    clean_cache(env.source, str(env.root))

    assert env.count_commits() == commits + 1
    assert env.git("log", "-1", "--format=%s") == (
        "feat(doc): drop the dependency SYS"
    )
    assert (env.root / "software.sdoc").read_bytes() == documents_before
    assert not os.path.exists(get_edition_path(env.cache_root, SYSTEM))
    assert find_edition_folder(env.cache_root, OTHER) is not None
    assert os.path.isdir(mirror)
    references = subprocess.run(
        ["git", "-C", mirror, "for-each-ref", "--format=%(refname)"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()
    assert references == ["refs/tags/OTH-SPEC/A"]
    assert env.is_loaded("SYS") is False
    reasons = [
        relation_.reason
        for relation_ in env.index.dependency_state.unresolved_relations
    ]
    assert reasons == [UnresolvedReason.UNKNOWN_ALIAS]

    env.remove(OTHER)
    clean_cache(env.source, str(env.root))

    assert json.loads(env.dependencies_file.read_text("utf8")) == {
        "version": 1,
        "dependencies": [],
    }
    assert env.git("ls-files", DEPENDENCIES_FILE_NAME) == DEPENDENCIES_FILE_NAME
    assert not os.path.exists(mirror)
    assert not os.path.exists(get_edition_path(env.cache_root, OTHER))
    assert (env.root / "software.sdoc").read_bytes() == documents_before
    assert env.git("status", "--porcelain") == ""


def test_710_the_local_references_to_an_alias_are_listed(
    make_env: Callable[..., _Env],
) -> None:
    software = """[DOCUMENT]
TITLE: Software

[GRAMMAR]
ELEMENTS:
- TAG: REQUIREMENT
  FIELDS:
  - TITLE: UID
    TYPE: String
    REQUIRED: True
  - TITLE: TITLE
    TYPE: String
    REQUIRED: False
  - TITLE: STATEMENT
    TYPE: String
    REQUIRED: True
  RELATIONS:
  - TYPE: Parent
  - TYPE: Child

[REQUIREMENT]
UID: SW-1
TITLE: Parent
STATEMENT: One.
RELATIONS:
- TYPE: Parent
  VALUE: SYS:REQ-001

[REQUIREMENT]
UID: SW-2
TITLE: Child
STATEMENT: Two.
RELATIONS:
- TYPE: Child
  VALUE: SYS:REQ-998

[REQUIREMENT]
UID: SW-3
TITLE: Link
STATEMENT: >>>
See [LINK: SYS:REQ-001].
<<<

[REQUIREMENT]
UID: SW-4
TITLE: Unresolved
STATEMENT: Four.
RELATIONS:
- TYPE: Parent
  VALUE: SYS:REQ-999

[REQUIREMENT]
UID: ABC:LOCAL-1
TITLE: Local
STATEMENT: Local.

[REQUIREMENT]
UID: SW-5
TITLE: Local target
STATEMENT: Five.
RELATIONS:
- TYPE: Parent
  VALUE: ABC:LOCAL-1
- TYPE: Parent
  VALUE: ABC:ELSEWHERE
"""
    env = make_env(software=software, is_built=False)
    # A relation inside the upstream document is not a reference of the project.
    upstream_text = UPSTREAM_B + (
        "\n[REQUIREMENT]\nUID: REQ-002\nTITLE: Second\n"
        "STATEMENT: Second.\nRELATIONS:\n- TYPE: Parent\n  VALUE: REQ-001\n"
    )
    env.publish({"system.sdoc": upstream_text}, "SYS-SPEC/B")
    env.declare()
    upstream_node = env.index.get_node_by_uid("SYS:REQ-002")
    assert upstream_node is not None
    assert [relation_.ref_uid for relation_ in upstream_node.relations] == [
        "SYS:REQ-001"
    ]

    references = find_local_references(env.index, "SYS")

    assert [
        (reference_.node_uid, reference_.target_uid, reference_.kind)
        for reference_ in references
    ] == [
        ("SW-1", "SYS:REQ-001", "Parent"),
        ("SW-2", "SYS:REQ-998", "Child"),
        ("SW-3", "SYS:REQ-001", "LINK"),
        ("SW-4", "SYS:REQ-999", "Parent"),
    ]
    other = find_local_references(env.index, "ABC")
    assert [
        (reference_.node_uid, reference_.target_uid, reference_.kind)
        for reference_ in other
    ] == [("SW-5", "ABC:ELSEWHERE", "Parent")]
    assert find_local_references(env.index, "NONE") == ()


def test_711_the_edition_changes_backwards_and_marks_the_suspect_links(
    make_env: Callable[..., _Env],
) -> None:
    env = make_env(suspect=True)
    _publish_two_editions(env)
    env.fetch_and_add()
    env.fetch(replace(SYSTEM, edition="A"))
    commits = env.count_commits()
    assert not env.baseline_file.exists()

    changed = env.follow("A", "B")

    assert changed.edition == "A"
    assert env.count_commits() == commits + 1
    assert env.git("log", "-1", "--format=%s") == (
        "feat(doc): follow SYS-SPEC/A for SYS"
    )
    assert sorted(
        env.git("show", "--name-only", "--format=", "HEAD").splitlines()
    ) == [DEPENDENCIES_FILE_NAME, "trace_baseline.json"]
    assert env.git("status", "--porcelain") == ""
    assert (
        "SW-001 < SYS:REQ-001" in Baseline.load(str(env.baseline_file)).entries
    )
    # The link was noted on B; the statement of A differs from it.
    assert env.is_loaded("SYS") is True
    assert env.count_suspect_links() == 1
    assert not os.path.exists(
        os.path.join(env.cache_root, "dependencies", "edition_updates.json")
    )

    env.follow("B", "A")

    assert env.count_commits() == commits + 2
    assert env.count_suspect_links() == 0
    assert env.git("status", "--porcelain") == ""


def test_712_a_page_that_is_out_of_date_is_refused(
    make_env: Callable[..., _Env],
) -> None:
    env = make_env()
    _publish_two_editions(env)
    env.fetch_and_add()
    env.fetch(replace(SYSTEM, edition="A"))
    before = env.dependencies_file.read_bytes()
    commits = env.count_commits()

    assert _refusal_of(lambda: env.follow("A", "A")).status_code == 409
    already = _refusal_of(lambda: env.follow("B", "B"))
    assert already.status_code == 409
    assert already.messages == (
        "The dependency SYS already follows the edition B.",
    )
    changed = _refusal_of(lambda: env.remove(replace(SYSTEM, edition="A")))
    assert changed.status_code == 409
    assert changed.messages == (
        "The dependency SYS was changed meanwhile. Reload the page.",
    )
    missing = replace(SYSTEM, alias="NONE")
    assert _refusal_of(lambda: env.remove(missing)).status_code == 404
    assert (
        _refusal_of(lambda: env.follow("A", "B", alias="NONE")).status_code
        == 404
    )
    assert _refusal_of(lambda: env.follow("HEAD", "B")).status_code == 422
    assert env.dependencies_file.read_bytes() == before
    assert env.count_commits() == commits

    env.remove()
    gone = _refusal_of(env.remove)
    assert gone.status_code == 404


def test_713_a_write_or_a_commit_that_fails_puts_the_file_back(
    make_env: Callable[..., _Env], monkeypatch: pytest.MonkeyPatch
) -> None:
    env = make_env(suspect=True, baseline=OLD_BASELINE)
    _publish_two_editions(env)
    env.fetch()
    baseline_before = env.baseline_file.read_bytes()
    commits = env.count_commits()
    save = dependency_editor.save_dependencies

    def write_then_fail(project_root: str, dependencies: Any) -> Any:
        save(project_root, dependencies)
        raise OSError("The disk is full.")

    with monkeypatch.context() as patch:
        patch.setattr(dependency_editor, "save_dependencies", write_then_fail)
        refusal = _refusal_of(env.add)

    assert refusal.status_code == 500
    assert refusal.messages == (
        "The change cannot be saved: nothing is changed.",
    )
    assert env.dependencies_file.read_bytes() == env.empty_file
    assert env.baseline_file.read_bytes() == baseline_before
    assert env.count_commits() == commits

    def refuse(*_arguments: Any, **_keywords: Any) -> bool:
        raise GitServiceError("The commit failed.")

    with monkeypatch.context() as patch:
        patch.setattr(GitService, "commit_paths", refuse)
        refusal = _refusal_of(env.add)

    assert refusal.status_code == 500
    assert "nothing is changed" in refusal.messages[0]
    assert env.dependencies_file.read_bytes() == env.empty_file
    assert env.baseline_file.read_bytes() == baseline_before
    assert env.count_commits() == commits
    assert env.git("status", "--porcelain") == ""
    assert env.git("diff", "--cached", "--name-only") == ""
    assert env.is_loaded("SYS") is False
    assert env.sent == []


def test_714_a_fetch_without_network_uses_the_edition_already_here(
    make_env: Callable[..., _Env], monkeypatch: pytest.MonkeyPatch
) -> None:
    env = make_env()
    _publish_two_editions(env)
    env.fetch()
    offline = replace(
        env.source,
        server_url=f"http://127.0.0.1:{_find_closed_port()}",
    )

    kept = fetch_for(offline, SYSTEM)

    assert kept.is_ready is True
    assert kept.is_kept is True
    assert kept.message == (
        "The server of the projects could not be asked: the edition B of "
        "SYS-SPEC already on this computer is used."
    )
    never_fetched = fetch_for(offline, replace(SYSTEM, edition="A"))
    assert never_fetched.is_ready is False
    assert never_fetched.message == (
        "The server of the projects does not answer. Try again when the "
        "network is back."
    )
    assert never_fetched.status_code == 502
    missing = fetch_for(env.source, replace(SYSTEM, edition="C"))
    assert missing.is_ready is False
    assert missing.message == (
        "The project Sat/ISIS has no edition C of the document SYS-SPEC."
    )
    assert missing.status_code == 404
    denied = fetch_for(env.source, replace(SYSTEM, project="Sat/Nothing"))
    assert denied.is_ready is False
    assert denied.message == (
        "The project Sat/Nothing cannot be found, or you have no access to it."
    )
    fresh = fetch_for(env.source, replace(SYSTEM, edition="A"))
    assert fresh.is_ready is True
    assert fresh.is_kept is False
    assert fresh.message == "The edition A of SYS-SPEC is on this computer."
    env.publish({"system.sdoc": UPSTREAM_B}, "SYS-SPEC/C")
    monkeypatch.setattr(edition_fetch, "MAXIMUM_EDITION_FILES", 0)
    too_large = fetch_for(env.source, replace(SYSTEM, edition="C"))
    assert too_large.is_ready is False
    assert too_large.message.startswith("The edition C of SYS-SPEC is larger")


def test_715_the_texts_are_french_and_have_no_tool_word(
    make_env: Callable[..., _Env],
) -> None:
    env = make_env(software=SOFTWARE.replace("UID: SW-001", "UID: SYS:LOCAL-1"))
    _publish_two_editions(env)
    env.fetch()
    closed = replace(
        env.source, server_url=f"http://127.0.0.1:{_find_closed_port()}"
    )
    producers: List[Callable[[], str]] = [
        lambda: (
            list_editions(
                replace(env.source, server_url=""),
                "Sat/ISIS",
                "SYS-SPEC",
                "SYS",
            ).message
        ),
        lambda: list_editions(closed, "Sat/ISIS", "SYS-SPEC", "SYS").message,
        lambda: (
            list_editions(env.source, "Sat/Nothing", "SYS-SPEC", "SYS").message
        ),
        lambda: (
            list_editions(env.source, "Sat/ISIS", "NONE-SPEC", "SYS").message
        ),
        lambda: fetch_for(closed, replace(SYSTEM, edition="D")).message,
        lambda: fetch_for(closed, SYSTEM).message,
        lambda: fetch_for(env.source, replace(SYSTEM, edition="C")).message,
        lambda: fetch_for(env.source, replace(SYSTEM, edition="A")).message,
        lambda: _refusal_of(env.add).messages[0],
        lambda: _refusal_of(
            lambda: check_new_dependency(
                load_dependencies(str(env.root)),
                SYSTEM,
                own_project=None,
                known_projects=("Sat/Other",),
                traceability_index=env.index,
            )
        ).messages[0],
        lambda: _refusal_of(
            lambda: env.follow("A", "B", alias="NONE")
        ).messages[0],
        lambda: get_link_refusal_text("SYS"),
        lambda: get_done_text("added", "SYS", ""),
        lambda: get_done_text("removed", "SYS", ""),
        lambda: get_done_text("edition", "SYS", "A"),
    ]
    english: List[str] = []
    for producer_ in producers:
        set_language("en")
        english.append(producer_())
    set_language("fr")
    try:
        french = [producer_() for producer_ in producers]
    finally:
        set_language("en")

    for english_, french_ in zip(english, french):
        assert len(french_) > 0
        assert french_ != english_
        assert BANNED_WORDS.findall(french_) == [], french_
    assert "Le serveur des projets ne répond pas" in french[1]
    assert get_done_text("unknown", "SYS", "A") == ""
    assert get_done_text("added", "<b>", "A") == ""
    assert get_done_text("edition", "SYS", "HEAD") == ""


def test_716_a_removal_is_refused_while_a_text_links_to_the_alias(
    make_env: Callable[..., _Env],
) -> None:
    software = SOFTWARE + (
        "\n[REQUIREMENT]\nUID: SW-002\nTITLE: Two\n"
        "STATEMENT: >>>\nSee [LINK: SYS:REQ-001].\n<<<\n"
    )
    env = make_env(software=software, is_built=False)
    _publish_two_editions(env)
    env.declare()
    before = env.dependencies_file.read_bytes()
    documents = (env.root / "software.sdoc").read_bytes()
    commits = env.count_commits()

    refusal = _refusal_of(env.remove)

    assert refusal.status_code == 409
    assert refusal.messages == (get_link_refusal_text("SYS"),)
    assert (
        "Links in the text of this project point to SYS."
        in (refusal.messages[0])
    )
    assert env.dependencies_file.read_bytes() == before
    assert (env.root / "software.sdoc").read_bytes() == documents
    assert env.count_commits() == commits

    (env.root / "software.sdoc").write_text(SOFTWARE, encoding="utf8")
    env.git("commit", "-q", "-a", "-m", "no link")
    env.rebuild()
    env.remove()

    assert load_dependencies(str(env.root)).dependencies.find("SYS") is None


def test_717_a_change_and_its_reviewed_links_make_one_commit(
    make_env: Callable[..., _Env],
) -> None:
    env = make_env(suspect=True, baseline=OLD_BASELINE)
    _publish_two_editions(env)
    env.fetch(replace(SYSTEM, edition="A"))
    env.fetch()
    commits = env.count_commits()

    env.add()

    assert env.count_commits() == commits + 1
    assert sorted(
        env.git("show", "--name-only", "--format=", "HEAD").splitlines()
    ) == [DEPENDENCIES_FILE_NAME, "trace_baseline.json"]
    entries = Baseline.load(str(env.baseline_file)).entries
    assert "SW-001 < SYS:REQ-001" in entries
    assert "SW-001 < OLD" not in entries
    assert env.git("status", "--porcelain") == ""
    assert env.sent == [True]

    env.follow("A", "B")

    assert env.count_commits() == commits + 2
    assert env.git("log", "-1", "--format=%s") == (
        "feat(doc): follow SYS-SPEC/A for SYS"
    )
    assert env.git("status", "--porcelain") == ""

    env.remove(replace(SYSTEM, edition="A"))

    assert env.count_commits() == commits + 3
    assert sorted(
        env.git("show", "--name-only", "--format=", "HEAD").splitlines()
    ) == [DEPENDENCIES_FILE_NAME, "trace_baseline.json"]
    assert Baseline.load(str(env.baseline_file)).entries == {}
    assert env.git("status", "--porcelain") == ""
    assert env.sent == [True, True, True]


def test_718_a_change_that_the_project_cannot_read_puts_everything_back(
    make_env: Callable[..., _Env],
) -> None:
    env = make_env(suspect=True, baseline=OLD_BASELINE)
    _publish_two_editions(env)
    env.fetch()
    commits = env.count_commits()
    baseline_before = env.baseline_file.read_bytes()
    calls: List[bool] = []

    def rebuild() -> None:
        calls.append(True)
        if len(calls) == 1:
            raise StrictDocException("The project is broken.")
        env.rebuild()

    refusal = _refusal_of(lambda: env.add(rebuild=rebuild))

    assert refusal.status_code == 500
    assert refusal.messages == (
        "The project cannot be read with this change: nothing is changed.",
        "The project is broken.",
    )
    assert len(calls) == 2
    assert env.dependencies_file.read_bytes() == env.empty_file
    assert env.baseline_file.read_bytes() == baseline_before
    assert env.count_commits() == commits
    assert env.git("status", "--porcelain") == ""
    assert env.sent == []


def test_718_b_any_failure_after_the_write_puts_everything_back(
    make_env: Callable[..., _Env], monkeypatch: pytest.MonkeyPatch
) -> None:
    env = make_env(suspect=True, baseline=OLD_BASELINE)
    _publish_two_editions(env)
    env.fetch()
    commits = env.count_commits()
    baseline_before = env.baseline_file.read_bytes()

    # An error that is not the project's: the export of the pages, the disk.
    calls: List[bool] = []

    def rebuild() -> None:
        calls.append(True)
        if len(calls) == 1:
            raise OSError("The disk is full.")
        env.rebuild()

    refusal = _refusal_of(lambda: env.add(rebuild=rebuild))

    assert refusal.status_code == 500
    # The text of an error that is not the project's is not shown.
    assert refusal.messages == (
        "The project cannot be read with this change: nothing is changed.",
    )
    assert len(calls) == 2
    assert env.dependencies_file.read_bytes() == env.empty_file
    assert env.baseline_file.read_bytes() == baseline_before
    assert env.count_commits() == commits

    def refuse(*_arguments: Any, **_keywords: Any) -> bool:
        raise RuntimeError("Git broke.")

    with monkeypatch.context() as patch:
        patch.setattr(GitService, "commit_paths", refuse)
        refusal = _refusal_of(env.add)

    assert refusal.status_code == 500
    assert env.dependencies_file.read_bytes() == env.empty_file
    assert env.baseline_file.read_bytes() == baseline_before
    assert env.count_commits() == commits
    assert env.git("status", "--porcelain") == ""

    save = dependency_editor.save_dependencies

    def write_then_fail(project_root: str, dependencies: Any) -> Any:
        save(project_root, dependencies)
        raise ValueError("The text is not valid.")

    with monkeypatch.context() as patch:
        patch.setattr(dependency_editor, "save_dependencies", write_then_fail)
        refusal = _refusal_of(env.add)

    assert refusal.status_code == 500
    assert env.dependencies_file.read_bytes() == env.empty_file
    assert env.git("status", "--porcelain") == ""

    def fail_to_sync(*_arguments: Any, **_keywords: Any) -> bool:
        raise RuntimeError("The links broke.")

    with monkeypatch.context() as patch:
        patch.setattr(dependency_editor, "sync_new_links", fail_to_sync)
        refusal = _refusal_of(env.add)

    assert refusal.status_code == 500
    assert env.dependencies_file.read_bytes() == env.empty_file
    assert env.baseline_file.read_bytes() == baseline_before
    assert env.git("status", "--porcelain") == ""


def test_719_a_project_without_a_folder_refuses_the_three_changes_alike(
    make_env: Callable[..., _Env],
) -> None:
    env = make_env()
    env.config.input_paths = []

    refusals = [
        _refusal_of(env.add),
        _refusal_of(env.remove),
        _refusal_of(lambda: env.follow("A", "B")),
    ]

    assert [refusal_.status_code for refusal_ in refusals] == [500, 500, 500]
    assert {refusal_.messages for refusal_ in refusals} == {
        ("The dependencies cannot be managed here.",)
    }


def _check_new(env: _Env, dependency: Dependency) -> Any:
    return check_new_dependency(
        load_dependencies(str(env.root)),
        dependency,
        own_project=None,
        known_projects=None,
        traceability_index=env.index,
    )


def _is_in(names: Set[str]) -> Callable[[str], bool]:
    def is_in(name: str) -> bool:
        return name in names

    return is_in


def _find_closed_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe_:
        probe_.bind(("127.0.0.1", 0))
        return int(probe_.getsockname()[1])
