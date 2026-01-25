# Backend Changes для Recipe Flow

## Изменённые файлы

### 1. core/db/user_model.py
Добавлено поле:
- `selected_recipe_id` (String, nullable) - ID выбранного рецепта для приоритета в лентах

### 2. core/db/consumption_history_model.py
Добавлены:
- `products_json` (Text, nullable) - JSON список продуктов для заказа
- `@property products` - десериализация JSON
- `@products.setter` - сериализация в JSON
- Обновлён статус: теперь поддерживает 'ordered' помимо 'confirmed', 'in_cooking'

### 3. core/services/shopping_service.py (НОВЫЙ)
Методы:
- `create_shopping_list_from_missing()` - создаёт список покупок из недостающих ингредиентов
- `log_order_to_history()` - логирует заказ в consumption_history
- `get_shopping_list_for_recipe()` - получает список покупок для рецепта

### 4. core/routes/recipe_flow.py (НОВЫЙ)
Новые эндпоинты:
- `POST /recipes/{recipe_id}/select` - выбрать рецепт (приоритет в лентах)
- `POST /recipes/{recipe_id}/create_shopping_list` - создать список покупок из missing
- `POST /shopping_lists/{list_id}/order` - заказать в магазин (логирует в history)
- `POST /recipes/{recipe_id}/begin_cook` - вернуть missing для заполнения
- `POST /recipes/{recipe_id}/fill_bought` - заполнить купленные qty, остаток → inventory
- `POST /recipes/{recipe_id}/confirm_cooked` - подтвердить готовку (unset selected)

## Как подключить

### Шаг 1: Обновить main.py

Добавить импорт роутера:
```python
from core.routes.recipe_flow import router as recipe_flow_router
```

Подключить роутер после app:
```python
app.include_router(recipe_flow_router)
```

### Шаг 2: Обновить /recipes/feeds

В эндпоинте `/recipes/feeds` добавить логику для приоритета selected_recipe:

```python
@app.get("/recipes/feeds")
async def get_feeds(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    feeds = await recipe_service.get_recipe_feeds(current_user.id, db)

    # НОВОЕ: Если есть selected_recipe, ставим его первым
    if current_user.selected_recipe_id:
        selected_recipe = await recipe_repo.get_by_id(current_user.selected_recipe_id, db)
        if selected_recipe:
            selected_dict = selected_recipe.model_dump()
            # Убираем из feeds если там есть
            feeds['best_matches'] = [r for r in feeds['best_matches'] if r['id'] != current_user.selected_recipe_id]
            feeds['recommendations'] = [r for r in feeds['recommendations'] if r['id'] != current_user.selected_recipe_id]
            # Добавляем в начало best_matches
            feeds['best_matches'].insert(0, selected_dict)

    return feeds
```

### Шаг 3: Создать миграцию Alembic

```bash
cd C:\Users\info\PycharmProjects\Pythonclaudebash\attemp\Saltv1
alembic revision --autogenerate -m "add selected_recipe_id and products_json"
alembic upgrade head
```

Или вручную добавить в БД:
```sql
ALTER TABLE users ADD COLUMN selected_recipe_id VARCHAR;
ALTER TABLE consumption_history ADD COLUMN products_json TEXT;
```

### Шаг 4: Обновить auth dependency

В `core/routes/recipe_flow.py` заменить все `Depends(lambda: None)` на:
```python
from main import get_current_user

# В каждом эндпоинте:
current_user: User = Depends(get_current_user)
```

## Тестирование flow

1. **Выбрать рецепт**:
```bash
curl -X POST http://localhost:8000/recipes/recipe_123/select \
  -H "Authorization: Bearer YOUR_TOKEN"
```

2. **Создать список покупок**:
```bash
curl -X POST http://localhost:8000/recipes/recipe_123/create_shopping_list \
  -H "Authorization: Bearer YOUR_TOKEN"
```

3. **Заказать в магазин**:
```bash
curl -X POST http://localhost:8000/shopping_lists/1/order \
  -H "Authorization: Bearer YOUR_TOKEN"
```

4. **Начать готовить (получить missing)**:
```bash
curl -X POST http://localhost:8000/recipes/recipe_123/begin_cook \
  -H "Authorization: Bearer YOUR_TOKEN"
```

5. **Заполнить купленные**:
```bash
curl -X POST http://localhost:8000/recipes/recipe_123/fill_bought \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"bought_quantities": {"молоко": 500.0, "мука": 300.0}}'
```

6. **Подтвердить готовку**:
```bash
curl -X POST http://localhost:8000/recipes/recipe_123/confirm_cooked \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"success": true}'
```

## Проверка auth (401)

Если получаете 401, проверьте:
1. Токен создаётся в `/auth/login/json` корректно
2. `verify_password` не делает double-hash
3. Хэш пароля в БД совпадает с тем, что ожидает verify_password

Тест логина:
```bash
curl -X POST http://localhost:8000/auth/login/json \
  -H "Content-Type: application/json" \
  -d '{"email": "newuser@example.com", "password": "password123"}'
```

Должен вернуть `{"access_token": "...", "refresh_token": "...", "token_type": "bearer"}`
