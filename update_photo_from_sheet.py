# update_photos_from_sheet.py
import pandas as pd
import sqlite3

CSV_PATH = "moderated_recipes.csv"  # Экспорт Sheet
DB_PATH = "kitchen.db"

df = pd.read_csv(CSV_PATH)
approved = df[df['Статус (готово/не нашёл)'] == 'готово']

conn = sqlite3.connect(DB_PATH)
updated = 0
for _, row in approved.iterrows():
    if pd.notna(row['Новое фото URL (вставь сюда)']):
        conn.execute("UPDATE recipes SET image_url = ? WHERE id = ?", (row['Новое фото URL (вставь сюда)'], row['ID']))
        updated += 1

conn.commit()
conn.close()
print(f"Обновлено {updated} фото!")