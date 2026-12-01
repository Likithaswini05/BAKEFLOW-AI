"""Transactional order creation and secure tracking service layer."""

import re
from decimal import Decimal

from sqlalchemy import inspect as sa_inspect
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.models import (
    BusinessSettings,
    Customer,
    Notification,
    Order,
    OrderItem,
    OrderStatusHistory,
    Product,
)
from app.services.nutrition import snapshot_product_nutrition_to_order_item


def normalize_phone_digits(phone: str | None) -> str:
    """Strip all non-digit characters for consistent phone comparison."""
    return re.sub(r"\D", "", phone or "")


def get_business_settings_safe() -> BusinessSettings | None:
    """Return BusinessSettings if tables exist, otherwise None."""
    try:
        if not sa_inspect(db.engine).has_table("business_settings"):
            return None
        return BusinessSettings.query.first()
    except SQLAlchemyError:
        return None


def get_available_order_type_choices(settings: BusinessSettings | None) -> list[tuple[str, str]]:
    """Build pickup/delivery SelectField choices from BusinessSettings."""
    choices: list[tuple[str, str]] = []
    pickup_on = settings.pickup_enabled if settings is not None else True
    delivery_on = settings.delivery_enabled if settings is not None else True

    if pickup_on:
        choices.append(("pickup", "In-Store Pickup"))
    if delivery_on:
        choices.append(("delivery", "Local Delivery"))
    if not choices:
        choices.append(("pickup", "In-Store Pickup"))
    return choices


def _get_or_create_customer(name: str, phone: str, email: str | None) -> Customer:
    """Find an existing customer by normalized phone digits or create a new record."""
    clean_phone = phone.strip()
    target_digits = normalize_phone_digits(clean_phone)
    clean_email = email.strip().lower() if email and email.strip() else None

    if target_digits:
        # Match against stored customers reliably by normalized digits
        for existing in Customer.query.filter(Customer.phone.isnot(None)).all():
            if normalize_phone_digits(existing.phone) == target_digits:
                existing.name = name.strip()
                if clean_email and not existing.email:
                    existing.email = clean_email
                return existing

    customer = Customer(
        name=name.strip(),
        phone=clean_phone,
        email=clean_email,
    )
    db.session.add(customer)
    db.session.flush()
    return customer


def create_catalog_order(
    *,
    product: Product,
    customer_name: str,
    phone: str,
    email: str | None,
    flavour: str,
    size: str,
    quantity: int,
    event_date,
    preferred_time: str,
    order_type: str,
    delivery_address: str | None,
    cake_message: str | None,
    special_instructions: str | None,
    submission_token: str,
) -> tuple[Order, bool]:
    """Create a PENDING_APPROVAL order for a catalog product inside a transaction.

    Returns (order, is_duplicate).
    """
    if not product.is_available:
        raise ValueError("Selected product is currently unavailable.")

    existing = Order.query.filter_by(submission_token=submission_token).first()
    if existing is not None:
        return existing, True

    try:
        customer = _get_or_create_customer(customer_name, phone, email)
        unit_price = Decimal(product.base_price).quantize(Decimal("0.01"))
        subtotal = (unit_price * int(quantity)).quantize(Decimal("0.01"))

        order = Order(
            customer_id=customer.id,
            order_type=order_type,
            status=Order.STATUS_PENDING_APPROVAL,
            event_date=event_date,
            preferred_time=preferred_time.strip(),
            delivery_address=(delivery_address or "").strip() or None
            if order_type == "delivery"
            else None,
            special_instructions=(special_instructions or "").strip() or None,
            total_amount=subtotal,
            submission_token=submission_token,
        )
        db.session.add(order)
        db.session.flush()

        item = OrderItem(
            order_id=order.id,
            product_id=product.id,
            quantity=int(quantity),
            unit_price=unit_price,
            subtotal=subtotal,
            flavour=flavour.strip(),
            size=size.strip(),
            cake_type=product.name,
            cake_message=(cake_message or "").strip() or None,
            customization_notes=(special_instructions or "").strip() or None,
        )
        snapshot_product_nutrition_to_order_item(product, item, is_customized=False)
        history = OrderStatusHistory(
            order_id=order.id,
            previous_status=None,
            new_status=Order.STATUS_PENDING_APPROVAL,
            changed_by="customer_website",
            note=f"Catalog order request submitted for {product.name} (x{quantity}).",
        )
        db.session.add_all([item, history])
        db.session.commit()
        return order, False
    except Exception:
        db.session.rollback()
        raise


def create_custom_cake_order(
    *,
    customer_name: str,
    phone: str,
    email: str | None,
    cake_type: str,
    flavour: str,
    size: str,
    design_description: str,
    cake_message: str | None,
    event_date,
    preferred_time: str,
    order_type: str,
    delivery_address: str | None,
    special_instructions: str | None,
    submission_token: str,
    request_nutrition_info: bool = False,
) -> tuple[Order, bool]:
    """Save a custom cake enquiry as PENDING_APPROVAL without inventing a price.

    Returns (order, is_duplicate).
    """
    existing = Order.query.filter_by(submission_token=submission_token).first()
    if existing is not None:
        return existing, True

    try:
        customer = _get_or_create_customer(customer_name, phone, email)
        zero_amount = Decimal("0.00")

        order = Order(
            customer_id=customer.id,
            order_type=order_type,
            status=Order.STATUS_PENDING_APPROVAL,
            event_date=event_date,
            preferred_time=preferred_time.strip(),
            delivery_address=(delivery_address or "").strip() or None
            if order_type == "delivery"
            else None,
            special_instructions=(special_instructions or "").strip() or None,
            total_amount=zero_amount,
            submission_token=submission_token,
        )
        db.session.add(order)
        db.session.flush()

        item = OrderItem(
            order_id=order.id,
            product_id=None,
            quantity=1,
            unit_price=zero_amount,
            subtotal=zero_amount,
            flavour=flavour.strip(),
            size=size.strip(),
            cake_type=cake_type.strip(),
            design_description=design_description.strip(),
            cake_message=(cake_message or "").strip() or None,
            customization_notes=(special_instructions or "").strip() or None,
        )
        snapshot_product_nutrition_to_order_item(None, item, is_customized=True)
        history = OrderStatusHistory(
            order_id=order.id,
            previous_status=None,
            new_status=Order.STATUS_PENDING_APPROVAL,
            changed_by="customer_website",
            note="Custom cake request submitted; quotation and approval pending owner review.",
        )
        db.session.add_all([item, history])
        if request_nutrition_info:
            db.session.add(
                Notification(
                    customer_id=customer.id,
                    order_id=order.id,
                    channel="website",
                    message=(
                        f"Nutrition info request for custom cake order {order.order_number} "
                        f"from {customer.name} ({customer.phone})."
                    ),
                    status="PENDING",
                )
            )
        db.session.commit()
        return order, False
    except Exception:
        db.session.rollback()
        raise


def verify_and_get_order(order_number: str, verification: str) -> Order | None:
    """Return Order only when order_number AND customer phone or email match."""
    clean_ref = (order_number or "").strip().upper()
    clean_verif = (verification or "").strip()
    if not clean_ref or not clean_verif:
        return None

    order = Order.query.filter_by(order_number=clean_ref).first()
    if order is None or order.customer is None:
        return None

    customer = order.customer
    verif_digits = normalize_phone_digits(clean_verif)
    customer_digits = normalize_phone_digits(customer.phone)

    phone_matches = bool(verif_digits and customer_digits and verif_digits == customer_digits)
    email_matches = bool(
        customer.email and clean_verif.lower() == customer.email.strip().lower()
    )

    if phone_matches or email_matches:
        return order
    return None
