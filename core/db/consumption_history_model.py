# core/db/consumption_history_model.py
from sqlalchemy import Column, String, Integer, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from core.db.base import Base
from datetime import datetime
import json

class ConsumptionHistory(Base):
    """История потребления рецептов с возможностью статуса 'in_cooking', 'ordered'"""
    __tablename__ = "consumption_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String, ForeignKey("users.id"), nullable=False)
    recipe_id = Column(String, ForeignKey("recipes.id"), nullable=False)
    recipe_title = Column(String, nullable=False)
    status = Column(String, default="confirmed")  # confirmed, in_cooking, ordered
    consumed_at = Column(DateTime, default=datetime.utcnow)
    confirmed = Column(Integer, default=1)  # 0=нет, 1=да
    products_json = Column(Text, nullable=True)  # JSON список продуктов для заказа {"name": str, "quantity": float, "unit": str}

    user = relationship("User", back_populates="consumption_history")
    recipe = relationship("Recipe", back_populates="consumption_history")

    @property
    def products(self):
        """Десериализация products_json"""
        if self.products_json:
            return json.loads(self.products_json)
        return []

    @products.setter
    def products(self, value):
        """Сериализация products в JSON"""
        self.products_json = json.dumps(value, ensure_ascii=False) if value else None
