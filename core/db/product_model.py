# core/db/product_model.py
from sqlalchemy import Column, String, Float, DateTime, Boolean, ForeignKey, Integer
from sqlalchemy.orm import relationship
from core.db.base import Base
from datetime import datetime
from typing import Optional

class Product(Base):
    __tablename__ = "products"

    id = Column(String, primary_key=True)
    ingredient_uri_id = Column(Integer, ForeignKey("ingredient_uris.id"), nullable=True)  # Foreign key на каноническую таблицу (nullable, заполняется через fuzzy matching)
    name = Column(String, nullable=False)  # Оригинальное имя
    normalized_name = Column(String, nullable=False, index=True)
    quantity_grams = Column(Float, nullable=False)
    original_quantity = Column(Float, nullable=True)  # Оригинальное количество до конвертации в граммы
    conversion_factor = Column(Float, nullable=True)  # Грамм на единицу (для динамического display = quantity_grams / conversion_factor)
    unit = Column(String, nullable=True)  # "г", "шт", "мл" etc.
    zone = Column(String, default="unassigned")
    expiration_date = Column(DateTime, nullable=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)  # NEW: Когда продукт добавлен
    last_updated = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    is_opened = Column(Boolean, default=False)
    opened_at = Column(DateTime, nullable=True)
    probability = Column(Float, default=1.0)  # NEW: Вероятность наличия продукта (1.0 = 100%)

    # relationships
    user = relationship("User", back_populates="products")
    ingredient_uri = relationship("IngredientUri")  # Доступ к normalized_name, URI etc.

    def calculate_probability(self) -> float:
        if not self.last_updated:
            return 0.5  # Default uncertainty

        days_since = (datetime.utcnow() - self.last_updated).days
        calculated = max(0.0, 1.0 - (days_since / 7.0))

        return round(calculated, 2)