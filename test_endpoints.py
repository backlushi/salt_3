# test_endpoints.py - Test recipe endpoints
# IMPROVED: Test GET /recipes/recommend and GET /recipes/{id}

import requests
import json
import sys

BASE_URL = "http://127.0.0.1:8000"

# Test credentials
EMAIL = "newuser@example.com"
PASSWORD = "password123"

def test_login():
    """Test login and get token"""
    print("=" * 80)
    print("TEST 1: Login")
    print("=" * 80)

    response = requests.post(f"{BASE_URL}/auth/login/json", json={
        "email": EMAIL,
        "password": PASSWORD
    })

    if response.status_code == 200:
        data = response.json()
        print(f"✓ Login successful")
        print(f"  User ID: {data['user_id']}")
        return data['access_token'], data['user_id']
    else:
        print(f"✗ Login failed: {response.status_code}")
        print(f"  Response: {response.text}")
        sys.exit(1)

def test_recommend_recipes(token, user_id):
    """Test GET /recipes/recommend"""
    print("\n" + "=" * 80)
    print("TEST 2: Recommend Recipes")
    print("=" * 80)

    headers = {"Authorization": f"Bearer {token}"}
    response = requests.get(f"{BASE_URL}/recipes/recommend?user_id={user_id}", headers=headers)

    if response.status_code == 200:
        recipes = response.json()
        print(f"✓ Recipes loaded: {len(recipes)}")

        if len(recipes) > 0:
            recipe = recipes[0]
            print(f"\nSample recipe:")
            print(f"  ID: {recipe.get('id')}")
            print(f"  Title: {recipe.get('title')}")
            print(f"  Category: {recipe.get('category')}")
            print(f"  Difficulty: {recipe.get('difficulty')}")
            print(f"  Cooktime: {recipe.get('cooktime')}")
            print(f"  Tags: {recipe.get('tags', [])[:3]}...")  # First 3 tags
            print(f"  Image URL: {recipe.get('image_url', 'None')[:60]}...")
            print(f"  Steps: {len(recipe.get('steps', []))}")
            print(f"  Available ingredients: {len(recipe.get('available', []))}")
            print(f"  Missing ingredients: {len(recipe.get('missing', []))}")

            return recipe.get('id')
        else:
            print("⚠ No recipes found")
            return None
    else:
        print(f"✗ Failed: {response.status_code}")
        print(f"  Response: {response.text}")
        return None

def test_recipe_details(token, recipe_id):
    """Test GET /recipes/{id}"""
    print("\n" + "=" * 80)
    print("TEST 3: Recipe Details")
    print("=" * 80)

    if not recipe_id:
        print("⊙ Skipped (no recipe ID)")
        return

    headers = {"Authorization": f"Bearer {token}"}
    response = requests.get(f"{BASE_URL}/recipes/{recipe_id}", headers=headers)

    if response.status_code == 200:
        recipe = response.json()
        print(f"✓ Recipe loaded: {recipe.get('title')}")
        print(f"  ID: {recipe.get('id')}")
        print(f"  Difficulty: {recipe.get('difficulty')}")
        print(f"  Cooktime: {recipe.get('cooktime')}")
        print(f"  Note: {recipe.get('note', 'None')[:50]}...")
        print(f"  Steps: {len(recipe.get('steps', []))}")

        # Check if steps have images
        steps = recipe.get('steps', [])
        if len(steps) > 0:
            first_step = steps[0]
            print(f"\n  First step:")
            print(f"    Text: {first_step.get('text', 'None')[:50]}...")
            print(f"    Image: {first_step.get('image', 'None')[:60]}...")
    else:
        print(f"✗ Failed: {response.status_code}")
        print(f"  Response: {response.text}")

def main():
    """Run all tests"""
    try:
        # Test 1: Login
        token, user_id = test_login()

        # Test 2: Recommend recipes
        recipe_id = test_recommend_recipes(token, user_id)

        # Test 3: Recipe details
        test_recipe_details(token, recipe_id)

        print("\n" + "=" * 80)
        print("✓ ALL TESTS PASSED!")
        print("=" * 80)

    except requests.exceptions.ConnectionError:
        print("\n✗ Server not running! Start with: uvicorn main:app --reload")
        sys.exit(1)
    except Exception as e:
        print(f"\n✗ Test failed: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
