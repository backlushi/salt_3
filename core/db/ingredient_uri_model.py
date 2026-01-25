# core/db/ingredient_uri_model.py
from sqlalchemy import Column, String, Integer, Text, JSON
from core.db.base import Base

class IngredientUri(Base):
    """Каноническая таблица ингредиентов с FoodOn URI и синонимами"""
    __tablename__ = "ingredient_uris"

    id = Column(Integer, primary_key=True, autoincrement=True)
    normalized_name = Column(String, unique=True, nullable=False, index=True)
    foodon_uri = Column(String, nullable=False, index=True)  # Добавили index
    synonyms = Column(JSON, nullable=True)  # список синонимов
    foodon_label = Column(String, nullable=True)
    foodon_label_ru = Column(String, nullable=True)
