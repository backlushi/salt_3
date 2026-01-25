import sqlite3
import sys
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

conn = sqlite3.connect(r'C:\Users\info\PycharmProjects\Pythonclaudebash\attemp\Saltv1\kitchen.db')
c = conn.cursor()

print('=== ПРОВЕРКА ФОТО ===')

# Главные фото (poster)
c.execute("SELECT COUNT(*) FROM recipes WHERE image_url IS NOT NULL AND image_url != ''")
with_poster = c.fetchone()[0]

# Фото в шагах
c.execute("SELECT COUNT(*) FROM recipes WHERE steps LIKE '%image%https%'")
with_step_images = c.fetchone()[0]

print(f'Рецептов всего: 500')
print(f'С главным фото (poster): {with_poster}')
print(f'С фото в шагах: {with_step_images}')

# Примеры
print('\n=== ПРИМЕРЫ РЕЦЕПТОВ С ФОТО ===')
c.execute("""
    SELECT title, image_url,
           CASE WHEN steps LIKE '%image%https%' THEN 'Да' ELSE 'Нет' END as has_step_images
    FROM recipes
    WHERE image_url IS NOT NULL AND image_url != ''
    LIMIT 5
""")
for row in c.fetchall():
    print(f'{row[0][:40]:40} | poster={row[1][:40] if row[1] else "None"} | steps_img={row[2]}')

conn.close()
