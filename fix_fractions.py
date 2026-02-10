#!/usr/bin/env python3
"""
Исправление дробей в БД

Проблема: HTML-сущности (&frac23;) и Unicode дроби (½) не парсятся
Решение: Заменяем на числа и пересчитываем quantity_grams
"""
import re
import sqlite3
import sys

if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

DB_PATH = 'kitchen.db'

# Mapping of fractions to float values
FRACTION_MAP = {
    '½': 0.5,
    '¼': 0.25,
    '¾': 0.75,
    '⅓': 0.333,
    '⅔': 0.667,
    '⅛': 0.125,
    '⅜': 0.375,
    '⅝': 0.625,
    '⅞': 0.875,
    '&frac12;': 0.5,
    '&frac14;': 0.25,
    '&frac34;': 0.75,
    '&frac13;': 0.333,
    '&frac23;': 0.667,
}

# Unit conversions (same as rebuild_database.py)
PIECE_WEIGHTS = {
    "яйцо": 50.0, "яйцо куриный": 50.0,
    "луковица": 75.0, "лук": 75.0, "лук красный": 75.0,
    "огурец": 100.0, "помидор": 100.0, "томат": 100.0,
    "морковь": 75.0, "картофель": 100.0,
    "яблоко": 150.0, "яблоки": 150.0,
    "банан": 120.0, "апельсин": 180.0, "лимон": 100.0,
    "авокадо": 200.0, "перец болгарский": 20.0,
    "лаваш": 20.0, "лаваш тонкий": 20.0,
    "хлеб": 20.0, "батон": 15.0,
}

VOLUME_TO_GRAMS = {
    "стакан": 240.0, "стакана": 240.0, "стаканов": 240.0,
    "ст.л.": 25.0, "ст.л": 25.0, "столовая ложка": 25.0,
    "ч.л.": 8.0, "ч.л": 8.0, "чайная ложка": 8.0,
    "щепотка": 1.0, "щепоток": 1.0,
    "банка": 400.0, "банок": 400.0,
}


def parse_fraction(value_str: str) -> float:
    """Parse value string with fraction support"""
    if not value_str:
        return 0.0

    value_str = str(value_str).strip()

    # Replace HTML entities and Unicode fractions
    for frac, num in FRACTION_MAP.items():
        if frac in value_str:
            # Handle cases like "1½" = 1.5
            prefix_match = re.match(r'^(\d+)', value_str)
            if prefix_match and frac not in value_str[:len(prefix_match.group(1))]:
                whole = float(prefix_match.group(1))
                return whole + num
            value_str = value_str.replace(frac, str(num))
            break

    # Clean up
    value_str = value_str.replace(',', '.').strip()

    # Handle simple fractions like 1/2
    if '/' in value_str:
        parts = value_str.split('/')
        try:
            return float(parts[0]) / float(parts[1])
        except:
            pass

    # Extract first number
    match = re.search(r'[\d.]+', value_str)
    if match:
        try:
            return float(match.group())
        except:
            pass

    return 0.0


def calculate_grams(value: float, unit: str, name: str) -> float:
    """Calculate grams from value and unit"""
    unit_lower = unit.lower().strip() if unit else ""
    name_lower = name.lower()

    # Direct grams
    if unit_lower in {'г', 'г.', 'гр', 'гр.', 'грамм', 'граммов'}:
        return value

    # Milliliters
    if unit_lower in {'мл', 'мл.', 'миллилитр'}:
        return value

    # Kilograms
    if unit_lower in {'кг', 'кг.', 'килограмм'}:
        return value * 1000

    # Pieces
    if unit_lower in {'шт', 'шт.', 'штук', 'штуки', 'штука'} or not unit_lower:
        for key, weight in PIECE_WEIGHTS.items():
            if key in name_lower:
                return value * weight
        return value * 50.0  # default

    # Volume units
    for vol_unit, grams in VOLUME_TO_GRAMS.items():
        if vol_unit in unit_lower:
            return value * grams

    return value


def main():
    print("=" * 60)
    print("Исправление дробей в БД")
    print("=" * 60)

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    # Find all problematic entries
    cur.execute('''
        SELECT id, name, original_value, unit, quantity_grams
        FROM recipe_ingredients
        WHERE original_value LIKE '%frac%'
           OR original_value LIKE '%½%'
           OR original_value LIKE '%¼%'
           OR original_value LIKE '%¾%'
           OR original_value LIKE '%⅓%'
           OR original_value LIKE '%⅔%'
           OR original_value LIKE '%⅛%'
    ''')

    rows = cur.fetchall()
    print(f"\nНайдено проблемных записей: {len(rows)}")

    fixed = 0
    for row_id, name, orig_val, unit, old_grams in rows:
        value = parse_fraction(orig_val)
        new_grams = calculate_grams(value, unit, name)

        if new_grams != old_grams and new_grams > 0:
            cur.execute(
                "UPDATE recipe_ingredients SET quantity_grams = ? WHERE id = ?",
                (new_grams, row_id)
            )
            fixed += 1
            if fixed <= 10:
                print(f"  {name}: {orig_val} {unit} | {old_grams}г -> {new_grams}г")

    conn.commit()

    print(f"\nИсправлено: {fixed}")

    # Verify
    cur.execute('''
        SELECT name, original_value, unit, quantity_grams
        FROM recipe_ingredients
        WHERE (original_value LIKE '%½%' OR original_value LIKE '%⅔%')
        AND quantity_grams > 0
        LIMIT 5
    ''')

    print("\nПроверка после исправления:")
    for row in cur.fetchall():
        print(f"  {row[0]}: {row[1]} {row[2]} -> {row[3]}г")

    conn.close()
    print("\nГотово!")


if __name__ == '__main__':
    main()
