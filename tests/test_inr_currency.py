"""Automated tests for Indian Rupee (INR) localization across BakeFlow AI."""

import re
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app import create_app
from app.extensions import db
from app.models import BusinessSettings, Product, User
from app.seed import seed_demo_data
from app.services.ai_agent import build_system_prompt, retrieve_bakery_knowledge
from app.utils.currency import format_inr


@pytest.fixture()
def app():
    """Create an isolated in-memory seeded app for INR verification."""
    application = create_app("testing")
    with application.app_context():
        db.create_all()
        seed_demo_data()
    yield application
    with application.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    """Return a Flask test client."""
    return app.test_client()


def extract_csrf_token(html: str) -> str:
    """Extract Flask-WTF CSRF token from form input."""
    match = re.search(r'<input[^>]*name="csrf_token"[^>]*value="([^"]+)"', html)
    assert match is not None
    return match.group(1)


def extract_submission_token(html: str) -> str:
    """Extract hidden submission_token from an order form."""
    match = re.search(
        r'<input[^>]*name="submission_token"[^>]*value="([^"]+)"', html
    )
    assert match is not None
    return match.group(1)


@pytest.mark.parametrize(
    "amount,expected",
    [
        (250, "₹250.00"),
        (1250, "₹1,250.00"),
        (12500, "₹12,500.00"),
        (125000, "₹1,25,000.00"),
        (Decimal("1250000.50"), "₹12,50,000.50"),
        (Decimal("0.00"), "₹0.00"),
        (Decimal("-1250"), "-₹1,250.00"),
    ],
)
def test_format_inr_indian_grouping(amount, expected):
    """Verify en-IN grouping and ₹ symbol formatting for various amounts."""
    assert format_inr(amount) == expected


def test_business_settings_and_database_prices_use_inr_and_decimal(app):
    """Default BusinessSettings uses INR and product prices remain numeric Decimal."""
    with app.app_context():
        settings = BusinessSettings.query.first()
        assert settings is not None
        assert settings.currency == "INR"

        # Verify model column default is also INR
        new_settings = BusinessSettings(
            business_name="Test Bakery",
            phone="9876543210",
            email="test@example.com",
            address="MG Road, Bengaluru",
        )
        db.session.add(new_settings)
        db.session.flush()
        assert new_settings.currency == "INR"

        product = Product.query.filter_by(
            name="Velvet Cocoa Truffle Cake (Demo)"
        ).first()
        assert product is not None
        assert isinstance(product.base_price, Decimal)
        assert product.base_price == Decimal("1250.00")


def test_no_dollar_symbols_on_storefront_or_dashboard_pages(client, app):
    """Storefront, menu, product detail, order flow, tracking, and owner dashboard use ₹ without $."""
    with app.app_context():
        product = Product.query.filter_by(
            name="Velvet Cocoa Truffle Cake (Demo)"
        ).first()
        pid = product.id

    # Homepage and Menu
    for path in ["/", "/menu", f"/product/{pid}", "/custom-order", "/track-order"]:
        resp = client.get(path)
        assert resp.status_code == 200
        html = resp.get_data(as_text=True)
        assert "$" not in html, f"Unexpected $ symbol found on {path}"
        if path in ("/", "/menu", f"/product/{pid}"):
            assert "₹1,250.00" in html

    # Order confirmation and tracking
    detail_html = client.get(f"/product/{pid}").get_data(as_text=True)
    order_resp = client.post(
        f"/product/{pid}",
        data={
            "csrf_token": extract_csrf_token(detail_html),
            "submission_token": extract_submission_token(detail_html),
            "customer_name": "Ananya Sharma",
            "phone": "+91 98765 43210",
            "email": "ananya@example.com",
            "flavour": "Dark Chocolate",
            "size": "1 kg (Serves 8-10)",
            "quantity": "3",
            "event_date": (date.today() + timedelta(days=5)).isoformat(),
            "preferred_time": "17:30",
            "order_type": "pickup",
        },
        follow_redirects=True,
    )
    assert order_resp.status_code == 200
    order_html = order_resp.get_data(as_text=True)
    assert "₹3,750.00" in order_html
    assert "$" not in order_html

    # Owner dashboard
    reg_html = client.get("/owner/register").get_data(as_text=True)
    client.post(
        "/owner/register",
        data={
            "csrf_token": extract_csrf_token(reg_html),
            "username": "inr_owner",
            "email": "inrowner@example.com",
            "password": "StrongOwnerPassword!1",
            "confirm_password": "StrongOwnerPassword!1",
        },
        follow_redirects=False,
    )
    login_html = client.get("/owner/login").get_data(as_text=True)
    dash_resp = client.post(
        "/owner/login",
        data={
            "csrf_token": extract_csrf_token(login_html),
            "identifier": "inr_owner",
            "password": "StrongOwnerPassword!1",
        },
        follow_redirects=True,
    )
    assert dash_resp.status_code == 200
    dash_html = dash_resp.get_data(as_text=True)
    assert "₹" in dash_html
    assert "INR" in dash_html
    assert "$" not in dash_html


def test_ai_prompt_enforces_inr_and_custom_cake_pending_quote(app):
    """Groq system prompt provides ₹ prices and forbids currency conversion."""
    with app.app_context():
        knowledge = retrieve_bakery_knowledge()
        prompt = build_system_prompt(knowledge)
        assert "₹1,250.00" in prompt
        assert "₹950.00" in prompt
        assert "ALWAYS display Indian Rupee amounts using the ₹ symbol" in prompt
        assert "Never convert currencies" in prompt
        assert "custom cake quotation is pending bakery owner approval" in prompt
        assert "$" not in prompt
