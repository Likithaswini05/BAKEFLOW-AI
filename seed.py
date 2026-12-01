"""Standalone CLI script to seed BakeFlow Demo Bakery data idempotently."""

from app import create_app
from app.seed import seed_demo_data


def main() -> None:
    app = create_app()
    with app.app_context():
        counts = seed_demo_data()
        print(
            "Seed complete — created "
            f"{counts['business_settings']} business_settings, "
            f"{counts['categories']} categories, "
            f"{counts['products']} products."
        )


if __name__ == "__main__":
    main()
