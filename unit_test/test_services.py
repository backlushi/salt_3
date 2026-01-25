"""
DEPRECATED: These tests were written for the old architecture (Redis/JSON-based).
After the radical SQLAlchemy migration (2025-12-22), these tests are no longer valid.
See tests/ folder for the new integration tests.
"""
import pytest

# Skip all tests in this file - architecture changed radically
pytestmark = pytest.mark.skip(reason="Deprecated: Architecture migrated from Redis/JSON to SQLAlchemy. Use tests/ instead.")

import asyncio
from unittest.mock import AsyncMock, MagicMock
from datetime import datetime
# Old imports - no longer exist after refactoring
# from core.services.order_service import OrderService
from core.services.product_service import ProductService
from core.services.recipe_service import RecipeService
# from core.services.shop_service import ShopService
from core.services.notification_service import NotificationService
# from core.services.sync_service import SyncService
# from core.services.vision_service import VisionService
from core.services.user_service import UserService
# from core.utils.budget import BudgetTracker
# from core.models.order import Order, OrderProduct
from core.models.product import Product
# from core.models.recipe import Recipe, RecipeIngredient
from core.models.user import User

@pytest.fixture(autouse=True)
async def cleanup_vision_tasks():
    loop = asyncio.get_event_loop()
    loop._context = {'testing': True}
    yield
    vision_service = VisionService(AsyncMock())
    await vision_service.cleanup_tasks()

@pytest.mark.asyncio
async def test_order_service_create_order():
    order_repo = AsyncMock()
    retail_api = AsyncMock()
    user_service = AsyncMock()
    user_service.get_by_id.return_value = User(id="user1", email="test@example.com", password_hash="hash", role="adult", group_id="group1")
    order_service = OrderService(order_repo, retail_api, user_service)
    products = [OrderProduct(product_id="prod1", quantity=100.0)]
    order = await order_service.create_order("user1", products)
    assert order.status == "cart"
    order_repo.add.assert_called_once()

@pytest.mark.asyncio
async def test_order_service_child_order():
    order_repo = AsyncMock()
    retail_api = AsyncMock()
    user_service = AsyncMock()
    user_service.get_by_id.return_value = User(id="user1", email="child@example.com", password_hash="hash", role="child", group_id="group1")
    order_service = OrderService(order_repo, retail_api, user_service)
    products = [OrderProduct(product_id="prod1", quantity=100.0)]
    with pytest.raises(PermissionError, match="Child order requires admin approval"):
        await order_service.create_order("user1", products)

@pytest.mark.asyncio
async def test_product_service_confirm_product():
    product_repo = AsyncMock()
    shop_repo = AsyncMock()
    shop_repo.get_unconfirmed.return_value = [ProductBuffer(
        product_id="prod1", name="Молоко", normalized_name="молоко",
        quantity_grams=1000.0, state="unconfirmed", zone="unknown",
        timestamp=datetime.now().isoformat(),
        foodon_uri="http://purl.obolibrary.org/obo/FOODON_00001024"
    )]
    product_service = ProductService(product_repo, shop_repo)
    product_data = {
        "product_id": "prod1", "name": "Молоко", "normalized_name": "молоко",
        "quantity_grams": 1000.0, "zone": "fridge", "foodon_uri": "http://purl.obolibrary.org/obo/FOODON_00001024"
    }
    product = await product_service.confirm_product("user1", product_data, is_adult=True)
    assert product.state == "confirmed"
    product_repo.add.assert_called_once()
    shop_repo.confirm_to_inventory.assert_called_once_with("prod1", product_repo)

@pytest.mark.asyncio
async def test_recipe_service_propose_dishes():
    recipe_repo = AsyncMock()
    user_service = AsyncMock()
    user_service.get_by_id.return_value = User(
        id="user1", email="test@example.com", password_hash="hash", role="adult",
        group_id="group1", preferences={"cuisine": ["russian"], "diet_type": ["meat"]}
    )
    recipe_service = RecipeService(recipe_repo, user_service)
    recipe_service.products = [Product(
        id="prod1", name="Молоко", normalized_name="молоко", quantity_grams=1000.0,
        state="confirmed", last_updated=datetime.now().isoformat(),
        zone="fridge", group_id="group1", nutrition={"diet_type": ["meat"]}
    )]
    recipe_repo.get_by_category.return_value = [Recipe(
        id="recipe1", name="Молочный суп", category="russian",
        ingredients=[RecipeIngredient(
            product_id="prod1", name="Молоко", normalized_name="молоко",
            quantity_grams=1000.0, is_spice=False,
            quantity=1.0, unit="л",
            foodon_uri="http://purl.obolibrary.org/obo/FOODON_00001024"
        )],
        steps=[{"step": "Вскипятить молоко"}],
        source="test_source",
        metadata={"cuisine": ["russian"]}
    )]
    dish = await recipe_service.choose_dish_of_the_day("user1")
    assert dish is not None
    assert dish["product_id"] == "prod1"

def test_notification_service_product_not_recognized():
    notification_service = NotificationService()
    data = {"product_id": "prod1", "user_id": "user1", "zone": "fridge"}
    notification_service._handle_product_not_recognized(data)

@pytest.mark.asyncio
async def test_sync_service():
    product_repo = AsyncMock()
    product_repo.get_by_group.return_value = [Product(
        id="prod1", name="Молоко", normalized_name="молоко", quantity_grams=1000.0,
        state="confirmed", last_updated=datetime.now().isoformat(),
        zone="fridge", group_id="group1"
    )]
    sync_service = SyncService(product_repo)
    products = await sync_service.sync_changes("group1")
    assert len(products) == 1
    assert products[0].name == "Молоко"
    product_repo.get_by_group.assert_called_once_with("group1")

@pytest.mark.asyncio
async def test_vision_service_cashier_frame():
    product_service = AsyncMock()
    product_service.process_camera_event.return_value = ProductBuffer(
        product_id="prod1", name="Молоко", normalized_name="молоко", quantity_grams=1000.0,
        state="unconfirmed", zone="unknown", timestamp=datetime.now().isoformat()
    )
    vision_service = VisionService(product_service)
    buffer = await vision_service.process_cashier_frame("frame.jpg", "prod1", "user1")
    assert buffer.name == "Молоко"
    product_service.process_camera_event.assert_called_once_with("prod1", "unconfirmed", "unknown")
    await vision_service.cleanup_tasks()

@pytest.mark.asyncio
async def test_user_service_get_family_preferences():
    user_repo = AsyncMock()
    user_repo.get_family_preferences.return_value = {
        "cuisine": ["russian"], "diet_type": ["meat"], "brands": ["Домик в деревне"]
    }
    user_service = UserService(user_repo)
    prefs = await user_service.get_family_preferences("group1")
    assert prefs["cuisine"] == ["russian"]
    user_repo.get_family_preferences.assert_called_once_with("group1")

@pytest.mark.asyncio
async def test_budget_tracker():
    retail_api = AsyncMock()
    retail_api.fetch_products.return_value = [Product(
        id="prod1", name="Молоко", normalized_name="молоко", quantity_grams=1000.0,
        price=80.0, state="confirmed", last_updated=datetime.now().isoformat(),
        zone="fridge", group_id="group1"
    )]
    budget_tracker = BudgetTracker(retail_api, monthly_limit=100.0)
    orders = [Order(
        id="order1", user_id="user1", products=[OrderProduct(product_id="prod1", quantity=1000.0)],
        status="ordered", created_at=datetime.now()
    )]
    result = await budget_tracker.track_spending(orders)
    assert result["total_spent"] == 80.0
    assert result["status"] == "green"