"""Owner authentication and dashboard routes."""

from functools import wraps
from urllib.parse import urlsplit

from flask import current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import func, or_

from app.extensions import db
from app.models import (
    BusinessSettings,
    Customer,
    Notification,
    NutritionVerificationHistory,
    Order,
    Product,
    ProductCategory,
    User,
)
from app.owner import owner_bp
from app.owner.forms import OwnerLoginForm, OwnerRegisterForm
from app.services.nutrition import (
    INGREDIENT_NUTRITION_PER_100G,
    STATUS_VERIFIED,
    parse_recipe_ingredients,
    update_product_recipe_and_nutrition,
    verify_product_nutrition,
)


def owner_exists() -> bool:
    """Return True if at least one owner account has already been created."""
    return db.session.query(User.id).filter(User.role == "owner").first() is not None


def is_safe_redirect_url(target: str | None) -> bool:
    """Ensure next redirect targets remain local to this application."""
    if not target:
        return False
    parsed = urlsplit(target)
    return not parsed.scheme and not parsed.netloc and target.startswith("/")


def owner_required(view_func):
    """Restrict access to authenticated active users with the owner role."""

    @wraps(view_func)
    @login_required
    def wrapped(*args, **kwargs):
        if getattr(current_user, "role", None) != "owner":
            flash("Owner authorization is required to view this page.", "danger")
            return redirect(url_for("owner.login"))
        return view_func(*args, **kwargs)

    return wrapped


@owner_bp.route("/register", methods=["GET", "POST"])
def register():
    """Allow initial first-time owner setup; block public registration afterward."""
    if owner_exists():
        flash(
            "An owner account is already configured. Public registration is closed.",
            "warning",
        )
        return redirect(url_for("owner.login"))

    form = OwnerRegisterForm()
    if form.validate_on_submit():
        if owner_exists():
            flash(
                "An owner account is already configured. Public registration is closed.",
                "warning",
            )
            return redirect(url_for("owner.login"))

        username = form.username.data.strip()
        email = form.email.data.strip().lower()

        duplicate = User.query.filter(
            or_(User.username == username, User.email == email)
        ).first()
        if duplicate:
            flash("Username or email is already in use.", "danger")
            return render_template("owner/register.html", form=form)

        owner = User(
            username=username,
            email=email,
            role="owner",
            is_active=True,
        )
        owner.set_password(form.password.data)
        db.session.add(owner)
        db.session.commit()

        current_app.logger.info("Initial owner account created: %s", owner.username)
        flash("Owner account created successfully. Please log in.", "success")
        return redirect(url_for("owner.login"))

    return render_template("owner/register.html", form=form)


@owner_bp.route("/login", methods=["GET", "POST"])
def login():
    """Authenticate an owner user and start a secure session."""
    if current_user.is_authenticated:
        return redirect(url_for("owner.dashboard"))

    setup_available = not owner_exists()
    form = OwnerLoginForm()

    if form.validate_on_submit():
        identifier = form.identifier.data.strip()
        user = User.query.filter(
            or_(User.username == identifier, User.email == identifier.lower())
        ).first()

        if user is None or not user.check_password(form.password.data):
            current_app.logger.warning("Failed owner login attempt for '%s'", identifier)
            flash("Invalid username/email or password.", "danger")
            return render_template(
                "owner/login.html", form=form, setup_available=setup_available
            ), 401

        if not user.is_active:
            flash("This account is currently inactive.", "danger")
            return render_template(
                "owner/login.html", form=form, setup_available=setup_available
            ), 403

        login_user(user, remember=form.remember_me.data)
        current_app.logger.info("Owner logged in: %s", user.username)
        flash(f"Welcome back, {user.username}!", "success")

        next_page = request.args.get("next")
        if is_safe_redirect_url(next_page):
            return redirect(next_page)
        return redirect(url_for("owner.dashboard"))

    return render_template(
        "owner/login.html", form=form, setup_available=setup_available
    )


@owner_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    """End the authenticated owner session."""
    username = current_user.username
    logout_user()
    current_app.logger.info("Owner logged out: %s", username)
    flash("You have been signed out.", "info")
    return redirect(url_for("owner.login"))


@owner_bp.route("/dashboard", methods=["GET"])
@owner_required
def dashboard():
    """Render the protected OVENIQ owner dashboard with live database KPIs and charts."""
    stats = {
        "categories_count": ProductCategory.query.filter_by(is_active=True).count(),
        "products_count": Product.query.count(),
        "available_products_count": Product.query.filter_by(is_available=True).count(),
        "customers_count": Customer.query.count(),
        "orders_count": Order.query.count(),
        "pending_orders_count": Order.query.filter_by(
            status=Order.STATUS_PENDING_APPROVAL
        ).count(),
    }
    business_settings = BusinessSettings.query.first()
    all_products = (
        Product.query.order_by(Product.name.asc()).all()
    )
    recent_orders = (
        Order.query.order_by(Order.created_at.desc()).limit(6).all()
    )
    nutrition_requests = (
        Notification.query.filter(Notification.message.ilike("%Nutrition info request%"))
        .order_by(Notification.created_at.desc())
        .limit(5)
        .all()
    )

    category_rows = (
        db.session.query(ProductCategory.name, func.count(Product.id))
        .outerjoin(Product, Product.category_id == ProductCategory.id)
        .filter(ProductCategory.is_active.is_(True))
        .group_by(ProductCategory.id, ProductCategory.name)
        .order_by(ProductCategory.name.asc())
        .all()
    )
    status_rows = (
        db.session.query(Order.status, func.count(Order.id))
        .group_by(Order.status)
        .order_by(Order.status.asc())
        .all()
    )

    chart_data = {
        "category_labels": [row[0] for row in category_rows],
        "category_counts": [int(row[1]) for row in category_rows],
        "status_labels": [row[0].replace("_", " ").title() for row in status_rows],
        "status_counts": [int(row[1]) for row in status_rows],
    }

    return render_template(
        "owner/dashboard.html",
        stats=stats,
        business_settings=business_settings,
        recent_products=all_products,
        recent_orders=recent_orders,
        nutrition_requests=nutrition_requests,
        chart_data=chart_data,
    )


@owner_bp.route("/products/<int:product_id>/nutrition", methods=["GET", "POST"])
@owner_required
def manage_product_nutrition(product_id: int):
    """Allow authorized owners to edit recipe ingredients, review estimates, and inspect audit history."""
    product = db.session.get(Product, product_id)
    if product is None:
        flash("Product not found.", "warning")
        return redirect(url_for("owner.dashboard"))

    if request.method == "POST":
        ingredient_keys = request.form.getlist("ingredient_key[]")
        ingredient_grams = request.form.getlist("ingredient_grams[]")
        servings_raw = request.form.get("servings_count", "").strip()
        serving_label = request.form.get("serving_size_label", "").strip()
        reason = request.form.get("change_reason", "").strip() or None

        ingredients: list[dict[str, object]] = []
        try:
            for key, grams_str in zip(ingredient_keys, ingredient_grams):
                key_clean = key.strip()
                grams_clean = grams_str.strip()
                if not key_clean and not grams_clean:
                    continue
                if not key_clean or not grams_clean:
                    raise ValueError(
                        "Each recipe row must include both an ingredient and a quantity in grams."
                    )
                ingredients.append({"ingredient": key_clean, "grams": grams_clean})

            servings_val = int(servings_raw) if servings_raw else None
            manual_nutrition = {
                "calories_per_serving": request.form.get("manual_calories"),
                "sugar_g_per_serving": request.form.get("manual_sugar"),
                "protein_g_per_serving": request.form.get("manual_protein"),
                "fat_g_per_serving": request.form.get("manual_fat"),
            }
            update_product_recipe_and_nutrition(
                product=product,
                ingredients=ingredients,
                servings_count=servings_val,
                serving_size_label=serving_label,
                changed_by=current_user.username,
                manual_nutrition=manual_nutrition,
                reason=reason,
            )
            flash(
                "Recipe & nutrition updated. Status is now "
                f"{product.nutrition_status.replace('_', ' ')}.",
                "success",
            )
            return redirect(
                url_for("owner.manage_product_nutrition", product_id=product.id)
            )
        except ValueError as exc:
            flash(str(exc), "danger")

    parsed_ingredients = parse_recipe_ingredients(product.recipe_ingredients_json)
    history_rows = (
        product.nutrition_history.order_by(
            NutritionVerificationHistory.created_at.desc()
        ).all()
    )
    last_verified_entry = (
        product.nutrition_history.filter_by(new_status=STATUS_VERIFIED)
        .order_by(NutritionVerificationHistory.created_at.desc())
        .first()
    )
    return render_template(
        "owner/nutrition.html",
        product=product,
        ingredients=parsed_ingredients,
        ingredient_catalog=INGREDIENT_NUTRITION_PER_100G,
        history_rows=history_rows,
        last_verified_entry=last_verified_entry,
    )


@owner_bp.route("/products/<int:product_id>/nutrition/verify", methods=["POST"])
@owner_required
def verify_product_nutrition_route(product_id: int):
    """Manually mark a product's nutrition as VERIFIED by the authenticated owner."""
    product = db.session.get(Product, product_id)
    if product is None:
        flash("Product not found.", "warning")
        return redirect(url_for("owner.dashboard"))

    note = request.form.get("verification_note", "").strip() or None
    try:
        verify_product_nutrition(
            product=product,
            owner_user=current_user,
            note=note,
        )
        flash(
            f"Nutrition for '{product.name}' marked as Verified by Bakery.",
            "success",
        )
    except (PermissionError, ValueError) as exc:
        flash(str(exc), "danger")

    return redirect(url_for("owner.manage_product_nutrition", product_id=product.id))
