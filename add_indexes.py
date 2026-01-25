#!/usr/bin/env python3
"""
Добавляет индексы в существующую базу данных БЕЗ пересоздания.
Безопасно запускать повторно - использует IF NOT EXISTS.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from core.db.database import engine
from sqlalchemy import text
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ============================================================================
# ВСЕ ИНДЕКСЫ ДЛЯ ПРОИЗВОДИТЕЛЬНОСТИ
# ============================================================================
ALL_INDEXES = [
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
    # Составной индекс для частого запроса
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

def add_all_indexes():
    """Добавляет все индексы в базу данных"""
    print("=" * 60)
    print("Adding performance indexes to database")
    print("=" * 60)

    success_count = 0
    fail_count = 0

    with engine.connect() as conn:
        for sql in ALL_INDEXES:
            try:
                conn.execute(text(sql))
                index_name = sql.split("IF NOT EXISTS ")[1].split(" ON")[0]
                print(f"  ✓ {index_name}")
                success_count += 1
            except Exception as e:
                index_name = sql.split("IF NOT EXISTS ")[1].split(" ON")[0] if "IF NOT EXISTS" in sql else "unknown"
                print(f"  ✗ {index_name}: {e}")
                fail_count += 1
        conn.commit()

    print("=" * 60)
    print(f"✅ Created: {success_count} indexes")
    if fail_count > 0:
        print(f"⚠️ Failed: {fail_count} indexes")
    print("=" * 60)

def show_existing_indexes():
    """Показывает существующие индексы в базе"""
    print("\n📊 Existing indexes in database:")
    print("-" * 40)

    with engine.connect() as conn:
        result = conn.execute(text("SELECT name, tbl_name FROM sqlite_master WHERE type='index' ORDER BY tbl_name"))
        for row in result:
            print(f"  {row[1]}.{row[0]}")

if __name__ == "__main__":
    add_all_indexes()
    show_existing_indexes()
