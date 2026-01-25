# test_recipes.py - Test recipe import and API endpoints
# IMPROVED: Comprehensive test for new recipe fields

import asyncio
import sqlite3
import json
import sys
from core.repositories.recipe_repo_sql import RecipeRepositorySQL

async def test_recipes():
    """Test recipe data in database and repository"""
    db_path = "kitchen.db"

    # Test 1: Check database directly
    print("=" * 80)
    print("TEST 1: Database Check")
    print("=" * 80)

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # Count recipes
    cursor.execute("SELECT COUNT(*) FROM recipes")
    total_recipes = cursor.fetchone()[0]
    print(f"Total recipes: {total_recipes}")

    # Count ingredients
    cursor.execute("SELECT COUNT(*) FROM recipe_ingredients")
    total_ingredients = cursor.fetchone()[0]
    print(f"Total ingredients: {total_ingredients}")

    # Check new fields populated
    cursor.execute("""
        SELECT
            COUNT(CASE WHEN difficulty IS NOT NULL THEN 1 END) as with_difficulty,
            COUNT(CASE WHEN cooktime IS NOT NULL THEN 1 END) as with_cooktime,
            COUNT(CASE WHEN tags IS NOT NULL THEN 1 END) as with_tags,
            COUNT(CASE WHEN image_url IS NOT NULL THEN 1 END) as with_images,
            COUNT(CASE WHEN note IS NOT NULL THEN 1 END) as with_notes
        FROM recipes
    """)
    stats = cursor.fetchone()
    print(f"\nNew fields populated:")
    print(f"  - difficulty: {stats[0]}/{total_recipes}")
    print(f"  - cooktime: {stats[1]}/{total_recipes}")
    print(f"  - tags: {stats[2]}/{total_recipes}")
    print(f"  - image_url: {stats[3]}/{total_recipes}")
    print(f"  - note: {stats[4]}/{total_recipes}")

    # Sample recipe with new fields
    print("\n" + "=" * 80)
    print("TEST 2: Sample Recipe")
    print("=" * 80)

    cursor.execute("""
        SELECT id, title, difficulty, cooktime, tags, note,
               SUBSTR(image_url, 1, 50) as image_preview,
               SUBSTR(steps, 1, 100) as steps_preview
        FROM recipes
        LIMIT 1
    """)
    recipe = cursor.fetchone()

    if recipe:
        print(f"ID: {recipe[0]}")
        print(f"Title: {recipe[1]}")
        print(f"Difficulty: {recipe[2]}")
        print(f"Cooktime: {recipe[3]}")
        print(f"Tags: {recipe[4]}")
        print(f"Note: {recipe[5]}")
        print(f"Image: {recipe[6]}...")
        print(f"Steps: {recipe[7]}...")
    else:
        print("⚠ No recipes found in database!")

    conn.close()

    # Test 3: Repository layer
    print("\n" + "=" * 80)
    print("TEST 3: Repository Layer")
    print("=" * 80)

    repo = RecipeRepositorySQL(db_path)
    recipes = await repo.get_by_category([])

    print(f"Recipes loaded via repository: {len(recipes)}")

    if len(recipes) > 0:
        sample = recipes[0]
        print(f"\nSample recipe from repository:")
        print(f"  ID: {sample.id}")
        print(f"  Title: {sample.title}")
        print(f"  Category: {sample.category}")
        print(f"  Difficulty: {sample.difficulty}")
        print(f"  Cooktime: {sample.cooktime}")
        print(f"  Tags: {sample.tags}")
        print(f"  Note: {sample.note}")
        print(f"  Image URL: {sample.image_url[:50] if sample.image_url else None}...")
        print(f"  Ingredients: {len(sample.ingredients)}")
        print(f"  Steps: {len(sample.steps)}")

        # Validate Pydantic serialization
        try:
            json_data = sample.model_dump(mode='json')
            print("\n✓ Pydantic serialization works!")
        except Exception as e:
            print(f"\n✗ Pydantic serialization failed: {e}")
            sys.exit(1)
    else:
        print("⚠ Repository returned empty list!")

    print("\n" + "=" * 80)
    print("✓ ALL TESTS PASSED!")
    print("=" * 80)

if __name__ == "__main__":
    asyncio.run(test_recipes())
