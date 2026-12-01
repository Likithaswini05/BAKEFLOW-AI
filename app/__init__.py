"""Application factory for BakeFlow AI."""

import logging
import os
from pathlib import Path

from flask import Flask, render_template
from werkzeug.middleware.proxy_fix import ProxyFix

from app.extensions import csrf, db, login_manager, migrate
from config import CONFIG_MAP, Config, normalize_database_url


def configure_logging(app: Flask) -> None:
    """Configure application-wide structured logging."""
    log_level = logging.DEBUG if app.config.get("DEBUG") else logging.INFO
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    app.logger.disabled = False
    app.logger.setLevel(log_level)


def create_app(config_name: str | None = None) -> Flask:
    """Create and configure a Flask application instance."""
    app = Flask(__name__)

    env_name = config_name or os.environ.get("FLASK_ENV", "development")
    config_cls = CONFIG_MAP.get(env_name, Config)
    app.config.from_object(config_cls)

    if not app.config.get("TESTING"):
        runtime_db_url = normalize_database_url(os.environ.get("DATABASE_URL"))
        if runtime_db_url:
            app.config["SQLALCHEMY_DATABASE_URI"] = runtime_db_url

        runtime_groq_key = (os.environ.get("GROQ_API_KEY") or "").strip()
        if runtime_groq_key:
            app.config["GROQ_API_KEY"] = runtime_groq_key

        runtime_groq_model = (os.environ.get("GROQ_MODEL") or "").strip()
        if runtime_groq_model:
            app.config["GROQ_MODEL"] = runtime_groq_model

    if env_name == "production":
        # Trust Render / reverse-proxy X-Forwarded-* headers for HTTPS & cookies
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    configure_logging(app)

    # Initialize extensions
    db.init_app(app)
    from app import models  # noqa: F401 - register all SQLAlchemy models

    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)

    @login_manager.user_loader
    def load_user(user_id: str):
        """Reload authenticated user from session user ID."""
        try:
            return db.session.get(models.User, int(user_id))
        except (TypeError, ValueError):
            return None

    # Register blueprints
    from app.api import chat_api_bp
    from app.owner import owner_bp
    from app.routes import main_bp
    from app.services.nutrition import get_nutrition_badge_meta
    from app.utils.currency import format_inr

    app.register_blueprint(main_bp)
    app.register_blueprint(owner_bp)
    app.register_blueprint(chat_api_bp)
    app.jinja_env.filters["inr"] = format_inr
    app.jinja_env.globals["nutrition_badge"] = get_nutrition_badge_meta

    @app.cli.command("seed-db")
    def seed_db_command():
        """Seed BakeFlow Demo Bakery data into the configured database."""
        from app.seed import seed_demo_data

        counts = seed_demo_data()
        print(
            "Seed complete — created "
            f"{counts['business_settings']} business_settings, "
            f"{counts['categories']} categories, "
            f"{counts['products']} products."
        )

    @app.context_processor
    def inject_bakery_context() -> dict:
        """Provide bakery branding, hours, and fulfillment settings to all templates."""
        from app.services.orders import get_business_settings_safe

        settings = get_business_settings_safe()
        if settings is not None:
            hours = f"Daily: {settings.opening_time} – {settings.closing_time}"
            return {
                "bakery": {
                    "name": settings.business_name,
                    "tagline": app.config["BAKERY_TAGLINE"],
                    "phone": settings.phone,
                    "email": settings.email,
                    "address": settings.address,
                    "hours": hours,
                    "currency": settings.currency or app.config["DEFAULT_CURRENCY"],
                    "delivery_enabled": settings.delivery_enabled,
                    "pickup_enabled": settings.pickup_enabled,
                }
            }

        return {
            "bakery": {
                "name": app.config["BAKERY_NAME"],
                "tagline": app.config["BAKERY_TAGLINE"],
                "phone": app.config["BAKERY_PHONE"],
                "email": app.config["BAKERY_EMAIL"],
                "address": app.config["BAKERY_ADDRESS"],
                "hours": app.config["BAKERY_HOURS"],
                "currency": app.config["DEFAULT_CURRENCY"],
                "delivery_enabled": True,
                "pickup_enabled": True,
            }
        }

    @app.errorhandler(404)
    def page_not_found(error):
        """Render the custom bakery-themed 404 error page."""
        app.logger.info("404 Not Found: %s", error)
        return render_template("errors/404.html"), 404

    app.logger.info(
        "OVENIQ initialized (env=%s, groq_configured=%s, groq_model=%s)",
        env_name,
        bool((app.config.get("GROQ_API_KEY") or "").strip()),
        (app.config.get("GROQ_MODEL") or "").strip() or "unset",
    )
    return app
