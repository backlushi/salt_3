#!/usr/bin/env python3
"""
Добавление недостающих рецептов в БД

Логика:
1. Находим названия рецептов из CSV, которых нет в БД
2. Ищем эти рецепты в JSON источнике
3. Импортируем с полной конвертацией единиц (как в rebuild_database.py)
4. Обновляем image_url из CSV
"""
import csv
import json
import os
import re
import sqlite3
import sys
from pathlib import Path
from uuid import uuid4

# Fix Windows console encoding
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# ============== PATHS ==============
JSON_DIR = Path(r'C:\Users\info\PycharmProjects\Pythonclaudebash\russian-recipes-parser\storage\recipes')
DB_PATH = Path(r'C:\Users\info\PycharmProjects\Pythonclaudebash\attemp\Saltv1\kitchen.db')
CSV_PATH = Path(r'C:\Users\info\PycharmProjects\Pythonclaudebash\attemp\Saltv1\recipes_for_moderation - recipes_for_moderation.csv')

# ============== UNIT CONVERSION (from rebuild_database.py) ==============
PIECE_WEIGHTS = {
    "яйцо": 50.0, "яйцо куриный": 50.0, "яйцо перепелиный": 10.0,
    "яичный желток": 20.0, "яичный белок": 23.0,
    "луковица": 75.0, "лук репчатый": 75.0, "лук": 75.0,
    "головка чеснок": 36.0, "зубчик чеснок": 5.0, "чеснок": 5.0,
    "огурец": 100.0, "помидор": 100.0, "томат": 100.0,
    "морковь": 75.0, "картофель": 100.0, "картошка": 100.0,
    "перец болгарский": 20.0, "кабачок": 200.0, "баклажан": 200.0,
    "редис": 25.0, "редька": 25.0,
    "яблоко": 150.0, "банан": 120.0, "апельсин": 180.0, "лимон": 100.0,
    "авокадо": 200.0, "киви": 75.0, "персик": 150.0, "груша": 150.0,
    "пучок укроп": 20.0, "пучок петрушка": 20.0, "пучок базилик": 5.0,
    "пучок кинза": 20.0, "пучок мята": 10.0,
    "веточка": 1.0, "веточка укроп": 1.0, "веточка петрушка": 1.0,
    "веточка мята": 2.0, "мята": 2.0,
    "куриная грудка": 150.0, "филе курица": 150.0,
    "хлеб": 20.0, "ломтик хлеб": 20.0, "батон": 15.0, "лаваш": 20.0,
}

VOLUME_TO_GRAMS = {
    "стакан": 240.0, "стаканов": 240.0,
    "столовая ложка": 25.0, "ст.л.": 25.0, "ст.л": 25.0,
    "чайная ложка": 8.0, "ч.л.": 8.0, "ч.л": 8.0,
    "щепотка": 1.0, "щепоток": 1.0,
    "банка": 400.0, "банок": 400.0,
    "веточки": 1.0, "веточек": 1.0,
    "ломтик": 20.0, "ломтиков": 20.0, "ломтика": 20.0,
}

DIRECT_UNITS = {"г", "г.", "гр", "гр.", "грамм", "граммов"}
ML_UNITS = {"мл", "мл.", "миллилитр", "миллилитров"}
KG_UNITS = {"кг", "кг.", "килограмм", "килограммов"}
PIECE_UNITS = {"шт", "шт.", "штук", "штуки", "штука"}


def normalize_name(name: str) -> str:
    """Нормализует название ингредиента"""
    name = name.lower().strip()
    name = re.sub(r'\s+', ' ', name)
    return name


def parse_value(value_str: str) -> float:
    """Парсит числовое значение"""
    if not value_str:
        return 0.0
    value_str = str(value_str).replace(',', '.').strip()
    # Handle fractions like "1/2"
    if '/' in value_str:
        parts = value_str.split('/')
        try:
            return float(parts[0]) / float(parts[1])
        except:
            return 0.0
    # Handle ranges like "2-3"
    if '-' in value_str:
        parts = value_str.split('-')
        try:
            return (float(parts[0]) + float(parts[1])) / 2
        except:
            pass
    # Handle "по вкусу"
    if 'вкус' in value_str.lower():
        return 1.0
    # Extract first number
    match = re.search(r'[\d.,]+', value_str)
    if match:
        try:
            return float(match.group().replace(',', '.'))
        except:
            return 0.0
    return 0.0


def convert_to_grams(value_str: str, unit: str, name: str, normalized_name: str) -> tuple:
    """Конвертирует в граммы"""
    value = parse_value(value_str)
    unit_lower = unit.lower().strip() if unit else ""

    # Already grams
    if unit_lower in DIRECT_UNITS:
        return value, "прямое значение в граммах"

    # Milliliters (1:1 for water-based)
    if unit_lower in ML_UNITS:
        return value, "мл → г (1:1)"

    # Kilograms
    if unit_lower in KG_UNITS:
        return value * 1000, "кг → г"

    # Pieces
    if unit_lower in PIECE_UNITS or not unit_lower:
        for key, weight in PIECE_WEIGHTS.items():
            if key in normalized_name or normalized_name in key:
                return value * weight, f"шт × {weight}г"
        # Default piece weight
        if value > 0:
            return value * 50.0, "шт × 50г (по умолчанию)"

    # Volume units
    for vol_unit, grams in VOLUME_TO_GRAMS.items():
        if vol_unit in unit_lower:
            return value * grams, f"{vol_unit} × {grams}г"

    # Fallback
    if value > 0:
        return value, "значение без конвертации"
    return 0.0, "не удалось конвертировать"


def get_or_create_uri(conn, normalized_name: str) -> int:
    """Получает или создает URI для ингредиента"""
    cursor = conn.cursor()
    cursor.execute(
        "SELECT id FROM ingredient_uris WHERE normalized_name = ?",
        (normalized_name,)
    )
    row = cursor.fetchone()
    if row:
        return row[0]

    cursor.execute(
        "INSERT INTO ingredient_uris (normalized_name, foodon_uri) VALUES (?, ?)",
        (normalized_name, "не найдено")
    )
    return cursor.lastrowid


def load_csv_data() -> dict:
    """Загружает данные из CSV: title_lower -> {photo_url, excluded}"""
    data = {}
    with open(CSV_PATH, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            title = row.get('Название рецепта', '').strip()
            title_lower = title.lower()
            photo_url = row.get('Новое фото URL (вставь сюда)', '').strip()
            excluded = 'Исключить' in str(row.get('Примечания', ''))

            if title and photo_url and not excluded:
                data[title_lower] = {'photo_url': photo_url, 'title': title}
    return data


def get_db_titles(conn) -> set:
    """Получает все названия рецептов из БД"""
    cursor = conn.cursor()
    cursor.execute("SELECT title FROM recipes")
    return set(row[0].strip().lower() for row in cursor.fetchall())


def find_recipe_in_json(title_lower: str) -> dict:
    """Ищет рецепт в JSON файлах по названию"""
    for root, dirs, files in os.walk(JSON_DIR):
        for fn in files:
            if fn.endswith('.json'):
                try:
                    with open(os.path.join(root, fn), 'r', encoding='utf-8') as f:
                        recipe = json.load(f)
                        if recipe.get('title', '').strip().lower() == title_lower:
                            return recipe
                except:
                    pass
    return None


def insert_recipe(conn, recipe_data: dict, photo_url: str) -> bool:
    """Вставляет рецепт в БД"""
    cursor = conn.cursor()

    title = recipe_data.get('title', '').strip()
    if not title:
        return False

    recipe_id = str(uuid4())

    # Recipe data
    steps = json.dumps(recipe_data.get('instruction', []), ensure_ascii=False)
    category = recipe_data.get('category', 'Прочее')
    difficulty = recipe_data.get('difficulty', 'Низкая')
    cooktime = recipe_data.get('cooktime')
    tags = json.dumps(recipe_data.get('tags', []), ensure_ascii=False)
    note = recipe_data.get('note')
    is_dessert = ('десерт' in (category or '').lower() or
                  'выпечка' in (category or '').lower())

    # Insert recipe
    cursor.execute("""
        INSERT INTO recipes (id, title, category, steps, difficulty, cooktime, tags, note, image_url, is_dessert)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (recipe_id, title, category, steps, difficulty, cooktime, tags, note, photo_url, is_dessert))

    # Process ingredients
    for ing_group in recipe_data.get('ingredients', []):
        for ing in ing_group.get('list', []):
            name = ing.get('name', '').strip()
            if not name or len(name) < 2:
                continue
            if ing.get('amount') == 'по вкусу' and not ing.get('value'):
                continue

            normalized_name = normalize_name(name)
            original_value = ing.get('value') or ing.get('amount') or ''
            original_unit = ing.get('type') or ''

            quantity_grams, conversion_note = convert_to_grams(
                original_value, original_unit, name, normalized_name
            )

            uri_id = get_or_create_uri(conn, normalized_name)

            cursor.execute("""
                INSERT INTO recipe_ingredients
                (recipe_id, ingredient_uri_id, name, quantity_grams, unit, original_value, normalized_name, conversion_note)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (recipe_id, uri_id, name, quantity_grams, original_unit, original_value, normalized_name, conversion_note))

    return True


def main():
    print("=" * 60)
    print("Добавление недостающих рецептов")
    print("=" * 60)

    # Load data
    csv_data = load_csv_data()
    print(f"\nВ CSV с фото: {len(csv_data)}")

    conn = sqlite3.connect(DB_PATH)
    db_titles = get_db_titles(conn)
    print(f"В БД: {len(db_titles)}")

    # Find missing
    missing_titles = set(csv_data.keys()) - db_titles
    print(f"Отсутствуют: {len(missing_titles)}")

    if not missing_titles:
        print("\nВсе рецепты уже в БД!")
        conn.close()
        return

    # Add missing recipes
    added = 0
    not_found = 0

    print("\nДобавление...")
    for title_lower in missing_titles:
        recipe_data = find_recipe_in_json(title_lower)
        if recipe_data:
            photo_url = csv_data[title_lower]['photo_url']
            if insert_recipe(conn, recipe_data, photo_url):
                added += 1
                if added % 20 == 0:
                    print(f"  Добавлено: {added}...")
        else:
            not_found += 1
            print(f"  [!] Не найден в JSON: {csv_data[title_lower]['title'][:50]}")

    conn.commit()

    # Final stats
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM recipes")
    final_recipes = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM recipe_ingredients")
    final_ingredients = cursor.fetchone()[0]
    conn.close()

    print("\n" + "=" * 60)
    print("РЕЗУЛЬТАТЫ")
    print("=" * 60)
    print(f"Добавлено рецептов: {added}")
    print(f"Не найдено в JSON: {not_found}")
    print(f"\nИтого рецептов: {final_recipes}")
    print(f"Итого ингредиентов: {final_ingredients}")


if __name__ == '__main__':
    main()
