"""Model registry for BakeFlow AI so SQLAlchemy and Flask-Migrate discover all tables."""

from app.models.business_settings import BusinessSettings
from app.models.conversation import Conversation
from app.models.customer import Customer
from app.models.message import Message
from app.models.notification import Notification
from app.models.nutrition_verification_history import NutritionVerificationHistory
from app.models.order import Order, generate_order_number
from app.models.order_item import OrderItem
from app.models.order_status_history import OrderStatusHistory
from app.models.product import Product
from app.models.product_category import ProductCategory
from app.models.user import User

__all__ = [
    "BusinessSettings",
    "Conversation",
    "Customer",
    "Message",
    "Notification",
    "NutritionVerificationHistory",
    "Order",
    "OrderItem",
    "OrderStatusHistory",
    "Product",
    "ProductCategory",
    "User",
    "generate_order_number",
]
