"""Public storefront, catalog, custom order, tracking, and health routes."""

import uuid
from datetime import datetime, timezone

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from sqlalchemy import inspect as sa_inspect
from sqlalchemy import or_
from sqlalchemy.exc import SQLAlchemyError

from app.demo_data import BAKERY_SERVICES, ORDERING_STEPS
from app.extensions import db
from app.forms import (
    CustomCakeOrderForm,
    NutritionRequestForm,
    OrderTrackingForm,
    ProductOrderForm,
)
from app.models import OrderStatusHistory, Product, ProductCategory
from app.services.nutrition import create_nutrition_info_request
from app.services.orders import (
    create_catalog_order,
    create_custom_cake_order,
    get_available_order_type_choices,
    get_business_settings_safe,
    verify_and_get_order,
)

main_bp = Blueprint("main", __name__)


def _tables_ready(*table_names: str) -> bool:
    """Safely check whether expected database tables exist."""
    try:
        inspector = sa_inspect(db.engine)
        return all(inspector.has_table(name) for name in table_names)
    except SQLAlchemyError:
        return False


def _product_image_fallback(product: Product) -> str:
    """Return product's configured local image path or a reliable local fallback."""
    if product.image_url and product.image_url.strip():
        return product.image_url.strip()
    return url_for("static", filename="images/hero-cake.jpg")


@main_bp.route("/", methods=["GET"])
def home():
    """Render the database-driven BakeFlow Demo Bakery storefront homepage."""
    featured_products: list[Product] = []
    categories: list[ProductCategory] = []

    if _tables_ready("product_categories", "products"):
        categories = (
            ProductCategory.query.filter_by(is_active=True)
            .order_by(ProductCategory.id.asc())
            .all()
        )
        featured_products = (
            Product.query.join(ProductCategory)
            .filter(
                ProductCategory.is_active.is_(True),
                Product.is_featured.is_(True),
                Product.is_available.is_(True),
            )
            .order_by(Product.id.asc())
            .limit(4)
            .all()
        )
        if not featured_products:
            featured_products = (
                Product.query.join(ProductCategory)
                .filter(
                    ProductCategory.is_active.is_(True),
                    Product.is_available.is_(True),
                )
                .order_by(Product.id.asc())
                .limit(4)
                .all()
            )

    return render_template(
        "home.html",
        featured_products=featured_products,
        categories=categories,
        services=BAKERY_SERVICES,
        ordering_steps=ORDERING_STEPS,
    )


@main_bp.route("/menu", methods=["GET"])
def menu():
    """Render the searchable, category-filterable bakery menu page."""
    category_id = request.args.get("category", type=int)
    search_query = (request.args.get("q") or "").strip()

    categories: list[ProductCategory] = []
    products: list[Product] = []

    if _tables_ready("product_categories", "products"):
        categories = (
            ProductCategory.query.filter_by(is_active=True)
            .order_by(ProductCategory.name.asc())
            .all()
        )
        query = Product.query.join(ProductCategory).filter(
            ProductCategory.is_active.is_(True)
        )
        if category_id:
            query = query.filter(Product.category_id == category_id)
        if search_query:
            pattern = f"%{search_query}%"
            query = query.filter(
                or_(Product.name.ilike(pattern), Product.description.ilike(pattern))
            )
        products = query.order_by(
            Product.is_available.desc(), Product.is_featured.desc(), Product.name.asc()
        ).all()

    return render_template(
        "menu.html",
        categories=categories,
        products=products,
        selected_category=category_id,
        search_query=search_query,
    )


@main_bp.route("/product/<int:product_id>", methods=["GET", "POST"])
def product_detail(product_id: int):
    """Display product details and handle catalog product order requests."""
    if not _tables_ready("products", "product_categories"):
        abort(404)

    product = db.session.get(Product, product_id)
    if product is None or not product.category.is_active:
        abort(404)

    settings = get_business_settings_safe()
    form = ProductOrderForm()
    nutrition_form = NutritionRequestForm()
    flavours = product.flavours_list or ["House Classic Flavour"]
    sizes = product.sizes_list or ["Standard Size"]
    form.flavour.choices = [(f, f) for f in flavours]
    form.size.choices = [(s, s) for s in sizes]
    form.order_type.choices = get_available_order_type_choices(settings)

    if request.method == "GET":
        form.submission_token.data = uuid.uuid4().hex

    if request.method == "POST":
        if not product.is_available:
            flash(
                "This item is currently unavailable and cannot be ordered right now.",
                "warning",
            )
            return (
                render_template(
                    "product_detail.html",
                    product=product,
                    form=form,
                    nutrition_form=nutrition_form,
                ),
                400,
            )

        if form.validate_on_submit():
            try:
                order, is_duplicate = create_catalog_order(
                    product=product,
                    customer_name=form.customer_name.data,
                    phone=form.phone.data,
                    email=form.email.data,
                    flavour=form.flavour.data,
                    size=form.size.data,
                    quantity=form.quantity.data,
                    event_date=form.event_date.data,
                    preferred_time=form.preferred_time.data,
                    order_type=form.order_type.data,
                    delivery_address=form.delivery_address.data,
                    cake_message=form.cake_message.data,
                    special_instructions=form.special_instructions.data,
                    submission_token=form.submission_token.data,
                )
            except ValueError as exc:
                flash(str(exc), "danger")
                return (
                    render_template(
                        "product_detail.html",
                        product=product,
                        form=form,
                        nutrition_form=nutrition_form,
                    ),
                    400,
                )
            except Exception:
                current_app.logger.exception("Error creating catalog order")
                flash(
                    "We could not save your order request right now. Please try again.",
                    "danger",
                )
                return (
                    render_template(
                        "product_detail.html",
                        product=product,
                        form=form,
                        nutrition_form=nutrition_form,
                    ),
                    500,
                )

            session["recent_order_number"] = order.order_number
            if is_duplicate:
                flash(
                    f"Order {order.order_number} was already submitted.",
                    "info",
                )
            else:
                flash(
                    f"Order request {order.order_number} received as Pending Approval!",
                    "success",
                )
            return redirect(
                url_for("main.order_confirmation", order_number=order.order_number)
            )

    return render_template(
        "product_detail.html",
        product=product,
        form=form,
        nutrition_form=nutrition_form,
    )


@main_bp.route("/product/<int:product_id>/request-nutrition", methods=["POST"])
def request_product_nutrition(product_id: int):
    """Save a customer request for missing product nutrition info."""
    if not _tables_ready("products", "product_categories"):
        abort(404)

    product = db.session.get(Product, product_id)
    if product is None or not product.category.is_active:
        abort(404)

    nutrition_form = NutritionRequestForm()
    if nutrition_form.validate_on_submit():
        create_nutrition_info_request(
            product=product,
            requester_name=nutrition_form.requester_name.data,
            requester_contact=nutrition_form.requester_contact.data,
            notes=nutrition_form.notes.data,
        )
        flash(
            "Your request for nutrition details has been sent to the bakery owner.",
            "success",
        )
        return redirect(url_for("main.product_detail", product_id=product.id))

    flash("Please enter your name and phone or email to request nutrition info.", "warning")
    return redirect(url_for("main.product_detail", product_id=product.id))


@main_bp.route("/custom-order", methods=["GET", "POST"])
def custom_order():
    """Display and process custom cake enquiry / order request submissions."""
    settings = get_business_settings_safe()
    form = CustomCakeOrderForm()
    form.order_type.choices = get_available_order_type_choices(settings)

    if request.method == "GET":
        form.submission_token.data = uuid.uuid4().hex

    if form.validate_on_submit():
        try:
            order, is_duplicate = create_custom_cake_order(
                customer_name=form.customer_name.data,
                phone=form.phone.data,
                email=form.email.data,
                cake_type=form.cake_type.data,
                flavour=form.flavour.data,
                size=form.size.data,
                design_description=form.design_description.data,
                cake_message=form.cake_message.data,
                event_date=form.event_date.data,
                preferred_time=form.preferred_time.data,
                order_type=form.order_type.data,
                delivery_address=form.delivery_address.data,
                special_instructions=form.special_instructions.data,
                submission_token=form.submission_token.data,
                request_nutrition_info=bool(form.request_nutrition_info.data),
            )
        except Exception:
            current_app.logger.exception("Error creating custom cake order")
            flash(
                "We could not submit your custom cake request. Please try again.",
                "danger",
            )
            return render_template("custom_order.html", form=form), 500

        session["recent_order_number"] = order.order_number
        if is_duplicate:
            flash(f"Request {order.order_number} was already submitted.", "info")
        else:
            flash(
                f"Custom cake request {order.order_number} submitted for owner review!",
                "success",
            )
        return redirect(
            url_for("main.order_confirmation", order_number=order.order_number)
        )

    status_code = 400 if request.method == "POST" and form.errors else 200
    return render_template("custom_order.html", form=form), status_code


@main_bp.route("/order-submitted/<string:order_number>", methods=["GET"])
def order_confirmation(order_number: str):
    """Display submission confirmation only for the active session's recent order."""
    if session.get("recent_order_number") != order_number:
        flash(
            "Please verify your order reference and phone or email to view order details.",
            "info",
        )
        return redirect(url_for("main.track_order"))

    from app.models import Order

    order = Order.query.filter_by(order_number=order_number).first_or_404()
    latest_history = (
        order.status_history.order_by(OrderStatusHistory.created_at.desc()).first()
    )
    return render_template(
        "order_confirmation.html", order=order, latest_history=latest_history
    )


@main_bp.route("/track-order", methods=["GET", "POST"])
def track_order():
    """Verify customer identity and display order status and items."""
    form = OrderTrackingForm()
    tracked_order = None
    latest_history = None
    lookup_attempted = False

    if form.validate_on_submit():
        lookup_attempted = True
        tracked_order = verify_and_get_order(
            form.order_number.data, form.verification.data
        )
        if tracked_order is not None:
            latest_history = (
                tracked_order.status_history.order_by(
                    OrderStatusHistory.created_at.desc()
                ).first()
            )
        else:
            flash(
                "No matching order was found for those details. Please double-check "
                "your order reference and phone number or email.",
                "warning",
            )

    return render_template(
        "track_order.html",
        form=form,
        tracked_order=tracked_order,
        latest_history=latest_history,
        lookup_attempted=lookup_attempted,
    )


@main_bp.route("/health", methods=["GET"])
def health_check():
    """Return service health metadata for monitoring and deployment checks."""
    return (
        jsonify(
            {
                "status": "ok",
                "service": "OVENIQ",
                "stage": 1,
                "environment": current_app.config.get("FLASK_ENV", "development"),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        ),
        200,
    )
