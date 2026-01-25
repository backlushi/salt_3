#!/usr/bin/env python3
"""
Парсер рецептов из JSON - ИСПРАВЛЕННАЯ ВЕРСИЯ

Исправлено:
1. convert_to_grams() теперь проверяет единицу измерения
2. APPROXIMATE_UNITS применяется ТОЛЬКО для штук
3. Поддержка вариантов написания единиц (шт., шт, штука и т.д.)
4. Базовый ингредиент извлекается для производных (яйцо вареное → яйцо)
"""
import json
import re
import sqlite3
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from uuid import uuid4
import pymorphy3
from fuzzywuzzy import fuzz, process

# Fix Windows console encoding
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8', errors='ignore')

# Конфигурация
JSON_DIR = Path(r'C:\Users\info\PycharmProjects\Pythonclaudebash\russian-recipes-parser\storage\recipes')
DB_PATH = Path(r'C:\Users\info\PycharmProjects\Pythonclaudebash\attemp\Saltv1\kitchen.db')
MAX_RECIPES = 500

SLOW_COOKING_VERBS = r'мариноват|мариновать|тушит|тушить|томит|томить|жарит|жарить'
PREFERRED_KEYWORDS = r'десерт|смузи|шакшук|овсянк|салат|быстр|прост|легк'

morph = pymorphy3.MorphAnalyzer()

# ============== ИСПРАВЛЕННЫЕ КОНСТАНТЫ ==============

APPROXIMATE_UNITS = {
    # Базовые формы
    "яйцо": 50.0,
    "головка чеснок": 36.0,
    "зубчик чеснок": 5.0,
    "луковица": 75.0,
    "лук репчатый": 75.0,  # Синоним
    "огурец": 100.0,
    "помидор": 100.0,
    "томат": 100.0,  # Синоним
    "морковь": 75.0,
    "картофель": 100.0,
    "картошка": 100.0,  # Разговорное
    "пучок укроп": 20.0,
    "пучок петрушка": 20.0,
    "пучок зелень": 30.0,
    "банан": 120.0,
    "яблоко": 150.0,
    "апельсин": 180.0,
    "лимон": 100.0,
    "авокадо": 150.0,
}

UNIT_CONVERSIONS = {
    # Ложки (с точкой и без)
    "ст.л.": 15.0,
    "ст.л": 15.0,
    "ст л": 15.0,
    "столовая ложка": 15.0,
    "tbsp": 15.0,

    "ч.л.": 5.0,
    "ч.л": 5.0,
    "ч л": 5.0,
    "чайная ложка": 5.0,
    "tsp": 5.0,

    # Стаканы
    "стакан": 240.0,
    "cup": 240.0,

    # Прочее
    "щепотка": 0.3,
    "щеп": 0.3,
}

# Ингредиент-специфичные конверсии для ложек
INGREDIENT_CONVERSIONS = {
    "мука": {"ст.л.": 15.0, "ст.л": 15.0, "ч.л.": 5.0, "ч.л": 5.0, "стакан": 130.0},
    "сахар": {"ст.л.": 25.0, "ст.л": 25.0, "ч.л.": 8.0, "ч.л": 8.0, "стакан": 200.0},
    "соль": {"ст.л.": 30.0, "ст.л": 30.0, "ч.л.": 10.0, "ч.л": 10.0},
    "сода": {"ч.л.": 7.0, "ч.л": 7.0},
    "разрыхлитель": {"ч.л.": 4.0, "ч.л": 4.0},
    "какао": {"ст.л.": 10.0, "ч.л.": 3.0},
    "крахмал": {"ст.л.": 12.0, "ч.л.": 4.0},
    "мед": {"ст.л.": 30.0, "ч.л.": 10.0},
    "масло растительный": {"ст.л.": 17.0, "ч.л.": 5.0},
    "масло сливочный": {"ст.л.": 20.0, "ч.л.": 7.0},
    "сметана": {"ст.л.": 25.0, "ч.л.": 10.0},
    "майонез": {"ст.л.": 25.0, "ч.л.": 8.0},
    "молоко": {"стакан": 250.0, "ст.л.": 18.0},
    "вода": {"стакан": 250.0, "ст.л.": 18.0},
    "рис": {"стакан": 230.0},
    "гречка": {"стакан": 210.0},
    "овсянка": {"стакан": 100.0},
}

def normalize_ingredient_name(name: str) -> str:
    """Нормализует имя ингредиента через pymorphy3"""
    words = re.sub(r'[^\w\s]', '', name.lower().replace('ё', 'е')).split()
    return ' '.join(morph.parse(word)[0].normal_form for word in words if word)


def extract_base_ingredient(normalized_name: str) -> str:
    """
    Извлекает базовый ингредиент из составного названия.
    'яйцо вареный' → 'яйцо'
    'молоко топленый' → 'молоко'
    """
    words = normalized_name.split()
    if len(words) > 1:
        return words[0]  # Первое слово - обычно базовый ингредиент
    return normalized_name


def normalize_unit(unit: Optional[str]) -> str:
    """Нормализует единицу измерения"""
    if not unit:
        return 'г'
    return unit.lower().strip()


def is_piece_unit(unit: str) -> bool:
    """Проверяет, является ли единица измерения штуками"""
    piece_units = ('шт.', 'шт', 'штука', 'штуки', 'штук', 'шт ')
    return unit in piece_units


def is_weight_unit(unit: str) -> bool:
    """Проверяет, является ли единица измерения весом"""
    weight_units = ('г', 'гр', 'грамм', 'граммов', 'кг', 'килограмм')
    return unit in weight_units


def is_volume_unit(unit: str) -> bool:
    """Проверяет, является ли единица измерения объёмом"""
    volume_units = ('мл', 'миллилитр', 'л', 'литр', 'литров')
    return unit in volume_units


def convert_to_grams(value: Optional[str], unit: Optional[str], ingredient_name: str) -> float:
    """
    Конвертация в граммы с ПРАВИЛЬНОЙ проверкой единицы измерения.

    Логика:
    1. Если unit уже граммы/мл - возвращаем как есть
    2. Если unit кг/л - умножаем на 1000
    3. Если unit штуки - используем APPROXIMATE_UNITS
    4. Если unit ложки/стаканы - используем UNIT_CONVERSIONS или INGREDIENT_CONVERSIONS
    """
    if not value:
        return 0.0

    # Извлекаем число из value
    try:
        # Поддержка дробей типа "1/2"
        if '/' in value:
            parts = value.split('/')
            quantity = float(parts[0]) / float(parts[1])
        else:
            numbers = re.findall(r'\d+\.?\d*', value)
            if not numbers:
                return 0.0
            quantity = float(numbers[0])
    except (ValueError, IndexError, ZeroDivisionError):
        return 0.0

    unit_norm = normalize_unit(unit)
    normalized_ing = normalize_ingredient_name(ingredient_name)
    base_ing = extract_base_ingredient(normalized_ing)

    # 1. ГРАММЫ - возвращаем как есть
    if unit_norm in ('г', 'гр', 'грамм', 'граммов'):
        return quantity

    # 2. МИЛЛИЛИТРЫ - возвращаем как есть (для жидкостей 1мл ≈ 1г)
    if unit_norm in ('мл', 'миллилитр', 'миллилитров'):
        return quantity

    # 3. КИЛОГРАММЫ - умножаем на 1000
    if unit_norm in ('кг', 'килограмм', 'килограммов'):
        return quantity * 1000.0

    # 4. ЛИТРЫ - умножаем на 1000
    if unit_norm in ('л', 'литр', 'литров'):
        return quantity * 1000.0

    # 5. ШТУКИ - используем APPROXIMATE_UNITS
    if is_piece_unit(unit_norm):
        # Сначала пробуем полное normalized_name
        if normalized_ing in APPROXIMATE_UNITS:
            return quantity * APPROXIMATE_UNITS[normalized_ing]

        # Потом пробуем базовый ингредиент
        if base_ing in APPROXIMATE_UNITS:
            return quantity * APPROXIMATE_UNITS[base_ing]

        # Fallback для неизвестных штучных продуктов: 1 шт = 100г
        print(f"  [WARN] Unknown piece unit for '{ingredient_name}', using 100g default")
        return quantity * 100.0

    # 6. ЛОЖКИ, СТАКАНЫ - используем конверсии
    # Сначала проверяем ингредиент-специфичные
    if normalized_ing in INGREDIENT_CONVERSIONS:
        ing_conv = INGREDIENT_CONVERSIONS[normalized_ing]
        if unit_norm in ing_conv:
            return quantity * ing_conv[unit_norm]

    if base_ing in INGREDIENT_CONVERSIONS:
        ing_conv = INGREDIENT_CONVERSIONS[base_ing]
        if unit_norm in ing_conv:
            return quantity * ing_conv[unit_norm]

    # Потом общие конверсии
    if unit_norm in UNIT_CONVERSIONS:
        return quantity * UNIT_CONVERSIONS[unit_norm]

    # 7. ЩЕПОТКА и подобные
    if 'щепот' in unit_norm:
        return quantity * 0.3

    # 8. Fallback: считаем что это граммы (с предупреждением)
    print(f"  [WARN] Unknown unit '{unit}' for '{ingredient_name}', treating as grams")
    return quantity


def extract_cooktime_minutes(cooktime_str: Optional[str]) -> int:
    if not cooktime_str:
        return 999
    numbers = re.findall(r'\d+', cooktime_str)
    if not numbers:
        return 999
    minutes = int(numbers[0])
    if 'час' in cooktime_str.lower():
        minutes *= 60
    return minutes


def should_skip_recipe(recipe_data: dict) -> Tuple[bool, str]:
    cooktime = extract_cooktime_minutes(recipe_data.get('cooktime'))
    if cooktime > 30:
        return True, f"cooktime={cooktime}min (>30)"
    instruction_text = ' '.join(step.get('text', '').lower() for step in recipe_data.get('instruction', []))
    if re.search(SLOW_COOKING_VERBS, instruction_text):
        return True, "slow cooking verbs found"
    return False, ""


def calculate_recipe_priority(recipe_data: dict) -> float:
    title = recipe_data.get('title', '').lower()
    tags = ' '.join(tag.get('name', '').lower() for tag in recipe_data.get('tags', []))
    keyword_bonus = 100 if re.search(PREFERRED_KEYWORDS, title + ' ' + tags) else 0
    cooktime_score = 100 - extract_cooktime_minutes(recipe_data.get('cooktime'))
    instruction_length = sum(len(step.get('text', '')) for step in recipe_data.get('instruction', []))
    instruction_score = max(0, 100 - instruction_length / 100)
    return keyword_bonus + cooktime_score + instruction_score


def get_or_create_ingredient_uri(conn: sqlite3.Connection, normalized_name: str) -> int:
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM ingredient_uris WHERE normalized_name = ?", (normalized_name,))
    row = cursor.fetchone()
    if row:
        return row[0]
    cursor.execute("""
        INSERT INTO ingredient_uris (normalized_name, foodon_uri) VALUES (?, 'не найдено')
        RETURNING id
    """, (normalized_name,))
    return cursor.fetchone()[0]


def parse_ingredients(recipe_data: dict, recipe_id: str, conn: sqlite3.Connection) -> None:
    cursor = conn.cursor()
    ing_dict = {}

    for ing_group in recipe_data.get('ingredients', []):
        for ing in ing_group.get('list', []):
            name = ing.get('name', '').strip()
            if not name or len(name) < 3 or ing.get('amount') == 'по вкусу':
                continue

            normalized_name = normalize_ingredient_name(name)
            unit = ing.get('type')
            original_value = ing.get('value')

            quantity_grams = convert_to_grams(original_value, unit, name)
            if quantity_grams == 0:
                continue

            if normalized_name in ing_dict:
                ing_dict[normalized_name]['quantity_grams'] += quantity_grams
            else:
                ing_dict[normalized_name] = {
                    'name': name,
                    'quantity_grams': quantity_grams,
                    'unit': unit,
                    'original_value': original_value
                }

    for normalized_name, data in ing_dict.items():
        uri_id = get_or_create_ingredient_uri(conn, normalized_name)
        cursor.execute("""
            INSERT INTO recipe_ingredients (recipe_id, ingredient_uri_id, name, quantity_grams, unit, original_value, normalized_name)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (recipe_id, uri_id, data['name'], data['quantity_grams'], data['unit'], data.get('original_value'), normalized_name))


def insert_recipe(recipe_data: dict, conn: sqlite3.Connection) -> Optional[str]:
    cursor = conn.cursor()
    title = recipe_data.get('title', '').strip()

    cursor.execute("SELECT id FROM recipes WHERE title = ?", (title,))
    if cursor.fetchone():
        print(f"[SKIP] Duplicate title: {title}")
        return None

    recipe_id = str(uuid4())
    steps = json.dumps(recipe_data.get('instruction', []), ensure_ascii=False)

    cursor.execute("""
        INSERT INTO recipes (id, title, category, steps, difficulty, cooktime)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (recipe_id, title, recipe_data.get('category', 'Прочее'), steps, recipe_data.get('difficulty', 'Низкая'), recipe_data.get('cooktime')))

    parse_ingredients(recipe_data, recipe_id, conn)
    conn.commit()
    print(f"[OK] Inserted: {title}")
    return recipe_id


def clear_recipes_tables(conn: sqlite3.Connection):
    """Очищает таблицы рецептов перед повторным импортом"""
    cursor = conn.cursor()
    cursor.execute("DELETE FROM recipe_ingredients")
    cursor.execute("DELETE FROM recipes")
    cursor.execute("DELETE FROM ingredient_uris")
    conn.commit()
    print("[CLEAR] Таблицы recipes, recipe_ingredients, ingredient_uris очищены")


def main():
    if not JSON_DIR.exists():
        print(f"[ERROR] JSON_DIR not found: {JSON_DIR}")
        sys.exit(1)
    if not DB_PATH.exists():
        print(f"[ERROR] DB not found: {DB_PATH}")
        sys.exit(1)

    conn = sqlite3.connect(DB_PATH)

    # Спрашиваем, нужно ли очистить таблицы
    print("Очистить существующие рецепты перед импортом? (y/n): ", end='')
    answer = input().strip().lower()
    if answer == 'y':
        clear_recipes_tables(conn)

    json_files = list(JSON_DIR.glob('*/*.json'))
    print(f"Found {len(json_files)} JSON files")

    recipes_with_priority = []
    for json_file in json_files:
        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            skip, reason = should_skip_recipe(data)
            if skip:
                continue
            priority = calculate_recipe_priority(data)
            recipes_with_priority.append((priority, data))
        except Exception as e:
            print(f"[ERROR] {json_file}: {e}")

    print(f"Passed filter: {len(recipes_with_priority)}")
    recipes_with_priority.sort(key=lambda x: x[0], reverse=True)
    recipes_to_import = recipes_with_priority[:MAX_RECIPES]

    inserted_count = 0
    for _, data in recipes_to_import:
        if insert_recipe(data, conn):
            inserted_count += 1

    conn.close()
    print(f"\n{'='*50}")
    print(f"ГОТОВО! Импортировано рецептов: {inserted_count}")


if __name__ == '__main__':
    main()
