#!/usr/bin/env python3
"""
Парсер рецептов из JSON: фильтрует быстрые (<=30 мин, без медленных глаголов), приоритизирует десерты/салаты, нормализует, дедуплицирует ингредиенты, добавляет в БД с канонической таблицей.
Лимит: 500 рецептов.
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
from core.oldtools.const import APPROXIMATE_UNITS, UNIT_CONVERSIONS, INGREDIENT_CONVERSIONS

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

def normalize_ingredient_name(name: str) -> str:
    words = re.sub(r'[^\w\s]', '', name.lower().replace('ё', 'е')).split()
    return ' '.join(morph.parse(word)[0].normal_form for word in words if word)

def convert_to_grams(value: Optional[str], unit: Optional[str], ingredient_name: str) -> float:
    normalized_ing = normalize_ingredient_name(ingredient_name)
    if not value:
        return 0.0
    try:
        quantity = float(re.findall(r'\d+\.?\d*', value)[0])
    except (ValueError, IndexError):
        return 0.0
    unit = (unit or 'г').lower()
    if normalized_ing in APPROXIMATE_UNITS:
        return quantity * APPROXIMATE_UNITS[normalized_ing]['quantity_grams']
    if normalized_ing in INGREDIENT_CONVERSIONS and unit in INGREDIENT_CONVERSIONS[normalized_ing]:
        return quantity * INGREDIENT_CONVERSIONS[normalized_ing][unit]
    return quantity * UNIT_CONVERSIONS.get(unit, 1.0)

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
    # Создаём новую (URI поставим потом в foodOn.py)
    cursor.execute("""
        INSERT INTO ingredient_uris (normalized_name, foodon_uri) VALUES (?, 'не найдено')
        RETURNING id
    """, (normalized_name,))
    return cursor.fetchone()[0]

def parse_ingredients(recipe_data: dict, recipe_id: str, conn: sqlite3.Connection) -> None:
    cursor = conn.cursor()
    ing_dict = {}  # Дедупликация: ключ - normalized_name, значение - суммарный quantity_grams
    for ing_group in recipe_data.get('ingredients', []):
        for ing in ing_group.get('list', []):
            name = ing.get('name', '').strip()
            if not name or len(name) < 3 or ing.get('amount') == 'по вкусу':
                continue
            normalized_name = normalize_ingredient_name(name)
            quantity_grams = convert_to_grams(ing.get('value'), ing.get('type'), name)
            if quantity_grams == 0:
                continue
            if normalized_name in ing_dict:
                ing_dict[normalized_name]['quantity_grams'] += quantity_grams
            else:
                ing_dict[normalized_name] = {'name': name, 'quantity_grams': quantity_grams, 'unit': ing.get('type'), 'original_value': ing.get('value')}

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

def main():
    if not JSON_DIR.exists() or not DB_PATH.exists():
        sys.exit(1)
    conn = sqlite3.connect(DB_PATH)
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
    print(f"Inserted: {inserted_count}")

if __name__ == '__main__':
    main()
