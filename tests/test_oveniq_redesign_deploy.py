"""Automated tests for OVENIQ redesign, owner dashboard charts, and production config."""

import contextlib
import io
import os
import re
import tempfile
from datetime import date, timedelta

import pytest
from alembic import command
from alembic.config import Config as AlembicConfig
from sqlalchemy import create_engine, text

from app import create_app
from app.extensions import db
from app.models import Product
from app.seed import seed_demo_data
from config import ProductionConfig, normalize_database_url


@pytest.fixture()
def app():
    """Create a seeded isolated test app."""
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
    """Extract CSRF token from rendered form HTML."""
    match = re.search(r'<input[^>]*name="csrf_token"[^>]*value="([^"]+)"', html)
    assert match is not None
    return match.group(1)


def extract_submission_token(html: str) -> str:
    """Extract hidden submission_token from order form HTML."""
    match = re.search(
        r'<input[^>]*name="submission_token"[^>]*value="([^"]+)"', html
    )
    assert match is not None
    return match.group(1)


def test_oveniq_branding_and_chat_widget_rendered(client):
    """OVENIQ branding, tagline, and chat widget render across customer pages."""
    resp = client.get("/")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "OVEN" in html
    assert "Intelligence Behind Every Order." in html
    assert "Ask OVENIQ AI" in html
    assert "OVENIQ AI Assistant" in html


def test_owner_dashboard_renders_kpis_charts_and_recent_orders(client, app):
    """Owner dashboard renders database-backed KPIs, Chart.js data, and Recent Orders table."""
    with app.app_context():
        product = Product.query.first()
        pid = product.id

    # Create a real customer order so recent_orders and status chart are populated
    detail_html = client.get(f"/product/{pid}").get_data(as_text=True)
    client.post(
        f"/product/{pid}",
        data={
            "csrf_token": extract_csrf_token(detail_html),
            "submission_token": extract_submission_token(detail_html),
            "customer_name": "Priya Nair",
            "phone": "+91 98450 11223",
            "flavour": product.flavours_list[0] if product.flavours_list else "House Classic Flavour",
            "size": product.sizes_list[0] if product.sizes_list else "Standard Size",
            "quantity": "1",
            "event_date": (date.today() + timedelta(days=4)).isoformat(),
            "preferred_time": "16:00",
            "order_type": "pickup",
        },
        follow_redirects=True,
    )

    # Register & sign in owner
    reg_html = client.get("/owner/register").get_data(as_text=True)
    client.post(
        "/owner/register",
        data={
            "csrf_token": extract_csrf_token(reg_html),
            "username": "oveniq_owner",
            "email": "oveniq@example.com",
            "password": "StrongPassword!2026",
            "confirm_password": "StrongPassword!2026",
        },
        follow_redirects=False,
    )
    login_html = client.get("/owner/login").get_data(as_text=True)
    dash_resp = client.post(
        "/owner/login",
        data={
            "csrf_token": extract_csrf_token(login_html),
            "identifier": "oveniq_owner",
            "password": "StrongPassword!2026",
        },
        follow_redirects=True,
    )
    assert dash_resp.status_code == 200
    html = dash_resp.get_data(as_text=True)
    assert "Products by Category" in html
    assert "Orders by Status" in html
    assert "Recent Order Requests" in html
    assert "Priya Nair" in html
    assert "categoryChart" in html
    assert "orderStatusChart" in html


def test_production_config_and_database_url_normalization(monkeypatch):
    """ProductionConfig disables debug, enables secure cookies, and normalizes PostgreSQL URIs to psycopg2."""
    assert ProductionConfig.DEBUG is False
    assert ProductionConfig.SESSION_COOKIE_SECURE is True
    assert ProductionConfig.REMEMBER_COOKIE_SECURE is True
    assert ProductionConfig.PREFERRED_URL_SCHEME == "https"

    expected = "postgresql+psycopg2://user:pass@host:5432/db"
    assert normalize_database_url("postgres://user:pass@host:5432/db") == expected
    assert normalize_database_url("postgresql://user:pass@host:5432/db") == expected
    assert normalize_database_url("postgresql+psycopg://user:pass@host:5432/db") == expected
    assert normalize_database_url("postgresql+psycopg2://user:pass@host:5432/db") == expected
    assert normalize_database_url("") is None
    assert normalize_database_url(None) is None

    monkeypatch.setenv("DATABASE_URL", "postgres://testuser:testpass@localhost:5432/oveniq_test")
    prod_app = create_app("production")
    assert prod_app.config["DEBUG"] is False
    assert prod_app.config["SESSION_COOKIE_SECURE"] is True
    assert (
        prod_app.config["SQLALCHEMY_DATABASE_URI"]
        == "postgresql+psycopg2://testuser:testpass@localhost:5432/oveniq_test"
    )
    with prod_app.app_context():
        assert db.engine.dialect.name == "postgresql"
        assert db.engine.dialect.driver == "psycopg2"
        assert "db" in prod_app.cli.commands


def test_stage3_migration_postgresql_boolean_defaults_and_roundtrip(monkeypatch):
    """Migration 40ff326bbc6d emits PostgreSQL BOOLEAN DEFAULT false/true and round-trips cleanly."""
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@localhost:5432/oveniq_test")
    prod_app = create_app("production")

    sql_buffer = io.StringIO()
    with prod_app.app_context(), contextlib.redirect_stdout(sql_buffer):
        cfg = AlembicConfig("migrations/alembic.ini")
        cfg.set_main_option("script_location", "migrations")
        command.upgrade(cfg, "838cb9973eca:40ff326bbc6d", sql=True)

    pg_sql = sql_buffer.getvalue()
    assert "ALTER TABLE products ADD COLUMN is_featured BOOLEAN DEFAULT false NOT NULL" in pg_sql
    assert "ALTER TABLE products ADD COLUMN is_customizable BOOLEAN DEFAULT true NOT NULL" in pg_sql
    assert "DEFAULT 0" not in pg_sql
    assert "DEFAULT 1" not in pg_sql

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
        tmp_path = tmp.name

    try:
        monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path.replace(os.sep, '/')}")
        dev_app = create_app("development")
        with dev_app.app_context():
            cfg = AlembicConfig("migrations/alembic.ini")
            cfg.set_main_option("script_location", "migrations")
            command.upgrade(cfg, "838cb9973eca")

            eng = create_engine(dev_app.config["SQLALCHEMY_DATABASE_URI"])
            with eng.begin() as conn:
                conn.execute(
                    text(
                        "INSERT INTO product_categories (name, description, is_active) "
                        "VALUES ('Migration Cat', 'Desc', 1)"
                    )
                )
                conn.execute(
                    text(
                        "INSERT INTO products (name, category_id, base_price, is_available, created_at, updated_at) "
                        "VALUES ('Legacy Cake', 1, 950.00, 1, '2026-12-01', '2026-12-01')"
                    )
                )

            command.upgrade(cfg, "head")
            with eng.connect() as conn:
                row = conn.execute(
                    text("SELECT is_featured, is_customizable FROM products WHERE name='Legacy Cake'")
                ).fetchone()
                assert tuple(row) == (0, 1)

            command.downgrade(cfg, "838cb9973eca")
            command.upgrade(cfg, "head")
            with eng.connect() as conn:
                rev = conn.execute(text("SELECT version_num FROM alembic_version")).fetchone()
                assert rev[0] == "93503889978a"
            eng.dispose()
            db.engine.dispose()
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
    assert prod_app.config["SESSION_COOKIE_SECURE"] is True
