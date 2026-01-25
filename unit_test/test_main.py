"""
DEPRECATED: These tests were written for the old API without authentication.
After the radical SQLAlchemy migration (2025-12-22), these tests are no longer valid.
See tests/ folder for the new integration tests with proper authentication fixtures.
"""
import pytest

# Skip all tests in this file - need proper auth fixtures from tests/conftest.py
pytestmark = pytest.mark.skip(reason="Deprecated: Use tests/ folder with proper authentication fixtures.")

import sys
import os

# Добавляем корневую директорию проекта в sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

@pytest.mark.asyncio
async def test_add_product():
    response = client.post("/inventory/add", json={
        "name": "Молоко",
        "quantity": 1,
        "unit": "л",
        "zone": "холодильник",
        "expiration_date": "2025-12-31"
    })
    if response.status_code != 200:
        print(f"Error: {response.json()}")
    assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.json()}"
    assert response.json() == {"status": "Product added"}

@pytest.mark.asyncio
async def test_add_product_voice():
    response = client.post("/inventory/add/voice", json={
        "voice_input": "добавь 0.5 кг картофель в шкаф до 2025-12-31"
    })
    if response.status_code != 200:
        print(f"Error: {response.json()}")
    assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.json()}"
    assert response.json() == {"status": "Product added"}

@pytest.mark.asyncio
async def test_get_inventory():
    response = client.get("/inventory?group_id=group1")
    if response.status_code != 200:
        print(f"Error: {response.json()}")
    assert response.status_code == 200, f"Expected 200, got {response.status_code}: {response.json()}"
    assert isinstance(response.json(), dict), f"Expected dict, got {type(response.json())}"
@pytest.mark.asyncio
async def test_by_category():
    response = client.get("/recipes/by_category?category=russian&group_id=group1")
    assert response.status_code == 200
    assert isinstance(response.json(), dict)

@pytest.mark.asyncio
async def test_by_zone():
    response = client.get("/inventory/by_zone?zone=холодильник&group_id=group1")
    assert response.status_code == 200
    assert isinstance(response.json(), list)
@pytest.mark.asyncio
async def test_consume_recipe():
    response = client.post("/recipes/recipe1/consume", json={"user_id": "user1"})
    assert response.status_code == 200
    assert response.json() == {"status": "Ingredients consumed"}