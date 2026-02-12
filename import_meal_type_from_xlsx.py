"""
Import meal_type from moderation xlsx (column G) into recipes DB.
Delete recipes marked "исключить" in column F.
Matching by TITLE (column B), not by ID — IDs differ between xlsx and DB.

Mapping:
  завтрак -> breakfast
  обед    -> lunch
  ужин    -> dinner
  десерт  -> dessert
  (пусто) -> NULL (показывается везде как fallback)

Col F = "исключить" -> DELETE recipe from DB.
Обед и ужин взаимозаменяемы на уровне фильтра (recipe_service).

Usage:
  python import_meal_type_from_xlsx.py
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import openpyxl
from sqlalchemy import update, delete
from core.db.database import SessionLocal
from core.db.recipe_model import Recipe, RecipeIngredient

XLSX_PATH = os.path.join(os.path.dirname(__file__), '..', '..', 'Копия recipes_for_moderation.xlsx')

MEAL_TYPE_MAP = {
    'завтрак': 'breakfast',
    'обед': 'lunch',
    'ужин': 'dinner',
    'десерт': 'dessert',
}


def import_from_xlsx():
    # Read xlsx
    wb = openpyxl.load_workbook(XLSX_PATH, read_only=True)
    ws = wb.active

    to_update = []
    to_delete = []

    for row in ws.iter_rows(min_row=2, max_col=7):
        title = row[1].value       # Col B = Название
        f_value = row[5].value     # Col F = Примечания
        g_value = row[6].value     # Col G = тип

        if not title:
            continue

        title = str(title).strip()

        # Проверка на исключение
        if f_value and 'исключ' in str(f_value).strip().lower():
            to_delete.append(title)
            continue

        # Определяем meal_type
        if g_value:
            g_lower = str(g_value).strip().lower()
            meal_type = MEAL_TYPE_MAP.get(g_lower)
        else:
            meal_type = None

        to_update.append({
            'title': title,
            'meal_type': meal_type,
        })

    wb.close()

    # Stats
    print(f"Total from xlsx: {len(to_update) + len(to_delete)}")
    print(f"  To update meal_type: {len(to_update)}")
    print(f"  To DELETE: {len(to_delete)}")

    stats = {}
    for r in to_update:
        key = r['meal_type'] or '(NULL)'
        stats[key] = stats.get(key, 0) + 1
    print("\nmeal_type distribution:")
    for k, v in sorted(stats.items()):
        print(f"  {k}: {v}")

    # Build title -> DB id map
    db = SessionLocal()
    try:
        all_recipes = db.query(Recipe.id, Recipe.title).all()
        # Exact title match map
        title_to_id = {}
        for r in all_recipes:
            title_to_id[r.title.strip()] = r.id

        print(f"\nDB recipes: {len(all_recipes)}")

        # 1. Delete excluded recipes by title match
        deleted = 0
        delete_not_found = 0
        for title in to_delete:
            db_id = title_to_id.get(title)
            if db_id:
                db.execute(delete(RecipeIngredient).where(RecipeIngredient.recipe_id == db_id))
                db.execute(delete(Recipe).where(Recipe.id == db_id))
                deleted += 1
            else:
                delete_not_found += 1

        # 2. Update meal_type by title match
        updated = 0
        not_found = 0
        for r in to_update:
            db_id = title_to_id.get(r['title'])
            if db_id:
                db.execute(
                    update(Recipe)
                    .where(Recipe.id == db_id)
                    .values(meal_type=r['meal_type'])
                )
                updated += 1
            else:
                not_found += 1

        db.commit()
        print(f"\nResults:")
        print(f"  Deleted: {deleted}/{len(to_delete)} (not found: {delete_not_found})")
        print(f"  Updated meal_type: {updated}/{len(to_update)} (not found: {not_found})")

        # Verify
        remaining = db.query(Recipe).count()
        with_meal = db.query(Recipe).filter(Recipe.meal_type.isnot(None)).count()
        without_meal = db.query(Recipe).filter(Recipe.meal_type.is_(None)).count()
        print(f"\nDB after import:")
        print(f"  Total recipes: {remaining}")
        print(f"  With meal_type: {with_meal}")
        print(f"  Without meal_type (NULL): {without_meal}")
    finally:
        db.close()


if __name__ == "__main__":
    import_from_xlsx()
