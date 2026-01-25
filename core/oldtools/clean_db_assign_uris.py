# clean_db_assign_uris.py - Clean garbage and assign custom URIs
import sqlite3
import hashlib
import json
from collections import defaultdict

def clean_garbage_chars(conn):
    """Remove or replace UTF-8 garbage characters"""
    print("=" * 80)
    print("STEP 1: CLEANING GARBAGE CHARACTERS")
    print("=" * 80)

    cursor = conn.cursor()

    # Find garbage in products
    cursor.execute("SELECT id, name, normalized_name FROM products WHERE name LIKE '%�%' OR normalized_name LIKE '%�%'")
    garbage_products = cursor.fetchall()

    print(f"\nFound {len(garbage_products)} products with garbage characters")

    for product_id, name, norm_name in garbage_products:
        # Try to fix or delete if too corrupted
        clean_name = name.replace('�', '').strip()
        clean_norm = norm_name.replace('�', '').strip()

        if len(clean_name) < 3:
            print(f"  [DELETE] Too corrupted: {name}")
            cursor.execute("DELETE FROM products WHERE id = ?", (product_id,))
        else:
            print(f"  [FIX] {name} -> {clean_name}")
            cursor.execute(
                "UPDATE products SET name = ?, normalized_name = ? WHERE id = ?",
                (clean_name, clean_norm, product_id)
            )

    # Find garbage in recipe_ingredients
    cursor.execute("SELECT id, name, normalized_name FROM recipe_ingredients WHERE name LIKE '%�%' OR normalized_name LIKE '%�%'")
    garbage_ingredients = cursor.fetchall()

    print(f"\nFound {len(garbage_ingredients)} recipe ingredients with garbage characters")

    for ing_id, name, norm_name in garbage_ingredients:
        clean_name = name.replace('�', '').strip()
        clean_norm = norm_name.replace('�', '').strip()

        if len(clean_name) < 3:
            print(f"  [DELETE] Too corrupted: {name}")
            cursor.execute("DELETE FROM recipe_ingredients WHERE id = ?", (ing_id,))
        else:
            print(f"  [FIX] {name} -> {clean_name}")
            cursor.execute(
                "UPDATE recipe_ingredients SET name = ?, normalized_name = ? WHERE id = ?",
                (clean_name, clean_norm, ing_id)
            )

    conn.commit()
    print(f"\n[OK] Cleaned {len(garbage_products) + len(garbage_ingredients)} records")

def assign_custom_uris(conn):
    """Assign unique custom URIs to all 'не найдено' entries"""
    print("\n" + "=" * 80)
    print("STEP 2: ASSIGNING CUSTOM URIs")
    print("=" * 80)

    cursor = conn.cursor()

    # Strategy: custom_URI = "CUSTOM_" + MD5(normalized_name)[:12]

    # Fix products
    cursor.execute("SELECT id, normalized_name FROM products WHERE foodon_uri = 'не найдено' OR foodon_uri IS NULL")
    products_no_uri = cursor.fetchall()

    print(f"\nFound {len(products_no_uri)} products without URI")

    for product_id, norm_name in products_no_uri:
        custom_uri = f"CUSTOM_{hashlib.md5(norm_name.encode()).hexdigest()[:12].upper()}"
        print(f"  {norm_name} -> {custom_uri}")
        cursor.execute(
            "UPDATE products SET foodon_uri = ? WHERE id = ?",
            (custom_uri, product_id)
        )

    # Fix recipe_ingredients
    cursor.execute("SELECT id, normalized_name FROM recipe_ingredients WHERE foodon_uri = 'не найдено' OR foodon_uri IS NULL")
    ingredients_no_uri = cursor.fetchall()

    print(f"\nFound {len(ingredients_no_uri)} recipe ingredients without URI")

    for ing_id, norm_name in ingredients_no_uri:
        custom_uri = f"CUSTOM_{hashlib.md5(norm_name.encode()).hexdigest()[:12].upper()}"
        print(f"  {norm_name} -> {custom_uri}")
        cursor.execute(
            "UPDATE recipe_ingredients SET foodon_uri = ? WHERE id = ?",
            (custom_uri, ing_id)
        )

    conn.commit()
    print(f"\n[OK] Assigned {len(products_no_uri) + len(ingredients_no_uri)} custom URIs")

def clean_recipe_junk(conn):
    """Clean junk from recipes (0g ingredients, duplicates)"""
    print("\n" + "=" * 80)
    print("STEP 3: CLEANING RECIPE JUNK")
    print("=" * 80)

    cursor = conn.cursor()

    # Delete 0g ingredients
    cursor.execute("DELETE FROM recipe_ingredients WHERE quantity_grams = 0 OR quantity_grams IS NULL")
    deleted_zero = cursor.rowcount
    print(f"\n[DELETE] {deleted_zero} ingredients with 0g or NULL quantity")

    # Delete ingredients with garbage names (too short)
    cursor.execute("DELETE FROM recipe_ingredients WHERE LENGTH(name) < 3")
    deleted_short = cursor.rowcount
    print(f"[DELETE] {deleted_short} ingredients with name < 3 chars")

    conn.commit()
    print(f"\n[OK] Cleaned {deleted_zero + deleted_short} junk ingredients")

def create_expanded_uri_map(conn):
    """Create expanded uri_map with all unique ingredients"""
    print("\n" + "=" * 80)
    print("STEP 4: CREATING EXPANDED URI MAP")
    print("=" * 80)

    cursor = conn.cursor()

    # Get all unique normalized_names with their URIs
    cursor.execute("""
        SELECT DISTINCT normalized_name, foodon_uri
        FROM (
            SELECT normalized_name, foodon_uri FROM products
            UNION
            SELECT normalized_name, foodon_uri FROM recipe_ingredients
        )
        ORDER BY normalized_name
    """)

    all_ingredients = cursor.fetchall()

    # Load existing uri_map
    try:
        with open('ingredient_uri_map.json', 'r', encoding='utf-8') as f:
            uri_map = json.load(f)
    except FileNotFoundError:
        uri_map = {}

    print(f"\nExisting uri_map has {len(uri_map)} entries")
    print(f"Database has {len(all_ingredients)} unique ingredients")

    added = 0
    for norm_name, uri in all_ingredients:
        if norm_name not in uri_map:
            uri_map[norm_name] = {
                "foodon_uri": uri,
                "synonyms": [],
                "foodon_label": "",
                "foodon_label_ru": norm_name
            }
            added += 1

    # Save expanded map
    with open('ingredient_uri_map_expanded.json', 'w', encoding='utf-8') as f:
        json.dump(uri_map, f, ensure_ascii=False, indent=2)

    print(f"\n[OK] Added {added} new entries")
    print(f"[SAVED] ingredient_uri_map_expanded.json ({len(uri_map)} total entries)")

def report_conflicts(conn):
    """Report remaining conflicts"""
    print("\n" + "=" * 80)
    print("STEP 5: CONFLICT REPORT")
    print("=" * 80)

    cursor = conn.cursor()

    # Find same normalized_name with different URIs
    cursor.execute("""
        SELECT normalized_name, COUNT(DISTINCT foodon_uri) as uri_count
        FROM (
            SELECT normalized_name, foodon_uri FROM products
            UNION ALL
            SELECT normalized_name, foodon_uri FROM recipe_ingredients
        )
        GROUP BY normalized_name
        HAVING uri_count > 1
    """)

    conflicts = cursor.fetchall()

    if conflicts:
        print(f"\n[!] Found {len(conflicts)} ingredients with multiple URIs:")
        for name, count in conflicts[:10]:
            print(f"  {name}: {count} different URIs")
        if len(conflicts) > 10:
            print(f"  ... and {len(conflicts) - 10} more")
    else:
        print("\n[OK] No conflicts found!")

if __name__ == "__main__":
    conn = sqlite3.connect('kitchen.db')

    print("COMPREHENSIVE DATABASE CLEANUP AND URI ASSIGNMENT")
    print("=" * 80)

    # Run all steps
    clean_garbage_chars(conn)
    assign_custom_uris(conn)
    clean_recipe_junk(conn)
    create_expanded_uri_map(conn)
    report_conflicts(conn)

    print("\n" + "=" * 80)
    print("[DONE] Database cleaned and URIs assigned!")
    print("=" * 80)
    print("\nNext steps:")
    print("1. Run check_recipe_match.py to verify improvements")
    print("2. Review ingredient_uri_map_expanded.json")
    print("3. Manually add synonyms for top 50 common ingredients")

    conn.close()
