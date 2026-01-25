#!/usr/bin/env python3
"""Анализ данных в kitchen.db для выявления проблем с единицами измерения"""
import sqlite3
import json
from pathlib import Path

DB_PATH = Path(r'C:\Users\info\PycharmProjects\Pythonclaudebash\attemp\Saltv1\kitchen.db')
JSON_DIR = Path(r'C:\Users\info\PycharmProjects\Pythonclaudebash\russian-recipes-parser\storage\recipes')

conn = sqlite3.connect(DB_PATH)
c = conn.cursor()

print("=" * 80)
print("=== РЕЦЕПТЫ С ЯЙЦАМИ В БД ===")
print("=" * 80)
c.execute('''
    SELECT r.title, ri.name, ri.quantity_grams, ri.unit, ri.original_value, ri.normalized_name
    FROM recipe_ingredients ri
    JOIN recipes r ON r.id = ri.recipe_id
    WHERE ri.normalized_name LIKE '%яйц%' OR ri.name LIKE '%яйц%'
    LIMIT 10
''')
for row in c.fetchall():
    title = row[0][:35] if row[0] else "?"
    name = row[1] or "?"
    qty_g = row[2] or 0
    unit = row[3] or "None"
    orig = row[4] or "None"
    norm = row[5] or "?"
    print(f'{title:35} | {name:15} | qty_g={qty_g:8.1f} | unit={unit:6} | orig={orig:6} | norm={norm}')

print("\n" + "=" * 80)
print("=== 5 ПРОИЗВОЛЬНЫХ РЕЦЕПТОВ ИЗ БД ===")
print("=" * 80)
c.execute('''
    SELECT r.id, r.title, ri.name, ri.quantity_grams, ri.unit, ri.original_value, ri.normalized_name
    FROM recipes r
    JOIN recipe_ingredients ri ON r.id = ri.recipe_id
    ORDER BY r.title
    LIMIT 50
''')

prev_title = None
count = 0
current_recipe_id = None
for row in c.fetchall():
    recipe_id, title, name, qty_g, unit, orig, norm = row
    if title != prev_title:
        if count >= 5:
            break
        print(f'\n--- {title} (id: {recipe_id[:8]}...) ---')
        prev_title = title
        current_recipe_id = recipe_id
        count += 1
    unit_str = unit or "None"
    orig_str = orig or "None"
    print(f'  {name:25} | qty_g={qty_g:8.1f} | unit={unit_str:8} | orig={orig_str:8} | norm={norm}')

# Теперь найдём соответствующие оригинальные JSON файлы
print("\n" + "=" * 80)
print("=== СРАВНЕНИЕ С ОРИГИНАЛЬНЫМИ JSON ===")
print("=" * 80)

# Ищем рецепт "Японский чизкейк" (10004.json)
json_file = JSON_DIR / "100" / "10004.json"
if json_file.exists():
    with open(json_file, 'r', encoding='utf-8') as f:
        original = json.load(f)

    print(f"\nОРИГИНАЛ: {original['title']}")
    print("-" * 60)
    for ing_group in original.get('ingredients', []):
        for ing in ing_group.get('list', []):
            name = ing.get('name', '')
            value = ing.get('value', 'N/A')
            type_ = ing.get('type', 'N/A')
            amount = ing.get('amount', '')
            print(f"  {name:25} | value={value:8} | type={type_:8} | amount={amount}")

    # Найдём этот рецепт в БД
    c.execute("SELECT id FROM recipes WHERE title LIKE ?", ('%чизкейк%',))
    db_recipe = c.fetchone()
    if db_recipe:
        print(f"\nВ БД (recipe_id: {db_recipe[0][:8]}...):")
        print("-" * 60)
        c.execute('''
            SELECT name, quantity_grams, unit, original_value, normalized_name
            FROM recipe_ingredients WHERE recipe_id = ?
        ''', (db_recipe[0],))
        for row in c.fetchall():
            print(f"  {row[0]:25} | qty_g={row[1]:8.1f} | unit={row[2] or 'None':8} | orig={row[3] or 'None':8} | norm={row[4]}")

print("\n" + "=" * 80)
print("=== АНАЛИЗ ПРОБЛЕМЫ ===")
print("=" * 80)

# Проверяем, есть ли яйца с некорректным quantity_grams
c.execute('''
    SELECT ri.name, ri.quantity_grams, ri.unit, ri.original_value
    FROM recipe_ingredients ri
    WHERE (ri.normalized_name LIKE '%яйц%' OR ri.name LIKE '%яйц%')
    AND ri.unit = 'шт.'
''')
print("\nЯйца с единицей 'шт.':")
for row in c.fetchall():
    name, qty_g, unit, orig = row
    orig_val = float(orig) if orig and orig.replace('.', '').isdigit() else 0
    expected_grams = orig_val * 50  # 1 яйцо = 50г
    status = "OK" if abs(qty_g - expected_grams) < 1 else f"ОШИБКА! Ожидалось {expected_grams}"
    print(f"  {name:20} | orig={orig:5} | qty_g={qty_g:8.1f} | {status}")

conn.close()
print("\nГотово!")
