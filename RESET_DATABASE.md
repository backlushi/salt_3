# Полная пересборка базы данных

## Шаг 1: Удалить всё

```bash
# 1. Удалить kitchen.db
rm kitchen.db

# 2. Удалить версию Alembic
rm -rf alembic/versions/*

# 3. (Опционально) Удалить кэш переводов если хочешь пересоздать
rm translation_cache.json
```

**Windows PowerShell:**
```powershell
Remove-Item kitchen.db -ErrorAction SilentlyContinue
Remove-Item alembic\versions\* -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item translation_cache.json -ErrorAction SilentlyContinue
```

**Windows CMD:**
```cmd
del kitchen.db
del /Q alembic\versions\*
del translation_cache.json
```

---

## Шаг 2: Создать базу с нуля

```bash
python init_db.py
```

**Результат:**
- ✅ Создаст все таблицы через SQLAlchemy
- ✅ Без миграций Alembic
- ✅ С правильными default=datetime.utcnow (БЕЗ server_default='CURRENT_TIMESTAMP')

**Ожидаемые таблицы:**
- users
- products
- purchases
- recipes
- recipe_ingredients
- ingredient_uris
- user_shopping_list
- scheduled_notifications
- user_preferences
- consumption_history
- event_logs
- user_favorites

---

## Шаг 3: Создать тестового пользователя

```bash
python recreate_user.py
```

**Результат:**
- Email: `newuser@example.com`
- Password: `password123`
- ID: будет новый (случайный UUID)

---

## Шаг 4: Импортировать рецепты

```bash
python parse_recipes.py
```

**Что делает:**
- Парсит 500 быстрых рецептов из JSON
- Создаёт записи в `recipes` и `recipe_ingredients`
- Создаёт записи в `ingredient_uris` с `foodon_uri = 'не найдено'`
- Использует `ingredient_uri_id` (Foreign Key) ✅

**Ожидаемый результат:**
```
ingredient_uris: ~480 записей (все с foodon_uri='не найдено')
recipes: 500
recipe_ingredients: ~2600
```

---

## Шаг 5: Маппинг FoodOn URI (долго! ~15-30 минут)

```bash
python mapping_recipe_improved.py
```

**Что делает:**
1. Переводит русские названия → английский (Google Translator)
2. Fuzzy match с FoodOn ontology (порог 85%)
3. Обновляет `foodon_uri` в `ingredient_uris`
4. Создаёт CUSTOM_URI для не найденных

**Особенности:**
- ✅ Кэширует переводы в `translation_cache.json`
- ✅ Retry logic (3 попытки с exponential backoff)
- ✅ Можно прервать и продолжить (прогресс сохраняется)
- ⚠️ Google может заблокировать → увеличить `BASE_DELAY` в коде

**Если Google блокирует:**
1. Прервать скрипт (Ctrl+C)
2. Подождать 5-10 минут
3. Увеличить `BASE_DELAY` в файле (например, до 2.5)
4. Запустить снова → продолжит с места остановки

**Ожидаемый результат:**
```
FoodOn matched: ~60-70%
Custom URIs: ~30-40%
```

---

## Шаг 6: Проверить базу

```bash
python -c "import sqlite3; conn = sqlite3.connect('kitchen.db'); cursor = conn.cursor(); cursor.execute('SELECT COUNT(*) FROM ingredient_uris WHERE foodon_uri != \"не найдено\"'); print(f'Mapped ingredients: {cursor.fetchone()[0]}'); conn.close()"
```

**Ожидается:** Mapped ingredients > 0 (если mapping_recipe_improved.py завершился)

---

## Шаг 7: Запустить сервер

```bash
python main.py
```

---

## Проверка что всё работает

### 1. Login
```bash
curl -X POST http://localhost:8000/auth/login/json \
  -H "Content-Type: application/json" \
  -d '{"email": "newuser@example.com", "password": "password123"}'
```

**Ожидается:** `200 OK` + access_token

### 2. Добавить продукт "молоко"

```bash
curl -X POST http://localhost:8000/inventory/add \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name": "молоко", "quantity": 1000, "unit": "г", "zone": "Холодильник"}'
```

**Ожидается:** `200 OK` (НЕ 500!)

### 3. Получить рецепты

```bash
curl http://localhost:8000/recipes/recommend?limit=5 \
  -H "Authorization: Bearer YOUR_TOKEN"
```

**Ожидается:** Список рецептов с available/missing ингредиентами

---

## Troubleshooting

### Ошибка: `ValueError: Invalid isoformat string: 'CURRENT_TIMESTAMP'`
**Причина:** Старая версия моделей с `server_default='CURRENT_TIMESTAMP'`

**Решение:**
1. Проверить `core/db/product_model.py` строка 20
2. Проверить `core/db/user_model.py` строка 13
3. Должно быть: `default=datetime.utcnow` (НЕ `server_default`)

### Ошибка: `TypeError: 'foodon_uri' is an invalid keyword argument for Product`
**Причина:** Repository пытается передать foodon_uri напрямую вместо ingredient_uri_id

**Решение:** Проверить `core/repositories/product_repo.py`:
- Метод `add()` должен использовать `get_or_create_ingredient_uri_id()`
- Все методы должны обращаться к foodon_uri через relationship: `p.ingredient_uri.foodon_uri`

### Ошибка: `[NO MATCH] milk - empty uri_map`
**Причина:** mapping_recipe_improved.py не был запущен

**Решение:** Запустить `python mapping_recipe_improved.py`

### Google Translator блокирует
**Решение:**
1. В `mapping_recipe_improved.py` увеличить `BASE_DELAY = 2.5` (строка 30)
2. Подождать 10 минут
3. Запустить снова → продолжит с кэша

---

## Чистая база БЕЗ mapping (для быстрого тестирования)

Если не хочешь ждать mapping, можно:

1. Запустить шаги 1-4 (init, user, parse_recipes)
2. Вручную добавить 5-10 популярных ингредиентов:

```sql
sqlite3 kitchen.db <<EOF
UPDATE ingredient_uris SET foodon_uri = 'FOODON_03301301' WHERE normalized_name = 'молоко';
UPDATE ingredient_uris SET foodon_uri = 'FOODON_03411348' WHERE normalized_name = 'яйцо';
UPDATE ingredient_uris SET foodon_uri = 'FOODON_00001001' WHERE normalized_name = 'мука';
UPDATE ingredient_uris SET foodon_uri = 'FOODON_00002473' WHERE normalized_name = 'сахар';
UPDATE ingredient_uris SET foodon_uri = 'FOODON_03301421' WHERE normalized_name = 'соль';
EOF
```

Это позволит протестировать fuzzy matching с 5 ингредиентами без Google Translator.