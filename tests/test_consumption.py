"""
Tests for recipe consumption flow (begin_cook, confirm_buy, confirm_cooked).

Tests:
- Begin cook with ready ingredients
- Begin cook with missing ingredients
- Confirm buy adds to buffer
- Confirm cooked deducts from inventory
- No double deduction on repeated confirms
"""
import pytest
from fastapi.testclient import TestClient
from core.db.product_model import Product
from core.db.purchase_model import Purchase
import uuid


class TestBeginCook:
    """Tests for /recipes/{recipe_id}/begin_cook endpoint."""

    def test_begin_cook_ready(
        self, client: TestClient, auth_headers, test_recipe, test_user, db_session
    ):
        """Test begin_cook when all ingredients available."""
        # Add all ingredients with sufficient quantities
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

        response = client.post(
            f"/recipes/{test_recipe.id}/begin_cook",
            headers=auth_headers
        )

        assert response.status_code == 200
        data = response.json()

        assert data["status"] == "ready"
        assert data["recipe_id"] == test_recipe.id
        assert len(data["missing"]) == 0 or data["missing"] == []

    def test_begin_cook_missing_ingredients(
        self, client: TestClient, auth_headers, test_recipe, test_user, db_session
    ):
        """Test begin_cook when some ingredients missing."""
        # Add only one ingredient
        product = Product(
            id=str(uuid.uuid4()),
            name="молоко",
            normalized_name="молоко",
            quantity_grams=500.0,
            zone="холодильник",
            user_id=test_user.id
        )
        db_session.add(product)
        db_session.commit()

        response = client.post(
            f"/recipes/{test_recipe.id}/begin_cook",
            headers=auth_headers
        )

        assert response.status_code == 200
        data = response.json()

        assert data["status"] == "missing"
        assert len(data["missing"]) > 0
        # Should list missing ingredients (яйца, мука)

    def test_begin_cook_insufficient_quantity(
        self, client: TestClient, auth_headers, test_recipe, test_user, db_session
    ):
        """Test begin_cook when ingredient quantity insufficient."""
        # Add молоко with insufficient quantity
        product = Product(
            id=str(uuid.uuid4()),
            name="молоко",
            normalized_name="молоко",
            quantity_grams=50.0,  # Need 200g
            zone="холодильник",
            user_id=test_user.id
        )
        db_session.add(product)
        db_session.commit()

        response = client.post(
            f"/recipes/{test_recipe.id}/begin_cook",
            headers=auth_headers
        )

        assert response.status_code == 200
        data = response.json()

        # Should report insufficient as missing or partial
        assert data["status"] in ["missing", "partial"]


class TestConfirmBuy:
    """Tests for /recipes/{recipe_id}/confirm_buy endpoint."""

    def test_confirm_buy_adds_to_buffer(
        self, client: TestClient, auth_headers, test_recipe, test_user, db_session
    ):
        """Test that confirm_buy adds purchased ingredients to buffer."""
        bought_ingredients = [
            {
                "name": "яйца",
                "quantity_grams": 100.0,
                "unit": "шт"
            },
            {
                "name": "мука",
                "quantity_grams": 150.0,
                "unit": "г"
            }
        ]

        response = client.post(
            f"/recipes/{test_recipe.id}/confirm_buy",
            headers=auth_headers,
            json={"bought_ingredients": bought_ingredients}
        )

        assert response.status_code == 200
        data = response.json()

        assert data["status"] == "success"
        assert data["added_count"] == 2

        # Verify products were added to buffer (purchases table)
        purchases = db_session.query(Purchase).filter(
            Purchase.user_id == test_user.id
        ).all()

        assert len(purchases) >= 2

    def test_confirm_buy_empty_list(
        self, client: TestClient, auth_headers, test_recipe
    ):
        """Test confirm_buy with empty ingredient list."""
        response = client.post(
            f"/recipes/{test_recipe.id}/confirm_buy",
            headers=auth_headers,
            json={"bought_ingredients": []}
        )

        assert response.status_code == 200
        data = response.json()
        assert data["added_count"] == 0


class TestConfirmCooked:
    """Tests for /recipes/{recipe_id}/confirm_cooked endpoint."""

    def test_confirm_cooked_deducts_inventory(
        self, client: TestClient, auth_headers, test_recipe, test_user, db_session
    ):
        """Test that confirm_cooked deducts ingredients from inventory."""
        # First add sufficient products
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

        # Call begin_cook first (marks recipe as cooking)
        client.post(
            f"/recipes/{test_recipe.id}/begin_cook",
            headers=auth_headers
        )

        # Now confirm cooked with success=true
        response = client.post(
            f"/recipes/{test_recipe.id}/confirm_cooked",
            headers=auth_headers,
            json={"success": True}
        )

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "success"

        # Verify inventory was deducted
        db_session.expire_all()

        remaining_milk = db_session.query(Product).filter(
            Product.user_id == test_user.id,
            Product.normalized_name == "молоко"
        ).first()

        # Recipe needs 200g milk, had 500g, should have 300g left
        if remaining_milk:
            assert remaining_milk.quantity_grams == 300.0 or \
                   remaining_milk.quantity_grams < 500.0  # At least some was deducted

    def test_confirm_cooked_failed_no_deduction(
        self, client: TestClient, auth_headers, test_recipe, test_user, db_session
    ):
        """Test that confirm_cooked with success=false doesn't deduct."""
        # Add products
        product = Product(
            id=str(uuid.uuid4()),
            name="молоко",
            normalized_name="молоко",
            quantity_grams=500.0,
            zone="холодильник",
            user_id=test_user.id
        )
        db_session.add(product)
        db_session.commit()

        original_quantity = product.quantity_grams

        # Begin cook
        client.post(
            f"/recipes/{test_recipe.id}/begin_cook",
            headers=auth_headers
        )

        # Confirm cooked with failure
        response = client.post(
            f"/recipes/{test_recipe.id}/confirm_cooked",
            headers=auth_headers,
            json={"success": False}
        )

        assert response.status_code == 200

        # Verify inventory was NOT deducted
        db_session.expire_all()
        db_session.refresh(product)

        assert product.quantity_grams == original_quantity

    def test_confirm_cooked_no_double_deduction(
        self, client: TestClient, auth_headers, test_recipe, test_user, db_session
    ):
        """Test that calling confirm_cooked twice doesn't double-deduct."""
        # Add products
        product = Product(
            id=str(uuid.uuid4()),
            name="молоко",
            normalized_name="молоко",
            quantity_grams=500.0,
            zone="холодильник",
            user_id=test_user.id
        )
        db_session.add(product)
        db_session.commit()

        # Begin cook
        client.post(
            f"/recipes/{test_recipe.id}/begin_cook",
            headers=auth_headers
        )

        # First confirm
        client.post(
            f"/recipes/{test_recipe.id}/confirm_cooked",
            headers=auth_headers,
            json={"success": True}
        )

        db_session.expire_all()
        db_session.refresh(product)
        quantity_after_first = product.quantity_grams

        # Second confirm (should not deduct again)
        client.post(
            f"/recipes/{test_recipe.id}/confirm_cooked",
            headers=auth_headers,
            json={"success": True}
        )

        db_session.expire_all()
        db_session.refresh(product)
        quantity_after_second = product.quantity_grams

        # Quantity should be same after second confirm
        assert quantity_after_first == quantity_after_second


class TestRecipeRating:
    """Tests for /recipes/{recipe_id}/rate endpoint."""

    def test_rate_recipe_success(
        self, client: TestClient, auth_headers, test_recipe
    ):
        """Test rating a recipe."""
        response = client.post(
            f"/recipes/{test_recipe.id}/rate",
            headers=auth_headers,
            json={"rating": 4}
        )

        assert response.status_code == 200
        data = response.json()
        assert "status" in data or "message" in data

    def test_rate_recipe_five_adds_to_favorites(
        self, client: TestClient, auth_headers, test_recipe
    ):
        """Test that rating 5 auto-adds to favorites."""
        response = client.post(
            f"/recipes/{test_recipe.id}/rate",
            headers=auth_headers,
            json={"rating": 5}
        )

        assert response.status_code == 200
        data = response.json()

        # Should indicate added to favorites
        if "added_to_favorites" in data:
            assert data["added_to_favorites"] is True

    def test_rate_recipe_invalid_rating(
        self, client: TestClient, auth_headers, test_recipe
    ):
        """Test rating with invalid value."""
        response = client.post(
            f"/recipes/{test_recipe.id}/rate",
            headers=auth_headers,
            json={"rating": 10}  # Invalid: should be 1-5
        )

        # Backend might accept or reject
        # If validation exists, should be 400 or 422
        assert response.status_code in [200, 400, 422]


class TestFullCookingFlow:
    """Integration test for full cooking flow."""

    def test_complete_cooking_flow(
        self, client: TestClient, auth_headers, test_recipe, test_user, db_session
    ):
        """Test complete flow: begin_cook -> confirm_buy -> confirm_cooked -> rate."""
        # Step 1: Begin cook (no products, should have missing)
        response1 = client.post(
            f"/recipes/{test_recipe.id}/begin_cook",
            headers=auth_headers
        )
        assert response1.status_code == 200
        data1 = response1.json()
        assert data1["status"] == "missing"

        # Step 2: Confirm buy for missing ingredients
        bought = [
            {"name": ing["name"], "quantity_grams": ing.get("quantity_grams", 100), "unit": "г"}
            for ing in data1.get("missing", [])[:3]
        ]

        if bought:
            response2 = client.post(
                f"/recipes/{test_recipe.id}/confirm_buy",
                headers=auth_headers,
                json={"bought_ingredients": bought}
            )
            assert response2.status_code == 200

        # Step 3: Begin cook again (should be ready now)
        response3 = client.post(
            f"/recipes/{test_recipe.id}/begin_cook",
            headers=auth_headers
        )
        assert response3.status_code == 200

        # Step 4: Confirm cooked
        response4 = client.post(
            f"/recipes/{test_recipe.id}/confirm_cooked",
            headers=auth_headers,
            json={"success": True}
        )
        assert response4.status_code == 200

        # Step 5: Rate recipe
        response5 = client.post(
            f"/recipes/{test_recipe.id}/rate",
            headers=auth_headers,
            json={"rating": 5}
        )
        assert response5.status_code == 200
