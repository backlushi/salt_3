# core/services/consumption_service.py
# РАДИКАЛЬНО ПЕРЕПИСАНО: SQLAlchemy Session вместо JSON файлов
from sqlalchemy.orm import Session
from fastapi import HTTPException
from typing import List
from datetime import datetime, date
import logging

from core.repositories.product_repo import ProductRepository
from core.repositories.recipe_repo import RecipeRepository
from core.services.notification_service import NotificationService
from core.db.consumption_history_model import ConsumptionHistory
from core.utils.unit_conversion import convert_to_grams

logger = logging.getLogger(__name__)


def _convert_ingredient_to_grams(ing) -> float:
    """
    Конвертирует количество ингредиента в граммы с учётом единиц измерения.

    Использует тот же convert_to_grams что и recipe_flow.py:
    - яйцо: 1 шт = 50г
    - зубчик чеснока: 1 шт = 5г
    - луковица: 1 шт = 75г
    - ст.л. = 15г, ч.л. = 5г, стакан = 200г и т.д.
    """
    unit = getattr(ing, 'unit', None) or 'г'
    ingredient_name = getattr(ing, 'normalized_name', '') or getattr(ing, 'name', '')
    quantity = ing.quantity_grams

    # Конвертируем через unit_conversion (тот же модуль что в recipe_flow)
    result_grams = convert_to_grams(quantity, unit, ingredient_name)

    logger.debug(f"[UNIT CONVERT] {quantity} {unit} {ingredient_name} -> {result_grams}g")

    return result_grams


class ConsumptionService:
    def __init__(self, product_repo: ProductRepository, recipe_repo: RecipeRepository, notification_service: NotificationService):
        self.product_repo = product_repo
        self.recipe_repo = recipe_repo
        self.notification_service = notification_service

    async def get_history(self, user_id: str, session: Session) -> List[dict]:
        """Получить историю потребления рецептов для пользователя"""
        db_history = session.query(ConsumptionHistory).filter(
            ConsumptionHistory.user_id == user_id
        ).all()

        history = []
        for h in db_history:
            history.append({
                "user_id": h.user_id,
                "recipe_id": h.recipe_id,
                "recipe_title": h.recipe_title,
                "status": h.status,
                "consumed_at": h.consumed_at.isoformat() if h.consumed_at else None,
                "confirmed": bool(h.confirmed)
            })

        logger.debug(f"Retrieved history for user {user_id}: {len(history)} entries")
        return history

    async def add_to_history(self, user_id: str, recipe_id: str, recipe_title: str, status: str, session: Session):
        """Добавить запись в историю потребления с поддержкой статуса 'in_cooking'"""
        history_entry = ConsumptionHistory(
            user_id=user_id,
            recipe_id=recipe_id,
            recipe_title=recipe_title,
            status=status,  # 'confirmed' или 'in_cooking'
            consumed_at=datetime.utcnow(),
            confirmed=1 if status == "confirmed" else 0
        )
        session.add(history_entry)
        session.commit()
        logger.debug(f"Added history entry for recipe {recipe_id} for user {user_id} with status {status}")

    async def begin_cooking(self, recipe_id: str, user_id: str, session: Session):
        """
        НАЧАЛО ГОТОВКИ: Пользователь вносит продукты из buffer (покупки).
        Buffer products СУММИРУЮТСЯ с инвентарем (не вычитаются!).
        Устанавливается статус 'in_cooking'.
        """
        logger.debug(f"BEGIN COOKING: recipe {recipe_id} for user {user_id}")

        recipe = await self.recipe_repo.get_by_id(recipe_id, session)
        if not recipe:
            logger.error(f"Recipe {recipe_id} not found")
            raise HTTPException(status_code=404, detail="Recipe not found")

        # Проверяем наличие ингредиентов (merged inventory)
        products = await self.product_repo.get_merged_inventory(user_id, session)
        missing = []

        for ing in recipe.ingredients:
            # ВАЖНО: конвертируем единицы в граммы (яйцо 2шт -> 100г)
            needed_grams = _convert_ingredient_to_grams(ing)

            match = next((p for p in products if p.foodon_uri == ing.foodon_uri and p.quantity_grams >= needed_grams), None)
            if not match:
                missing.append({
                    "name": ing.name,
                    "foodon_uri": ing.foodon_uri,
                    "needed": needed_grams,  # В граммах!
                    "unit": getattr(ing, 'unit', 'г'),
                    "original_quantity": ing.quantity_grams
                })

        if missing:
            logger.debug(f"Missing ingredients for recipe {recipe_id}: {missing}")
            return {"status": "partial", "missing": missing}

        # Добавить в историю со статусом 'in_cooking' (без вычитания продуктов!)
        await self.add_to_history(user_id, recipe_id, recipe.title, "in_cooking", session)

        # Запланировать уведомление (через 3 часа)
        await self.notification_service.schedule_notification(recipe_id, user_id, session)

        logger.info(f"BEGIN COOKING: Recipe {recipe_id} started for user {user_id}")
        return {"status": "success"}

    async def consume_recipe(self, recipe_id: str, user_id: str, confirm: bool, session: Session):
        """DEPRECATED: Use begin_cooking() instead. Kept for backward compatibility."""
        return await self.begin_cooking(recipe_id, user_id, session)

    async def confirm_consumption(self, user_id: str, recipe_id: str, confirmed: bool, session: Session):
        """
        ЗАВЕРШЕНИЕ ГОТОВКИ: Подтверждение потребления рецепта.
        При confirmed=True → ВЫЧИТАЮТСЯ ингредиенты из инвентаря.
        При confirmed=False → отмена готовки (ничего не вычитается).
        """
        recipe = await self.recipe_repo.get_by_id(recipe_id, session)
        if not recipe:
            logger.error(f"Recipe {recipe_id} not found")
            raise HTTPException(status_code=404, detail="Recipe not found")

        # Найти запись в истории со статусом 'in_cooking'
        history_entry = session.query(ConsumptionHistory).filter(
            ConsumptionHistory.user_id == user_id,
            ConsumptionHistory.recipe_id == recipe_id,
            ConsumptionHistory.status == "in_cooking"
        ).order_by(ConsumptionHistory.consumed_at.desc()).first()

        if not confirmed:
            # ОТМЕНЕНО: Просто меняем статус на 'cancelled' (продукты НЕ вычитаются)
            if history_entry:
                history_entry.status = "cancelled"
                session.commit()
            logger.info(f"COOKING CANCELLED for recipe {recipe_id}")
            return

        # ПОДТВЕРЖДЕНО: ВЫЧИТАЕМ ингредиенты из инвентаря
        logger.debug(f"CONFIRM CONSUMPTION: Deducting ingredients for recipe {recipe_id}")

        products = await self.product_repo.get_merged_inventory(user_id, session)

        for ing in recipe.ingredients:
            products_for_ing = [p for p in products if p.foodon_uri == ing.foodon_uri]
            products_for_ing.sort(key=lambda p: (not p.is_opened, p.expiration_date or date(9999, 12, 31)))

            # КРИТИЧЕСКОЕ ИСПРАВЛЕНИЕ: конвертируем единицы в граммы!
            # Было: remaining = ing.quantity_grams (2 яйца = 2г НЕВЕРНО!)
            # Стало: remaining = 100г (2 яйца * 50г = 100г ВЕРНО!)
            remaining = _convert_ingredient_to_grams(ing)

            logger.info(f"[DEDUCT] {ing.name}: {ing.quantity_grams} {getattr(ing, 'unit', 'г')} -> {remaining}g to deduct")

            for product in products_for_ing:
                if remaining <= 0:
                    break

                quantity_to_use = min(remaining, product.quantity_grams)
                product.quantity_grams -= quantity_to_use

                if not product.is_opened:
                    product.is_opened = True
                    product.opened_at = datetime.utcnow()

                remaining -= quantity_to_use

                if product.quantity_grams <= 0:
                    await self.product_repo.delete(product.id, session)
                    logger.debug(f"Deleted product {product.id} (empty)")
                else:
                    await self.product_repo.update(product, session)
                    logger.debug(f"Updated product {product.id}: {product.quantity_grams}g remaining")

        # Обновить статус в истории на 'confirmed'
        if history_entry:
            history_entry.status = "confirmed"
            history_entry.confirmed = 1
            session.commit()
            logger.info(f"CONSUMPTION CONFIRMED for recipe {recipe_id} by user {user_id}")
        else:
            # Если не найдено 'in_cooking', добавляем новую запись со статусом 'confirmed'
            await self.add_to_history(user_id, recipe_id, recipe.title, "confirmed", session)

    def add_back_from_history(self, user_id: str, recipe_id: str, session: Session):
        """Find last history для recipe, add back products_json если status=cancelled"""
        from core.utils.events import EventBus

        history = session.query(ConsumptionHistory).filter(
            ConsumptionHistory.user_id == user_id,
            ConsumptionHistory.recipe_id == recipe_id,
            ConsumptionHistory.status.in_(["in_cooking", "cancelled"])
        ).order_by(ConsumptionHistory.consumed_at.desc()).first()

        if not history or not history.products:
            logger.warning(f"No products to add back for {recipe_id}")
            return []

        products_list = [p for p in history.products if p.get('quantity_grams', 0) > 0]

        # bulk_add_from_list вернёт список добавленных продуктов
        added = self.product_repo.bulk_add_from_list(user_id, products_list, session)

        # Publish event для уведомления об изменениях
        EventBus.publish(EventBus.PRODUCT_ADDED, {"user_id": user_id, "added": added})

        logger.info(f"Added back {len(added)} products from cancelled recipe {recipe_id}")
        return added
