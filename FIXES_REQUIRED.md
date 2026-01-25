# Список необходимых исправлений

## 1. main.py

### Добавить импорты (строка 12):
```python
from typing import List, Optional, Annotated  # Добавить Annotated
from jose import JWTError  # Добавить после импорта auth
```

## 2. shopping_service.py

### Удалить дубликат класса (строка 30):
```python
# УДАЛИТЬ:
class ShoppingService:

# ОСТАВИТЬ:
class ShoppingService:
    """Сервис для создания и управления списками покупок"""
```

### Добавить импорт asyncio (строка 12):
```python
import asyncio
```

### Исправить fetch_prices (строки 178-190):
```python
async def fetch_prices_async(self, items: List[UserShoppingList], store: str) -> List[UserShoppingList]:
    """
    Async fetch prices от store API.
    Update item.price (add field price: Float в UserShoppingList model если нет).
    """
    async with aiohttp.ClientSession() as session:
        for item in items:
            try:
                url = f"https://{store.lower()}.ru/api/price?query={item.normalized_name}"
                async with session.get(url, timeout=5) as response:
                    if response.status == 200:
                        data = await response.json()
                        item.price = data.get('price', 0.0)
                    else:
                        item.price = 0.0
            except Exception as e:
                logger.error(f"Price fetch failed for {item.normalized_name}: {e}")
                item.price = 0.0
    return items

def validate_shopping_list(self, items: List[dict]):
    """Validate list перед create/fetch"""
    for item in items:
        ShoppingItemValidate(**item)
    logger.info("Shopping list validated")
```

## 3. consumption_service.py

### Завершить метод add_back_from_history (строки 146-150):
```python
def add_back_from_history(self, user_id: str, recipe_id: str, session: Session):
    """Find last history для recipe, add back products_json если status=cancelled"""
    from core.utils.events import EventBus

    history = session.query(ConsumptionHistory).filter(
        ConsumptionHistory.user_id == user_id,
        ConsumptionHistory.recipe_id == recipe_id,
        ConsumptionHistory.status.in_(["in_cooking", "cancelled"])
    ).order_by(ConsumptionHistory.consumed_at.desc()).first()

    if not history or not history.products:
        logger.warning(f"No products to add back for {recipe_id}")
        return []

    products_list = [p for p in history.products if p['quantity_grams'] > 0]
    added = self.product_repo.bulk_add_from_list(user_id, products_list, session)
    EventBus.publish(EventBus.PRODUCT_ADDED, {"user_id": user_id, "added": added})
    return added
```

### Обновить confirm_consumption (строки 119-145):
```python
async def confirm_consumption(self, user_id: str, recipe_id: str, confirmed: bool, session: Session):
    """Подтвердить потребление рецепта (обновить статус на 'confirmed')"""
    recipe = await self.recipe_repo.get_by_id(recipe_id, session)
    if not recipe:
        logger.error(f"Recipe {recipe_id} not found")
        raise HTTPException(status_code=404, detail="Recipe not found")

    history_entry = session.query(ConsumptionHistory).filter(
        ConsumptionHistory.user_id == user_id,
        ConsumptionHistory.recipe_id == recipe_id,
        ConsumptionHistory.status == "in_cooking"
    ).order_by(ConsumptionHistory.consumed_at.desc()).first()

    if not confirmed:
        # Вернуть продукты если отменено
        if history_entry:
            history_entry.status = "cancelled"
            session.commit()
        self.add_back_from_history(user_id, recipe_id, session)
        logger.info(f"Consumption cancelled for {recipe_id}")
        return

    # Подтверждено
    if history_entry:
        history_entry.status = "confirmed"
        history_entry.confirmed = 1
        session.commit()
        logger.info(f"Consumption confirmed for recipe {recipe_id} by user {user_id}")
    else:
        await self.add_to_history(user_id, recipe_id, recipe.title, "confirmed", session)
```

## 4. recipe_service.py

### Добавить метод parse_from_json (в конец класса RecipeService):
```python
def parse_from_json(self, json_data: dict, session: Session):
    """Parse vkuso-like JSON to Recipe/Ingredients"""
    from uuid import uuid4
    import json
    from core.db.recipe_model import Recipe
    from core.db.recipe_ingredient_model import RecipeIngredient
    import pymorphy3

    morph = pymorphy3.MorphAnalyzer()

    recipe_id = str(uuid4())

    recipe = Recipe(
        id=recipe_id,
        title=json_data['title'],
        category=json_data['category'],
        steps=json.dumps(json_data.get('instruction', []), ensure_ascii=False),
        difficulty=json_data.get('difficulty', 'Низкая')
    )

    ingredients = []
    for ing_group in json_data.get('ingredients', []):
        for ing in ing_group.get('list', []):
            qty = 0.0
            try:
                value = ing.get('value', '1')
                if value and '-' in str(value):
                    value = value.split('-')[0]
                qty = float(value) * (1000 if ing.get('type') in ['кг', 'л'] else 1)
            except:
                qty = 1.0

            # Нормализация через pymorphy3
            normalized = morph.parse(ing['name'].lower())[0].normal_form

            # Получение FoodOn URI с fuzzy matching
            foodon_uri = self.get_foodon_uri(normalized, session)

            ingredients.append(RecipeIngredient(
                id=str(uuid4()),
                recipe_id=recipe_id,
                name=ing['name'],
                normalized_name=normalized,
                quantity_grams=qty,
                foodon_uri=foodon_uri,
                synonyms=json.dumps([])
            ))

    return recipe, ingredients
```

## 5. requirements.txt

### Добавить зависимости:
```txt
aiohttp>=3.9.0
python-jose[cryptography]>=3.3.0  # Если еще нет
```

## 6. Проверить модель UserShoppingList

### Убедиться что есть поле price:
```python
# В core/db/shopping_list_model.py
class UserShoppingList(Base):
    # ... existing fields ...
    price = Column(Float, nullable=True, default=0.0)  # Добавить если нет
```

## 7. Проверить модель ConsumptionHistory

### Убедиться что есть поле products_json с property:
```python
# В core/db/consumption_history_model.py
class ConsumptionHistory(Base):
    # ... existing fields ...
    products_json = Column(Text, nullable=True)

    @property
    def products(self):
        if self.products_json:
            return json.loads(self.products_json)
        return []

    @products.setter
    def products(self, value):
        self.products_json = json.dumps(value, ensure_ascii=False)
```

## Порядок исправлений:

1. ✅ main.py - добавить импорты
2. ✅ requirements.txt - добавить aiohttp
3. ✅ shopping_service.py - убрать дубликат класса, исправить async методы
4. ✅ consumption_service.py - завершить add_back_from_history, обновить confirm_consumption
5. ✅ recipe_service.py - добавить parse_from_json
6. ✅ Проверить модели (UserShoppingList, ConsumptionHistory)
7. ✅ Запустить миграции: `alembic revision --autogenerate -m "Add price to shopping list"`
8. ✅ Тестирование

## Тестирование после исправлений:

```bash
# 1. Проверить импорты
python -c "from main import get_current_user; print('OK')"

# 2. Запустить сервер
python main.py

# 3. Проверить /auth/login/json
curl -X POST http://localhost:8000/auth/login/json \
  -H "Content-Type: application/json" \
  -d '{"email": "newuser@example.com", "password": "password123"}'

# 4. Проверить shopping list с ценами
# (requires API endpoint implementation)
```
