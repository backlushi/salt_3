# core/db/user_preference_model.py
from sqlalchemy import Column, String, Integer, ForeignKey
from sqlalchemy.orm import relationship
from core.db.base import Base

class UserPreference(Base):
    """Запоминание зон для продуктов (автоматическая зона если count >=5)"""
    __tablename__ = "user_preferences"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    product_normalized_name = Column(String, nullable=False)
    preferred_zone = Column(String, nullable=False)
    count = Column(Integer, default=1)  # инкремент при каждом add/update/move

    user = relationship("User", back_populates="preferences")
