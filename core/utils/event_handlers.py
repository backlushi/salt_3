# core/utils/event_handlers.py
"""
Event handlers (subscribers) для EventBus.

Подписываются на события и выполняют side-effects:
- Обновление preference count при добавлении продукта
- Обновление probability при использовании продукта
- Триггер уведомлений при завершении рецепта
"""
import logging
from sqlalchemy.orm import Session
from core.db.user_preference_model import UserPreference
from core.db.product_model import Product
from core.db.notification_model import ScheduledNotification
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


async def on_product_added(data: dict):
    """
    Handler для события PRODUCT_ADDED.

    Обновляет preference count для продукта в указанной зоне.
    Если count достигает 5 - продукт будет автоназначаться в эту зону.

    data = {
        "user_id": str,
        "product_id": str,
        "normalized_name": str,
        "zone": str,
        "db_session": Session
    }
    """
    try:
        user_id = data.get("user_id")
        normalized_name = data.get("normalized_name")
        zone = data.get("zone")
        db_session = data.get("db_session")

        if not all([user_id, normalized_name, zone, db_session]) or zone == "unassigned":
            logger.debug(f"Skipping preference update - missing data or unassigned zone")
            return

        # Ищем существующее предпочтение
        preference = db_session.query(UserPreference).filter(
            UserPreference.user_id == user_id,
            UserPreference.product_normalized_name == normalized_name
        ).first()

        if preference:
            # Если зона совпадает - увеличиваем count
            if preference.preferred_zone == zone:
                preference.count += 1
                preference.last_updated = datetime.utcnow()
                logger.info(f"Preference count increased: {normalized_name} in {zone} → {preference.count}")
            else:
                # Если зона отличается - сбрасываем count для новой зоны
                preference.preferred_zone = zone
                preference.count = 1
                preference.last_updated = datetime.utcnow()
                logger.info(f"Preference zone changed: {normalized_name} → {zone}")
        else:
            # Создаём новое предпочтение
            preference = UserPreference(
                user_id=user_id,
                product_normalized_name=normalized_name,
                preferred_zone=zone,
                count=1
            )
            db_session.add(preference)
            logger.info(f"New preference created: {normalized_name} in {zone}")

        db_session.commit()

        # Проверяем достиг ли count порога auto-assign (>=5)
        if preference.count >= 5:
            logger.info(f"AUTO-ASSIGN ENABLED: {normalized_name} will be auto-assigned to {zone}")

    except Exception as e:
        logger.error(f"Error in on_product_added handler: {e}")
        if db_session:
            db_session.rollback()


async def on_product_used(data: dict):
    """
    Handler для события PRODUCT_USED.

    Обновляет probability продукта после использования в рецепте.
    Вычитает quantity и обновляет last_updated.

    data = {
        "product_id": str,
        "quantity_used": float,
        "db_session": Session
    }
    """
    try:
        product_id = data.get("product_id")
        quantity_used = data.get("quantity_used")
        db_session = data.get("db_session")

        if not all([product_id, quantity_used, db_session]):
            logger.debug("Skipping product_used handler - missing data")
            return

        product = db_session.query(Product).filter(Product.id == product_id).first()
        if not product:
            logger.warning(f"Product not found: {product_id}")
            return

        # Вычитаем quantity
        product.quantity_grams -= quantity_used
        if product.quantity_grams < 0:
            product.quantity_grams = 0

        # Обновляем last_updated для корректного расчёта probability
        product.last_updated = datetime.utcnow()

        db_session.commit()
        logger.info(f"Product used: {product.name} - {quantity_used}g (remaining: {product.quantity_grams}g)")

    except Exception as e:
        logger.error(f"Error in on_product_used handler: {e}")
        if db_session:
            db_session.rollback()


async def on_recipe_completed(data: dict):
    """
    Handler для события RECIPE_COMPLETED.

    Создаёт scheduled notification для запроса рейтинга через 1 день.

    data = {
        "user_id": str,
        "recipe_id": str,
        "recipe_title": str,
        "db_session": Session
    }
    """
    try:
        user_id = data.get("user_id")
        recipe_id = data.get("recipe_id")
        recipe_title = data.get("recipe_title")
        db_session = data.get("db_session")

        if not all([user_id, recipe_id, db_session]):
            logger.debug("Skipping recipe_completed handler - missing data")
            return

        # Создаём уведомление на завтра
        notification = ScheduledNotification(
            user_id=user_id,
            recipe_id=recipe_id,
            message=f"Как вам понравился рецепт '{recipe_title}'? Оцените его!",
            scheduled_at=datetime.utcnow() + timedelta(days=1),
            is_sent=False
        )

        db_session.add(notification)
        db_session.commit()
        logger.info(f"Rating notification scheduled for recipe: {recipe_title}")

    except Exception as e:
        logger.error(f"Error in on_recipe_completed handler: {e}")
        if db_session:
            db_session.rollback()


async def on_zone_changed(data: dict):
    """
    Handler для события ZONE_CHANGED.

    Обновляет preference для продукта при изменении зоны.

    data = {
        "user_id": str,
        "product_id": str,
        "normalized_name": str,
        "old_zone": str,
        "new_zone": str,
        "db_session": Session
    }
    """
    try:
        user_id = data.get("user_id")
        normalized_name = data.get("normalized_name")
        new_zone = data.get("new_zone")
        db_session = data.get("db_session")

        if not all([user_id, normalized_name, new_zone, db_session]) or new_zone == "unassigned":
            logger.debug("Skipping zone_changed handler - missing data or unassigned zone")
            return

        # Увеличиваем count для новой зоны
        preference = db_session.query(UserPreference).filter(
            UserPreference.user_id == user_id,
            UserPreference.product_normalized_name == normalized_name
        ).first()

        if preference:
            if preference.preferred_zone == new_zone:
                preference.count += 1
            else:
                preference.preferred_zone = new_zone
                preference.count = 1
            preference.last_updated = datetime.utcnow()
        else:
            preference = UserPreference(
                user_id=user_id,
                product_normalized_name=normalized_name,
                preferred_zone=new_zone,
                count=1
            )
            db_session.add(preference)

        db_session.commit()
        logger.info(f"Zone preference updated: {normalized_name} → {new_zone} (count: {preference.count})")

    except Exception as e:
        logger.error(f"Error in on_zone_changed handler: {e}")
        if db_session:
            db_session.rollback()


def register_event_handlers():
    """
    Регистрация всех event handlers при старте приложения.

    Вызывается в lifespan() в main.py.
    """
    from core.utils.events import EventBus

    EventBus.subscribe(EventBus.PRODUCT_ADDED, on_product_added)
    EventBus.subscribe(EventBus.PRODUCT_USED, on_product_used)
    EventBus.subscribe(EventBus.RECIPE_COMPLETED, on_recipe_completed)
    EventBus.subscribe(EventBus.ZONE_CHANGED, on_zone_changed)

    logger.info("Event handlers registered successfully")
