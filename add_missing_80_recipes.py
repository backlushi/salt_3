"""
Поиск и добавление 80 недостающих рецептов из JSON в базу данных.
С правильной конверсией единиц измерения.
"""
import sqlite3
import csv
import json
import os
import sys
import uuid
import re
from difflib import SequenceMatcher

if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# Пути
JSON_BASE = r'C:\Users\info\PycharmProjects\Pythonclaudebash\russian-recipes-parser\storage\recipes'
CSV_MISSING = r'C:\Users\info\PycharmProjects\Pythonclaudebash\attemp\Saltv1\recipes_missing_photos.csv'
DB_PATH = r'C:\Users\info\PycharmProjects\Pythonclaudebash\attemp\Saltv1\kitchen.db'

# ============== КОНВЕРСИЯ ЕДИНИЦ (из rebuild_database.py) ==============

PIECE_WEIGHTS = {
    "яйцо": 50.0, "яйцо куриный": 50.0, "яйца": 50.0,
    "луковица": 75.0, "лук репчатый": 75.0,
    "зубчик": 5.0, "чеснок": 5.0,
    "морковь": 80.0, "картофель": 100.0, "картошка": 100.0,
    "огурец": 100.0, "помидор": 120.0, "томат": 120.0,
    "перец болгарский": 150.0, "яблоко": 150.0, "банан": 120.0,
    "лимон": 100.0, "апельсин": 200.0, "авокадо": 200.0,
    "хлеб": 30.0, "ломтик": 30.0,
}

SPOON_UNITS = {
    "ст. л.": 15.0, "ст.л.": 15.0, "столовая ложка": 15.0,
    "ч. л.": 5.0, "ч.л.": 5.0, "чайная ложка": 5.0,
}

VOLUME_TO_GRAMS = {
    "мл": 1.0, "л": 1000.0, "литр": 1000.0,
    "стакан": 250.0, "чашка": 250.0,
}

def normalize_unit(unit_str):
    if not unit_str:
        return ""
    return unit_str.lower().strip().replace(".", "").replace(" ", "")

def parse_value(value_str):
    if not value_str:
        return 0.0
    if isinstance(value_str, (int, float)):
        return float(value_str)

    text = str(value_str).replace(",", ".").strip()

    # "1/2" → 0.5
    if "/" in text:
        parts = text.split("/")
        try:
            return float(parts[0]) / float(parts[1])
        except:
            pass

    # Извлекаем первое число
    match = re.search(r'[\d.]+', text)
    if match:
        try:
            return float(match.group())
        except:
            pass
    return 0.0

def convert_to_grams(value, unit, ingredient_name):
    """Конвертация в граммы с проверкой единицы."""
    quantity = parse_value(value)
    unit_norm = normalize_unit(unit)
    ing_lower = (ingredient_name or "").lower()

    # 1. Уже в граммах
    if unit_norm in ["г", "гр", "грамм"]:
        return quantity
    if unit_norm in ["кг", "килограмм"]:
        return quantity * 1000

    # 2. Объём → граммы
    for vol_unit, multiplier in VOLUME_TO_GRAMS.items():
        if vol_unit in unit_norm:
            return quantity * multiplier

    # 3. Ложки
    for spoon, grams in SPOON_UNITS.items():
        if spoon.replace(".", "").replace(" ", "") in unit_norm:
            return quantity * grams

    # 4. Штуки - ищем в словаре
    if unit_norm in ["шт", "штук", "штука", "штуки", ""]:
        for key, weight in PIECE_WEIGHTS.items():
            if key in ing_lower:
                return quantity * weight
        # Дефолт для штук
        return quantity * 100

    # 5. По вкусу
    if "вкус" in unit_norm:
        return 5.0

    # Fallback
    return quantity if quantity > 0 else 50.0

def normalize_ingredient_name(name):
    """Нормализация названия ингредиента."""
    if not name:
        return ""
    text = name.lower().strip()
    # Убираем скобки и их содержимое
    text = re.sub(r'\([^)]*\)', '', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text

# ============== ЗАГРУЗКА ДАННЫХ ==============

# Читаем 80 недостающих названий и их фото из CSV
missing_recipes = {}
with open(CSV_MISSING, 'r', encoding='utf-8') as f:
    reader = csv.DictReader(f)
    for row in reader:
        title = row['Название из CSV'].strip()
        photo = row.get('Новое фото URL', '').strip()
        missing_recipes[title] = photo

print(f"Ищем {len(missing_recipes)} рецептов...")

# Загружаем ВСЕ JSON рецепты
all_json_recipes = []
for subdir in os.listdir(JSON_BASE):
    subdir_path = os.path.join(JSON_BASE, subdir)
    if os.path.isdir(subdir_path):
        for filename in os.listdir(subdir_path):
            if filename.endswith('.json'):
                filepath = os.path.join(subdir_path, filename)
                try:
                    with open(filepath, 'r', encoding='utf-8') as f:
                        recipe = json.load(f)
                        recipe['_source_file'] = filepath
                        all_json_recipes.append(recipe)
                except Exception as e:
                    pass

print(f"Загружено {len(all_json_recipes)} рецептов из JSON")

# ============== ПОИСК СОВПАДЕНИЙ ==============

found_recipes = []

for missing_title, photo_url in missing_recipes.items():
    best_match = None
    best_score = 0

    for recipe in all_json_recipes:
        json_title = recipe.get('title', '')
        score = SequenceMatcher(None, missing_title.lower(), json_title.lower()).ratio()
        if score > best_score:
            best_score = score
            best_match = recipe

    if best_score >= 0.70:  # 70% совпадение
        found_recipes.append({
            'csv_title': missing_title,
            'json_recipe': best_match,
            'score': best_score,
            'photo_url': photo_url
        })

print(f"Найдено совпадений: {len(found_recipes)}")

# ============== ДОБАВЛЕНИЕ В БАЗУ ==============

conn = sqlite3.connect(DB_PATH)
c = conn.cursor()

added_count = 0
skipped_count = 0

for item in found_recipes:
    recipe = item['json_recipe']
    photo = item['photo_url']

    title = recipe.get('title', '')

    # Проверяем нет ли уже такого рецепта
    c.execute("SELECT id FROM recipes WHERE title = ?", (title,))
    if c.fetchone():
        skipped_count += 1
        continue

    # Генерируем ID
    recipe_id = str(uuid.uuid4())

    # Категория
    category = recipe.get('category', '') or recipe.get('categories', [''])[0] if isinstance(recipe.get('categories'), list) else ''
    if isinstance(category, list):
        category = category[0] if category else ''

    # Шаги
    steps_raw = recipe.get('steps', []) or recipe.get('instructions', [])
    steps_json = json.dumps(steps_raw, ensure_ascii=False)

    # Фото - из CSV или из JSON
    image_url = photo or recipe.get('poster', '') or recipe.get('image', '')

    # Вставляем рецепт
    c.execute("""
        INSERT INTO recipes (id, title, category, steps, image_url, difficulty)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (recipe_id, title, category, steps_json, image_url, recipe.get('difficulty', '')))

    # Ингредиенты
    ingredients = recipe.get('ingredients', [])
    for ing in ingredients:
        if isinstance(ing, dict):
            name = ing.get('name', '') or ing.get('title', '')
            value = ing.get('value', '') or ing.get('amount', '') or ing.get('quantity', '')
            unit = ing.get('unit', '') or ing.get('measure', '')
        elif isinstance(ing, str):
            name = ing
            value = ""
            unit = ""
        else:
            continue

        if not name:
            continue

        normalized = normalize_ingredient_name(name)
        quantity_grams = convert_to_grams(value, unit, normalized)

        c.execute("""
            INSERT INTO recipe_ingredients
            (recipe_id, name, normalized_name, quantity_grams, unit, original_value)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (recipe_id, name, normalized, quantity_grams, unit, str(value)))

    added_count += 1
    print(f"[+] {title[:50]}")

conn.commit()

# Итоговая статистика
c.execute("SELECT COUNT(*) FROM recipes")
total = c.fetchone()[0]

print(f"\n{'='*60}")
print(f"РЕЗУЛЬТАТ")
print(f"{'='*60}")
print(f"Добавлено рецептов: {added_count}")
print(f"Пропущено (уже есть): {skipped_count}")
print(f"Не найдено в JSON: {len(missing_recipes) - len(found_recipes)}")
print(f"\nВСЕГО рецептов в БД: {total}")

conn.close()
print("\nГОТОВО!")
