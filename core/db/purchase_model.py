# core/db/purchase_model.py
from sqlalchemy import Column, String, Float, DateTime, Boolean, ForeignKey, Integer
from sqlalchemy.orm import relationship
from core.db.base import Base
from datetime import datetime

class Purchase(Base):
    """Буфер продуктов (new_purchases) до подтверждения в инвентарь"""
    __tablename__ = "purchases"

    id = Column(String, primary_key=True)
    ingredient_uri_id = Column(Integer, ForeignKey("ingredient_uris.id"), nullable=True)  # Foreign key на каноническую таблицу (nullable для буфера)
    name = Column(String, nullable=False)
    normalized_name = Column(String, nullable=False, index=True)
    quantity_grams = Column(Float, nullable=False)
    original_quantity = Column(Float, nullable=True)  # Оригинальное количество до конвертации в граммы
    conversion_factor = Column(Float, nullable=True)  # Грамм на единицу (для динамического display = quantity_grams / conversion_factor)
    unit = Column(String, nullable=True)  # "г", "шт", "мл" etc.
    foodon_uri = Column(String, default="не найдено")
    zone = Column(String, default="unassigned")
    expiration_date = Column(DateTime, nullable=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    is_opened = Column(Boolean, default=False)
    opened_at = Column(DateTime, nullable=True)

    # Relationships
    user = relationship("User", back_populates="purchases")
    ingredient_uri = relationship("IngredientUri")  # Доступ к normalized_name, URI etc.
