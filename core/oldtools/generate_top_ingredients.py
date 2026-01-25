# generate_top_ingredients.py - Generate list of top ingredients for manual synonym addition
import sqlite3
import json

conn = sqlite3.connect('kitchen.db')
cursor = conn.cursor()

# Get ingredient usage frequency
cursor.execute("""
    SELECT normalized_name, foodon_uri, COUNT(*) as usage_count
    FROM (
        SELECT normalized_name, foodon_uri FROM recipe_ingredients
        UNION ALL
        SELECT normalized_name, foodon_uri FROM products
    )
    GROUP BY normalized_name
    ORDER BY usage_count DESC
    LIMIT 50
""")

top_ingredients = cursor.fetchall()

print("=" * 80)
print("TOP 50 INGREDIENTS BY USAGE FREQUENCY")
print("=" * 80)

# Create template for manual editing
synonym_template = []

for idx, (name, uri, count) in enumerate(top_ingredients, 1):
    print(f"{idx:2d}. {name:30s} (URI: {uri[:30]:30s}, used {count} times)")

    # Create template entry
    synonym_template.append({
        "name": name,
        "foodon_uri": uri,
        "synonyms": [],  # MANUAL: Add synonyms here
        "foodon_label": "",
        "foodon_label_ru": name,
        "usage_count": count
    })

# Save template
with open('top_50_ingredients_template.json', 'w', encoding='utf-8') as f:
    json.dump(synonym_template, f, ensure_ascii=False, indent=2)

print("\n" + "=" * 80)
print("[SAVED] top_50_ingredients_template.json")
print("\nNext steps:")
print("1. Edit top_50_ingredients_template.json - add synonyms manually")
print("2. Common synonyms to add:")
print("   молоко: ['milk', 'молочко', 'молоко 3.2%']")
print("   яйца: ['яйцо', 'egg', 'куриное яйцо', 'яичко']")
print("   мука: ['flour', 'мучка', 'пшеничная мука']")
print("   соль: ['salt', 'морская соль', 'поваренная соль']")

conn.close()
