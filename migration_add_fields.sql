-- migration_add_fields.sql
-- Добавление новых полей для recipe flow

-- Добавить selected_recipe_id в таблицу users
ALTER TABLE users ADD COLUMN IF NOT EXISTS selected_recipe_id VARCHAR;

-- Добавить products_json в таблицу consumption_history
ALTER TABLE consumption_history ADD COLUMN IF NOT EXISTS products_json TEXT;

-- Комментарии для полей
COMMENT ON COLUMN users.selected_recipe_id IS 'ID выбранного рецепта для приоритета в лентах';
COMMENT ON COLUMN consumption_history.products_json IS 'JSON список продуктов для заказа {"name": str, "quantity": float, "unit": str}';

-- Проверка
SELECT column_name, data_type, is_nullable
FROM information_schema.columns
WHERE table_name = 'users' AND column_name = 'selected_recipe_id';

SELECT column_name, data_type, is_nullable
FROM information_schema.columns
WHERE table_name = 'consumption_history' AND column_name = 'products_json';
