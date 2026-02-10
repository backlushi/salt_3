
from pydantic import BaseModel
from typing import Optional
from datetime import date, datetime

class ProductBase(BaseModel):
    name: str
    normalized_name: str
    quantity_grams: float
    original_quantity: Optional[float] = None  # Оригинальное количество до конвертации (e.g. 1 для "1 л")
    conversion_factor: Optional[float] = None  # Грамм на единицу (e.g. 1030 для "л молоко", 50 для "шт яйца")
    unit: Optional[str] = "г"  # FIXED #6: Добавлено для match front Product.fromJson
    foodon_uri: Optional[str] = "не найдено"
    zone: Optional[str] = "unassigned"
    expiration_date: Optional[date] = None
    is_opened: bool = False
    opened_at: Optional[date] = None

class ProductCreate(ProductBase):
    user_id: str

class Product(ProductBase):
    id: str
    user_id: str
    last_updated: Optional[datetime] = None
    probability: float = 1.0  # NEW: Вероятность наличия (calc from last_updated)

    class Config:
        from_attributes = True  # для orm_mode в новых pydantic

    def calculate_probability(self) -> float:
        """
        Расчёт вероятности на основе last_updated.
        Логика: 1 - (days_since / 7)
        """
        if not self.last_updated:
            return 0.5

        days_since = (datetime.utcnow() - self.last_updated).days
        calculated = max(0.0, 1.0 - (days_since / 7.0))

        return round(calculated, 2)