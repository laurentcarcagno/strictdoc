"""
A page of a project writes only into its own project: the write that comes
from a page of another project is refused with a 409.
"""

from typing import Optional

import pytest
from bs4 import BeautifulSoup

from strictdoc.features.i18n.languages import set_language
from tests.support.projects_fixture import (
    PLATFORM_ADMINS,
    ROOT,
    as_user,
    client_for,
    group,
    make_dispatcher,
)

ROOT_BOTH = as_user(
    group("alpha", "admins"), group("beta", "admins"), user="root"
)
FORM = {"document_title": "Mixed", "document_path": "mixed.sdoc"}
CREATE_DOCUMENT = "/actions/project_index/create_document"
MESSAGE = "This page belongs to another project; reload it."


@pytest.fixture(name="french")
def fixture_french(monkeypatch):
    """A server in French; the process language goes back to English."""
    monkeypatch.setenv("STRICTDOC_LANGUAGE", "fr")
    yield
    set_language("en")


def test_001_a_write_from_a_page_of_another_project_is_refused(
    tmp_path, monkeypatch
):
    dispatcher = make_dispatcher(tmp_path, monkeypatch)
    beta = client_for(dispatcher, f"beta.{ROOT}")
    response = beta.post(
        CREATE_DOCUMENT,
        data=FORM,
        headers={**ROOT_BOTH, "X-Sdoc-Project": "alpha"},
    )
    assert response.status_code == 409
    assert response.headers["x-sdoc-project-mismatch"] == "1"
    assert response.text == MESSAGE
    assert not (tmp_path / "data" / "alpha" / "mixed.sdoc").exists()
    assert not (tmp_path / "data" / "beta" / "mixed.sdoc").exists()


def test_002_the_project_of_a_form_in_its_address_is_checked_too(
    tmp_path, monkeypatch
):
    dispatcher = make_dispatcher(tmp_path, monkeypatch)
    beta = client_for(dispatcher, f"beta.{ROOT}")
    response = beta.post(
        CREATE_DOCUMENT + "?sdoc_project=alpha",
        data=FORM,
        headers=ROOT_BOTH,
    )
    assert response.status_code == 409
    assert response.headers["x-sdoc-project-mismatch"] == "1"
    assert response.text == MESSAGE
    assert not (tmp_path / "data" / "alpha" / "mixed.sdoc").exists()
    assert not (tmp_path / "data" / "beta" / "mixed.sdoc").exists()


def test_003_a_write_from_a_page_of_the_current_project_passes(
    tmp_path, monkeypatch
):
    dispatcher = make_dispatcher(tmp_path, monkeypatch)
    beta = client_for(dispatcher, f"beta.{ROOT}")
    response = beta.post(
        CREATE_DOCUMENT,
        data=FORM,
        headers={**ROOT_BOTH, "X-Sdoc-Project": "beta"},
    )
    assert response.status_code == 200
    assert (tmp_path / "data" / "beta" / "mixed.sdoc").is_file()


def test_004_a_write_without_the_project_of_a_page_passes_as_before(
    tmp_path, monkeypatch
):
    dispatcher = make_dispatcher(tmp_path, monkeypatch)
    beta = client_for(dispatcher, f"beta.{ROOT}")
    response = beta.post(CREATE_DOCUMENT, data=FORM, headers=ROOT_BOTH)
    assert response.status_code == 200
    assert (tmp_path / "data" / "beta" / "mixed.sdoc").is_file()


def test_005_reads_are_not_checked(tmp_path, monkeypatch):
    dispatcher = make_dispatcher(tmp_path, monkeypatch)
    beta = client_for(dispatcher, f"beta.{ROOT}")
    with_header = beta.get(
        "/beta/beta_doc.html",
        headers={**ROOT_BOTH, "X-Sdoc-Project": "alpha"},
    )
    assert with_header.status_code == 200
    assert "Beta spec" in with_header.text
    with_parameter = beta.get(
        "/beta/beta_doc.html?sdoc_project=alpha", headers=ROOT_BOTH
    )
    assert with_parameter.status_code == 200
    assert "Beta spec" in with_parameter.text


def test_006_each_page_names_its_project(tmp_path, monkeypatch):
    dispatcher = make_dispatcher(tmp_path, monkeypatch)
    alpha = client_for(dispatcher, f"alpha.{ROOT}")
    beta = client_for(dispatcher, f"beta.{ROOT}")
    portal = client_for(dispatcher, ROOT)
    assert (
        _project_of_page(
            alpha.get("/alpha/alpha_doc.html", headers=ROOT_BOTH).text
        )
        == "alpha"
    )
    assert _project_of_page(alpha.get("/", headers=ROOT_BOTH).text) == "alpha"
    assert (
        _project_of_page(
            beta.get("/beta/beta_doc.html", headers=ROOT_BOTH).text
        )
        == "beta"
    )
    portal_page = portal.get("/_projects", headers=ROOT_BOTH)
    assert portal_page.status_code == 200
    assert _project_of_page(portal_page.text) is None


def test_007_the_portal_is_not_checked(tmp_path, monkeypatch):
    dispatcher = make_dispatcher(tmp_path, monkeypatch)
    beta = client_for(dispatcher, f"beta.{ROOT}")
    response = beta.post(
        "/_projects/create",
        data={"slug": "gamma", "title": "Gamma program"},
        headers={
            **as_user(PLATFORM_ADMINS, user="root"),
            "X-Sdoc-Project": "alpha",
        },
        follow_redirects=False,
    )
    assert response.status_code != 409


@pytest.mark.usefixtures("french")
def test_008_the_refusal_speaks_the_language_of_the_server(
    tmp_path, monkeypatch
):
    dispatcher = make_dispatcher(tmp_path, monkeypatch)
    beta = client_for(dispatcher, f"beta.{ROOT}")
    response = beta.post(
        CREATE_DOCUMENT,
        data=FORM,
        headers={**ROOT_BOTH, "X-Sdoc-Project": "alpha"},
    )
    assert response.status_code == 409
    assert (
        response.text
        == "Cette page appartient à un autre projet ; rechargez-la."
    )


def _project_of_page(html: str) -> Optional[str]:
    tag = BeautifulSoup(html, "html.parser").find(
        "meta", attrs={"name": "sdoc-project"}
    )
    if tag is None:
        return None
    return str(tag.get("content"))
