# Анализ проблем конвертации единиц измерения

## Дата анализа: 2025-01-25

---

## 1. ВЫЯВЛЕННЫЕ БАГИ

### БАГ 1: APPROXIMATE_UNITS применяется без проверки единицы измерения

**Файл:** `parse_recipes.py`, строки 44-45

```python
if normalized_ing in APPROXIMATE_UNITS:
    return quantity * APPROXIMATE_UNITS[normalized_ing]['quantity_grams']
```

**Проблема:** Конвертация применяется ВСЕГДА, если ингредиент в словаре, даже когда в JSON уже указаны граммы.

**Пример искажения:**
| Ингредиент | JSON value | JSON type | Результат в БД | Правильно |
|------------|-----------|-----------|----------------|-----------|
| капуста    | 250       | г         | 375000г        | 250г      |
| яйцо       | 1         | шт.       | 50г            | 50г ✓     |

**Причина:** 250г × 1500 (вес кочана) = 375000г

---

### БАГ 2: Несоответствие ключей в UNIT_CONVERSIONS

**Файл:** `core/oldtools/const.py`

```python
UNIT_CONVERSIONS = {
    "шт": 100.0,   # <-- без точки
    ...
}
```

**Проблема:** В JSON единица указана как `"type": "шт."` (с точкой), но в словаре ключ `"шт"` (без точки).

**Результат:** `UNIT_CONVERSIONS.get('шт.', 1.0)` возвращает 1.0, конвертация не происходит.

---

### БАГ 3: Нормализованные имена не совпадают

**Примеры из БД:**
| Исходное имя       | normalized_name      | Есть в APPROXIMATE_UNITS? |
|--------------------|----------------------|---------------------------|
| яйцо               | яйцо                 | ✓ Да (50г)               |
| яйцо вареное       | яйцо вареный         | ✗ Нет                    |
| яйцо куриное       | яйцо куриный         | ✗ Нет                    |
| яйца               | яйцо                 | ✓ Да (50г)               |

**Проблема:** Производные формы ("яйцо вареное", "яйцо куриное") не матчатся с базовым "яйцо".

---

## 2. ДАННЫЕ ИЗ БАЗЫ (примеры искажений)

### Рецепты с яйцами:
```
яйцо вареное        | qty_g=3.0   | orig=3  | ОШИБКА: должно быть 150г
яйцо куриное        | qty_g=1.0   | orig=1  | ОШИБКА: должно быть 50г
яйцо                | qty_g=50.0  | orig=1  | OK
яйца                | qty_g=300.0 | orig=6  | OK
яйцо перепелиное    | qty_g=6.0   | orig=6  | ОШИБКА: должно быть ~60г
```

### Рецепт "Американская классика..."
```
капуста  | qty_g=375000.0 | unit=г | orig=250  | ОШИБКА: должно быть 250г!
сметана  | qty_g=3750.0   | unit=г | orig=50   | ОШИБКА: должно быть 50г!
```

---

## 3. СРАВНЕНИЕ JSON ↔ БД

### Рецепт 10004 "Японский чизкейк с повидлом"

**Оригинальный JSON:**
```json
{"name": "яйца", "value": "6", "type": "шт."}
{"name": "молоко", "value": "100", "type": "мл"}
{"name": "мука", "value": "60", "type": "г"}
```

**В БД:**
```
яйца  | qty_g=??? | unit=шт. | orig=6
```

**Математика:**
- Если `normalized_name = "яйцо"` и найден в APPROXIMATE_UNITS: 6 × 50 = 300г ✓
- Если не найден: 6 × UNIT_CONVERSIONS.get('шт.', 1.0) = 6 × 1.0 = 6г ✗

---

## 4. ИСПРАВЛЕННАЯ ЛОГИКА

### Новая функция convert_to_grams:

```python
def convert_to_grams(value: Optional[str], unit: Optional[str], ingredient_name: str) -> float:
    """
    Конвертация в граммы с учётом единицы измерения.

    Логика:
    1. Если unit уже граммы/мл/кг/л - просто конвертируем
    2. Если unit штуки - используем APPROXIMATE_UNITS для известных продуктов
    3. Иначе - используем UNIT_CONVERSIONS (ст.л., ч.л., стакан и т.д.)
    """
    normalized_ing = normalize_ingredient_name(ingredient_name)

    if not value:
        return 0.0

    try:
        quantity = float(re.findall(r'\d+\.?\d*', value)[0])
    except (ValueError, IndexError):
        return 0.0

    # Нормализуем единицу (убираем точку, приводим к нижнему регистру)
    unit_normalized = (unit or 'г').lower().rstrip('.')

    # ГРАММЫ, МИЛЛИЛИТРЫ - возвращаем как есть
    if unit_normalized in ('г', 'гр', 'грамм', 'мл', 'миллилитр'):
        return quantity

    # КИЛОГРАММЫ, ЛИТРЫ - умножаем на 1000
    if unit_normalized in ('кг', 'килограмм', 'л', 'литр'):
        return quantity * 1000

    # ШТУКИ - ищем в APPROXIMATE_UNITS
    if unit_normalized in ('шт', 'штука', 'штуки', 'штук'):
        # Пробуем точное совпадение
        if normalized_ing in APPROXIMATE_UNITS:
            return quantity * APPROXIMATE_UNITS[normalized_ing]['quantity_grams']

        # Пробуем найти базовый ингредиент (убираем прилагательные)
        base_ing = normalized_ing.split()[0] if ' ' in normalized_ing else normalized_ing
        if base_ing in APPROXIMATE_UNITS:
            return quantity * APPROXIMATE_UNITS[base_ing]['quantity_grams']

        # Fallback: 1 шт = 100г (для неизвестных)
        return quantity * 100.0

    # ЛОЖКИ, СТАКАНЫ - используем UNIT_CONVERSIONS
    if unit_normalized in UNIT_CONVERSIONS:
        return quantity * UNIT_CONVERSIONS[unit_normalized]

    # Пробуем с ингредиент-специфичными конверсиями
    if normalized_ing in INGREDIENT_CONVERSIONS:
        ing_conv = INGREDIENT_CONVERSIONS[normalized_ing]
        if unit_normalized in ing_conv:
            return quantity * ing_conv[unit_normalized]

    # Fallback: считаем что это граммы
    return quantity
```

---

## 5. ОБНОВЛЁННЫЕ КОНСТАНТЫ

### const.py - добавить недостающие ключи:

```python
UNIT_CONVERSIONS = {
    # Ложки
    "ст.л": 15.0,
    "ст.л.": 15.0,
    "ст л": 15.0,
    "столовая ложка": 15.0,
    "tbsp": 15.0,

    "ч.л": 5.0,
    "ч.л.": 5.0,
    "ч л": 5.0,
    "чайная ложка": 5.0,
    "tsp": 5.0,

    # Стаканы
    "стакан": 240.0,
    "cup": 240.0,

    # Вес
    "кг": 1000.0,
    "г": 1.0,
    "гр": 1.0,

    # Объём
    "мл": 1.0,
    "л": 1000.0,

    # Штуки - НЕ здесь! Только в APPROXIMATE_UNITS
    # "шт": 100.0,  # УДАЛИТЬ - опасно для универсального использования

    # Прочее
    "щепотка": 0.3,
}

# Добавить в APPROXIMATE_UNITS:
APPROXIMATE_UNITS = {
    "яйцо": {"quantity_grams": 50.0, "is_spice": False},
    "яйцо вареный": {"quantity_grams": 50.0, "is_spice": False},  # Добавить!
    "яйцо куриный": {"quantity_grams": 50.0, "is_spice": False},  # Добавить!
    "яйцо перепелиный": {"quantity_grams": 10.0, "is_spice": False},  # Перепелиные меньше
    # ... остальные
}
```

---

## 6. РЕКОМЕНДАЦИИ

### Вариант A: Пересобрать базу (РЕКОМЕНДУЕТСЯ)

1. Исправить `convert_to_grams()` в `parse_recipes.py`
2. Обновить `const.py` с недостающими ключами
3. Удалить все данные из таблиц `recipes` и `recipe_ingredients`
4. Перезапустить `parse_recipes.py`

**Плюсы:** Чистые данные, гарантированная корректность
**Минусы:** Потеря любых ручных правок

### Вариант B: Исправить существующие данные

```sql
-- Пример: исправить капусту (вернуть к original_value)
UPDATE recipe_ingredients
SET quantity_grams = CAST(original_value AS FLOAT)
WHERE unit = 'г' AND quantity_grams != CAST(original_value AS FLOAT);

-- Пример: пересчитать яйца
UPDATE recipe_ingredients
SET quantity_grams = CAST(original_value AS FLOAT) * 50
WHERE normalized_name LIKE '%яйц%' AND unit = 'шт.';
```

**Плюсы:** Сохранение существующих данных
**Минусы:** Сложно учесть все edge cases, риск ошибок

---

## 7. ТЕСТОВЫЕ ДАННЫЕ ДЛЯ ВЕРИФИКАЦИИ

После исправления проверить:

| Ингредиент | value | type | Ожидаемый quantity_grams |
|------------|-------|------|--------------------------|
| яйца       | 6     | шт.  | 300                      |
| яйцо вареное| 3    | шт.  | 150                      |
| капуста    | 250   | г    | 250                      |
| молоко     | 100   | мл   | 100                      |
| мука       | 2     | ст.л.| 30 (2 × 15)             |
| сахар      | 1     | ч.л. | 5                        |
| картофель  | 3     | шт.  | 300 (3 × 100)           |

---

## 8. ЗАКЛЮЧЕНИЕ

**База данных требует пересборки.** Текущие данные содержат критические искажения:
- Капуста: 375000г вместо 250г (в 1500 раз больше!)
- Яйца: непоследовательная конвертация

**Корневая причина:** Функция `convert_to_grams()` не проверяла единицу измерения перед применением APPROXIMATE_UNITS.
