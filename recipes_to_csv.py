# recipes_to_csv.py
import sqlite3
import csv

DB_PATH = "kitchen.db"  # В Saltv1
CSV_PATH = "recipes_for_moderation.csv"

conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

cursor.execute("SELECT id, title, image_url FROM recipes ORDER BY title")
rows = cursor.fetchall()

with open(CSV_PATH, "w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f)
    writer.writerow(["ID", "Название рецепта", "Текущее фото (не трогай)", "Новое фото URL (вставь сюда)", "Статус (готово/не нашёл)", "Примечания"])
    for row in rows:
        writer.writerow(list(row) + ["", "", ""])  # FIX: list(row) для конкатенации

conn.close()
print(f"Выгружено {len(rows)} рецептов в {CSV_PATH}")
print("Загрузи CSV в Google Sheets!")