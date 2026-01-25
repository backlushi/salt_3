"""
DEPRECATED: These tests were written for the old Redis-based architecture.
After the radical SQLAlchemy migration (2025-12-22), these tests are no longer valid.
See tests/ folder for the new integration tests.
"""
import pytest

# Skip all tests in this file - architecture changed to SQLAlchemy
pytestmark = pytest.mark.skip(reason="Deprecated: Architecture migrated from Redis to SQLAlchemy. Use tests/ instead.")

import json
from datetime import datetime
try:
    from fakeredis import FakeRedis
except ImportError:
    FakeRedis = None  # Not installed

# from core.services.shop_service import ShopService  # Changed
# from core.repositories.shop_repo import ShopRepository  # No longer exists
# from core.models.product import ProductBuffer  # Model changed

@pytest.mark.asyncio
async def test_add_purchase():
    redis_client = FakeRedis(decode_responses=True)
    shop_repo = ShopRepository(redis_host="fake")
    shop_repo.redis_client = redis_client
    shop_service = ShopService(shop_repo)
    products = [{
        "product_id": "prod1",
        "name": "Молоко",
        "normalized_name": "молоко",
        "quantity_grams": 1000.0,
        "state": "unconfirmed",
        "zone": "unknown",
        "timestamp": "2025-06-25T08:20:00",
        "foodon_uri": "http://purl.obolibrary.org/obo/FOODON_00001024"
    }]
    buffers = await shop_service.add_purchase("mock_user", products)
    assert len(buffers) == 1
    assert buffers[0].name == "Молоко"
    product_json = redis_client.hget("buffer:shop", "prod1")
    assert product_json is not None
    stored_product = json.loads(product_json)
    assert stored_product["name"] == "Молоко"
    assert stored_product["foodon_uri"] == "http://purl.obolibrary.org/obo/FOODON_00001024"