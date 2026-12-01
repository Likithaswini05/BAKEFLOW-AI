"""Deterministic nutrition calculation, verification, and audit trail service."""

import hashlib
import json
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from app.extensions import db
from app.models import (
    Notification,
    NutritionVerificationHistory,
    OrderItem,
    Product,
    User,
)

STATUS_VERIFIED = "VERIFIED"
STATUS_ESTIMATED = "ESTIMATED"
STATUS_NOT_AVAILABLE = "NOT_AVAILABLE"

VALID_NUTRITION_STATUSES = {
    STATUS_VERIFIED,
    STATUS_ESTIMATED,
    STATUS_NOT_AVAILABLE,
}

# Standard reference nutrition per 100g (calories kcal, sugar g, protein g, fat g)
INGREDIENT_NUTRITION_PER_100G: dict[str, dict[str, Any]] = {
    "all_purpose_flour": {
        "label": "All-Purpose Flour",
        "calories": Decimal("364.0"),
        "sugar": Decimal("0.3"),
        "protein": Decimal("10.3"),
        "fat": Decimal("1.0"),
    },
    "unsalted_butter": {
        "label": "Unsalted Butter",
        "calories": Decimal("717.0"),
        "sugar": Decimal("0.1"),
        "protein": Decimal("0.9"),
        "fat": Decimal("81.1"),
    },
    "granulated_sugar": {
        "label": "Granulated Sugar",
        "calories": Decimal("387.0"),
        "sugar": Decimal("99.8"),
        "protein": Decimal("0.0"),
        "fat": Decimal("0.0"),
    },
    "dark_chocolate_70": {
        "label": "Dark Chocolate (70% Cocoa)",
        "calories": Decimal("598.0"),
        "sugar": Decimal("24.0"),
        "protein": Decimal("7.8"),
        "fat": Decimal("42.6"),
    },
    "milk_chocolate": {
        "label": "Milk Chocolate",
        "calories": Decimal("535.0"),
        "sugar": Decimal("51.5"),
        "protein": Decimal("7.7"),
        "fat": Decimal("29.7"),
    },
    "cocoa_powder": {
        "label": "Unsweetened Cocoa Powder",
        "calories": Decimal("228.0"),
        "sugar": Decimal("1.8"),
        "protein": Decimal("19.6"),
        "fat": Decimal("13.7"),
    },
    "whole_eggs": {
        "label": "Whole Eggs",
        "calories": Decimal("143.0"),
        "sugar": Decimal("0.4"),
        "protein": Decimal("12.6"),
        "fat": Decimal("9.5"),
    },
    "heavy_cream": {
        "label": "Heavy Whipping Cream",
        "calories": Decimal("340.0"),
        "sugar": Decimal("2.9"),
        "protein": Decimal("2.8"),
        "fat": Decimal("36.1"),
    },
    "whole_milk": {
        "label": "Whole Milk",
        "calories": Decimal("61.0"),
        "sugar": Decimal("5.1"),
        "protein": Decimal("3.2"),
        "fat": Decimal("3.3"),
    },
    "fresh_strawberries": {
        "label": "Fresh Strawberries",
        "calories": Decimal("32.0"),
        "sugar": Decimal("4.9"),
        "protein": Decimal("0.7"),
        "fat": Decimal("0.3"),
    },
    "mascarpone_cheese": {
        "label": "Mascarpone / Cream Cheese",
        "calories": Decimal("429.0"),
        "sugar": Decimal("2.5"),
        "protein": Decimal("4.8"),
        "fat": Decimal("44.0"),
    },
    "espresso_coffee": {
        "label": "Brewed Espresso",
        "calories": Decimal("9.0"),
        "sugar": Decimal("0.0"),
        "protein": Decimal("0.1"),
        "fat": Decimal("0.2"),
    },
    "salted_caramel": {
        "label": "Salted Caramel Sauce",
        "calories": Decimal("382.0"),
        "sugar": Decimal("66.0"),
        "protein": Decimal("1.5"),
        "fat": Decimal("12.0"),
    },
    "pistachios": {
        "label": "Roasted Pistachios",
        "calories": Decimal("562.0"),
        "sugar": Decimal("7.7"),
        "protein": Decimal("20.2"),
        "fat": Decimal("45.3"),
    },
    "almonds": {
        "label": "Almonds",
        "calories": Decimal("579.0"),
        "sugar": Decimal("4.4"),
        "protein": Decimal("21.2"),
        "fat": Decimal("49.9"),
    },
    "vanilla_extract": {
        "label": "Vanilla Extract",
        "calories": Decimal("288.0"),
        "sugar": Decimal("12.7"),
        "protein": Decimal("0.1"),
        "fat": Decimal("0.1"),
    },
}


def utcnow() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


def get_nutrition_badge_meta(status: str | None) -> dict[str, str]:
    """Return consistent UI label, CSS badge class, and icon for a nutrition status."""
    if status == STATUS_VERIFIED:
        return {
            "status": STATUS_VERIFIED,
            "label": "Verified by Bakery",
            "badge_class": "bg-pastel-mint",
            "icon": "bi-patch-check-fill",
        }
    if status == STATUS_ESTIMATED:
        return {
            "status": STATUS_ESTIMATED,
            "label": "Estimated Nutrition",
            "badge_class": "bg-pastel-butter",
            "icon": "bi-calculator",
        }
    return {
        "status": STATUS_NOT_AVAILABLE,
        "label": "Nutrition Information Not Available",
        "badge_class": "bg-secondary-subtle text-secondary",
        "icon": "bi-info-circle",
    }


def parse_recipe_ingredients(raw_json: str | None) -> list[dict[str, Any]]:
    """Safely parse stored recipe JSON into a normalized list of ingredient dicts."""
    if not raw_json:
        return []
    try:
        parsed = json.loads(raw_json)
    except (ValueError, TypeError):
        return []
    if not isinstance(parsed, list):
        return []

    cleaned: list[dict[str, Any]] = []
    for item in parsed:
        if not isinstance(item, dict):
            continue
        key = str(item.get("ingredient") or "").strip()
        if key not in INGREDIENT_NUTRITION_PER_100G:
            continue
        try:
            grams = Decimal(str(item.get("grams")))
        except (InvalidOperation, ValueError, TypeError):
            continue
        if grams <= 0:
            continue
        cleaned.append(
            {
                "ingredient": key,
                "label": INGREDIENT_NUTRITION_PER_100G[key]["label"],
                "grams": float(grams.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
            }
        )
    return cleaned


def calculate_nutrition_from_ingredients(
    ingredients: list[dict[str, Any]],
    servings_count: int | None,
) -> dict[str, Decimal] | None:
    """Calculate per-serving macros from ingredient weights using reference data.

    Returns None when required recipe ingredients or servings are missing.
    """
    if not ingredients or not servings_count or int(servings_count) < 1:
        return None

    servings = Decimal(int(servings_count))
    total_cal = Decimal("0.00")
    total_sugar = Decimal("0.00")
    total_protein = Decimal("0.00")
    total_fat = Decimal("0.00")

    for row in ingredients:
        key = str(row.get("ingredient") or "").strip()
        ref = INGREDIENT_NUTRITION_PER_100G.get(key)
        if ref is None:
            return None
        try:
            grams = Decimal(str(row.get("grams")))
        except (InvalidOperation, ValueError, TypeError):
            return None
        if grams <= 0:
            return None

        factor = grams / Decimal("100")
        total_cal += ref["calories"] * factor
        total_sugar += ref["sugar"] * factor
        total_protein += ref["protein"] * factor
        total_fat += ref["fat"] * factor

    q = Decimal("0.01")
    return {
        "calories_per_serving": (total_cal / servings).quantize(q, rounding=ROUND_HALF_UP),
        "sugar_g_per_serving": (total_sugar / servings).quantize(q, rounding=ROUND_HALF_UP),
        "protein_g_per_serving": (total_protein / servings).quantize(q, rounding=ROUND_HALF_UP),
        "fat_g_per_serving": (total_fat / servings).quantize(q, rounding=ROUND_HALF_UP),
    }


def compute_recipe_hash(
    *,
    ingredients: list[dict[str, Any]],
    servings_count: int | None,
    serving_size_label: str | None,
    calories: Decimal | None,
    sugar: Decimal | None,
    protein: Decimal | None,
    fat: Decimal | None,
) -> str | None:
    """Generate a deterministic SHA-256 fingerprint of the recipe and nutrition values."""
    if calories is None and not ingredients:
        return None
    canonical = {
        "ingredients": sorted(
            [
                {"ingredient": i["ingredient"], "grams": f"{Decimal(str(i['grams'])):.2f}"}
                for i in ingredients
            ],
            key=lambda x: (x["ingredient"], x["grams"]),
        ),
        "servings_count": int(servings_count) if servings_count else None,
        "serving_size_label": (serving_size_label or "").strip(),
        "calories": f"{Decimal(calories):.2f}" if calories is not None else None,
        "sugar": f"{Decimal(sugar):.2f}" if sugar is not None else None,
        "protein": f"{Decimal(protein):.2f}" if protein is not None else None,
        "fat": f"{Decimal(fat):.2f}" if fat is not None else None,
    }
    encoded = json.dumps(canonical, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _to_nonneg_decimal(val: Any) -> Decimal | None:
    """Convert numeric input to quantized non-negative Decimal, or None if blank."""
    if val is None or (isinstance(val, str) and not val.strip()):
        return None
    dec = Decimal(str(val)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if dec < 0:
        raise ValueError("Nutrition values cannot be negative.")
    return dec


def update_product_recipe_and_nutrition(
    *,
    product: Product,
    ingredients: list[dict[str, Any]],
    servings_count: int | None,
    serving_size_label: str | None,
    changed_by: str,
    manual_nutrition: dict[str, Any] | None = None,
    reason: str | None = None,
) -> Product:
    """Update product recipe/nutrition and invalidate prior verification on change.

    Never automatically marks a product as VERIFIED.
    """
    previous_status = product.nutrition_status
    previous_verified_hash = product.verified_recipe_hash

    normalized_ingredients: list[dict[str, Any]] = []
    for row in ingredients:
        key = str(row.get("ingredient") or "").strip()
        if key not in INGREDIENT_NUTRITION_PER_100G:
            raise ValueError(f"Unknown ingredient key: {key}")
        grams = Decimal(str(row.get("grams")))
        if grams <= 0:
            raise ValueError("Ingredient quantity must be greater than 0 grams.")
        normalized_ingredients.append(
            {
                "ingredient": key,
                "grams": float(grams.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
            }
        )

    clean_servings = int(servings_count) if servings_count else None
    if clean_servings is not None and clean_servings < 1:
        raise ValueError("Servings count must be at least 1.")
    clean_label = (serving_size_label or "").strip() or None

    calculated = calculate_nutrition_from_ingredients(normalized_ingredients, clean_servings)

    calories = calculated["calories_per_serving"] if calculated else None
    sugar = calculated["sugar_g_per_serving"] if calculated else None
    protein = calculated["protein_g_per_serving"] if calculated else None
    fat = calculated["fat_g_per_serving"] if calculated else None

    # Allow owner-entered manual values when ingredients aren't in the reference table
    if calculated is None and manual_nutrition:
        m_cal = _to_nonneg_decimal(manual_nutrition.get("calories_per_serving"))
        m_sug = _to_nonneg_decimal(manual_nutrition.get("sugar_g_per_serving"))
        m_pro = _to_nonneg_decimal(manual_nutrition.get("protein_g_per_serving"))
        m_fat = _to_nonneg_decimal(manual_nutrition.get("fat_g_per_serving"))
        if any(v is not None for v in (m_cal, m_sug, m_pro, m_fat)):
            if None in (m_cal, m_sug, m_pro, m_fat):
                raise ValueError(
                    "Please enter all four nutrition fields (calories, sugar, protein, fat) or clear them."
                )
            calories, sugar, protein, fat = m_cal, m_sug, m_pro, m_fat

    new_hash = compute_recipe_hash(
        ingredients=normalized_ingredients,
        servings_count=clean_servings,
        serving_size_label=clean_label,
        calories=calories,
        sugar=sugar,
        protein=protein,
        fat=fat,
    )

    product.recipe_ingredients_json = (
        json.dumps(normalized_ingredients, sort_keys=True)
        if normalized_ingredients
        else None
    )
    product.servings_count = clean_servings
    product.serving_size_label = clean_label
    product.calories_per_serving = calories
    product.sugar_g_per_serving = sugar
    product.protein_g_per_serving = protein
    product.fat_g_per_serving = fat
    product.recipe_hash = new_hash

    has_nutrition = calories is not None
    if not has_nutrition:
        new_status = STATUS_NOT_AVAILABLE
    else:
        new_status = STATUS_ESTIMATED

    recipe_changed = (
        previous_status == STATUS_VERIFIED and new_hash != previous_verified_hash
    )
    if recipe_changed:
        # Invalidate prior verification when recipe or quantities change
        product.nutrition_status = new_status
        product.nutrition_verified_at = None
        product.nutrition_verified_by = None
        product.verified_recipe_hash = None
        audit_reason = (
            reason
            or "Recipe or nutrition data changed; previous verification automatically invalidated."
        )
    elif previous_status == STATUS_VERIFIED and new_hash == previous_verified_hash:
        # Recipe is identical to verified snapshot
        new_status = STATUS_VERIFIED
        audit_reason = None
    else:
        product.nutrition_status = new_status
        audit_reason = reason or "Recipe and estimated nutrition updated."

    if new_status != previous_status or recipe_changed:
        history = NutritionVerificationHistory(
            product_id=product.id,
            previous_status=previous_status,
            new_status=product.nutrition_status,
            changed_by=changed_by,
            reason=audit_reason,
            recipe_hash=new_hash,
        )
        db.session.add(history)

    db.session.commit()
    return product


def verify_product_nutrition(
    *,
    product: Product,
    owner_user: User,
    note: str | None = None,
) -> Product:
    """Manually mark a product's nutrition as VERIFIED by an authenticated owner."""
    if owner_user is None or not getattr(owner_user, "is_authenticated", True):
        raise PermissionError("Authentication is required to verify nutrition.")
    if getattr(owner_user, "role", None) != "owner":
        raise PermissionError("Only an authorized bakery owner can verify nutrition.")
    if product.calories_per_serving is None or product.recipe_hash is None:
        raise ValueError(
            "Cannot verify nutrition while required recipe or nutrition values are missing."
        )

    previous_status = product.nutrition_status
    product.nutrition_status = STATUS_VERIFIED
    product.nutrition_verified_at = utcnow()
    product.nutrition_verified_by = owner_user.username
    product.verified_recipe_hash = product.recipe_hash

    history = NutritionVerificationHistory(
        product_id=product.id,
        previous_status=previous_status,
        new_status=STATUS_VERIFIED,
        changed_by=owner_user.username,
        reason=(note or "").strip() or "Owner reviewed and verified recipe and nutrition data.",
        recipe_hash=product.recipe_hash,
    )
    db.session.add(history)
    db.session.commit()
    return product


def snapshot_product_nutrition_to_order_item(
    product: Product | None,
    order_item: OrderItem,
    *,
    is_customized: bool = False,
) -> None:
    """Populate OrderItem nutrition status safely without inventing values."""
    if product is None or is_customized:
        order_item.nutrition_status = STATUS_NOT_AVAILABLE
        order_item.calories_per_serving = None
        order_item.sugar_g_per_serving = None
        order_item.protein_g_per_serving = None
        order_item.fat_g_per_serving = None
        order_item.nutrition_verified_at = None
        order_item.nutrition_notes = (
            "Custom cake or customized instructions require owner recipe review before nutrition can be confirmed."
        )
        return

    order_item.nutrition_status = product.nutrition_status
    if product.nutrition_status in (STATUS_VERIFIED, STATUS_ESTIMATED):
        order_item.calories_per_serving = product.calories_per_serving
        order_item.sugar_g_per_serving = product.sugar_g_per_serving
        order_item.protein_g_per_serving = product.protein_g_per_serving
        order_item.fat_g_per_serving = product.fat_g_per_serving
        order_item.nutrition_verified_at = product.nutrition_verified_at
        if product.nutrition_status == STATUS_ESTIMATED:
            order_item.nutrition_notes = (
                "Estimated nutrition may vary based on preparation and serving size."
            )
    else:
        order_item.calories_per_serving = None
        order_item.sugar_g_per_serving = None
        order_item.protein_g_per_serving = None
        order_item.fat_g_per_serving = None
        order_item.nutrition_verified_at = None


def verify_order_item_nutrition(
    *,
    order_item: OrderItem,
    owner_user: User,
    calories: Any,
    sugar: Any,
    protein: Any,
    fat: Any,
    note: str | None = None,
) -> OrderItem:
    """Allow an authenticated owner to verify nutrition for a customized cake order item."""
    if owner_user is None or getattr(owner_user, "role", None) != "owner":
        raise PermissionError("Only an authorized bakery owner can verify nutrition.")

    cal = _to_nonneg_decimal(calories)
    sug = _to_nonneg_decimal(sugar)
    pro = _to_nonneg_decimal(protein)
    fat_v = _to_nonneg_decimal(fat)
    if None in (cal, sug, pro, fat_v):
        raise ValueError("All four nutrition values are required to verify.")

    previous_status = order_item.nutrition_status
    order_item.nutrition_status = STATUS_VERIFIED
    order_item.calories_per_serving = cal
    order_item.sugar_g_per_serving = sug
    order_item.protein_g_per_serving = pro
    order_item.fat_g_per_serving = fat_v
    order_item.nutrition_verified_at = utcnow()
    order_item.nutrition_notes = (note or "").strip() or "Verified by bakery owner."

    history = NutritionVerificationHistory(
        order_item_id=order_item.id,
        previous_status=previous_status,
        new_status=STATUS_VERIFIED,
        changed_by=owner_user.username,
        reason=order_item.nutrition_notes,
    )
    db.session.add(history)
    db.session.commit()
    return order_item


def create_nutrition_info_request(
    *,
    product: Product | None = None,
    requester_name: str,
    requester_contact: str,
    notes: str | None = None,
    order_id: int | None = None,
) -> Notification:
    """Record a customer request for nutrition details as an owner Notification."""
    subject = product.name if product is not None else "Custom Cake Order"
    msg = (
        f"Nutrition info request for '{subject}' from {requester_name.strip()} "
        f"({requester_contact.strip()})."
    )
    if notes and notes.strip():
        msg += f" Notes: {notes.strip()}"

    notif = Notification(
        customer_id=None,
        order_id=order_id,
        channel="website",
        message=msg,
        status="PENDING",
    )
    db.session.add(notif)
    db.session.commit()
    return notif
