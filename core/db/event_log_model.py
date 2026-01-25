# core/db/event_log_model.py
from sqlalchemy import Column, String, DateTime, Integer, JSON, ForeignKey
from sqlalchemy.orm import relationship
from core.db.base import Base
from datetime import datetime

class EventLog(Base):
    """
    НОВАЯ МОДЕЛЬ: Логирование пользовательских событий для метрик.

    События:
    - 'recipe_opened' - Открыл детали рецепта
    - 'recipe_steps_opened' - Открыл шаги рецепта (начал готовить)
    - 'recipe_completed' - Завершил приготовление рецепта
    - 'store_link_clicked' - Нажал "Перейти в магазин"
    - 'product_added' - Добавил продукт в инвентарь
    - 'product_from_receipt' - Добавил продукты из чека
    - 'zone_changed' - Изменил зону продукта
    - 'shopping_list_generated' - Сгенерировал список покупок
    - 'notification_shown' - Показано push-уведомление
    - 'notification_clicked' - Кликнул на push-уведомление

    params:
    - recipe_id, product_id, zone, store_name, recipe_title, etc (JSON)
    """
    __tablename__ = "event_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    event_type = Column(String, nullable=False)  # 'recipe_opened', 'store_link_clicked', etc
    params = Column(JSON, nullable=True)  # {"recipe_id": "...", "recipe_title": "..."}
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    # Relationship
    user = relationship("User", backref="event_logs")
