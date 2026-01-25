# Database Setup Guide

## Сценарий 1: Создание базы данных с нуля (Рекомендуется)

Используйте этот сценарий, если создаете новую чистую базу данных.

### Шаг 1: Инициализация БД
```bash
python init_db.py
```

**Что это делает:**
- Удаляет старую базу kitchen.db (если существует)
- Создает все таблицы через SQLAlchemy
- **Автоматически создает все индексы** (определены в моделях с `index=True`)

**Созданные индексы:**
- `ingredient_uris.normalized_name` (UNIQUE)
- `ingredient_uris.foodon_uri`
- `products.normalized_name`
- `purchases.normalized_name`
- `recipe_ingredients.normalized_name`

### Шаг 2: Импорт рецептов
```bash
python parse_recipes.py
```

**Что это делает:**
- Парсит 500 быстрых рецептов из JSON файлов
- Создает записи в `recipes` и `recipe_ingredients`
- Создает записи в `ingredient_uris` с `foodon_uri = 'не найдено'`

### Шаг 3: Маппинг FoodOn URI (Улучшенная версия)
```bash
python mapping_recipe_improved.py
```

**Улучшения:**
- ✅ Кэширование переводов в `translation_cache.json` (можно прервать и продолжить)
- ✅ Retry logic с exponential backoff (3 попытки с задержкой 5s, 10s, 20s)
- ✅ Увеличенная задержка между запросами: 1.5s (вместо 1.2s)
- ✅ Сохранение кэша каждые 10 переводов
- ✅ Статистика: FoodOn matched / Custom URIs

**Если Google блокирует:**
1. Скрипт сохранит прогресс в `translation_cache.json`
2. Подождите 5-10 минут
3. Запустите снова - он продолжит с места остановки

**Настройка задержки** (в файле `mapping_recipe_improved.py`):
```python
BASE_DELAY = 1.5  # Увеличьте до 2.0 или 3.0 при блокировках
```

---

## Сценарий 2: Обновление существующей базы данных

Используйте этот сценарий, если база уже существует и нужно добавить индексы.

### Применить миграцию для индексов
```bash
alembic upgrade head
```

**Что это делает:**
- Создает индексы на существующих таблицах
- Использует batch mode для SQLite (безопасно)

**Проверка текущей версии:**
```bash
alembic current
```

**История миграций:**
```bash
alembic history
```

---

## Проверка индексов

### SQLite команды:
```bash
sqlite3 kitchen.db

# Показать все индексы для таблицы
.indexes ingredient_uris
.indexes products
.indexes purchases
.indexes recipe_ingredients

# Показать SQL создания индекса
.schema ingredient_uris
```

### Ожидаемый результат:
```sql
CREATE UNIQUE INDEX ix_ingredient_uris_normalized_name ON ingredient_uris (normalized_name);
CREATE INDEX ix_ingredient_uris_foodon_uri ON ingredient_uris (foodon_uri);
CREATE INDEX ix_products_normalized_name ON products (normalized_name);
CREATE INDEX ix_purchases_normalized_name ON purchases (normalized_name);
CREATE INDEX ix_recipe_ingredients_normalized_name ON recipe_ingredients (normalized_name);
```

---

## Troubleshooting

### Ошибка: "Connection aborted" при маппинге
**Причина:** Google Translator блокирует частые запросы

**Решение:**
1. Используйте `mapping_recipe_improved.py` вместо старой версии
2. Увеличьте `BASE_DELAY` в коде (например, до 2.5s)
3. Прогресс сохраняется автоматически - просто запустите снова после паузы

### Ошибка: "Index already exists"
**Причина:** Индексы уже созданы (через init_db.py или предыдущую миграцию)

**Решение:** Это нормально, можно игнорировать. Alembic пропустит существующие индексы.

### Ошибка: "Table does not exist"
**Причина:** База не инициализирована

**Решение:** Запустите `python init_db.py` сначала

---

## Performance Tips

### Fuzzy Matching с индексами:
```python
# ✅ БЫСТРО - использует индекс
session.query(IngredientUri).filter(
    IngredientUri.normalized_name == "молоко"
).first()

# ❌ МЕДЛЕННО - не использует индекс
session.query(IngredientUri).filter(
    IngredientUri.normalized_name.like("%молоко%")
).first()
```

### Рекомендации:
1. Всегда нормализуйте имя перед поиском (pymorphy3)
2. Используйте точное совпадение сначала
3. Fuzzy matching только если точное не найдено
4. Кэшируйте результаты fuzzy matching

---

## Summary Checklist

### Новая база данных:
- [ ] `python init_db.py` ✅ Создает таблицы + индексы
- [ ] `python parse_recipes.py` ✅ Импортирует 500 рецептов
- [ ] `python mapping_recipe_improved.py` ✅ Маппит FoodOn URI (с кэшем)
- [ ] `python main.py` ✅ Запускает сервер

### Существующая база данных:
- [ ] `alembic upgrade head` ✅ Добавляет индексы
- [ ] `python mapping_recipe_improved.py` ✅ Обновляет URI (если нужно)

---

## Files Reference

| Файл | Назначение |
|------|-----------|
| `init_db.py` | Создание чистой БД с нуля |
| `parse_recipes.py` | Импорт рецептов из JSON |
| `mapping_recipe.py` | Старая версия маппинга (⚠️ блокировки) |
| `mapping_recipe_improved.py` | Улучшенный маппинг (✅ кэш + retry) |
| `translation_cache.json` | Кэш переводов (автоматически) |
| `alembic/versions/2d34a628f0d6_*.py` | Миграция для индексов |

---

## Next Steps

После успешной инициализации БД:
1. Создайте тестового пользователя через `/auth/register`
2. Добавьте несколько продуктов в инвентарь
3. Протестируйте рекомендацию рецептов (`/recipes/recommend`)
4. Проверьте fuzzy matching через autocomplete (`/ingredients/autocomplete?prefix=мол`)
