from pydantic import BaseModel
from typing import Optional

class User(BaseModel):
    id: str
    email: str
    password: Optional[str] = None  # Сделали password необязательным
    password_hash: str
    role: str

    # NEW: Anketa fields
    age: Optional[int] = None
    favorite_store: Optional[str] = "Пятёрочка"
    delivery_method: Optional[str] = "доставка"
    theme: Optional[str] = "system"
    recipe_display_mode: Optional[str] = "single"

class UserSettings(BaseModel):
    """Pydantic модель для обновления настроек пользователя"""
    age: Optional[int] = None
    favorite_store: Optional[str] = None
    delivery_method: Optional[str] = None
    theme: Optional[str] = None
    recipe_display_mode: Optional[str] = None
    selected_recipe_id: Optional[str] = None  # FIXED #3: Добавлено для приоритета в лентах