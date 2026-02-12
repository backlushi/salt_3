from pydantic import BaseModel, HttpUrl
from typing import List, Optional

class RecipeIngredient(BaseModel):
    name: str
    normalized_name: str
    quantity_grams: float
    foodon_uri: Optional[HttpUrl | str] = "не найдено"
    synonyms: Optional[List[str]] = []
    foodon_label: Optional[str] = ""
    foodon_label_ru: Optional[str] = ""
    unit: Optional[str] = "г"  # NEW: Unit from DB model
    original_value: Optional[str] = None  # НОВОЕ: Оригинальное значение из рецепта (например "1-2")
    ingredient_uri_id: Optional[int] = None  # NEW: Foreign key ID

    class Config:
        extra = "allow"

class Recipe(BaseModel):
    id: str
    title: str
    category: Optional[str] = "Без категории"
    ingredients: List[RecipeIngredient]
    steps: List[dict]
    # IMPROVED: Added new fields for full recipe details
    difficulty: Optional[str] = None
    cooktime: Optional[str] = None
    tags: Optional[List[str]] = []
    note: Optional[str] = None
    image_url: Optional[str] = None
    meal_type: Optional[str] = None  # breakfast, lunch, dinner, dessert

    class Config:
        extra = "allow"