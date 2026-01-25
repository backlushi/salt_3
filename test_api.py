# test_api.py - Test script for Salt Kitchen API with SQLite backend
# FIXED: Comprehensive API testing script

import requests
import json
from datetime import datetime

BASE_URL = "http://127.0.0.1:8000"
TEST_USER = {
    "email": "newuser@example.com",
    "password": "password123"
}

def print_test(name, result):
    """Pretty print test result"""
    status = "[PASS]" if result.get("success") else "[FAIL]"
    print(f"\n{status} | {name}")
    if "data" in result:
        print(f"  Data: {json.dumps(result['data'], indent=2, ensure_ascii=False)[:200]}...")
    if "error" in result:
        print(f"  Error: {result['error']}")

def test_auth():
    """Test authentication endpoints"""
    print("\n" + "="*60)
    print("TESTING: Authentication Endpoints")
    print("="*60)

    # Test 1: Login
    try:
        response = requests.post(
            f"{BASE_URL}/auth/login/json",
            json=TEST_USER,
            timeout=5
        )
        token_data = response.json()
        print_test("Login (/auth/login/json)", {
            "success": response.status_code == 200,
            "data": {
                "user_id": token_data.get("user_id"),
                "token_type": token_data.get("token_type"),
                "has_access_token": "access_token" in token_data,
                "has_refresh_token": "refresh_token" in token_data
            }
        })
        return token_data.get("access_token"), token_data.get("refresh_token"), token_data.get("user_id")
    except Exception as e:
        print_test("Login", {"success": False, "error": str(e)})
        return None, None, None

    # Test 2: Refresh token
    if refresh_token:
        try:
            response = requests.post(
                f"{BASE_URL}/auth/refresh",
                json={"refresh_token": refresh_token},
                timeout=5
            )
            refresh_data = response.json()
            print_test("Refresh Token (/auth/refresh)", {
                "success": response.status_code == 200,
                "data": {"has_new_access_token": "access_token" in refresh_data}
            })
        except Exception as e:
            print_test("Refresh Token", {"success": False, "error": str(e)})

def test_inventory(token, user_id):
    """Test inventory endpoints"""
    print("\n" + "="*60)
    print("TESTING: Inventory Endpoints")
    print("="*60)

    headers = {"Authorization": f"Bearer {token}"}

    # Test 1: Get inventory
    try:
        response = requests.get(f"{BASE_URL}/inventory", headers=headers, timeout=5)
        inventory = response.json()
        print_test("Get Inventory (/inventory)", {
            "success": response.status_code == 200,
            "data": {
                "zones": list(inventory.keys()),
                "total_products": sum(len(v) for v in inventory.values())
            }
        })
    except Exception as e:
        print_test("Get Inventory", {"success": False, "error": str(e)})

    # Test 2: Add product
    try:
        new_product = {
            "name": "тестовый продукт",
            "quantity": 500,
            "unit": "г",
            "zone": "холодильник",
            "expiration_date": "2025-12-31"
        }
        response = requests.post(
            f"{BASE_URL}/inventory/add",
            json=new_product,
            headers=headers,
            timeout=5
        )
        print_test("Add Product (/inventory/add)", {
            "success": response.status_code == 200,
            "data": response.json()
        })
    except Exception as e:
        print_test("Add Product", {"success": False, "error": str(e)})

def test_buffer(token, user_id):
    """Test buffer (new_purchases) endpoints"""
    print("\n" + "="*60)
    print("TESTING: Buffer (New Purchases) Endpoints")
    print("="*60)

    headers = {"Authorization": f"Bearer {token}"}

    # Test 1: Get buffer
    try:
        response = requests.get(f"{BASE_URL}/new_purchases/{user_id}", headers=headers, timeout=5)
        buffer = response.json()
        print_test("Get Buffer (/new_purchases/{user_id})", {
            "success": response.status_code == 200,
            "data": {"buffer_count": len(buffer), "items": buffer[:2]}
        })
        return buffer
    except Exception as e:
        print_test("Get Buffer", {"success": False, "error": str(e)})
        return []

def test_recipes(token, user_id):
    """Test recipe endpoints and check available/missing products"""
    print("\n" + "="*60)
    print("TESTING: Recipe Endpoints")
    print("="*60)

    headers = {"Authorization": f"Bearer {token}"}

    # Test 1: Recommend recipes
    try:
        response = requests.get(
            f"{BASE_URL}/recipes/recommend",
            params={"limit": 3},
            headers=headers,
            timeout=5
        )
        recipes = response.json()
        print_test("Recommend Recipes (/recipes/recommend)", {
            "success": response.status_code == 200 and isinstance(recipes, list),
            "data": {
                "recipe_count": len(recipes),
                "first_recipe": recipes[0] if recipes else None
            }
        })

        # Check available/missing for first recipe
        if recipes:
            recipe = recipes[0]
            print(f"\nRecipe Analysis: {recipe.get('title', 'Unknown')}")
            print(f"  [+] Available ingredients: {len(recipe.get('available', []))}")
            print(f"  [-] Missing ingredients: {len(recipe.get('missing', []))}")
            if recipe.get('available'):
                print(f"  Available: {', '.join([ing['name'] for ing in recipe['available'][:3]])}")
            if recipe.get('missing'):
                print(f"  Missing: {', '.join([ing['name'] for ing in recipe['missing'][:3]])}")

        return recipes
    except Exception as e:
        import traceback
        print_test("Recommend Recipes", {"success": False, "error": f"{str(e)}\n{traceback.format_exc()}"})
        return []

    # Test 2: Dish of the day
    try:
        response = requests.get(f"{BASE_URL}/recipes/dish_of_the_day", headers=headers, timeout=5)
        dish = response.json()
        print_test("Dish of the Day (/recipes/dish_of_the_day)", {
            "success": response.status_code == 200,
            "data": {"title": dish.get("title")} if dish else {"message": "No dish available"}
        })
    except Exception as e:
        print_test("Dish of the Day", {"success": False, "error": str(e)})

def test_move_from_buffer(token, user_id, buffer):
    """Test moving product from buffer to inventory"""
    print("\n" + "="*60)
    print("TESTING: Move from Buffer to Inventory")
    print("="*60)

    if not buffer:
        print("[!] Skipping: No products in buffer")
        return

    headers = {"Authorization": f"Bearer {token}"}
    product = buffer[0]

    try:
        response = requests.post(
            f"{BASE_URL}/new_purchases/move_to_inventory",
            json={"product_id": product["id"], "zone": "холодильник"},
            headers=headers,
            timeout=5
        )
        print_test("Move to Inventory (/new_purchases/move_to_inventory)", {
            "success": response.status_code == 200,
            "data": response.json()
        })
    except Exception as e:
        print_test("Move to Inventory", {"success": False, "error": str(e)})

if __name__ == "__main__":
    print("\n" + "="*60)
    print("SALT KITCHEN API TEST SUITE (SQLite Backend)")
    print("="*60)
    print(f"Base URL: {BASE_URL}")
    print(f"Test User: {TEST_USER['email']}")
    print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    # Run tests
    access_token, refresh_token, user_id = test_auth()

    if access_token and user_id:
        test_inventory(access_token, user_id)
        buffer = test_buffer(access_token, user_id)
        test_recipes(access_token, user_id)
        test_move_from_buffer(access_token, user_id, buffer)
    else:
        print("\n[X] Authentication failed, skipping other tests")

    print("\n" + "="*60)
    print(f"[OK] Test suite completed at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*60)
