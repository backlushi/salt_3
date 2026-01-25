"""
Обновление фото рецептов из CSV и удаление исключённых.
Сопоставление по НАЗВАНИЮ рецепта (не по ID).
"""
import sqlite3
import csv
import sys

if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

CSV_PATH = r'C:\Users\info\Downloads\recipes_for_moderation - recipes_for_moderation.csv'
DB_PATH = r'C:\Users\info\PycharmProjects\Pythonclaudebash\attemp\Saltv1\kitchen.db'

conn = sqlite3.connect(DB_PATH)
c = conn.cursor()

# Статистика
excluded_count = 0
photo_updated_count = 0
not_found_count = 0
no_photo_count = 0

excluded_recipes = []
updated_recipes = []
not_found_recipes = []

with open(CSV_PATH, 'r', encoding='utf-8') as f:
    reader = csv.DictReader(f)

    for row in reader:
        title = row['Название рецепта'].strip()
        new_photo = row.get('Новое фото URL (вставь сюда)', '').strip()
        notes = row.get('Примечания', '').strip().lower()

        # 1. Проверяем на исключение
        if 'исключить' in notes:
            # Находим рецепт по названию
            c.execute("SELECT id FROM recipes WHERE title = ?", (title,))
            result = c.fetchone()
            if result:
                recipe_id = result[0]
                c.execute("DELETE FROM recipe_ingredients WHERE recipe_id = ?", (recipe_id,))
                c.execute("DELETE FROM recipes WHERE id = ?", (recipe_id,))
                excluded_count += 1
                excluded_recipes.append(title)
            continue

        # 2. Обновляем фото если есть
        if new_photo:
            c.execute("UPDATE recipes SET image_url = ? WHERE title = ?", (new_photo, title))
            if c.rowcount > 0:
                photo_updated_count += 1
                updated_recipes.append((title, new_photo[:60]))
            else:
                not_found_count += 1
                not_found_recipes.append(title)
        else:
            no_photo_count += 1

conn.commit()

# Итоговая статистика
print("\n" + "="*60)
print("РЕЗУЛЬТАТ ОБНОВЛЕНИЯ")
print("="*60)

c.execute("SELECT COUNT(*) FROM recipes")
remaining = c.fetchone()[0]

c.execute("SELECT COUNT(*) FROM recipes WHERE image_url LIKE 'https://i.ibb.co%'")
ibb_photos = c.fetchone()[0]

print(f"\nИСКЛЮЧЕНО рецептов: {excluded_count}")
print(f"ОБНОВЛЕНО фото: {photo_updated_count}")
print(f"Без нового фото в CSV: {no_photo_count}")
print(f"Не найдено в БД: {not_found_count}")
print(f"\nОСТАЛОСЬ рецептов в БД: {remaining}")
print(f"С новыми фото (ibb.co): {ibb_photos}")

print("\n--- Исключённые рецепты ---")
for title in excluded_recipes[:15]:
    print(f"  - {title}")
if len(excluded_recipes) > 15:
    print(f"  ... и ещё {len(excluded_recipes) - 15}")

print("\n--- Примеры обновлённых фото ---")
for title, photo in updated_recipes[:5]:
    print(f"  {title[:35]:35} → {photo}...")

if not_found_recipes:
    print(f"\n--- Не найдено в БД ({len(not_found_recipes)}) ---")
    for title in not_found_recipes[:10]:
        print(f"  ? {title}")

conn.close()
print("\nГОТОВО!")
