# test_fuzzy_matching.py - Test fuzzy matching for specific ingredients
import sqlite3
from fuzzywuzzy import fuzz

conn = sqlite3.connect('kitchen.db')
cursor = conn.cursor()

# Get pancake recipe ingredients
cursor.execute("""
    SELECT normalized_name, foodon_uri
    FROM recipe_ingredients
    WHERE recipe_id = '100041'
""")
pancake_ingredients = cursor.fetchall()

# Get user products
cursor.execute("""
    SELECT normalized_name, foodon_uri
    FROM products
    WHERE user_id = 'd0c23f23-5845-4338-af22-19cc4a879fbe'
""")
user_products = cursor.fetchall()

print("=" * 80)
print("FUZZY MATCHING TEST FOR PANCAKES RECIPE")
print("=" * 80)

print("\nRecipe ingredients:")
for ing_name, ing_uri in pancake_ingredients:
    print(f"  - {ing_name} (URI: {ing_uri})")

print("\nUser products:")
for prod_name, prod_uri in user_products:
    print(f"  - {prod_name} (URI: {prod_uri})")

print("\n" + "=" * 80)
print("FUZZY MATCHING RESULTS (threshold: 85%)")
print("=" * 80)

for ing_name, ing_uri in pancake_ingredients:
    print(f"\nLooking for: {ing_name}")
    best_match = None
    best_score = 0

    for prod_name, prod_uri in user_products:
        score = fuzz.ratio(prod_name.lower(), ing_name.lower())
        if score > best_score:
            best_score = score
            best_match = prod_name

        if score >= 85:
            print(f"  [MATCH {score}%] {prod_name}")

    if best_score < 85:
        print(f"  [NO MATCH] Best: {best_match} ({best_score}%)")

conn.close()
