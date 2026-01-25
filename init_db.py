#!/usr/bin/env python3
"""
Инициализация чистой базы данных с нуля.
Создает все таблицы через SQLAlchemy без Alembic.
Добавляет критичные индексы для производительности.
"""
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from core.db import Base
from core.db.database import engine
from sqlalchemy import text
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ============================================================================
# ВСЕ ИНДЕКСЫ ДЛЯ ПРОИЗВОДИТЕЛЬНОСТИ (30 индексов)
# ============================================================================
PERFORMANCE_INDEXES = [
    # ========== ingredient_uris (КРИТИЧНО для fuzzy matching) ==========
    "CREATE INDEX IF NOT EXISTS ix_ingredient_uris_normalized_name ON ingredient_uris(normalized_name)",
    "CREATE INDEX IF NOT EXISTS ix_ingredient_uris_foodon_uri ON ingredient_uris(foodon_uri)",

    # ========== recipe_ingredients (КРИТИЧНО для JOIN) ==========
    "CREATE INDEX IF NOT EXISTS ix_recipe_ingredients_recipe_id ON recipe_ingredients(recipe_id)",
    "CREATE INDEX IF NOT EXISTS ix_recipe_ingredients_ingredient_uri_id ON recipe_ingredients(ingredient_uri_id)",
    "CREATE INDEX IF NOT EXISTS ix_recipe_ingredients_normalized_name ON recipe_ingredients(normalized_name)",

    # ========== recipes ==========
    "CREATE INDEX IF NOT EXISTS ix_recipes_category ON recipes(category)",
    "CREATE INDEX IF NOT EXISTS ix_recipes_title ON recipes(title)",

    # ========== products (inventory) ==========
    "CREATE INDEX IF NOT EXISTS ix_products_user_id ON products(user_id)",
    "CREATE INDEX IF NOT EXISTS ix_products_normalized_name ON products(normalized_name)",
    "CREATE INDEX IF NOT EXISTS ix_products_ingredient_uri_id ON products(ingredient_uri_id)",
    "CREATE INDEX IF NOT EXISTS ix_products_zone ON products(zone)",
    "CREATE INDEX IF NOT EXISTS ix_products_expiration_date ON products(expiration_date)",
    "CREATE INDEX IF NOT EXISTS ix_products_user_zone ON products(user_id, zone)",

    # ========== purchases (buffer) ==========
    "CREATE INDEX IF NOT EXISTS ix_purchases_user_id ON purchases(user_id)",
    "CREATE INDEX IF NOT EXISTS ix_purchases_normalized_name ON purchases(normalized_name)",
    "CREATE INDEX IF NOT EXISTS ix_purchases_ingredient_uri_id ON purchases(ingredient_uri_id)",

    # ========== consumption_history ==========
    "CREATE INDEX IF NOT EXISTS ix_consumption_history_user_id ON consumption_history(user_id)",
    "CREATE INDEX IF NOT EXISTS ix_consumption_history_recipe_id ON consumption_history(recipe_id)",
    "CREATE INDEX IF NOT EXISTS ix_consumption_history_consumed_at ON consumption_history(consumed_at)",

    # ========== user_shopping_list ==========
    "CREATE INDEX IF NOT EXISTS ix_user_shopping_list_user_id ON user_shopping_list(user_id)",
    "CREATE INDEX IF NOT EXISTS ix_user_shopping_list_recipe_id ON user_shopping_list(recipe_id)",

    # ========== scheduled_notifications ==========
    "CREATE INDEX IF NOT EXISTS ix_scheduled_notifications_user_id ON scheduled_notifications(user_id)",
    "CREATE INDEX IF NOT EXISTS ix_scheduled_notifications_scheduled_at ON scheduled_notifications(scheduled_at)",
    "CREATE INDEX IF NOT EXISTS ix_scheduled_notifications_is_sent ON scheduled_notifications(is_sent)",

    # ========== user_preferences ==========
    "CREATE INDEX IF NOT EXISTS ix_user_preferences_user_id ON user_preferences(user_id)",
    "CREATE INDEX IF NOT EXISTS ix_user_preferences_product_normalized_name ON user_preferences(product_normalized_name)",

    # ========== users ==========
    "CREATE INDEX IF NOT EXISTS ix_users_email ON users(email)",
]

def init_database():
    """Создает все таблицы в базе данных"""
    logger.info("Creating all tables...")

    # Удаляем все существующие таблицы (осторожно!)
    Base.metadata.drop_all(bind=engine)
    logger.info("Dropped all existing tables")

    # Создаем все таблицы заново
    Base.metadata.create_all(bind=engine)
    logger.info("Created all tables successfully")

    # Выводим список созданных таблиц
    logger.info(f"Tables created: {list(Base.metadata.tables.keys())}")

def create_performance_indexes():
    """Создает критичные индексы для производительности"""
    logger.info("Creating performance indexes...")

    with engine.connect() as conn:
        for sql in PERFORMANCE_INDEXES:
            try:
                conn.execute(text(sql))
                index_name = sql.split("IF NOT EXISTS ")[1].split(" ON")[0]
                logger.info(f"  ✓ Created index: {index_name}")
            except Exception as e:
                logger.warning(f"  ✗ Failed to create index: {e}")
        conn.commit()

    logger.info(f"Created {len(PERFORMANCE_INDEXES)} performance indexes")

if __name__ == "__main__":
    init_database()
    create_performance_indexes()

    print("\n" + "=" * 60)
    print("✅ Database initialized successfully!")
    print("=" * 60)
    print("\n📋 Next steps:")
    print("   1. python parse_recipes.py     - Parse 500 recipes from JSON")
    print("   2. python mapping_recipe_improved.py - Map FoodOn URIs")
    print("   3. python main.py              - Start the server")
    print("\n💡 Or run all at once:")
    print("   python init_db.py && python parse_recipes.py && python mapping_recipe_improved.py")