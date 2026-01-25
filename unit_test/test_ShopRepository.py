"""
DEPRECATED: These tests were written for the old Redis-based architecture.
After the radical SQLAlchemy migration (2025-12-22), these tests are no longer valid.
See tests/ folder for the new integration tests.
"""
import pytest

# Skip all tests in this file - architecture changed to SQLAlchemy
pytestmark = pytest.mark.skip(reason="Deprecated: Architecture migrated from Redis to SQLAlchemy. Use tests/ instead.")

import json
try:
    from fakeredis import FakeRedis
except ImportError:
    FakeRedis = None  # Not installed

# from core.repositories.shop_repo import ShopRepository  # No longer exists
# from core.models.product import ProductBuffer  # Model changed

@pytest.mark.asyncio
async def test_shop_repo_add_to_buffer():
    redis_client = FakeRedis(decode_responses=True)
    repo = ShopRepository(redis_host="fake", buffer_key="buffer:shop")
    repo.redis_client = redis_client
    buffer = ProductBuffer(
        product_id="prod1",
        name="Молоко",
        normalized_name="молоко",
        quantity_grams=1000.0,
        state="unconfirmed",
        zone="unknown",
        timestamp="2025-06-25T08:20:00",
        foodon_uri="http://purl.obolibrary.org/obo/FOODON_00001024"
    )
    await repo.add_to_buffer(buffer)
    unconfirmed = await repo.get_unconfirmed("user1")
    assert len(unconfirmed) == 1
    assert unconfirmed[0].name == "Молоко"
    assert redis_client.hget("buffer:shop", "prod1") == json.dumps(buffer.model_dump(), ensure_ascii=False)