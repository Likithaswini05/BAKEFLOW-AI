"""Stage 1 automated tests for BakeFlow AI."""

import pytest

from app import create_app


@pytest.fixture()
def client():
    """Create a Flask test client using TestingConfig."""
    app = create_app("testing")
    return app.test_client()


def test_homepage_renders_all_required_sections(client):
    """Homepage returns HTTP 200 and includes all required Stage 1 sections."""
    response = client.get("/")
    assert response.status_code == 200

    html = response.get_data(as_text=True)
    assert "BakeFlow Demo Bakery" in html
    assert "OVENIQ" in html
    assert "Intelligence Behind Every Order." in html
    assert "Popular Signature Cakes" in html
    assert "Bakery Services" in html
    assert "How Ordering Works" in html
    assert "Meet the OVENIQ AI Assistant" in html
    assert "Live Application Health" in html
    assert "Demonstration Mode" in html


def test_health_endpoint_returns_ok_json(client):
    """GET /health returns 200 with structured JSON status."""
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.get_json()
    assert payload is not None
    assert payload["status"] == "ok"
    assert payload["service"] == "OVENIQ"
    assert payload["stage"] == 1


def test_custom_404_page_renders(client):
    """Unknown routes return 404 with the custom bakery 404 template."""
    response = client.get("/nonexistent-pastry-page")
    assert response.status_code == 404
    html = response.get_data(as_text=True)
    assert "404" in html
    assert "Back to Home" in html
