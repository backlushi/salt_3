#!/usr/bin/env python3
"""
Load Test Script - 5 Concurrent Users
=====================================
Simulates 5 users performing full cooking flow simultaneously.
Sends metrics to Firebase Analytics.

Usage:
    python load_test_5users.py

Metrics tracked:
- user_registered, user_logged_in
- products_added, inventory_size
- recipe_selected, cooking_started, cooking_completed
- ingredients_bought, products_consumed
- recipe_rated, favorite_added
- error_occurred
"""

import asyncio
import aiohttp
import json
import time
import random
import hashlib
from datetime import datetime
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
import logging

# Firebase is optional - only import if available
try:
    import firebase_admin
    from firebase_admin import credentials
    FIREBASE_AVAILABLE = True
except ImportError:
    FIREBASE_AVAILABLE = False

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)s | %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger(__name__)

# =============================================================================
# Configuration
# =============================================================================

BASE_URL = "http://localhost:8000"
NUM_USERS = 5

# Test products to add for each user
TEST_PRODUCTS = [
    {"name": "молоко", "quantity_grams": 1000, "unit": "г"},
    {"name": "яйца", "quantity_grams": 300, "unit": "г"},  # ~6 eggs
    {"name": "мука", "quantity_grams": 500, "unit": "г"},
    {"name": "сахар", "quantity_grams": 200, "unit": "г"},
    {"name": "масло сливочное", "quantity_grams": 200, "unit": "г"},
    {"name": "соль", "quantity_grams": 100, "unit": "г"},
    {"name": "овсяные хлопья", "quantity_grams": 300, "unit": "г"},
    {"name": "бананы", "quantity_grams": 500, "unit": "г"},
    {"name": "черника", "quantity_grams": 150, "unit": "г"},
    {"name": "мед", "quantity_grams": 100, "unit": "г"},
]

# =============================================================================
# Metrics Collector (Firebase + Console)
# =============================================================================

@dataclass
class UserMetrics:
    """Metrics for a single user session"""
    user_id: str
    user_email: str

    # Timing
    start_time: float = 0
    end_time: float = 0

    # Counts
    products_added: int = 0
    recipes_viewed: int = 0
    recipes_cooked: int = 0
    ingredients_bought: int = 0
    products_consumed: int = 0
    ratings_given: int = 0
    favorites_added: int = 0
    errors: int = 0

    # Lists
    error_messages: List[str] = field(default_factory=list)
    cooked_recipes: List[str] = field(default_factory=list)

    @property
    def duration_seconds(self) -> float:
        return self.end_time - self.start_time if self.end_time else 0


class MetricsCollector:
    """Collects and reports metrics to Firebase and console"""

    def __init__(self, firebase_enabled: bool = False):
        self.firebase_enabled = firebase_enabled and FIREBASE_AVAILABLE
        self.user_metrics: Dict[str, UserMetrics] = {}
        self.global_start_time = time.time()

        # Try to initialize Firebase
        if self.firebase_enabled:
            try:
                # Look for Firebase credentials
                cred_path = "firebase-credentials.json"
                cred = credentials.Certificate(cred_path)
                firebase_admin.initialize_app(cred)
                logger.info("Firebase initialized successfully")
            except Exception as e:
                logger.warning(f"Firebase init failed: {e}. Metrics will be console-only.")
                self.firebase_enabled = False
        elif firebase_enabled and not FIREBASE_AVAILABLE:
            logger.warning("firebase_admin not installed. Metrics will be console-only.")

    def register_user(self, user_id: str, email: str):
        """Register a new user for tracking"""
        self.user_metrics[user_id] = UserMetrics(
            user_id=user_id,
            user_email=email,
            start_time=time.time()
        )
        self._log_event("user_registered", user_id, {"email": email})

    def log_event(self, user_id: str, event_name: str, params: Dict = None):
        """Log an event for a user"""
        self._log_event(event_name, user_id, params or {})

        # Update local metrics
        metrics = self.user_metrics.get(user_id)
        if metrics:
            if event_name == "product_added":
                metrics.products_added += 1
            elif event_name == "recipe_viewed":
                metrics.recipes_viewed += 1
            elif event_name == "cooking_completed":
                metrics.recipes_cooked += 1
                if params and "recipe_title" in params:
                    metrics.cooked_recipes.append(params["recipe_title"])
            elif event_name == "ingredients_bought":
                metrics.ingredients_bought += params.get("count", 0)
            elif event_name == "products_consumed":
                metrics.products_consumed += params.get("count", 0)
            elif event_name == "recipe_rated":
                metrics.ratings_given += 1
                if params and params.get("rating") == 5:
                    metrics.favorites_added += 1
            elif event_name == "error_occurred":
                metrics.errors += 1
                if params and "message" in params:
                    metrics.error_messages.append(params["message"])

    def _log_event(self, event_name: str, user_id: str, params: Dict):
        """Internal: log event to Firebase and console"""
        # Console output
        params_str = ", ".join(f"{k}={v}" for k, v in params.items()) if params else ""
        logger.info(f"[{user_id[:8]}] {event_name} {params_str}")

        # Firebase Analytics (if enabled)
        if self.firebase_enabled:
            try:
                # Firebase Analytics event logging would go here
                # Note: Server-side Firebase Analytics requires Measurement Protocol
                pass
            except Exception as e:
                logger.debug(f"Firebase log error: {e}")

    def finish_user(self, user_id: str):
        """Mark user session as finished"""
        if user_id in self.user_metrics:
            self.user_metrics[user_id].end_time = time.time()

    def print_summary(self):
        """Print final summary of all metrics"""
        total_duration = time.time() - self.global_start_time

        print("\n" + "=" * 70)
        print("                    LOAD TEST SUMMARY")
        print("=" * 70)
        print(f"Total Duration: {total_duration:.2f}s")
        print(f"Users Tested: {len(self.user_metrics)}")
        print("-" * 70)

        # Per-user summary
        print("\n{:<12} {:>8} {:>8} {:>8} {:>8} {:>8} {:>6}".format(
            "USER", "PRODUCTS", "RECIPES", "COOKED", "BOUGHT", "ERRORS", "TIME"
        ))
        print("-" * 70)

        total_products = 0
        total_cooked = 0
        total_errors = 0

        for user_id, m in self.user_metrics.items():
            print("{:<12} {:>8} {:>8} {:>8} {:>8} {:>8} {:>5.1f}s".format(
                m.user_email.split("@")[0][:12],
                m.products_added,
                m.recipes_viewed,
                m.recipes_cooked,
                m.ingredients_bought,
                m.errors,
                m.duration_seconds
            ))
            total_products += m.products_added
            total_cooked += m.recipes_cooked
            total_errors += m.errors

        print("-" * 70)
        print("{:<12} {:>8} {:>8} {:>8} {:>8} {:>8}".format(
            "TOTAL", total_products, "-", total_cooked, "-", total_errors
        ))

        # Error summary
        all_errors = []
        for m in self.user_metrics.values():
            all_errors.extend(m.error_messages)

        if all_errors:
            print("\n" + "-" * 70)
            print("ERRORS:")
            for err in set(all_errors):
                count = all_errors.count(err)
                print(f"  [{count}x] {err[:60]}")

        print("=" * 70 + "\n")

        # Return summary dict for programmatic use
        return {
            "total_duration": total_duration,
            "users_count": len(self.user_metrics),
            "total_products_added": total_products,
            "total_recipes_cooked": total_cooked,
            "total_errors": total_errors,
            "success_rate": (len(self.user_metrics) - sum(1 for m in self.user_metrics.values() if m.errors > 0)) / len(self.user_metrics) * 100
        }


# =============================================================================
# API Client
# =============================================================================

class APIClient:
    """Async API client for a single user"""

    def __init__(self, session: aiohttp.ClientSession, metrics: MetricsCollector):
        self.session = session
        self.metrics = metrics
        self.token: Optional[str] = None
        self.user_id: Optional[str] = None
        self.email: Optional[str] = None

    async def register(self, email: str, password: str) -> bool:
        """Register a new user, then login to get token"""
        try:
            async with self.session.post(
                f"{BASE_URL}/auth/register",
                json={"email": email, "password": password}
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    self.user_id = data.get("user_id")
                    self.email = email
                    self.metrics.register_user(self.user_id, email)
                    # After registration, login to get token
                    return await self.login(email, password)
                elif resp.status == 400:
                    # User might already exist, try login
                    return await self.login(email, password)
                else:
                    error = await resp.text()
                    logger.error(f"Register failed: {error}")
                    return False
        except Exception as e:
            logger.error(f"Register error: {e}")
            return False

    async def login(self, email: str, password: str) -> bool:
        """Login and get token"""
        try:
            async with self.session.post(
                f"{BASE_URL}/auth/login/json",
                json={"email": email, "password": password}
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    self.token = data.get("access_token")
                    self.user_id = data.get("user_id")
                    self.email = email
                    if self.user_id not in self.metrics.user_metrics:
                        self.metrics.register_user(self.user_id, email)
                    self.metrics.log_event(self.user_id, "user_logged_in")
                    return True
                else:
                    return False
        except Exception as e:
            logger.error(f"Login error: {e}")
            return False

    def _headers(self) -> Dict:
        """Get auth headers"""
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    async def add_product(self, name: str, quantity_grams: float, unit: str = "г") -> bool:
        """Add product to inventory"""
        try:
            async with self.session.post(
                f"{BASE_URL}/inventory/add",
                headers=self._headers(),
                json={
                    "name": name,
                    "quantity": quantity_grams,  # API expects 'quantity' not 'quantity_grams'
                    "unit": unit,
                    "zone": "unassigned"
                }
            ) as resp:
                if resp.status == 200:
                    self.metrics.log_event(self.user_id, "product_added", {
                        "name": name, "quantity": quantity_grams
                    })
                    return True
                else:
                    error = await resp.text()
                    self.metrics.log_event(self.user_id, "error_occurred", {
                        "endpoint": "add_product", "message": error[:100]
                    })
                    return False
        except Exception as e:
            self.metrics.log_event(self.user_id, "error_occurred", {
                "endpoint": "add_product", "message": str(e)
            })
            return False

    async def get_recipe_feeds(self) -> Dict:
        """Get recipe recommendations"""
        try:
            async with self.session.get(
                f"{BASE_URL}/recipes/feeds",
                headers=self._headers()
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    best_matches = data.get("best_matches", [])
                    recommendations = data.get("recommendations", [])
                    self.metrics.log_event(self.user_id, "recipe_feeds_loaded", {
                        "best_matches": len(best_matches),
                        "recommendations": len(recommendations)
                    })
                    return data
                else:
                    return {}
        except Exception as e:
            self.metrics.log_event(self.user_id, "error_occurred", {
                "endpoint": "recipe_feeds", "message": str(e)
            })
            return {}

    async def select_recipe(self, recipe_id: str) -> bool:
        """Select a recipe for cooking"""
        try:
            async with self.session.post(
                f"{BASE_URL}/recipes/{recipe_id}/select",
                headers=self._headers()
            ) as resp:
                if resp.status == 200:
                    self.metrics.log_event(self.user_id, "recipe_selected", {
                        "recipe_id": recipe_id[:8]
                    })
                    return True
                return False
        except Exception as e:
            self.metrics.log_event(self.user_id, "error_occurred", {
                "endpoint": "select_recipe", "message": str(e)
            })
            return False

    async def begin_cook(self, recipe_id: str) -> Dict:
        """Start cooking a recipe"""
        try:
            async with self.session.post(
                f"{BASE_URL}/recipes/{recipe_id}/begin_cook",
                headers=self._headers()
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    status = data.get("status")
                    missing_count = len(data.get("missing", []))
                    self.metrics.log_event(self.user_id, "cooking_started", {
                        "recipe_id": recipe_id[:8],
                        "status": status,
                        "missing_count": missing_count
                    })
                    return data
                else:
                    error = await resp.text()
                    self.metrics.log_event(self.user_id, "error_occurred", {
                        "endpoint": "begin_cook", "message": error[:100]
                    })
                    return {}
        except Exception as e:
            self.metrics.log_event(self.user_id, "error_occurred", {
                "endpoint": "begin_cook", "message": str(e)
            })
            return {}

    async def confirm_buy(self, recipe_id: str, ingredients: List[Dict]) -> bool:
        """Confirm bought ingredients"""
        if not ingredients:
            return True

        try:
            async with self.session.post(
                f"{BASE_URL}/recipes/{recipe_id}/confirm_buy",
                headers=self._headers(),
                json={"bought_ingredients": ingredients}
            ) as resp:
                if resp.status == 200:
                    self.metrics.log_event(self.user_id, "ingredients_bought", {
                        "count": len(ingredients)
                    })
                    return True
                else:
                    error = await resp.text()
                    self.metrics.log_event(self.user_id, "error_occurred", {
                        "endpoint": "confirm_buy", "message": error[:100]
                    })
                    return False
        except Exception as e:
            self.metrics.log_event(self.user_id, "error_occurred", {
                "endpoint": "confirm_buy", "message": str(e)
            })
            return False

    async def confirm_cooked(self, recipe_id: str, recipe_title: str, success: bool = True) -> bool:
        """Confirm cooking completed"""
        try:
            async with self.session.post(
                f"{BASE_URL}/recipes/{recipe_id}/confirm_cooked",
                headers=self._headers(),
                json={"success": success}
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    self.metrics.log_event(self.user_id, "cooking_completed", {
                        "recipe_id": recipe_id[:8],
                        "recipe_title": recipe_title[:20],
                        "success": success
                    })
                    return True
                else:
                    error = await resp.text()
                    self.metrics.log_event(self.user_id, "error_occurred", {
                        "endpoint": "confirm_cooked", "message": error[:100]
                    })
                    return False
        except Exception as e:
            self.metrics.log_event(self.user_id, "error_occurred", {
                "endpoint": "confirm_cooked", "message": str(e)
            })
            return False

    async def rate_recipe(self, recipe_id: str, rating: int) -> bool:
        """Rate a recipe"""
        try:
            async with self.session.post(
                f"{BASE_URL}/recipes/{recipe_id}/rate",
                headers=self._headers(),
                json={"rating": rating}
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    added_to_favorites = data.get("added_to_favorites", False)
                    self.metrics.log_event(self.user_id, "recipe_rated", {
                        "rating": rating,
                        "added_to_favorites": added_to_favorites
                    })
                    return True
                return False
        except Exception as e:
            self.metrics.log_event(self.user_id, "error_occurred", {
                "endpoint": "rate_recipe", "message": str(e)
            })
            return False

    async def get_inventory(self) -> List[Dict]:
        """Get current inventory"""
        try:
            async with self.session.get(
                f"{BASE_URL}/inventory",
                headers=self._headers()
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    # Flatten zones
                    all_products = []
                    for zone, products in data.items():
                        all_products.extend(products)
                    return all_products
                return []
        except Exception as e:
            return []


# =============================================================================
# User Simulation
# =============================================================================

async def simulate_user(user_num: int, metrics: MetricsCollector):
    """Simulate a single user's full cooking journey"""

    email = f"testuser{user_num}@loadtest.com"
    password = "testpass123"

    async with aiohttp.ClientSession() as session:
        client = APIClient(session, metrics)

        # 1. Register or login
        logger.info(f"[User {user_num}] Starting...")

        if not await client.register(email, password):
            if not await client.login(email, password):
                logger.error(f"[User {user_num}] Auth failed")
                return

        # 2. Add products (randomize slightly)
        products_to_add = random.sample(TEST_PRODUCTS, k=min(7, len(TEST_PRODUCTS)))
        for product in products_to_add:
            # Randomize quantity a bit
            qty = product["quantity_grams"] * random.uniform(0.8, 1.5)
            await client.add_product(product["name"], qty, product["unit"])
            await asyncio.sleep(0.1)  # Small delay

        # 3. Get recipe feeds
        feeds = await client.get_recipe_feeds()
        best_matches = feeds.get("best_matches", [])

        if not best_matches:
            logger.warning(f"[User {user_num}] No recipes available")
            metrics.finish_user(client.user_id)
            return

        # 4. Pick a recipe to cook (prefer canCook=true)
        cookable = [r for r in best_matches if r.get("canCook")]
        recipe = cookable[0] if cookable else best_matches[0]
        recipe_id = recipe["id"]
        recipe_title = recipe["title"]

        # 5. Select and begin cooking
        await client.select_recipe(recipe_id)
        cook_data = await client.begin_cook(recipe_id)

        # 6. Handle missing ingredients
        if cook_data.get("status") == "need_fill":
            missing = cook_data.get("missing", [])
            if missing:
                # Simulate buying missing ingredients
                bought = []
                for ing in missing[:3]:  # Buy up to 3
                    bought.append({
                        "name": ing["name"],
                        "normalized_name": ing["normalized_name"],
                        "bought_grams": ing.get("required_grams", 100),
                        "bought_unit": "г",
                        "ingredient_uri_id": ing.get("ingredient_uri_id", 0),
                        "foodon_uri": ing.get("foodon_uri", "")
                    })
                await client.confirm_buy(recipe_id, bought)

        # 7. Confirm cooking completed
        await client.confirm_cooked(recipe_id, recipe_title, success=True)

        # 8. Rate the recipe (random 4-5 stars)
        rating = random.choice([4, 5])
        await client.rate_recipe(recipe_id, rating)

        # 9. Maybe cook another recipe
        if len(best_matches) > 1 and random.random() > 0.5:
            second_recipe = best_matches[1]
            recipe_id2 = second_recipe["id"]
            recipe_title2 = second_recipe["title"]

            await client.select_recipe(recipe_id2)
            cook_data2 = await client.begin_cook(recipe_id2)

            if cook_data2.get("status") == "ready":
                await client.confirm_cooked(recipe_id2, recipe_title2, success=True)
                await client.rate_recipe(recipe_id2, random.choice([3, 4, 5]))

        # 10. Final inventory check
        final_inventory = await client.get_inventory()
        metrics.log_event(client.user_id, "session_completed", {
            "final_inventory_count": len(final_inventory)
        })

        metrics.finish_user(client.user_id)
        logger.info(f"[User {user_num}] Completed successfully")


# =============================================================================
# Main
# =============================================================================

async def run_load_test():
    """Run load test with multiple concurrent users"""

    print("\n" + "=" * 70)
    print("         LOAD TEST - 5 CONCURRENT USERS")
    print("=" * 70)
    print(f"Base URL: {BASE_URL}")
    print(f"Users: {NUM_USERS}")
    print(f"Products per user: ~{len(TEST_PRODUCTS)}")
    print("=" * 70 + "\n")

    # Initialize metrics collector
    # Set firebase_enabled=True if you have firebase-credentials.json
    metrics = MetricsCollector(firebase_enabled=False)

    # Create tasks for all users
    tasks = [
        simulate_user(i + 1, metrics)
        for i in range(NUM_USERS)
    ]

    # Run all users concurrently
    await asyncio.gather(*tasks, return_exceptions=True)

    # Print summary
    summary = metrics.print_summary()

    return summary


if __name__ == "__main__":
    try:
        summary = asyncio.run(run_load_test())

        # Exit with error code if success rate < 80%
        if summary["success_rate"] < 80:
            exit(1)
    except KeyboardInterrupt:
        print("\nTest interrupted by user")
        exit(1)
    except Exception as e:
        logger.error(f"Test failed: {e}")
        exit(1)
