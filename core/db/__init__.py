# core/db/__init__.py - импорт всех моделей для Alembic
from core.db.base import Base
from core.db.user_model import User
from core.db.product_model import Product
from core.db.purchase_model import Purchase
from core.db.recipe_model import Recipe, RecipeIngredient
from core.db.ingredient_uri_model import IngredientUri
from core.db.shopping_list_model import UserShoppingList
from core.db.notification_model import ScheduledNotification
from core.db.user_preference_model import UserPreference
from core.db.consumption_history_model import ConsumptionHistory
from core.db.event_log_model import EventLog

__all__ = [
    "Base",
    "User",
    "Product",
    "Purchase",
    "Recipe",
    "RecipeIngredient",
    "IngredientUri",
    "UserShoppingList",
    "ScheduledNotification",
    "UserPreference",
    "ConsumptionHistory",
    "EventLog",
]
