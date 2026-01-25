# core/db/notification_model.py
from sqlalchemy import Column, String, Integer, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from core.db.base import Base
from datetime import datetime

class ScheduledNotification(Base):
    """Запланированные уведомления для таймеров рецептов"""
    __tablename__ = "scheduled_notifications"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    recipe_id = Column(String, ForeignKey("recipes.id"), nullable=False)
    message = Column(String, nullable=False)
    scheduled_at = Column(DateTime, nullable=False)
    is_sent = Column(Integer, default=0)  # 0=не отправлено, 1=отправлено
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="notifications")
    recipe = relationship("Recipe", back_populates="notifications")
