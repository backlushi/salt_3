# core/db/user_model.py
from sqlalchemy import Column, String, DateTime, Integer, Table, ForeignKey
from sqlalchemy.orm import relationship
from core.db.base import Base
from datetime import datetime

# Many-to-many association table for favorites
user_favorites = Table(
    'user_favorites',
    Base.metadata,
    Column('user_id', String, ForeignKey('users.id'), primary_key=True),
    Column('recipe_id', String, ForeignKey('recipes.id'), primary_key=True),
    Column('added_at', DateTime, default=datetime.utcnow, nullable=False)
)

class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True)
    email = Column(String, unique=True, nullable=False)
    password_hash = Column(String, nullable=False)
    role = Column(String, default="adult")
    created_at = Column(DateTime, default=datetime.utcnow)

    # NEW: Anketa fields (настройки пользователя)
    age = Column(Integer, nullable=True)  # Возраст для анкеты
    favorite_store = Column(String, nullable=True, default="Пятёрочка")  # Любимый магазин
    delivery_method = Column(String, nullable=True, default="доставка")  # "доставка" или "самовывоз"
    theme = Column(String, nullable=True, default="system")  # "light", "dark", "system"
    recipe_display_mode = Column(String, nullable=True, default="single")  # "single" (по 1) или "three" (по 3)
    selected_recipe_id = Column(String, nullable=True)  # ID выбранного рецепта (для приоритета в лентах)
    selected_feed = Column(String, nullable=True)  # "recommendations" или "best_matches" - из какой ленты выбран рецепт

    products = relationship("Product", back_populates="user", cascade="all, delete-orphan")
    purchases = relationship("Purchase", back_populates="user", cascade="all, delete-orphan")
    shopping_lists = relationship("UserShoppingList", back_populates="user", cascade="all, delete-orphan")
    notifications = relationship("ScheduledNotification", back_populates="user", cascade="all, delete-orphan")
    preferences = relationship("UserPreference", back_populates="user", cascade="all, delete-orphan")
    consumption_history = relationship("ConsumptionHistory", back_populates="user", cascade="all, delete-orphan")

    # NEW: Favorites relationship (many-to-many with Recipe)
    favorites = relationship("Recipe", secondary=user_favorites, back_populates="favorited_by")