"""Stage 3 automated tests for the database-driven bakery storefront and order flows."""

import re
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app import create_app
from app.extensions import db
from app.models import BusinessSettings, Order, Product, ProductCategory
from app.seed import seed_demo_data


@pytest.fixture()
def app():
    """Create a seeded isolated in-memory database app for Stage 3 tests."""
    application = create_app("testing")
    with application.app_context():
        db.create_all()
        seed_demo_data()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    """Return a Flask test client."""
    return app.test_client()


def extract_csrf_token(html: str) -> str:
    """Extract CSRF token from a rendered HTML form."""
    match = re.search(r'<input[^>]*name="csrf_token"[^>]*value="([^"]+)"', html)
    assert match is not None, "Expected csrf_token input in form."
    return match.group(1)


def extract_submission_token(html: str) -> str:
    """Extract hidden submission_token from an order form."""
    match = re.search(
        r'<input[^>]*name="submission_token"[^>]*value="([^"]+)"', html
    )
    assert match is not None, "Expected submission_token input in order form."
    return match.group(1)


def test_homepage_loads_database_products_and_categories(client):
    """Homepage renders seeded products, categories, BusinessSettings footer, and responsive layout."""
    resp = client.get("/")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)

    assert "Velvet Cocoa Truffle Cake (Demo)" in html
    assert "Birthday Cakes (Demo)" in html
    assert "BakeFlow Demo Bakery" in html
    assert "navbar-toggler" in html
    assert "Open Website Chat" in html


def test_menu_category_filtering_and_search(client, app):
    """Menu displays seeded products, filters by category, searches by keyword, and shows empty state."""
    resp = client.get("/menu")
    assert resp.status_code == 200
    assert "Artisan Patisserie Tasting Box (Demo)" in resp.get_data(as_text=True)

    with app.app_context():
        pastries_cat = ProductCategory.query.filter_by(name="Pastries (Demo)").first()
        assert pastries_cat is not None

    filtered = client.get(f"/menu?category={pastries_cat.id}")
    filtered_html = filtered.get_data(as_text=True)
    assert filtered.status_code == 200
    assert "Artisan Patisserie Tasting Box (Demo)" in filtered_html
    assert "Velvet Cocoa Truffle Cake (Demo)" not in filtered_html

    searched = client.get("/menu?q=Salted%20Caramel")
    searched_html = searched.get_data(as_text=True)
    assert searched.status_code == 200
    assert "Salted Caramel Espresso Tier (Demo)" in searched_html
    assert "Artisan Patisserie Tasting Box (Demo)" not in searched_html

    empty = client.get("/menu?q=NonExistentZucchiniPie")
    assert empty.status_code == 200
    assert "No Matching Products Found" in empty.get_data(as_text=True)


def test_product_details_and_invalid_id_404(client, app):
    """Product detail page renders configured details and returns 404 for unknown IDs."""
    with app.app_context():
        product = Product.query.filter_by(
            name="Velvet Cocoa Truffle Cake (Demo)"
        ).first()
        assert product is not None
        pid = product.id

    resp = client.get(f"/product/{pid}")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Velvet Cocoa Truffle Cake (Demo)" in html
    assert "₹1,250.00" in html
    assert "$" not in html
    assert "Dark Chocolate" in html

    missing = client.get("/product/999999")
    assert missing.status_code == 404


def test_unavailable_product_cannot_be_ordered(client, app):
    """Unavailable products show unavailable state and reject POST order attempts."""
    with app.app_context():
        unavailable = Product.query.filter_by(is_available=False).first()
        assert unavailable is not None
        pid = unavailable.id

    get_resp = client.get(f"/product/{pid}")
    assert get_resp.status_code == 200
    html = get_resp.get_data(as_text=True)
    assert "Currently Unavailable" in html

    # Attempt direct POST even without the form button
    custom_page = client.get("/custom-order").get_data(as_text=True)
    csrf_tok = extract_csrf_token(custom_page)
    post_resp = client.post(
        f"/product/{pid}",
        data={
            "csrf_token": csrf_tok,
            "submission_token": "tok-unavailable-1",
            "customer_name": "Test Buyer",
            "phone": "+1 555 222 3333",
            "flavour": "House Classic Flavour",
            "size": "Standard Size",
            "quantity": "1",
            "event_date": (date.today() + timedelta(days=3)).isoformat(),
            "preferred_time": "14:00",
            "order_type": "pickup",
        },
    )
    assert post_resp.status_code == 400
    with app.app_context():
        assert Order.query.count() == 0


def test_catalog_product_order_persistence_and_duplicate_prevention(client, app):
    """Ordering an available catalog product calculates Decimal totals and prevents duplicates."""
    with app.app_context():
        product = Product.query.filter_by(
            name="Velvet Cocoa Truffle Cake (Demo)"
        ).first()
        pid = product.id

    page_html = client.get(f"/product/{pid}").get_data(as_text=True)
    csrf_tok = extract_csrf_token(page_html)
    sub_tok = extract_submission_token(page_html)
    future_date = (date.today() + timedelta(days=5)).isoformat()

    payload = {
        "csrf_token": csrf_tok,
        "submission_token": sub_tok,
        "customer_name": "Maya Lin",
        "phone": "+1 (555) 765-4321",
        "email": "maya@example.com",
        "flavour": "Dark Chocolate",
        "size": "1 kg (Serves 8-10)",
        "quantity": "2",
        "event_date": future_date,
        "preferred_time": "16:00",
        "order_type": "pickup",
        "cake_message": "Happy Birthday!",
    }

    resp = client.post(f"/product/{pid}", data=payload, follow_redirects=True)
    assert resp.status_code == 200
    body = resp.get_data(as_text=True)
    assert "Order Request Received" in body
    assert "Pending Approval" in body
    assert "₹2,500.00" in body
    assert "$" not in body

    # Duplicate submission with same submission_token must not create a second order
    dup_resp = client.post(f"/product/{pid}", data=payload, follow_redirects=True)
    assert dup_resp.status_code == 200

    with app.app_context():
        orders = Order.query.all()
        assert len(orders) == 1
        order = orders[0]
        assert order.status == Order.STATUS_PENDING_APPROVAL
        assert order.total_amount == Decimal("2500.00")
        assert order.order_number.startswith("BF-")
        assert order.status_history.count() == 1


def test_custom_order_validation_and_persistence(client, app):
    """Custom order rejects past dates and missing delivery addresses, and saves valid requests."""
    page_html = client.get("/custom-order").get_data(as_text=True)
    csrf_tok = extract_csrf_token(page_html)
    sub_tok = extract_submission_token(page_html)

    # 1. Past date rejected
    past_date = (date.today() - timedelta(days=1)).isoformat()
    bad_date_resp = client.post(
        "/custom-order",
        data={
            "csrf_token": csrf_tok,
            "submission_token": sub_tok,
            "customer_name": "Jordan Lee",
            "phone": "5551234567",
            "cake_type": "Birthday Cake",
            "flavour": "Vanilla Strawberry",
            "size": "1 kg",
            "design_description": "Soft pastel cream buttercream with flowers",
            "event_date": past_date,
            "preferred_time": "15:00",
            "order_type": "pickup",
        },
    )
    assert bad_date_resp.status_code == 400
    assert "Requested date cannot be in the past." in bad_date_resp.get_data(as_text=True)

    # 2. Delivery without address rejected
    future_date = (date.today() + timedelta(days=7)).isoformat()
    bad_delivery_resp = client.post(
        "/custom-order",
        data={
            "csrf_token": csrf_tok,
            "submission_token": sub_tok,
            "customer_name": "Jordan Lee",
            "phone": "5551234567",
            "cake_type": "Birthday Cake",
            "flavour": "Vanilla Strawberry",
            "size": "1 kg",
            "design_description": "Soft pastel cream buttercream with flowers",
            "event_date": future_date,
            "preferred_time": "15:00",
            "order_type": "delivery",
            "delivery_address": "",
        },
    )
    assert bad_delivery_resp.status_code == 400
    assert "Delivery address is required" in bad_delivery_resp.get_data(as_text=True)

    # 3. Valid custom cake request persists as PENDING_APPROVAL with $0.00 unquoted total
    ok_resp = client.post(
        "/custom-order",
        data={
            "csrf_token": csrf_tok,
            "submission_token": sub_tok,
            "customer_name": "Jordan Lee",
            "phone": "+1 555-123-4567",
            "email": "jordan@example.com",
            "cake_type": "Tiered Celebration Cake",
            "flavour": "Pistachio Rosewater",
            "size": "2 kg Two-Tier",
            "design_description": "Pastel blush buttercream with fresh berries",
            "cake_message": "Congratulations!",
            "event_date": future_date,
            "preferred_time": "15:00",
            "order_type": "delivery",
            "delivery_address": "88 Bakery Way, Apt 4B",
            "special_instructions": "Nut allergy note: pistachio on top only",
        },
        follow_redirects=True,
    )
    assert ok_resp.status_code == 200
    ok_html = ok_resp.get_data(as_text=True)
    assert "Order Request Received" in ok_html
    assert "Quotation pending" in ok_html

    with app.app_context():
        order = Order.query.first()
        assert order is not None
        assert order.status == Order.STATUS_PENDING_APPROVAL
        assert order.total_amount == Decimal("0.00")
        assert order.items[0].cake_type == "Tiered Celebration Cake"
        assert order.items[0].cake_message == "Congratulations!"


def test_secure_order_tracking_requires_verification(client, app):
    """Order tracking reveals details only when order_number AND phone/email match."""
    page_html = client.get("/custom-order").get_data(as_text=True)
    csrf_tok = extract_csrf_token(page_html)
    sub_tok = extract_submission_token(page_html)
    future_date = (date.today() + timedelta(days=4)).isoformat()

    client.post(
        "/custom-order",
        data={
            "csrf_token": csrf_tok,
            "submission_token": sub_tok,
            "customer_name": "Alex Rivera",
            "phone": "+1 (555) 890-1122",
            "email": "alex@example.com",
            "cake_type": "Birthday Cake",
            "flavour": "Dark Chocolate",
            "size": "1 kg",
            "design_description": "Chocolate drip finish",
            "event_date": future_date,
            "preferred_time": "17:00",
            "order_type": "pickup",
        },
        follow_redirects=True,
    )

    with app.app_context():
        order = Order.query.first()
        order_ref = order.order_number

    # Wrong verification phone/email must NOT expose order details
    track_html = client.get("/track-order").get_data(as_text=True)
    track_csrf = extract_csrf_token(track_html)

    wrong_resp = client.post(
        "/track-order",
        data={
            "csrf_token": track_csrf,
            "order_number": order_ref,
            "verification": "9999999999",
        },
    )
    assert wrong_resp.status_code == 200
    wrong_html = wrong_resp.get_data(as_text=True)
    assert "No matching order was found" in wrong_html
    assert "Latest Status Update" not in wrong_html

    # Matching normalized phone succeeds
    good_resp = client.post(
        "/track-order",
        data={
            "csrf_token": track_csrf,
            "order_number": order_ref,
            "verification": "15558901122",
        },
    )
    assert good_resp.status_code == 200
    good_html = good_resp.get_data(as_text=True)
    assert order_ref in good_html
    assert "Latest Status Update" in good_html
    assert "Birthday Cake" in good_html

    # Matching email also succeeds
    email_resp = client.post(
        "/track-order",
        data={
            "csrf_token": track_csrf,
            "order_number": order_ref,
            "verification": "ALEX@example.com",
        },
    )
    assert email_resp.status_code == 200
    assert "Latest Status Update" in email_resp.get_data(as_text=True)


def test_business_settings_controls_delivery_option(client, app):
    """Disabling delivery in BusinessSettings removes delivery option from forms."""
    with app.app_context():
        settings = BusinessSettings.query.first()
        settings.delivery_enabled = False
        db.session.commit()

    html = client.get("/custom-order").get_data(as_text=True)
    assert "In-Store Pickup" in html
    assert "Local Delivery" not in html
