import os
import subprocess
from pathlib import Path
from typing import Optional, Tuple

import pytest
from fastapi.testclient import TestClient

from strictdoc.commands.server_config import ServerCommandConfig
from strictdoc.core.project_config import (
    ProjectConfig,
    ProjectConfigLoader,
    ProjectFeature,
)
from strictdoc.features.git_config.config import GitConfig
from strictdoc.features.roles.route_roles import match_route_key
from strictdoc.server.app import create_app

VERSION_A1 = """[DOCUMENT]
TITLE: Versions

[REQUIREMENT]
UID: REQ-1
TITLE: First
STATEMENT: Alpha.

[REQUIREMENT]
UID: REQ-2
TITLE: Second
STATEMENT: Beta.
"""

VERSION_A2 = """[DOCUMENT]
TITLE: Versions

[REQUIREMENT]
UID: REQ-1
TITLE: First
STATEMENT: Alpha, reworded.

[REQUIREMENT]
UID: REQ-3
TITLE: Third
STATEMENT: Gamma.
"""

MARKDOWN_A1 = """# Versions

## First

**UID**: REQ-1

**Statement**: Alpha.

## Second

**UID**: REQ-2

**Statement**: Beta.
"""

MARKDOWN_A2 = """# Versions

## First

**UID**: REQ-1

**Statement**: Alpha, reworded.

## Third

**UID**: REQ-3

**Statement**: Gamma.
"""


FIXED_DATE = "2026-01-02T12:00:00+00:00"


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        env={
            **os.environ,
            "GIT_AUTHOR_DATE": FIXED_DATE,
            "GIT_COMMITTER_DATE": FIXED_DATE,
        },
    )


def _client(
    root: Path,
    feature: bool = True,
    markdown: bool = False,
    document_uid: Optional[str] = None,
    extra_tags: Tuple[str, ...] = (),
) -> Tuple[TestClient, str]:
    input_path = root / "input"
    input_path.mkdir()
    document = input_path / ("doc.md" if markdown else "doc.sdoc")
    _git(root, "init", "-q", "-b", "master")
    _git(root, "config", "user.name", "i")
    _git(root, "config", "user.email", "i@e")
    uid_line = "" if document_uid is None else f"UID: {document_uid}\n"
    document.write_text(
        MARKDOWN_A1
        if markdown
        else VERSION_A1.replace(
            "TITLE: Versions\n", f"TITLE: Versions\n{uid_line}", 1
        ),
        encoding="utf8",
    )
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "first version")
    _git(root, "tag", "A1")
    document.write_text(
        MARKDOWN_A2
        if markdown
        else VERSION_A2.replace(
            "TITLE: Versions\n", f"TITLE: Versions\n{uid_line}", 1
        ),
        encoding="utf8",
    )
    _git(root, "commit", "-q", "-am", "second version")
    _git(root, "tag", "A2")
    for extra_tag_ in extra_tags:
        _git(root, "tag", extra_tag_)
    config: ProjectConfig = ProjectConfigLoader.load_using_server_config(
        ServerCommandConfig(
            debug=False,
            command="server",
            input_path=str(input_path),
            output_path=str(root / "output"),
            config=None,
            reload=False,
            host="127.0.0.1",
            port=8001,
        )
    )
    if feature:
        config.project_features.append(ProjectFeature.GIT)
        config.git = GitConfig()
    app = create_app(project_config=config)
    index = app.state.project_context.export_action.traceability_index
    document_mid = index.document_tree.document_list[
        0
    ].reserved_mid.get_string_value()
    client = TestClient(app)
    return client, document_mid


def test_001_the_screens_need_the_git_feature(tmp_path: Path) -> None:
    client, document_mid = _client(tmp_path, feature=False)

    assert client.get(f"/versions/{document_mid}").status_code == 412


def test_002_the_tags_are_listed_latest_first(tmp_path: Path) -> None:
    client, document_mid = _client(tmp_path)

    page = client.get(f"/versions/{document_mid}").text

    table = page.split('data-testid="versions-table"')[1]
    assert table.index(">A2<") < table.index(">A1<")
    assert "second version" in page
    assert f"/versions/{document_mid}/A1" in page
    assert 'data-testid="versions-compare-form"' in page


def test_003_a_version_shows_the_items_as_they_were(tmp_path: Path) -> None:
    client, document_mid = _client(tmp_path)

    page = client.get(f"/versions/{document_mid}/A1").text

    assert 'data-testid="version-error"' not in page, page.split(
        'data-testid="version-error"'
    )[1][:300]
    assert "REQ-2" in page
    assert "REQ-3" not in page
    assert "Alpha." in page
    assert "Alpha, reworded." not in page


def test_004_the_comparison_lists_the_differences(tmp_path: Path) -> None:
    client, document_mid = _client(tmp_path)

    page = client.get(
        f"/versions/{document_mid}/compare?from_tag=A1&to_tag=A2"
    ).text

    assert "1 added, 1 removed, 1 changed, 0 unchanged" in " ".join(
        page.split()
    )
    assert "REQ-3" in page.split('data-testid="compare-added"')[1]
    assert "REQ-2" in page.split('data-testid="compare-removed"')[1]
    assert "+ Alpha, reworded." in page
    assert "- Alpha." in page


def test_005_unknown_tag_and_document_are_not_found(tmp_path: Path) -> None:
    client, document_mid = _client(tmp_path)

    assert client.get(f"/versions/{document_mid}/nope").status_code == 404
    assert client.get("/versions/unknown").status_code == 404


def test_006_a_missing_tag_says_so_instead_of_failing(tmp_path: Path) -> None:
    client, document_mid = _client(tmp_path)

    page = client.get(f"/versions/{document_mid}/B9").text

    assert 'data-testid="version-error"' in page


def test_007_a_markdown_document_is_shown_and_compared(tmp_path: Path) -> None:
    client, document_mid = _client(tmp_path, markdown=True)

    page = client.get(f"/versions/{document_mid}/A1").text
    assert 'data-testid="version-error"' not in page
    assert "REQ-2" in page
    assert "Alpha." in page

    page = client.get(
        f"/versions/{document_mid}/compare?from_tag=A1&to_tag=A2"
    ).text
    assert "1 added, 1 removed, 1 changed, 0 unchanged" in " ".join(
        page.split()
    )
    assert "REQ-3" in page.split('data-testid="compare-added"')[1]


EXPECTED_VERSIONS = """<h1 data-testid="versions-title">Versions</h1>
<form action="/versions/{mid}/compare" method="GET" data-testid="versions-compare-form">
  <label>Compare
    <select name="from_tag" data-testid="versions-from">
      <option value="A1">A1</option>
      <option value="A2">A2</option>
    </select>
  </label>
  <label>with
    <select name="to_tag" data-testid="versions-to">
      <option value="A2">A2</option>
      <option value="A1">A1</option>
    </select>
  </label>
  <button type="submit" class="action_button" data-testid="versions-compare">Compare versions</button>
</form>
<table data-testid="versions-table">
  <tr><th>Version</th><th>Date</th><th>Change</th></tr>
  <tr data-testid="versions-row">
    <td><a href="/versions/{mid}/A2">A2</a></td>
    <td>2026-01-02</td>
    <td>second version</td>
  </tr>
  <tr data-testid="versions-row">
    <td><a href="/versions/{mid}/A1">A1</a></td>
    <td>2026-01-02</td>
    <td>first version</td>
  </tr>
</table>"""
EXPECTED_VERSION = """<p><a href="/versions/{mid}" data-testid="version-back">&larr; Versions of the document: Versions</a></p>
<h1 data-testid="version-title">Versions &middot; A1</h1>
<p>Read only: this is the document as it was at this version.</p>
<table data-testid="version-items">
  <tr><th>Item</th><th>Title</th><th>Fields</th></tr>
  <tr data-testid="version-item">
    <td>REQ-1</td>
    <td>First</td>
    <td>
      <details>
        <summary>3</summary>
        <dl>
          <dt>UID</dt>
          <dd style="white-space: pre-wrap">REQ-1</dd>
          <dt>TITLE</dt>
          <dd style="white-space: pre-wrap">First</dd>
          <dt>STATEMENT</dt>
          <dd style="white-space: pre-wrap">Alpha.</dd>
        </dl>
      </details>
    </td>
  </tr>
  <tr data-testid="version-item">
    <td>REQ-2</td>
    <td>Second</td>
    <td>
      <details>
        <summary>3</summary>
        <dl>
          <dt>UID</dt>
          <dd style="white-space: pre-wrap">REQ-2</dd>
          <dt>TITLE</dt>
          <dd style="white-space: pre-wrap">Second</dd>
          <dt>STATEMENT</dt>
          <dd style="white-space: pre-wrap">Beta.</dd>
        </dl>
      </details>
    </td>
  </tr>
</table>"""
EXPECTED_COMPARE = """<p><a href="/versions/{mid}" data-testid="compare-back">&larr; Versions of the document: Versions</a></p>
<h1 data-testid="compare-title">Versions &middot; A1 &rarr; A2</h1>
<p data-testid="compare-summary">
  1 added,
  1 removed,
  1 changed,
  0 unchanged
</p>
<h2>Added</h2>
<ul data-testid="compare-added"><li>REQ-3 Third</li>
</ul>
<h2>Removed</h2>
<ul data-testid="compare-removed"><li>REQ-2 Second</li>
</ul>
<h2>Changed</h2>
<section data-testid="compare-changed">
  <h3>REQ-1 First</h3>
  <p>STATEMENT</p>
  <pre style="white-space: pre-wrap">- Alpha.</pre>
  <pre style="white-space: pre-wrap">+ Alpha, reworded.</pre>
</section>"""
EXPECTED_HEADER = """<a
      class="header__version"
      title="Latest version tag of the repository that holds this document"
      href="/versions/{mid}"
      data-testid="header-document-version"
    >Version A2</a>"""


def _fragment(page: str, start: str, end: str) -> str:
    return page[page.index(start) : page.rindex(end) + len(end)]


def _header_version(page: str) -> str:
    marker = page.index('data-testid="header-document-version"')
    return page[page.rindex("<a", 0, marker) : page.index("</a>", marker) + 4]


@pytest.mark.parametrize(
    "document_uid, extra_tags",
    [
        (None, ()),
        ("DOC", ()),
        ("DOC", ("OTHER/B1", "DOC1/A1", "doc/A1")),
    ],
)
def test_008_without_document_tags_the_screens_are_as_before(
    tmp_path: Path, document_uid: Optional[str], extra_tags: Tuple[str, ...]
) -> None:
    client, document_mid = _client(
        tmp_path, document_uid=document_uid, extra_tags=extra_tags
    )

    versions = client.get(f"/versions/{document_mid}").text
    assert _fragment(
        versions, '<h1 data-testid="versions-title">', "</table>"
    ) == EXPECTED_VERSIONS.replace("{mid}", document_mid)

    version = client.get(f"/versions/{document_mid}/A1").text
    assert _fragment(
        version, '<p><a href="/versions/', "</table>"
    ) == EXPECTED_VERSION.replace("{mid}", document_mid)

    compare = client.get(
        f"/versions/{document_mid}/compare?from_tag=A1&to_tag=A2"
    ).text
    assert _fragment(
        compare, '<p><a href="/versions/', "</section>"
    ) == EXPECTED_COMPARE.replace("{mid}", document_mid)

    page = client.get("/input/doc.html").text
    assert _header_version(page) == EXPECTED_HEADER.replace(
        "{mid}", document_mid
    )


def _client_with_editions(root: Path) -> Tuple[TestClient, str]:
    """
    The document DOC with the old tags A1 and A2, the editions DOC/A1 (first
    commit), DOC/A2 and DOC/A (second commit) and a tag of another document.
    """
    client, document_mid = _client(
        root,
        document_uid="DOC",
        extra_tags=("DOC/A2", "DOC/A", "OTHER/B1"),
    )
    _git(root, "tag", "DOC/A1", "A1")
    return client, document_mid


def test_009_the_editions_are_listed_before_the_project_versions(
    tmp_path: Path,
) -> None:
    client, document_mid = _client_with_editions(tmp_path)

    page = client.get(f"/versions/{document_mid}").text

    table = page.split('data-testid="versions-table"')[1].split("</table>")[0]
    assert table.index(">A<") < table.index(">A2<") < table.index(">A1<")
    assert f"/versions/{document_mid}/DOC/A" in table
    project_table = page.split('data-testid="versions-project-table"')[1]
    assert 'data-testid="versions-project-title"' in page
    assert ">A1<" in project_table
    assert ">A2<" in project_table
    assert "OTHER" not in page.split('data-testid="versions-title"')[1]
    assert 'value="DOC/A1"' in page
    assert 'value="A1"' in page
    header = _header_version(client.get("/input/doc.html").text)
    assert ">Version A</a>" in header


def test_010_an_edition_is_shown_as_it_was(tmp_path: Path) -> None:
    client, document_mid = _client_with_editions(tmp_path)

    page = client.get(f"/versions/{document_mid}/DOC/A1").text

    assert 'data-testid="version-error"' not in page
    assert "REQ-2" in page
    assert "REQ-3" not in page
    assert "&middot; A1" in page


def test_011_editions_and_project_versions_are_compared(
    tmp_path: Path,
) -> None:
    client, document_mid = _client_with_editions(tmp_path)

    for query_ in (
        "from_tag=DOC/A1&to_tag=DOC/A2",
        "from_tag=A1&to_tag=DOC/A2",
    ):
        page = client.get(f"/versions/{document_mid}/compare?{query_}").text

        assert "1 added, 1 removed, 1 changed, 0 unchanged" in " ".join(
            page.split()
        )


def test_012_the_tags_of_another_document_are_not_found(
    tmp_path: Path,
) -> None:
    client, document_mid = _client_with_editions(tmp_path)

    for path_ in ("OTHER/B1", "DOC/nope", "DOC/A/B"):
        assert (
            client.get(f"/versions/{document_mid}/{path_}").status_code == 404
        )
    response = client.get(
        f"/versions/{document_mid}/compare?from_tag=OTHER/B1&to_tag=DOC/A"
    )
    assert response.status_code == 404


def test_013_a_document_without_uid_does_not_read_document_tags(
    tmp_path: Path,
) -> None:
    client, document_mid = _client(tmp_path, extra_tags=("DOC/A1",))

    page = client.get(f"/versions/{document_mid}").text

    assert 'data-testid="versions-project-title"' not in page
    assert client.get(f"/versions/{document_mid}/DOC/A1").status_code == 404


def test_014_the_version_route_keeps_its_role() -> None:
    version_key = ("GET", "/versions/{document_mid}/{tag:path}")

    assert match_route_key("GET", "/versions/m/DOC/A1") == version_key
    assert match_route_key("GET", "/versions/m/A1") == version_key
    assert match_route_key("GET", "/versions/m/compare") == (
        "GET",
        "/versions/{document_mid}/compare",
    )


@pytest.mark.parametrize(
    "document_uid, branch", [("tags", ""), ("heads", "B1")]
)
def test_015_only_a_tag_is_read_never_another_reference(
    tmp_path: Path, document_uid: str, branch: str
) -> None:
    client, document_mid = _client(tmp_path, document_uid=document_uid)
    if branch != "":
        _git(tmp_path, "branch", branch)
    reference = "A1" if branch == "" else branch

    page = client.get(f"/versions/{document_mid}/{document_uid}/{reference}")

    assert page.status_code == 200
    assert 'data-testid="version-error"' in page.text
    assert 'data-testid="version-items"' not in page.text


def test_016_the_comparison_does_not_read_head(tmp_path: Path) -> None:
    client, document_mid = _client(tmp_path)

    page = client.get(
        f"/versions/{document_mid}/compare?from_tag=HEAD&to_tag=A2"
    )

    assert 'data-testid="compare-error"' in page.text
    assert 'data-testid="compare-summary"' not in page.text


# Git reads refs/tags/<name> by the rules of rev-parse: with no such tag, it
# also tries these other references.
_REFERENCES_NAMED_LIKE_A_TAG = (
    ("branch", ("branch", "{name}", "A1")),
    ("reference", ("update-ref", "refs/{name}", "A1")),
    ("remote", ("update-ref", "refs/remotes/{name}", "A1")),
)


@pytest.mark.parametrize(
    "git_arguments",
    [arguments_ for _, arguments_ in _REFERENCES_NAMED_LIKE_A_TAG],
    ids=[kind_ for kind_, _ in _REFERENCES_NAMED_LIKE_A_TAG],
)
@pytest.mark.parametrize("document_uid, tag", [("DOC", "DOC/A1"), (None, "B1")])
def test_017_a_reference_named_like_a_tag_is_not_read(
    tmp_path: Path,
    git_arguments: Tuple[str, ...],
    document_uid: Optional[str],
    tag: str,
) -> None:
    client, document_mid = _client(tmp_path, document_uid=document_uid)
    name = f"refs/tags/{tag}"
    _git(
        tmp_path,
        *(argument_.format(name=name) for argument_ in git_arguments),
    )

    page = client.get(f"/versions/{document_mid}/{tag}")

    assert page.status_code == 200
    assert 'data-testid="version-error"' in page.text
    assert 'data-testid="version-items"' not in page.text


@pytest.mark.parametrize(
    "git_arguments",
    [arguments_ for _, arguments_ in _REFERENCES_NAMED_LIKE_A_TAG],
    ids=[kind_ for kind_, _ in _REFERENCES_NAMED_LIKE_A_TAG],
)
def test_018_the_comparison_does_not_read_a_reference_named_like_head(
    tmp_path: Path, git_arguments: Tuple[str, ...]
) -> None:
    client, document_mid = _client(tmp_path)
    _git(
        tmp_path,
        *(
            argument_.format(name="refs/tags/HEAD")
            for argument_ in git_arguments
        ),
    )

    page = client.get(
        f"/versions/{document_mid}/compare?from_tag=HEAD&to_tag=A2"
    )

    assert 'data-testid="compare-error"' in page.text
    assert 'data-testid="compare-summary"' not in page.text


def test_019_the_header_title_says_the_document_is_published(
    tmp_path: Path,
) -> None:
    client, _ = _client_with_editions(tmp_path)

    header = _header_version(client.get("/input/doc.html").text)

    assert 'title="Latest published version of this document"' in header
    assert ">Version A</a>" in header


def test_020_git_gets_the_commit_not_the_name_of_the_tag(
    tmp_path: Path,
) -> None:
    client, document_mid = _client_with_editions(tmp_path)
    # Git resolves the name DOC/A1 to refs/DOC/A1 before refs/tags/DOC/A1.
    _git(tmp_path, "update-ref", "refs/DOC/A1", "A2")

    page = client.get(f"/versions/{document_mid}/DOC/A1").text

    assert 'data-testid="version-error"' not in page
    assert "REQ-2" in page
    assert "REQ-3" not in page
