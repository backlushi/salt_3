# core/db/shopping_list_model.py
from sqlalchemy import Column, String, Integer, Float, ForeignKey, DateTime
from sqlalchemy.orm import relationship
from core.db.base import Base
from datetime import datetime

class UserShoppingList(Base):
    """
    UPDATED: Добавлено поле store_suggestion для рекомендации магазина.

    Динамический список покупок для конкретного рецепта с рекомендацией магазина.
    """
    __tablename__ = "user_shopping_list"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    recipe_id = Column(String, ForeignKey("recipes.id"), nullable=True)
    ingredient_name = Column(String, nullable=False)
    normalized_name = Column(String, nullable=False)
    quantity_grams = Column(Float, nullable=False)
    foodon_uri = Column(String, nullable=False)
    is_purchased = Column(Integer, default=0)  # 0=нет, 1=да
    created_at = Column(DateTime, default=datetime.utcnow)
    store_suggestion = Column(String, nullable=True)  # NEW: Рекомендация магазина (Пятёрочка/VkusVill/etc)
    unit = Column(String, nullable=True)

    user = relationship("User", back_populates="shopping_lists")
    recipe = relationship("Recipe", back_populates="shopping_lists")
