from typing import Callable, Dict, Any, List
import asyncio
import logging

logger = logging.getLogger(__name__)

class EventBus:
    """
    UPDATED: Добавлены новые события и интеграция с EventLog для персистентности.

    События:
    - PRODUCT_USED: Продукт использован в рецепте (subtract quantity)
    - RECIPE_COMPLETED: Рецепт завершён (update consumption history)
    - INVENTORY_ADDED: Продукт добавлен в инвентарь
    - PRODUCT_ADDED: Продукт добавлен (любой - inventory или purchases)
    - ZONE_CHANGED: Зона продукта изменена
    - PREFERENCE_UPDATED: Предпочтение зоны обновлено (auto-assign if count >=5)
    """
    # Event constants
    PRODUCT_USED = "product_used"
    RECIPE_COMPLETED = "recipe_completed"
    INVENTORY_ADDED = "inventory_added"
    PRODUCT_ADDED = "product_added"
    ZONE_CHANGED = "zone_changed"
    PREFERENCE_UPDATED = "preference_updated"

    _subscribers: Dict[str, List[Callable]] = {}

    @classmethod
    def subscribe(cls, event: str, callback: Callable):
        """Подписаться на событие"""
        if event not in cls._subscribers:
            cls._subscribers[event] = []
        cls._subscribers[event].append(callback)
        logger.debug(f"Subscribed to event: {event}")

    @classmethod
    async def publish(cls, event: str, data: dict):
        """
        Опубликовать событие.

        UPDATED: Добавлено логирование для отладки.
        В будущем можно интегрировать с EventLog для персистентности.
        """
        logger.info(f"Publishing event: {event} with data: {data}")

        subscribers = cls._subscribers.get(event, [])
        if not subscribers:
            logger.warning(f"No subscribers for event: {event}")

        for callback in subscribers:
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(data)
                else:
                    callback(data)
            except Exception as e:
                logger.error(f"Error in event callback for {event}: {e}")

    @classmethod
    async def publish_with_persistence(cls, event: str, data: dict, user_id: str, db_session):
        """
        НОВОЕ: Опубликовать событие И сохранить в EventLog для персистентности.

        Это решает проблему "if app restart, subscribers lost" -
        события будут сохранены в БД и можно будет воспроизвести их при старте.
        """
        from core.db.event_log_model import EventLog

        # Publish to subscribers
        await cls.publish(event, data)

        # Persist to database
        try:
            event_log = EventLog(
                user_id=user_id,
                event_type=event,
                params=data
            )
            db_session.add(event_log)
            db_session.commit()
            logger.debug(f"Event {event} persisted to EventLog")
        except Exception as e:
            logger.error(f"Failed to persist event {event}: {e}")
            db_session.rollback()