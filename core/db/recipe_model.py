# core/db/recipe_model.py
from sqlalchemy import Column, String, Integer, Float, Text, ForeignKey, JSON, Boolean
from sqlalchemy.orm import relationship
from core.db.base import Base

class Recipe(Base):
    __tablename__ = "recipes"

    id = Column(String, primary_key=True)
    title = Column(String, nullable=False)
    category = Column(String, default="Без категории")
    steps = Column(Text, nullable=False)  # JSON как строка
    difficulty = Column(String, nullable=True)
    cooktime = Column(String, nullable=True)
    tags = Column(Text, nullable=True)  # JSON как строка
    note = Column(Text, nullable=True)
    image_url = Column(String, nullable=True)
    is_dessert = Column(Boolean, default=False)  # NEW: Флаг десерта для быстрого поиска
    meal_type = Column(String, nullable=True)  # breakfast, lunch, dinner, dessert, any

    # КБЖУ (на порцию)
    kbzhu_calories = Column(Float, nullable=True)   # ккал
    kbzhu_protein  = Column(Float, nullable=True)   # г белков
    kbzhu_fat      = Column(Float, nullable=True)   # г жиров
    kbzhu_carbs    = Column(Float, nullable=True)   # г углеводов
    kbzhu_servings = Column(Integer, nullable=True, default=4)

    # Embedding (TF-IDF вектор как JSON, обновляется при старте сервера)
    embedding = Column(Text, nullable=True)

    # Связи
    ingredients = relationship("RecipeIngredient", back_populates="recipe", cascade="all, delete-orphan")
    shopping_lists = relationship("UserShoppingList", back_populates="recipe", cascade="all, delete-orphan")
    notifications = relationship("ScheduledNotification", back_populates="recipe", cascade="all, delete-orphan")
    consumption_history = relationship("ConsumptionHistory", back_populates="recipe", cascade="all, delete-orphan")

    # NEW: Favorited by (many-to-many with User, reverse of User.favorites)
    favorited_by = relationship("User", secondary="user_favorites", back_populates="favorites")

class RecipeIngredient(Base):
    __tablename__ = "recipe_ingredients"

    id = Column(Integer, primary_key=True, autoincrement=True)
    recipe_id = Column(String, ForeignKey("recipes.id"), nullable=False)
    ingredient_uri_id = Column(Integer, ForeignKey("ingredient_uris.id"), nullable=True)  # Foreign key на каноническую таблицу (nullable, создается parse_recipes.py)
    name = Column(String, nullable=False)  # Оригинальное имя (не нормализованное)
    quantity_grams = Column(Float, nullable=False)
    unit = Column(String, nullable=True)  # Единица из парсера (г, шт, etc.)
    original_value = Column(String, nullable=True)  # НОВОЕ: Оригинальное значение из рецепта (например "1-2", "150-200")
    normalized_name = Column(String, nullable=False, index=True)  # ВАЖНО: для fuzzy matching
    # Relationships
    recipe = relationship("Recipe", back_populates="ingredients")
    ingredient_uri = relationship("IngredientUri")  # Доступ к URI/лейблам/синонимам через это