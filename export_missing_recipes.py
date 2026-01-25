"""
Экспорт 80 ненайденных рецептов в CSV и перенос в отдельную таблицу.
"""
import sqlite3
import csv
import sys

if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

CSV_INPUT = r'C:\Users\info\Downloads\recipes_for_moderation - recipes_for_moderation.csv'
DB_PATH = r'C:\Users\info\PycharmProjects\Pythonclaudebash\attemp\Saltv1\kitchen.db'
CSV_OUTPUT = r'C:\Users\info\PycharmProjects\Pythonclaudebash\attemp\Saltv1\recipes_missing_photos.csv'

conn = sqlite3.connect(DB_PATH)
c = conn.cursor()

# Собираем названия из CSV которых нет в БД
missing_recipes = []

with open(CSV_INPUT, 'r', encoding='utf-8') as f:
    reader = csv.DictReader(f)
    for row in reader:
        title = row['Название рецепта'].strip()
        notes = row.get('Примечания', '').strip().lower()
        new_photo = row.get('Новое фото URL (вставь сюда)', '').strip()

        # Пропускаем исключённые
        if 'исключить' in notes:
            continue

        # Проверяем есть ли в БД
        c.execute("SELECT id FROM recipes WHERE title = ?", (title,))
        if not c.fetchone() and new_photo:
            # Нет в БД но есть фото в CSV - значит название отличается
            missing_recipes.append({
                'title': title,
                'new_photo': new_photo
            })

print(f"Найдено {len(missing_recipes)} рецептов с фото, которых нет в БД по названию")

# Создаём CSV для модерации
with open(CSV_OUTPUT, 'w', newline='', encoding='utf-8') as f:
    writer = csv.writer(f)
    writer.writerow(["Название из CSV", "Новое фото URL", "Похожее название в БД", "Статус"])

    for rec in missing_recipes:
        # Ищем похожее название в БД (простой LIKE)
        c.execute("SELECT title FROM recipes WHERE title LIKE ? LIMIT 1",
                  (f"%{rec['title'].split()[0]}%",))
        similar = c.fetchone()
        similar_title = similar[0] if similar else ""

        writer.writerow([rec['title'], rec['new_photo'], similar_title, ""])

print(f"Сохранено в {CSV_OUTPUT}")

# Показываем примеры
print("\n=== Примеры ненайденных рецептов ===")
for rec in missing_recipes[:10]:
    print(f"  {rec['title'][:50]}")

conn.close()
