"""
Extract recipes from DB -> JSON for manual meal_type tagging.
Then import back to update DB.

Usage:
  python extract_recipes_meal_type.py extract   # -> recipes_meal_type.json
  python extract_recipes_meal_type.py import     # <- recipes_meal_type.json -> DB
"""

import json
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sqlalchemy import select, update
from core.db.database import SessionLocal
from core.db.recipe_model import Recipe


def extract_recipes_to_json(output_file='recipes_meal_type.json'):
    """Extract all recipe id + title to JSON with empty meal_type."""
    db = SessionLocal()
    try:
        recipes = db.execute(select(Recipe.id, Recipe.title, Recipe.category, Recipe.is_dessert, Recipe.meal_type)).all()

        data = []
        for r in recipes:
            data.append({
                "id": r.id,
                "title": r.title,
                "category": r.category,
                "is_dessert": r.is_dessert,
                "meal_type": r.meal_type  # Will be None if not yet set
            })

        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=4)

        print(f"Extracted {len(data)} recipes to {output_file}")
        print("Fill meal_type with: breakfast, lunch, dinner, dessert, any")
        print("Then run: python extract_recipes_meal_type.py import")
    finally:
        db.close()


def auto_tag_by_keywords(output_file='recipes_meal_type.json'):
    """
    Auto-tag meal_type by keywords in title/category.
    Run after extract, before manual review.
    """
    with open(output_file, 'r', encoding='utf-8') as f:
        data = json.load(f)

    breakfast_keywords = [
        'каша', 'овсянк', 'блин', 'оладь', 'сырник', 'омлет', 'яичниц',
        'тост', 'бутерброд', 'мюсли', 'гранол', 'завтрак', 'творог',
        'запеканк', 'смузи', 'йогурт'
    ]
    lunch_keywords = [
        'суп', 'борщ', 'щи', 'рассольник', 'солянк', 'бульон', 'харчо',
        'лагман', 'плов', 'гуляш', 'жаркое', 'рагу', 'котлет',
        'тефтел', 'пельмен', 'вареник', 'макарон', 'паста', 'лазань',
        'обед', 'второе'
    ]
    dinner_keywords = [
        'салат', 'закуск', 'лёгк', 'легк', 'ужин', 'сэндвич',
        'ролл', 'тарталетк', 'канапе', 'брускетт'
    ]
    dessert_keywords = [
        'торт', 'пирог', 'печень', 'кекс', 'маффин', 'десерт',
        'мороженое', 'желе', 'пудинг', 'крем', 'шоколад', 'конфет',
        'пирожн', 'булочк', 'рулет', 'чизкейк', 'тирамису',
        'панна', 'суфле', 'безе', 'меренг', 'варень', 'джем',
        'коктейл', 'напиток', 'компот', 'морс', 'сладк'
    ]

    tagged = 0
    for item in data:
        if item['meal_type']:
            continue  # Already tagged

        title_lower = item['title'].lower()
        category_lower = (item.get('category') or '').lower()
        combined = title_lower + ' ' + category_lower

        # Check is_dessert flag first
        if item.get('is_dessert'):
            item['meal_type'] = 'dessert'
            tagged += 1
            continue

        # Check keywords
        matched = False
        for kw in dessert_keywords:
            if kw in combined:
                item['meal_type'] = 'dessert'
                tagged += 1
                matched = True
                break
        if matched:
            continue

        for kw in breakfast_keywords:
            if kw in combined:
                item['meal_type'] = 'breakfast'
                tagged += 1
                matched = True
                break
        if matched:
            continue

        for kw in lunch_keywords:
            if kw in combined:
                item['meal_type'] = 'lunch'
                tagged += 1
                matched = True
                break
        if matched:
            continue

        for kw in dinner_keywords:
            if kw in combined:
                item['meal_type'] = 'dinner'
                tagged += 1
                matched = True
                break

    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

    # Stats
    total = len(data)
    tagged_total = sum(1 for item in data if item['meal_type'])
    untagged = total - tagged_total
    print(f"Auto-tagged {tagged} recipes by keywords")
    print(f"Total: {total}, Tagged: {tagged_total}, Untagged: {untagged}")
    if untagged > 0:
        print(f"\nUntagged recipes (set to 'any' or tag manually):")
        for item in data:
            if not item['meal_type']:
                print(f"  - [{item['id']}] {item['title']} ({item.get('category', '')})")


def import_meal_type(json_file='recipes_meal_type.json'):
    """Import meal_type from JSON back to DB."""
    db = SessionLocal()
    try:
        with open(json_file, 'r', encoding='utf-8') as f:
            data = json.load(f)

        updated = 0
        for item in data:
            meal_type = item.get('meal_type')
            if meal_type:
                db.execute(
                    update(Recipe)
                    .where(Recipe.id == item['id'])
                    .values(meal_type=meal_type)
                )
                updated += 1

        db.commit()
        print(f"Imported meal_type for {updated} recipes")
    finally:
        db.close()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python extract_recipes_meal_type.py extract    # DB -> JSON")
        print("  python extract_recipes_meal_type.py autotag    # Auto-tag by keywords")
        print("  python extract_recipes_meal_type.py import     # JSON -> DB")
        sys.exit(1)

    command = sys.argv[1].lower()
    if command == 'extract':
        extract_recipes_to_json()
    elif command == 'autotag':
        auto_tag_by_keywords()
    elif command == 'import':
        import_meal_type()
    else:
        print(f"Unknown command: {command}")
        print("Use: extract, autotag, or import")
