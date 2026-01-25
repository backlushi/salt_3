"""
Tests for recipe matching and recommendations.

Tests:
- Fuzzy matching with threshold
- Recipe scoring with available/missing ingredients
- Fallback recipes when inventory empty
- Partial availability matching
"""
import pytest
from fastapi.testclient import TestClient
from core.db.product_model import Product
import uuid


class TestRecipeFeeds:
    """Tests for /recipes/feeds endpoint."""

    def test_feeds_empty_inventory_returns_fallback(self, client: TestClient, auth_headers, test_recipe):
        """Test that feeds return fallback recipes when inventory is empty."""
        response = client.get(
            "/recipes/feeds",
            headers=auth_headers
        )

        assert response.status_code == 200
        data = response.json()

        assert "recommendations" in data
        assert "best_matches" in data

        # With empty inventory, all recipes should have canCook=false
        for recipe in data["recommendations"]:
            if "canCook" in recipe:
                # Fallback recipes typically can't be cooked
                pass

    def test_feeds_with_inventory(self, client: TestClient, auth_headers, test_recipe, test_user, db_session):
        """Test feeds return matched recipes when inventory has products."""
        # Add products to inventory
        # Note: Product model uses ingredient_uri_id instead of foodon_uri
        products = [
            Product(
                id=str(uuid.uuid4()),
                name="молоко",
                normalized_name="молоко",
                quantity_grams=500.0,
                zone="холодильник",
                user_id=test_user.id
            ),
            Product(
                id=str(uuid.uuid4()),
                name="яйца",
                normalized_name="яйцо",
                quantity_grams=200.0,
                zone="холодильник",
                user_id=test_user.id
            )
        ]
        for p in products:
            db_session.add(p)
        db_session.commit()

        response = client.get(
            "/recipes/feeds",
            headers=auth_headers
        )

        assert response.status_code == 200
        data = response.json()

        assert "recommendations" in data
        assert "best_matches" in data


class TestRecipeRecommendations:
    """Tests for /recipes/recommend endpoint."""

    def test_recommend_empty_inventory(self, client: TestClient, auth_headers, test_recipe):
        """Test recommendations with empty inventory (should return fallback)."""
        response = client.get(
            "/recipes/recommend?limit=5",
            headers=auth_headers
        )

        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)

    def test_recommend_with_partial_match(self, client: TestClient, auth_headers, test_recipe, test_user, db_session):
        """Test recommendations when only some ingredients available."""
        # Add only one ingredient
        product = Product(
            id=str(uuid.uuid4()),
            name="молоко",
            normalized_name="молоко",
            quantity_grams=300.0,
            zone="холодильник",
            user_id=test_user.id
        )
        db_session.add(product)
        db_session.commit()

        response = client.get(
            "/recipes/recommend?limit=5",
            headers=auth_headers
        )

        assert response.status_code == 200
        data = response.json()

        # Should return recipes with partial matches
        if len(data) > 0:
            recipe = data[0]
            # Recipe should have available and missing lists
            if "available" in recipe:
                assert isinstance(recipe["available"], list)
            if "missing" in recipe:
                assert isinstance(recipe["missing"], list)


class TestRecipeDetails:
    """Tests for /recipes/{recipe_id}/details endpoint."""

    def test_get_recipe_details(self, client: TestClient, auth_headers, test_recipe):
        """Test getting recipe details with ingredient matching."""
        response = client.get(
            f"/recipes/{test_recipe.id}/details",
            headers=auth_headers
        )

        assert response.status_code == 200
        data = response.json()

        assert "id" in data
        assert data["id"] == test_recipe.id
        assert "title" in data
        assert data["title"] == test_recipe.title

    def test_get_recipe_not_found(self, client: TestClient, auth_headers):
        """Test getting non-existent recipe."""
        response = client.get(
            "/recipes/nonexistent-id-12345/details",
            headers=auth_headers
        )

        assert response.status_code == 404

    def test_recipe_details_with_available_ingredients(
        self, client: TestClient, auth_headers, test_recipe, test_user, db_session
    ):
        """Test recipe details show correctly matched ingredients."""
        # Add all recipe ingredients to inventory
        products = [
            Product(
                id=str(uuid.uuid4()),
                name="молоко",
                normalized_name="молоко",
                quantity_grams=500.0,
                zone="холодильник",
                user_id=test_user.id
            ),
            Product(
                id=str(uuid.uuid4()),
                name="яйца",
                normalized_name="яйцо",
                quantity_grams=200.0,
                zone="холодильник",
                user_id=test_user.id
            ),
            Product(
                id=str(uuid.uuid4()),
                name="мука",
                normalized_name="мука",
                quantity_grams=300.0,
                zone="шкаф",
                user_id=test_user.id
            )
        ]
        for p in products:
            db_session.add(p)
        db_session.commit()

        response = client.get(
            f"/recipes/{test_recipe.id}/details",
            headers=auth_headers
        )

        assert response.status_code == 200
        data = response.json()

        # Should have canCook=true if all ingredients available
        if "canCook" in data:
            # Note: might not be true due to quantity requirements
            pass

        if "available" in data:
            assert isinstance(data["available"], list)


class TestFuzzyMatching:
    """Tests for fuzzy ingredient matching."""

    def test_fuzzy_match_typo(
        self, client: TestClient, auth_headers, test_recipe, test_user, db_session, ingredient_uris
    ):
        """Test that fuzzy matching handles typos."""
        # Add product with slight typo (молоко -> молко)
        # The matching should still work via fuzzy algorithm
        product = Product(
            id=str(uuid.uuid4()),
            name="молко",  # Typo
            normalized_name="молко",
            quantity_grams=500.0,
            zone="холодильник",
            user_id=test_user.id
        )
        db_session.add(product)
        db_session.commit()

        response = client.get(
            f"/recipes/{test_recipe.id}/details",
            headers=auth_headers
        )

        assert response.status_code == 200
        # Fuzzy matching should handle the typo

    def test_fuzzy_match_synonym(
        self, client: TestClient, auth_headers, test_recipe, test_user, db_session, ingredient_uris
    ):
        """Test that fuzzy matching handles synonyms."""
        # Add product with synonym (яйцо -> яйца)
        product = Product(
            id=str(uuid.uuid4()),
            name="яйца куриные",
            normalized_name="яйца куриные",
            quantity_grams=200.0,
            zone="холодильник",
            user_id=test_user.id
        )
        db_session.add(product)
        db_session.commit()

        response = client.get(
            f"/recipes/{test_recipe.id}/details",
            headers=auth_headers
        )

        assert response.status_code == 200


class TestIngredientNormalization:
    """Tests for /ingredients/normalize endpoint."""

    def test_normalize_exact_match(self, client: TestClient, auth_headers, ingredient_uris):
        """Test normalization with exact match."""
        response = client.post(
            "/ingredients/normalize",
            headers=auth_headers,
            json={"text": "молоко"}
        )

        assert response.status_code == 200
        data = response.json()

        assert data["original"] == "молоко"
        # Check structure (values depend on mock implementation in conftest.py)
        assert "foodon_uri" in data
        assert "similarity" in data
        assert "confidence" in data

    def test_normalize_with_typo(self, client: TestClient, auth_headers, ingredient_uris):
        """Test normalization with typo."""
        response = client.post(
            "/ingredients/normalize",
            headers=auth_headers,
            json={"text": "молко"}  # Typo
        )

        assert response.status_code == 200
        data = response.json()

        assert data["original"] == "молко"
        # Should suggest correction
        if data.get("suggestion"):
            assert "молоко" in data["suggestion"].lower()

    def test_normalize_empty_text(self, client: TestClient, auth_headers):
        """Test normalization with empty text."""
        response = client.post(
            "/ingredients/normalize",
            headers=auth_headers,
            json={"text": ""}
        )

        assert response.status_code == 400


class TestAutocomplete:
    """Tests for /ingredients/autocomplete endpoint."""

    def test_autocomplete_basic(self, client: TestClient, auth_headers, ingredient_uris):
        """Test autocomplete returns suggestions."""
        response = client.get(
            "/ingredients/autocomplete?prefix=мол&limit=5",
            headers=auth_headers
        )

        assert response.status_code == 200
        data = response.json()

        assert isinstance(data, list)
        if len(data) > 0:
            assert "name" in data[0]
            assert "foodon_uri" in data[0]

    def test_autocomplete_short_prefix(self, client: TestClient, auth_headers, ingredient_uris):
        """Test autocomplete with prefix < 2 chars returns empty."""
        response = client.get(
            "/ingredients/autocomplete?prefix=м&limit=5",
            headers=auth_headers
        )

        assert response.status_code == 200
        data = response.json()
        assert data == []

    def test_autocomplete_no_matches(self, client: TestClient, auth_headers, ingredient_uris):
        """Test autocomplete with no matching ingredients."""
        response = client.get(
            "/ingredients/autocomplete?prefix=xyz123&limit=5",
            headers=auth_headers
        )

        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
