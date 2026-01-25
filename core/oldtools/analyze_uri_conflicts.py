# analyze_uri_conflicts.py - Analyze FoodOn URI conflicts in database
import sqlite3
import json
from collections import defaultdict

def analyze_conflicts():
    conn = sqlite3.connect('kitchen.db')
    cursor = conn.cursor()

    # Load ingredient_uri_map.json
    with open('ingredient_uri_map.json', 'r', encoding='utf-8') as f:
        uri_map = json.load(f)

    print("=" * 80)
    print("FOODON URI CONFLICT ANALYSIS")
    print("=" * 80)

    # 1. Group all URIs by normalized_name
    name_to_uris = defaultdict(set)

    # From products
    cursor.execute("SELECT DISTINCT normalized_name, foodon_uri FROM products WHERE foodon_uri != 'не найдено'")
    for name, uri in cursor.fetchall():
        name_to_uris[name.lower()].add(uri)

    # From recipe_ingredients
    cursor.execute("SELECT DISTINCT normalized_name, foodon_uri FROM recipe_ingredients WHERE foodon_uri != 'не найдено'")
    for name, uri in cursor.fetchall():
        name_to_uris[name.lower()].add(uri)

    # From uri_map
    for name, data in uri_map.items():
        if data['foodon_uri'] != 'не найдено':
            name_to_uris[name.lower()].add(data['foodon_uri'])

    # 2. Find conflicts (same name, multiple URIs)
    conflicts = {name: uris for name, uris in name_to_uris.items() if len(uris) > 1}

    if conflicts:
        print(f"\n[!] FOUND {len(conflicts)} CONFLICTS (same name, different URIs):\n")
        for name, uris in sorted(conflicts.items()):
            print(f"  {name}:")
            for uri in sorted(uris):
                print(f"    - {uri}")
    else:
        print("\n[OK] No conflicts found!")

    # 3. Find products without URI
    cursor.execute("SELECT COUNT(*) FROM products WHERE foodon_uri = 'не найдено'")
    products_no_uri = cursor.fetchone()[0]

    cursor.execute("SELECT COUNT(*) FROM recipe_ingredients WHERE foodon_uri = 'не найдено'")
    ingredients_no_uri = cursor.fetchone()[0]

    print(f"\nSTATISTICS:")
    print(f"  Products without URI: {products_no_uri}")
    print(f"  Recipe ingredients without URI: {ingredients_no_uri}")
    print(f"  Total unique products in DB: {len(name_to_uris)}")

    # 4. Show usage by source
    print(f"\nURI USAGE BY SOURCE:")

    cursor.execute("SELECT normalized_name, foodon_uri FROM products WHERE foodon_uri != 'не найдено'")
    products = cursor.fetchall()
    print(f"\n  Products ({len(products)} items):")
    for name, uri in sorted(set(products))[:10]:
        print(f"    {name}: {uri}")
    if len(set(products)) > 10:
        print(f"    ... and {len(set(products)) - 10} more")

    cursor.execute("SELECT normalized_name, foodon_uri FROM recipe_ingredients WHERE foodon_uri != 'не найдено'")
    ingredients = cursor.fetchall()
    print(f"\n  Recipe ingredients ({len(set(ingredients))} unique items):")
    for name, uri in sorted(set(ingredients))[:10]:
        print(f"    {name}: {uri}")
    if len(set(ingredients)) > 10:
        print(f"    ... and {len(set(ingredients)) - 10} more")

    print("\n" + "=" * 80)

    # 5. Suggest canonical URIs for conflicts
    if conflicts:
        print("\nSUGGESTED CANONICAL URIs (most common + from uri_map priority):\n")
        suggestions = {}
        for name, uris in sorted(conflicts.items()):
            # Priority: uri_map > recipe_ingredients > products
            canonical = None
            if name in uri_map and uri_map[name]['foodon_uri'] in uris:
                canonical = uri_map[name]['foodon_uri']
                source = "uri_map"
            else:
                # Count usage in recipes (more important than products)
                cursor.execute(
                    "SELECT foodon_uri, COUNT(*) FROM recipe_ingredients WHERE normalized_name = ? AND foodon_uri != 'не найдено' GROUP BY foodon_uri ORDER BY COUNT(*) DESC",
                    (name,)
                )
                recipe_counts = cursor.fetchall()
                if recipe_counts:
                    canonical = recipe_counts[0][0]
                    source = f"recipes ({recipe_counts[0][1]} uses)"
                else:
                    canonical = sorted(uris)[0]  # fallback: first alphabetically
                    source = "fallback"

            suggestions[name] = canonical
            print(f"  {name}: {canonical} (from {source})")

        # Save suggestions to JSON
        with open('uri_canonical_mapping.json', 'w', encoding='utf-8') as f:
            json.dump(suggestions, f, ensure_ascii=False, indent=2)
        print(f"\n[SAVED] uri_canonical_mapping.json")

    conn.close()

if __name__ == "__main__":
    analyze_conflicts()
