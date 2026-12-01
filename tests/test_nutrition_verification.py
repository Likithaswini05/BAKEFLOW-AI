"""Automated tests for the Nutrition Verification Status System."""

import re
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app import create_app
from app.extensions import db
from app.models import (
    BusinessSettings,
    Notification,
    NutritionVerificationHistory,
    Order,
    Product,
    ProductCategory,
    User,
)
from app.seed import seed_demo_data
from app.services.ai_agent import build_system_prompt, retrieve_bakery_knowledge
from app.services.nutrition import (
    STATUS_ESTIMATED,
    STATUS_NOT_AVAILABLE,
    STATUS_VERIFIED,
    update_product_recipe_and_nutrition,
    verify_product_nutrition,
)


@pytest.fixture()
def app():
    """Create an isolated seeded test app."""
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
    """Extract CSRF token from HTML form."""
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


def _create_and_login_owner(client, app):
    """Register and sign in the owner user."""
    reg_html = client.get("/owner/register").get_data(as_text=True)
    client.post(
        "/owner/register",
        data={
            "csrf_token": extract_csrf_token(reg_html),
            "username": "bakery_owner",
            "email": "owner@example.com",
            "password": "StrongPassword!123",
            "confirm_password": "StrongPassword!123",
        },
        follow_redirects=False,
    )
    login_html = client.get("/owner/login").get_data(as_text=True)
    client.post(
        "/owner/login",
        data={
            "csrf_token": extract_csrf_token(login_html),
            "identifier": "bakery_owner",
            "password": "StrongPassword!123",
        },
        follow_redirects=True,
    )
    with app.app_context():
        return User.query.filter_by(username="bakery_owner").first().id


def test_new_product_defaults_to_not_available(app):
    """Every newly created product defaults to NOT_AVAILABLE with no fabricated values."""
    with app.app_context():
        cat = ProductCategory.query.first()
        prod = Product(
            name="Brand New Vanilla Loaf",
            description="Fresh loaf",
            category_id=cat.id,
            base_price=Decimal("450.00"),
            is_available=True,
        )
        db.session.add(prod)
        db.session.commit()

        saved = db.session.get(Product, prod.id)
        assert saved.nutrition_status == STATUS_NOT_AVAILABLE
        assert saved.calories_per_serving is None
        assert saved.sugar_g_per_serving is None
        assert saved.protein_g_per_serving is None
        assert saved.fat_g_per_serving is None
        assert saved.nutrition_verified_at is None


def test_recipe_update_calculates_estimated_and_never_auto_verifies(app):
    """Saving recipe ingredients calculates ESTIMATED nutrition and never auto-verifies."""
    with app.app_context():
        prod = Product.query.filter_by(
            name="Salted Caramel Espresso Tier (Demo)"
        ).first()
        assert prod.nutrition_status == STATUS_NOT_AVAILABLE

        update_product_recipe_and_nutrition(
            product=prod,
            ingredients=[
                {"ingredient": "all_purpose_flour", "grams": 200},
                {"ingredient": "granulated_sugar", "grams": 150},
                {"ingredient": "unsalted_butter", "grams": 100},
            ],
            servings_count=10,
            serving_size_label="1 slice (80 g)",
            changed_by="bakery_owner",
        )

        assert prod.nutrition_status == STATUS_ESTIMATED
        assert prod.calories_per_serving > Decimal("0")
        assert prod.nutrition_verified_at is None

        history = prod.nutrition_history.all()
        assert len(history) == 1
        assert history[0].previous_status == STATUS_NOT_AVAILABLE
        assert history[0].new_status == STATUS_ESTIMATED


def test_only_owner_can_verify_and_recipe_change_invalidates_verification(client, app):
    """Only an authenticated owner can verify; recipe edits automatically invalidate verification."""
    with app.app_context():
        prod = Product.query.filter_by(
            name="Velvet Cocoa Truffle Cake (Demo)"
        ).first()
        pid = prod.id

        # Non-owner user cannot call verify_product_nutrition
        non_owner = User(
            username="customer_user",
            email="cust@example.com",
            role="customer",
            is_active=True,
        )
        non_owner.set_password("StrongPassword!1")
        db.session.add(non_owner)
        db.session.commit()

        with pytest.raises(PermissionError):
            verify_product_nutrition(product=prod, owner_user=non_owner)

    # Unauthenticated HTTP POST to verify redirects to login
    unauth = client.post(
        f"/owner/products/{pid}/nutrition/verify", follow_redirects=False
    )
    assert unauth.status_code in (302, 400)

    # Authenticated owner manually verifies
    _create_and_login_owner(client, app)
    page_html = client.get(f"/owner/products/{pid}/nutrition").get_data(as_text=True)
    assert "Estimated Nutrition" in page_html

    verify_resp = client.post(
        f"/owner/products/{pid}/nutrition/verify",
        data={
            "csrf_token": extract_csrf_token(page_html),
            "verification_note": "Kitchen recipe weights double-checked.",
        },
        follow_redirects=True,
    )
    assert verify_resp.status_code == 200
    verify_html = verify_resp.get_data(as_text=True)
    assert "Verified by Bakery" in verify_html
    assert "Verified on:" in verify_html

    with app.app_context():
        prod = db.session.get(Product, pid)
        assert prod.nutrition_status == STATUS_VERIFIED
        assert prod.nutrition_verified_at is not None
        assert prod.nutrition_verified_by == "bakery_owner"

    # Now owner changes recipe ingredient quantity -> MUST invalidate VERIFIED!
    edit_page = client.get(f"/owner/products/{pid}/nutrition").get_data(as_text=True)
    edit_resp = client.post(
        f"/owner/products/{pid}/nutrition",
        data={
            "csrf_token": extract_csrf_token(edit_page),
            "servings_count": "10",
            "serving_size_label": "1 slice (110 g)",
            "ingredient_key[]": ["all_purpose_flour", "dark_chocolate_70"],
            "ingredient_grams[]": ["250", "320"],
            "change_reason": "Increased dark chocolate ganache layer",
        },
        follow_redirects=True,
    )
    assert edit_resp.status_code == 200
    edit_html = edit_resp.get_data(as_text=True)
    assert "Estimated Nutrition" in edit_html
    assert "re-verification required" in edit_html

    with app.app_context():
        prod = db.session.get(Product, pid)
        assert prod.nutrition_status == STATUS_ESTIMATED
        assert prod.nutrition_verified_at is None
        assert prod.verified_recipe_hash is None
        audit_events = prod.nutrition_history.order_by(
            NutritionVerificationHistory.created_at.asc()
        ).all()
        assert audit_events[-1].previous_status == STATUS_VERIFIED
        assert audit_events[-1].new_status == STATUS_ESTIMATED


def test_cannot_verify_product_with_missing_nutrition(app):
    """Products with NOT_AVAILABLE status cannot be marked VERIFIED."""
    with app.app_context():
        owner = User(
            username="strict_owner",
            email="strict@example.com",
            role="owner",
            is_active=True,
        )
        owner.set_password("StrongPassword!1")
        db.session.add(owner)
        db.session.flush()

        prod = Product.query.filter_by(
            name="Belgian Fudge Celebration Cake (Demo)"
        ).first()
        assert prod.nutrition_status == STATUS_NOT_AVAILABLE

        with pytest.raises(ValueError):
            verify_product_nutrition(product=prod, owner_user=owner)


def test_customer_displays_and_request_nutrition_notification(client, app):
    """Product detail, custom order, confirmation, and tracking display nutrition statuses accurately."""
    with app.app_context():
        est_prod = Product.query.filter_by(
            name="Velvet Cocoa Truffle Cake (Demo)"
        ).first()
        na_prod = Product.query.filter_by(
            name="Belgian Fudge Celebration Cake (Demo)"
        ).first()
        est_id, na_id = est_prod.id, na_prod.id

    # Estimated product detail shows disclaimer and calculated values
    est_html = client.get(f"/product/{est_id}").get_data(as_text=True)
    assert "Estimated Nutrition" in est_html
    assert "may vary based on preparation and serving size" in est_html
    assert "kcal" in est_html

    # Not Available product detail hides macros and lets customer request nutrition info
    na_html = client.get(f"/product/{na_id}").get_data(as_text=True)
    assert "Nutrition Information Not Available" in na_html
    assert "kcal" not in na_html
    req_resp = client.post(
        f"/product/{na_id}/request-nutrition",
        data={
            "csrf_token": extract_csrf_token(na_html),
            "requester_name": "Kavya Rao",
            "requester_contact": "kavya@example.com",
            "notes": "Please share sugar per slice.",
        },
        follow_redirects=True,
    )
    assert req_resp.status_code == 200
    assert "sent to the bakery owner" in req_resp.get_data(as_text=True)

    with app.app_context():
        notif = Notification.query.first()
        assert notif is not None
        assert "Belgian Fudge Celebration Cake (Demo)" in notif.message
        assert "Kavya Rao" in notif.message

    # Custom cake order defaults to NOT_AVAILABLE and records nutrition request when checked
    custom_html = client.get("/custom-order").get_data(as_text=True)
    assert "Nutrition Information Not Available" in custom_html
    custom_resp = client.post(
        "/custom-order",
        data={
            "csrf_token": extract_csrf_token(custom_html),
            "submission_token": extract_submission_token(custom_html),
            "customer_name": "Rohan Verma",
            "phone": "+91 98111 22334",
            "cake_type": "Birthday Cake",
            "flavour": "Pistachio Rosewater",
            "size": "1.5 kg",
            "design_description": "Pastel buttercream floral ring",
            "event_date": (date.today() + timedelta(days=6)).isoformat(),
            "preferred_time": "17:00",
            "order_type": "pickup",
            "request_nutrition_info": "y",
        },
        follow_redirects=True,
    )
    assert custom_resp.status_code == 200
    conf_html = custom_resp.get_data(as_text=True)
    assert "Nutrition Information Not Available" in conf_html

    with app.app_context():
        order = Order.query.first()
        assert order is not None
        assert order.items[0].nutrition_status == STATUS_NOT_AVAILABLE
        assert order.items[0].calories_per_serving is None
        assert Notification.query.count() == 2


def test_ai_prompt_enforces_nutrition_verification_rules(app):
    """AI prompt exposes status labels and forbids inventing missing nutrition values."""
    with app.app_context():
        knowledge = retrieve_bakery_knowledge()
        prompt = build_system_prompt(knowledge)
        assert "Estimated Nutrition" in prompt
        assert "Nutrition Information Not Available" in prompt
        assert "NEVER invent or guess calories, sugar, protein, or fat values" in prompt
        assert "NEVER present estimated values as verified" in prompt


def test_seed_does_not_overwrite_real_production_business_or_products(app):
    """seed_demo_data never overwrites real bakery settings or existing product nutrition."""
    from app.seed import seed_demo_data

    with app.app_context():
        settings = BusinessSettings.query.first()
        settings.business_name = "Real Artisan Bakery"
        db.session.flush()

        real_cat = ProductCategory(name="Real Bakery Cakes", is_active=True)
        db.session.add(real_cat)
        db.session.flush()

        real_prod = Product(
            name="Real Signature Cake",
            category_id=real_cat.id,
            base_price=Decimal("1800.00"),
            is_available=True,
        )
        db.session.add(real_prod)
        db.session.commit()

        before_prod_count = Product.query.count()
        counts = seed_demo_data()
        assert counts == {"business_settings": 0, "categories": 0, "products": 0}
        assert Product.query.count() == before_prod_count
        assert BusinessSettings.query.first().business_name == "Real Artisan Bakery"
        assert db.session.get(Product, real_prod.id).nutrition_status == STATUS_NOT_AVAILABLE
