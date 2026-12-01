"""Stage 2 automated tests for database models, seed idempotency, and owner auth."""

import re
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import inspect

from app import create_app
from app.extensions import db
from app.models import (
    BusinessSettings,
    Conversation,
    Customer,
    Message,
    Notification,
    Order,
    OrderItem,
    OrderStatusHistory,
    Product,
    ProductCategory,
    User,
)
from app.seed import seed_demo_data


@pytest.fixture()
def app():
    """Create a fresh Flask app backed by an isolated in-memory SQLite database."""
    application = create_app("testing")
    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    """Return a Flask test client for the isolated test app."""
    return app.test_client()


def extract_csrf_token(html: str) -> str:
    """Extract Flask-WTF CSRF token from rendered HTML form."""
    match = re.search(
        r'<input[^>]*name="csrf_token"[^>]*value="([^"]+)"', html
    )
    assert match is not None, "Expected csrf_token hidden input in HTML form."
    return match.group(1)


def register_first_owner(client, username="bakery_owner", email="owner@example.com", password="StrongPass!2026"):
    """Register the initial owner through the real CSRF-protected form."""
    get_resp = client.get("/owner/register")
    assert get_resp.status_code == 200
    token = extract_csrf_token(get_resp.get_data(as_text=True))
    return client.post(
        "/owner/register",
        data={
            "csrf_token": token,
            "username": username,
            "email": email,
            "password": password,
            "confirm_password": password,
        },
        follow_redirects=False,
    )


def test_database_initialization_creates_all_tables(app):
    """All 11 required domain tables are created cleanly."""
    with app.app_context():
        table_names = set(inspect(db.engine).get_table_names())
        expected = {
            "users",
            "customers",
            "product_categories",
            "products",
            "orders",
            "order_items",
            "order_status_history",
            "conversations",
            "messages",
            "business_settings",
            "notifications",
        }
        assert expected.issubset(table_names)


def test_model_creation_and_relationships(app):
    """Verify model creation, Decimal money fields, and relationships."""
    with app.app_context():
        category = ProductCategory(
            name="Test Cakes",
            description="Test cake category",
            is_active=True,
        )
        db.session.add(category)
        db.session.flush()

        product = Product(
            name="Test Chocolate Cake",
            description="Rich dark chocolate",
            category_id=category.id,
            base_price=Decimal("44.50"),
            is_available=True,
            image_url="",
        )
        db.session.add(product)
        db.session.flush()

        # Product-category relationship
        assert product.category.id == category.id
        assert category.products.count() == 1
        assert product.base_price == Decimal("44.50")

        customer = Customer(
            name="Demo Customer",
            phone="+15550199999",
            email="customer@demo.local",
        )
        db.session.add(customer)
        db.session.flush()

        order = Order(
            customer_id=customer.id,
            order_type="delivery",
            status=Order.STATUS_PENDING_APPROVAL,
            event_date=date(2026, 12, 20),
            preferred_time="16:00",
            delivery_address="100 Demo St",
            special_instructions="Write Happy Birthday",
            total_amount=Decimal("89.00"),
        )
        db.session.add(order)
        db.session.flush()

        item = OrderItem(
            order_id=order.id,
            product_id=product.id,
            quantity=2,
            unit_price=Decimal("44.50"),
            subtotal=Decimal("89.00"),
            flavour="Dark Chocolate",
            size="1 kg",
            customization_notes="Less sugar",
        )
        history = OrderStatusHistory(
            order_id=order.id,
            previous_status=None,
            new_status=Order.STATUS_PENDING_APPROVAL,
            changed_by="system",
            note="Order created",
        )
        conversation = Conversation(
            customer_id=customer.id,
            channel="website",
            session_identifier="web-session-001",
        )
        db.session.add_all([item, history, conversation])
        db.session.flush()

        message = Message(
            conversation_id=conversation.id,
            sender="customer",
            message_text="Hello, I want to order a cake.",
        )
        settings = BusinessSettings(
            business_name="BakeFlow Demo Bakery",
            phone="+15550148920",
            email="hello@bakeflow-demo.example",
            address="245 Maple Sugar Lane",
        )
        notification = Notification(
            customer_id=customer.id,
            order_id=order.id,
            channel="website",
            message="Order received as Pending Approval.",
            status="QUEUED",
        )
        db.session.add_all([message, settings, notification])
        db.session.commit()

        saved_order = db.session.get(Order, order.id)
        assert saved_order.order_number.startswith("BF-")
        assert saved_order.customer.id == customer.id
        assert customer.orders.count() == 1
        assert len(saved_order.items) == 1
        assert saved_order.items[0].product.name == "Test Chocolate Cake"
        assert saved_order.status_history.count() == 1
        assert customer.conversations.count() == 1
        assert conversation.messages.count() == 1
        assert saved_order.notifications.count() == 1


def test_seed_demo_data_is_idempotent(app):
    """Running seed_demo_data twice inserts demo records once without duplicates."""
    with app.app_context():
        first_counts = seed_demo_data()
        assert first_counts["business_settings"] == 1
        assert first_counts["categories"] >= 4
        assert first_counts["products"] >= 5

        total_products = Product.query.count()
        total_categories = ProductCategory.query.count()

        second_counts = seed_demo_data()
        assert second_counts == {"business_settings": 0, "categories": 0, "products": 0}
        assert Product.query.count() == total_products
        assert ProductCategory.query.count() == total_categories


def test_owner_registration_and_duplicate_prevention(app, client):
    """First owner can register; subsequent public registration is blocked."""
    resp = register_first_owner(client)
    assert resp.status_code == 302
    assert "/owner/login" in resp.headers["Location"]

    with app.app_context():
        owners = User.query.all()
        assert len(owners) == 1
        assert owners[0].username == "bakery_owner"
        assert owners[0].password_hash != "StrongPass!2026"
        assert owners[0].check_password("StrongPass!2026")

    # Second GET /owner/register should redirect to login
    second_get = client.get("/owner/register")
    assert second_get.status_code == 302
    assert "/owner/login" in second_get.headers["Location"]

    # Attempting POST /owner/register must not create another user
    login_page = client.get("/owner/login")
    token = extract_csrf_token(login_page.get_data(as_text=True))
    second_post = client.post(
        "/owner/register",
        data={
            "csrf_token": token,
            "username": "second_owner",
            "email": "second@example.com",
            "password": "AnotherStrongPass!1",
            "confirm_password": "AnotherStrongPass!1",
        },
        follow_redirects=False,
    )
    assert second_post.status_code == 302
    assert "/owner/login" in second_post.headers["Location"]

    with app.app_context():
        assert User.query.count() == 1


def test_dashboard_requires_authentication(client):
    """Unauthenticated requests to /owner/dashboard redirect to /owner/login."""
    resp = client.get("/owner/dashboard", follow_redirects=False)
    assert resp.status_code == 302
    assert "/owner/login" in resp.headers["Location"]


def test_owner_login_success_wrong_password_and_logout(app, client):
    """Verify valid login, wrong password rejection, dashboard access, and logout."""
    register_first_owner(
        client,
        username="owner_demo",
        email="owner_demo@example.com",
        password="ValidPassword123!",
    )

    # Wrong password rejected
    login_page = client.get("/owner/login")
    token = extract_csrf_token(login_page.get_data(as_text=True))
    bad_login = client.post(
        "/owner/login",
        data={
            "csrf_token": token,
            "identifier": "owner_demo",
            "password": "WrongPassword999",
        },
        follow_redirects=False,
    )
    assert bad_login.status_code == 401
    assert "Invalid username/email or password." in bad_login.get_data(as_text=True)

    # Dashboard still protected
    dash_unauth = client.get("/owner/dashboard", follow_redirects=False)
    assert dash_unauth.status_code == 302

    # Correct login succeeds
    login_page = client.get("/owner/login")
    token = extract_csrf_token(login_page.get_data(as_text=True))
    good_login = client.post(
        "/owner/login",
        data={
            "csrf_token": token,
            "identifier": "owner_demo",
            "password": "ValidPassword123!",
        },
        follow_redirects=True,
    )
    assert good_login.status_code == 200
    body = good_login.get_data(as_text=True)
    assert "Welcome, owner_demo" in body
    assert "Authenticated Owner Portal" in body

    # Logout via CSRF-protected POST ends session
    logout_token = extract_csrf_token(body)
    logout_resp = client.post(
        "/owner/logout",
        data={"csrf_token": logout_token},
        follow_redirects=False,
    )
    assert logout_resp.status_code == 302
    assert "/owner/login" in logout_resp.headers["Location"]

    # Dashboard is protected again after logout
    dash_after_logout = client.get("/owner/dashboard", follow_redirects=False)
    assert dash_after_logout.status_code == 302
    assert "/owner/login" in dash_after_logout.headers["Location"]
