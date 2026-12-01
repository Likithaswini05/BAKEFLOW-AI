"""Idempotent fictional demo seed data (INR) for BakeFlow Demo Bakery."""

from decimal import Decimal

from app.extensions import db
from app.models import BusinessSettings, Product, ProductCategory
from app.services.nutrition import (
    STATUS_NOT_AVAILABLE,
    update_product_recipe_and_nutrition,
)

DEMO_CATEGORIES = [
    {
        "name": "Birthday Cakes (Demo)",
        "description": "Fictional sample birthday cakes crafted for celebrations of all ages.",
        "is_active": True,
    },
    {
        "name": "Chocolate Cakes (Demo)",
        "description": "Fictional sample dark cocoa, ganache, and fudge cakes.",
        "is_active": True,
    },
    {
        "name": "Pastries (Demo)",
        "description": "Fictional sample flaky croissants, tartlets, and patisserie boxes.",
        "is_active": True,
    },
    {
        "name": "Custom Cakes (Demo)",
        "description": "Fictional sample bespoke tiered and sculpted celebration cakes.",
        "is_active": True,
    },
    {
        "name": "Signature Chocolate (Demo)",
        "description": "Fictional sample rich cocoa and ganache cakes for demonstration.",
        "is_active": True,
    },
    {
        "name": "Fresh Fruit & Cream (Demo)",
        "description": "Fictional sample light sponge cakes layered with fruit and whipped cream.",
        "is_active": True,
    },
    {
        "name": "Celebration Classics (Demo)",
        "description": "Fictional sample birthday and anniversary cakes.",
        "is_active": True,
    },
    {
        "name": "Artisan Pastels (Demo)",
        "description": "Fictional sample pastel-frosted specialty cakes.",
        "is_active": True,
    },
]

DEMO_PRODUCTS = [
    {
        "category": "Chocolate Cakes (Demo)",
        "name": "Velvet Cocoa Truffle Cake (Demo)",
        "description": (
            "Fictional demo cake (fictional demo price): dark cocoa sponge layered with "
            "whipped chocolate ganache and toasted hazelnut crunch."
        ),
        "base_price": Decimal("1250.00"),
        "is_available": True,
        "is_featured": True,
        "is_customizable": True,
        "available_flavours": "Dark Chocolate, Belgian Milk Chocolate, Espresso Mocha",
        "available_sizes": "0.5 kg (Serves 4-6), 1 kg (Serves 8-10), 2 kg (Serves 16-20)",
        "image_url": "/static/images/chocolate-truffle-cake.jpg",
    },
    {
        "category": "Chocolate Cakes (Demo)",
        "name": "Belgian Fudge Celebration Cake (Demo)",
        "description": (
            "Fictional demo cake (fictional demo price): double chocolate fudge layers with "
            "smooth cocoa buttercream."
        ),
        "base_price": Decimal("1450.00"),
        "is_available": True,
        "is_featured": False,
        "is_customizable": True,
        "available_flavours": "Double Fudge, Chocolate Orange",
        "available_sizes": "1 kg (Serves 8-10), 1.5 kg (Serves 12-15)",
        "image_url": "/static/images/chocolate-truffle-cake.jpg",
    },
    {
        "category": "Birthday Cakes (Demo)",
        "name": "Strawberry Vanilla Cloud (Demo)",
        "description": (
            "Fictional demo cake (fictional demo price): vanilla chiffon filled with "
            "mascarpone chantilly and fresh strawberries."
        ),
        "base_price": Decimal("950.00"),
        "is_available": True,
        "is_featured": True,
        "is_customizable": True,
        "available_flavours": "Madagascar Vanilla & Strawberry, White Chocolate Berry",
        "available_sizes": "0.5 kg (Serves 4-6), 1 kg (Serves 8-10), 2 kg (Serves 16-20)",
        "image_url": "/static/images/strawberry-vanilla-cake.jpg",
    },
    {
        "category": "Birthday Cakes (Demo)",
        "name": "Salted Caramel Espresso Tier (Demo)",
        "description": (
            "Fictional demo cake (fictional demo price): roasted espresso sponge with "
            "house-style salted caramel drizzle."
        ),
        "base_price": Decimal("1350.00"),
        "is_available": True,
        "is_featured": True,
        "is_customizable": True,
        "available_flavours": "Salted Caramel Espresso, Vanilla Bean Caramel",
        "available_sizes": "1 kg (Serves 10-12), 2 kg (Serves 18-22)",
        "image_url": "/static/images/salted-caramel-cake.jpg",
    },
    {
        "category": "Pastries (Demo)",
        "name": "Artisan Patisserie Tasting Box (Demo)",
        "description": (
            "Fictional demo assortment (fictional demo price): butter croissants, raspberry "
            "pistachio tartlets, and vanilla choux puffs."
        ),
        "base_price": Decimal("650.00"),
        "is_available": True,
        "is_featured": True,
        "is_customizable": False,
        "available_flavours": "Classic Butter & Berry Assortment",
        "available_sizes": "Box of 6, Box of 12",
        "image_url": "/static/images/artisan-pastries.jpg",
    },
    {
        "category": "Custom Cakes (Demo)",
        "name": "Pistachio Rosewater Tiered Cake (Demo)",
        "description": (
            "Fictional demo cake (fictional demo price): pistachio sponge finished with "
            "pastel rosewater buttercream and floral piping."
        ),
        "base_price": Decimal("1650.00"),
        "is_available": True,
        "is_featured": False,
        "is_customizable": True,
        "available_flavours": "Pistachio Rosewater, Lemon Elderflower, Vanilla Almond",
        "available_sizes": "1 kg (Serves 8-10), 2 kg Two-Tier (Serves 18-24)",
        "image_url": "/static/images/hero-cake.jpg",
    },
    {
        "category": "Custom Cakes (Demo)",
        "name": "Seasonal Spiced Pear Reserve (Demo)",
        "description": (
            "Fictional demo seasonal cake (fictional demo price) currently resting from our "
            "kitchen schedule."
        ),
        "base_price": Decimal("1500.00"),
        "is_available": False,
        "is_featured": False,
        "is_customizable": True,
        "available_flavours": "Spiced Pear & Vanilla",
        "available_sizes": "1 kg (Serves 8-10)",
        "image_url": "/static/images/salted-caramel-cake.jpg",
    },
]

# Legacy Stage 2/3 metadata + placeholder USD -> realistic INR demo price mapping
LEGACY_PRODUCT_UPDATES = {
    "Velvet Cocoa Truffle Cake (Demo)": {
        "image_url": "/static/images/chocolate-truffle-cake.jpg",
        "is_featured": True,
        "available_flavours": "Dark Chocolate, Belgian Milk Chocolate, Espresso Mocha",
        "available_sizes": "0.5 kg (Serves 4-6), 1 kg (Serves 8-10), 2 kg (Serves 16-20)",
        "old_usd_price": Decimal("42.00"),
        "inr_price": Decimal("1250.00"),
    },
    "Belgian Fudge Celebration Cake (Demo)": {
        "image_url": "/static/images/chocolate-truffle-cake.jpg",
        "available_flavours": "Double Fudge, Chocolate Orange",
        "available_sizes": "1 kg (Serves 8-10), 1.5 kg (Serves 12-15)",
        "old_usd_price": Decimal("45.00"),
        "inr_price": Decimal("1450.00"),
    },
    "Strawberry Vanilla Cloud (Demo)": {
        "image_url": "/static/images/strawberry-vanilla-cake.jpg",
        "is_featured": True,
        "available_flavours": "Madagascar Vanilla & Strawberry, White Chocolate Berry",
        "available_sizes": "0.5 kg (Serves 4-6), 1 kg (Serves 8-10), 2 kg (Serves 16-20)",
        "old_usd_price": Decimal("38.00"),
        "inr_price": Decimal("950.00"),
    },
    "Salted Caramel Espresso Tier (Demo)": {
        "image_url": "/static/images/salted-caramel-cake.jpg",
        "is_featured": True,
        "available_flavours": "Salted Caramel Espresso, Vanilla Bean Caramel",
        "available_sizes": "1 kg (Serves 10-12), 2 kg (Serves 18-22)",
        "old_usd_price": Decimal("46.00"),
        "inr_price": Decimal("1350.00"),
    },
    "Pistachio Rosewater Delight (Demo)": {
        "image_url": "/static/images/hero-cake.jpg",
        "available_flavours": "Pistachio Rosewater, Vanilla Almond",
        "available_sizes": "1 kg (Serves 8-10), 2 kg (Serves 16-20)",
        "old_usd_price": Decimal("48.00"),
        "inr_price": Decimal("1650.00"),
    },
    "Artisan Patisserie Tasting Box (Demo)": {
        "old_usd_price": Decimal("24.00"),
        "inr_price": Decimal("650.00"),
    },
    "Pistachio Rosewater Tiered Cake (Demo)": {
        "old_usd_price": Decimal("54.00"),
        "inr_price": Decimal("1650.00"),
    },
    "Seasonal Spiced Pear Reserve (Demo)": {
        "old_usd_price": Decimal("49.00"),
        "inr_price": Decimal("1500.00"),
    },
}


def seed_demo_data() -> dict[str, int]:
    """Insert fictional BakeFlow Demo Bakery records without duplicating existing rows."""
    created_counts = {"business_settings": 0, "categories": 0, "products": 0}

    settings = BusinessSettings.query.first()
    if settings is not None and settings.business_name != "BakeFlow Demo Bakery":
        # Preserve real production bakery configuration and catalog without seeding demo rows
        return created_counts

    if settings is None:
        settings = BusinessSettings(
            business_name="BakeFlow Demo Bakery",
            phone="+1 (555) 014-8920",
            email="hello@bakeflow-demo.example",
            address="245 Maple Sugar Lane, Sweetwater District (Fictional Demo Address)",
            opening_time="08:00",
            closing_time="20:00",
            currency="INR",
            delivery_enabled=True,
            pickup_enabled=True,
        )
        db.session.add(settings)
        created_counts["business_settings"] += 1
    elif settings.currency == "USD":
        settings.currency = "INR"

    # Only seed demo categories/products when the catalog is empty (initial setup)
    if ProductCategory.query.count() == 0 and Product.query.count() == 0:
        category_map: dict[str, ProductCategory] = {}
        for cat_data in DEMO_CATEGORIES:
            category = ProductCategory(
                name=cat_data["name"],
                description=cat_data["description"],
                is_active=cat_data["is_active"],
            )
            db.session.add(category)
            db.session.flush()
            created_counts["categories"] += 1
            category_map[cat_data["name"]] = category

        for prod_data in DEMO_PRODUCTS:
            category = category_map[prod_data["category"]]
            product = Product(
                name=prod_data["name"],
                description=prod_data["description"],
                category_id=category.id,
                base_price=prod_data["base_price"],
                is_available=prod_data["is_available"],
                is_featured=prod_data["is_featured"],
                is_customizable=prod_data["is_customizable"],
                available_flavours=prod_data["available_flavours"],
                available_sizes=prod_data["available_sizes"],
                image_url=prod_data["image_url"],
            )
            db.session.add(product)
            created_counts["products"] += 1

    # Safely backfill Stage 3 metadata & upgrade old placeholder USD prices to INR on demo rows only
    for prod_name, meta in LEGACY_PRODUCT_UPDATES.items():
        for prod in Product.query.filter_by(name=prod_name).all():
            if meta.get("image_url") and (
                not prod.image_url or prod.image_url.endswith(".png")
            ):
                prod.image_url = meta["image_url"]
            if not prod.available_flavours and "available_flavours" in meta:
                prod.available_flavours = meta["available_flavours"]
            if not prod.available_sizes and "available_sizes" in meta:
                prod.available_sizes = meta["available_sizes"]
            if meta.get("is_featured") and not prod.is_featured:
                prod.is_featured = True
            if (
                "old_usd_price" in meta
                and "inr_price" in meta
                and Decimal(prod.base_price) == meta["old_usd_price"]
            ):
                prod.base_price = meta["inr_price"]

    db.session.commit()

    # Seed sample calculated (ESTIMATED, never auto-VERIFIED) recipes ONLY on initial product creation
    if created_counts["products"] > 0:
        sample_recipes = {
            "Velvet Cocoa Truffle Cake (Demo)": {
                "servings_count": 10,
                "serving_size_label": "1 slice (100 g)",
                "ingredients": [
                    {"ingredient": "all_purpose_flour", "grams": 220},
                    {"ingredient": "dark_chocolate_70", "grams": 240},
                    {"ingredient": "unsalted_butter", "grams": 160},
                    {"ingredient": "granulated_sugar", "grams": 180},
                    {"ingredient": "whole_eggs", "grams": 200},
                    {"ingredient": "heavy_cream", "grams": 180},
                ],
            },
            "Strawberry Vanilla Cloud (Demo)": {
                "servings_count": 10,
                "serving_size_label": "1 slice (100 g)",
                "ingredients": [
                    {"ingredient": "all_purpose_flour", "grams": 200},
                    {"ingredient": "granulated_sugar", "grams": 150},
                    {"ingredient": "whole_eggs", "grams": 180},
                    {"ingredient": "mascarpone_cheese", "grams": 220},
                    {"ingredient": "heavy_cream", "grams": 160},
                    {"ingredient": "fresh_strawberries", "grams": 250},
                ],
            },
        }
        for prod_name, recipe in sample_recipes.items():
            for prod in Product.query.filter_by(name=prod_name).all():
                if (
                    prod.nutrition_status == STATUS_NOT_AVAILABLE
                    and not prod.recipe_ingredients_json
                ):
                    update_product_recipe_and_nutrition(
                        product=prod,
                        ingredients=recipe["ingredients"],
                        servings_count=recipe["servings_count"],
                        serving_size_label=recipe["serving_size_label"],
                        changed_by="demo_seed",
                        reason="Initial fictional demo recipe estimate.",
                    )

    return created_counts
