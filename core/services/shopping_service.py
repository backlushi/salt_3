# core/services/shopping_service.py
"""
Сервис для работы со списками покупок.
"""
from sqlalchemy.orm import Session
from core.db.shopping_list_model import UserShoppingList
from core.db.consumption_history_model import ConsumptionHistory
from core.db.user_model import User
from datetime import datetime
import uuid
import logging
import asyncio
from typing import List
from pydantic import BaseModel, validator  # Для validation class
import aiohttp

logger = logging.getLogger(__name__)

class ShoppingItemValidate(BaseModel):
    normalized_name: str
    quantity_grams: float

    @validator('quantity_grams')
    def qty_positive(cls, v):
        if v <= 0:
            raise ValueError("Quantity must be positive")
        return v

    @validator('normalized_name')
    def name_not_empty(cls, v):
        if not v.strip():
            raise ValueError("Normalized name cannot be empty")
        return v

class ShoppingService:
    """Сервис для создания и управления списками покупок"""

    @staticmethod
    def create_shopping_list_from_missing(
        db: Session,
        user_id: str,
        recipe_id: str,
        missing_ingredients: list[dict],
        store_suggestion: str = None
    ) -> list[UserShoppingList]:
        """
        Создает список покупок из недостающих ингредиентов.

        Args:
            db: Database session
            user_id: ID пользователя
            recipe_id: ID рецепта
            missing_ingredients: Список недостающих ингредиентов [{"name": str, "quantity": float, "unit": str, "foodon_uri": str, "normalized_name": str}]
            store_suggestion: Рекомендуемый магазин (из user.favorite_store)

        Returns:
            Список созданных записей UserShoppingList
        """
        shopping_items = []

        for ing in missing_ingredients:
            # Берем unit из ing (из recipe_ingredient), fallback "г"
            unit = ing.get("unit", "г")

            # Проверяем, нет ли уже такого ингредиента в списке
            existing = db.query(UserShoppingList).filter(
                UserShoppingList.user_id == user_id,
                UserShoppingList.recipe_id == recipe_id,
                UserShoppingList.normalized_name == ing.get("normalized_name", ing["name"]),
                UserShoppingList.is_purchased == 0
            ).first()

            if existing:
                # Обновляем количество
                existing.quantity_grams += ing.get("quantity", 0.0)
                # Обновляем unit, если он отличается (редкий случай, но безопасно)
                if existing.unit != unit:
                    existing.unit = unit
                    logger.debug(f"Updated unit for existing item {existing.normalized_name}: {unit}")
                db.commit()
                db.refresh(existing)
                shopping_items.append(existing)
            else:
                # Создаем новую запись
                new_item = UserShoppingList(
                    user_id=user_id,
                    recipe_id=recipe_id,
                    ingredient_name=ing["name"],
                    normalized_name=ing.get("normalized_name", ing["name"]),
                    quantity_grams=ing.get("quantity", 0.0),
                    unit=unit,  # Здесь правильно присваиваем unit
                    foodon_uri=ing.get("foodon_uri", ""),
                    is_purchased=0,
                    store_suggestion=store_suggestion
                )
                db.add(new_item)
                db.commit()
                db.refresh(new_item)
                shopping_items.append(new_item)

        return shopping_items

    @staticmethod
    def log_order_to_history(
        db: Session,
        user_id: str,
        recipe_id: str,
        recipe_title: str,
        shopping_items: list[UserShoppingList]
    ) -> ConsumptionHistory:
        """
        Логирует заказ в историю потребления.

        Args:
            db: Database session
            user_id: ID пользователя
            recipe_id: ID рецепта
            recipe_title: Название рецепта
            shopping_items: Список элементов заказа

        Returns:
            Созданная запись ConsumptionHistory
        """
        # Формируем список продуктов для JSON
        products = [
            {
                "name": item.ingredient_name,
                "quantity": item.quantity_grams,
                "unit": "г",  # По умолчанию граммы
                "normalized_name": item.normalized_name
            }
            for item in shopping_items
        ]

        # Создаем запись в истории
        history_entry = ConsumptionHistory(
            user_id=user_id,
            recipe_id=recipe_id,
            recipe_title=recipe_title,
            status="ordered",
            consumed_at=datetime.utcnow(),
            confirmed=0,  # Пока не подтверждено
            products_json=None  # Используем setter
        )
        history_entry.products = products  # Используем property setter

        db.add(history_entry)
        db.commit()
        db.refresh(history_entry)

        return history_entry

    @staticmethod
    def get_shopping_list_for_recipe(
        db: Session,
        user_id: str,
        recipe_id: str
    ) -> list[UserShoppingList]:
        """
        Получает список покупок для рецепта.

        Args:
            db: Database session
            user_id: ID пользователя
            recipe_id: ID рецепта

        Returns:
            Список элементов покупок
        """
        return db.query(UserShoppingList).filter(
            UserShoppingList.user_id == user_id,
            UserShoppingList.recipe_id == recipe_id,
            UserShoppingList.is_purchased == 0
        ).all()
    def get_by_recipe(self, user_id: str, recipe_id: str, session: Session) -> List[UserShoppingList]:
        return session.query(UserShoppingList).filter(
            UserShoppingList.user_id == user_id,
            UserShoppingList.recipe_id == recipe_id
        ).all()

    def update_prices(self, items: List[UserShoppingList], store: str, session: Session):
        """Stub для fetch prices из store API, update в db (add price field если нет)"""
        for item in items:
            # Real: response = requests.get(f"https://{store}.ru/api/search?query={item.normalized_name}")
            # Stub:
            item.price = 100.0  # Fake price
        session.commit()

    async def fetch_prices_async(self, items: List[UserShoppingList], store: str) -> List[UserShoppingList]:
        """
        Async fetch prices от store API (stub на fake, replace с real).
        Update item.price (add field в model если нет: Float in shopping_list_model).
        """
        async with aiohttp.ClientSession() as session:
            for item in items:
                try:
                    url = f"https://{store.lower()}.ru/api/price?query={item.normalized_name}"
                    async with session.get(url, timeout=aiohttp.ClientTimeout(total=5)) as response:
                        if response.status == 200:
                            data = await response.json()
                            item.price = data.get('price', 0.0)  # Real parse: найди lowest или avg
                        else:
                            item.price = 0.0  # Fallback
                except Exception as e:
                    logger.error(f"Price fetch failed for {item.normalized_name}: {e}")
                    item.price = 0.0
        return items

    def validate_shopping_list(self, items: List[dict]):
        """Validate list перед create/fetch"""
        for item in items:
            ShoppingItemValidate(**item)  # Raise если invalid
        logger.info("Shopping list validated")