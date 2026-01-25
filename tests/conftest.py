"""
Pytest configuration and fixtures for backend tests.
"""
import pytest
import sys
import os
from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi import FastAPI
from fastapi.testclient import TestClient
from contextlib import asynccontextmanager

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Import all models to register them with Base.metadata
from core.db.database import Base, get_db
from core.db.user_model import User, user_favorites
from core.db.product_model import Product
from core.db.purchase_model import Purchase
from core.db.recipe_model import Recipe, RecipeIngredient
from core.db.ingredient_uri_model import IngredientUri
from core.db.shopping_list_model import UserShoppingList
from core.db.notification_model import ScheduledNotification
from core.db.user_preference_model import UserPreference
from core.db.consumption_history_model import ConsumptionHistory
from core.utils.auth import hash_password, create_access_token


# Test database URL (in-memory SQLite)
TEST_DATABASE_URL = "sqlite:///:memory:"


@pytest.fixture(scope="function")
def test_engine():
    """Create a test database engine with StaticPool for in-memory SQLite."""
    engine = create_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool  # Required for in-memory SQLite to share across connections
    )
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="function")
def db_session(test_engine):
    """Create a fresh test database session for each test."""
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture(scope="function")
def test_app(db_session):
    """Create a test FastAPI app without lifespan events."""
    from fastapi.middleware.cors import CORSMiddleware
    from pydantic import BaseModel
    from typing import Optional

    # Create minimal test app
    app = FastAPI()

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Override get_db dependency
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db

    # Import utilities (not get_current_user - we override it)
    from core.utils.auth import create_access_token, create_refresh_token, verify_password, verify_refresh_token, verify_jwt_token
    from core.repositories.user_repo import UserRepository
    from core.repositories.product_repo import ProductRepository
    from core.repositories.recipe_repo import RecipeRepository
    from fastapi import HTTPException, status
    from fastapi.security import OAuth2PasswordBearer

    oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/login")

    # Custom get_current_user that uses test db_session
    async def get_current_user(token: str = Depends(oauth2_scheme)):
        """Test version of get_current_user that uses the test db_session."""
        credentials_exception = HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

        try:
            payload = verify_jwt_token(token)
            user_id = payload.get("sub")
            if user_id is None:
                raise credentials_exception
        except Exception:
            raise credentials_exception

        # Use test db_session directly (not get_db())
        user = db_session.query(User).filter(User.id == user_id).first()

        if user is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User not found or deactivated"
            )

        return user

    # Pydantic models
    class RegisterRequest(BaseModel):
        email: str
        password: str

    class LoginRequest(BaseModel):
        email: str
        password: str

    class RefreshRequest(BaseModel):
        refresh_token: str

    class ProductInput(BaseModel):
        name: str
        quantity: float
        unit: str
        zone: Optional[str] = None

    user_repo = UserRepository()
    product_repo = ProductRepository()
    recipe_repo = RecipeRepository()

    # Auth endpoints
    @app.post("/auth/register")
    async def register(request: RegisterRequest):
        existing_user = await user_repo.get_by_email(request.email, db_session)
        if existing_user:
            from fastapi import HTTPException
            raise HTTPException(status_code=400, detail="Email already registered")

        from core.services.user_service import UserService
        user_service = UserService(user_repo)
        user = await user_service.create_user(request.email, request.password, db_session)
        access_token = create_access_token({"sub": user.id})
        refresh_token = create_refresh_token({"sub": user.id})
        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "user_id": user.id
        }

    @app.post("/auth/login/json")
    async def login(request: LoginRequest):
        from fastapi import HTTPException, status
        user = await user_repo.get_by_email(request.email, db_session)
        if not user or not verify_password(request.password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials",
                headers={"WWW-Authenticate": "Bearer"},
            )

        access_token = create_access_token({"sub": user.id})
        refresh_token = create_refresh_token({"sub": user.id})
        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
            "user_id": user.id
        }

    @app.post("/auth/refresh")
    async def refresh_token_endpoint(request: RefreshRequest):
        from fastapi import HTTPException
        payload = verify_refresh_token(request.refresh_token)
        if not payload:
            raise HTTPException(401, "Invalid refresh token")

        user_id = payload.get("sub")
        user = await user_repo.get_by_id(user_id, db_session)
        if not user:
            raise HTTPException(403, "User not found or deactivated")

        access_token = create_access_token({"sub": user.id})
        return {"access_token": access_token, "token_type": "bearer"}

    @app.get("/inventory")
    async def get_inventory(user: User = Depends(get_current_user)):
        products = await product_repo.get_by_group(user.id, db_session)
        zones = {}
        for p in products:
            zone = p.zone or "unassigned"
            zones.setdefault(zone, []).append(p.model_dump(mode='json'))
        return zones

    @app.get("/recipes/feeds")
    async def get_recipe_feeds(user: User = Depends(get_current_user)):
        return {"recommendations": [], "best_matches": []}

    # Recipe cooking endpoints
    class BoughtIngredient(BaseModel):
        name: str
        quantity_grams: float
        unit: str

    class ConfirmBuyRequest(BaseModel):
        bought_ingredients: list[BoughtIngredient] = []

    class ConfirmCookedRequest(BaseModel):
        success: bool

    class RateRequest(BaseModel):
        rating: int

    # Store cooking state in memory for tests
    cooking_state = {}

    @app.post("/recipes/{recipe_id}/begin_cook")
    async def begin_cook(recipe_id: str, user: User = Depends(get_current_user)):
        from fastapi import HTTPException
        # Get recipe
        recipe = db_session.query(Recipe).filter(Recipe.id == recipe_id).first()
        if not recipe:
            raise HTTPException(404, "Recipe not found")

        # Get user's products
        products = await product_repo.get_by_group(user.id, db_session)

        # Get recipe ingredients
        ingredients = db_session.query(RecipeIngredient).filter(
            RecipeIngredient.recipe_id == recipe_id
        ).all()

        missing = []
        available = []

        for ing in ingredients:
            found = False
            for p in products:
                if p.normalized_name.lower() == ing.normalized_name.lower():
                    if p.quantity_grams >= ing.quantity_grams:
                        available.append({
                            "name": ing.name,
                            "quantity_grams": ing.quantity_grams,
                            "available_quantity": p.quantity_grams
                        })
                        found = True
                        break

            if not found:
                missing.append({
                    "name": ing.name,
                    "normalized_name": ing.normalized_name,
                    "quantity_grams": ing.quantity_grams
                })

        status = "ready" if len(missing) == 0 else "missing"
        cooking_state[f"{user.id}_{recipe_id}"] = {"status": status, "confirmed": False}

        return {
            "status": status,
            "recipe_id": recipe_id,
            "available": available,
            "missing": missing
        }

    @app.post("/recipes/{recipe_id}/confirm_buy")
    async def confirm_buy(
        recipe_id: str,
        request: ConfirmBuyRequest,
        user: User = Depends(get_current_user)
    ):
        from core.db.purchase_model import Purchase
        import uuid

        added_count = 0
        for ing in request.bought_ingredients:
            purchase = Purchase(
                id=str(uuid.uuid4()),
                name=ing.name,
                normalized_name=ing.name.lower(),
                quantity_grams=ing.quantity_grams,
                zone="unassigned",
                user_id=user.id
            )
            db_session.add(purchase)
            added_count += 1

        db_session.commit()
        return {"status": "success", "added_count": added_count}

    @app.post("/recipes/{recipe_id}/confirm_cooked")
    async def confirm_cooked(
        recipe_id: str,
        request: ConfirmCookedRequest,
        user: User = Depends(get_current_user)
    ):
        key = f"{user.id}_{recipe_id}"

        # Check if already confirmed
        if cooking_state.get(key, {}).get("confirmed"):
            return {"status": "already_confirmed"}

        if request.success:
            # Deduct ingredients from inventory
            ingredients = db_session.query(RecipeIngredient).filter(
                RecipeIngredient.recipe_id == recipe_id
            ).all()

            for ing in ingredients:
                product = db_session.query(Product).filter(
                    Product.user_id == user.id,
                    Product.normalized_name == ing.normalized_name
                ).first()

                if product and product.quantity_grams >= ing.quantity_grams:
                    product.quantity_grams -= ing.quantity_grams

            db_session.commit()
            cooking_state[key] = {"status": "confirmed", "confirmed": True}

        return {"status": "success"}

    @app.post("/recipes/{recipe_id}/rate")
    async def rate_recipe(
        recipe_id: str,
        request: RateRequest,
        user: User = Depends(get_current_user)
    ):
        from fastapi import HTTPException

        if request.rating < 1 or request.rating > 5:
            raise HTTPException(422, "Rating must be between 1 and 5")

        added_to_favorites = request.rating == 5
        return {"status": "success", "added_to_favorites": added_to_favorites}

    @app.get("/recipes/recommend")
    async def recommend_recipes(user: User = Depends(get_current_user)):
        recipes = db_session.query(Recipe).limit(10).all()
        return [{
            "id": r.id,
            "title": r.title,
            "category": r.category,
            "available": [],
            "missing": [],
            "canCook": False
        } for r in recipes]

    @app.get("/recipes/{recipe_id}")
    async def get_recipe(recipe_id: str, user: User = Depends(get_current_user)):
        from fastapi import HTTPException
        recipe = db_session.query(Recipe).filter(Recipe.id == recipe_id).first()
        if not recipe:
            raise HTTPException(404, "Recipe not found")
        return {
            "id": recipe.id,
            "title": recipe.title,
            "category": recipe.category,
            "steps": recipe.steps
        }

    @app.get("/recipes/{recipe_id}/details")
    async def get_recipe_details(recipe_id: str, user: User = Depends(get_current_user)):
        from fastapi import HTTPException
        recipe = db_session.query(Recipe).filter(Recipe.id == recipe_id).first()
        if not recipe:
            raise HTTPException(404, "Recipe not found")

        # Get recipe ingredients
        ingredients = db_session.query(RecipeIngredient).filter(
            RecipeIngredient.recipe_id == recipe_id
        ).all()

        # Get user's products
        products = await product_repo.get_by_group(user.id, db_session)

        available = []
        missing = []

        for ing in ingredients:
            found = False
            for p in products:
                if p.normalized_name.lower() == ing.normalized_name.lower():
                    if p.quantity_grams >= ing.quantity_grams:
                        available.append({
                            "name": ing.name,
                            "quantity_grams": ing.quantity_grams
                        })
                        found = True
                        break
            if not found:
                missing.append({
                    "name": ing.name,
                    "quantity_grams": ing.quantity_grams
                })

        return {
            "id": recipe.id,
            "title": recipe.title,
            "category": recipe.category,
            "steps": recipe.steps,
            "available": available,
            "missing": missing,
            "canCook": len(missing) == 0
        }

    @app.post("/ingredients/normalize")
    async def normalize_ingredient(data: dict, user: User = Depends(get_current_user)):
        from fastapi import HTTPException
        text = data.get("text", "").strip()
        if not text:
            raise HTTPException(status_code=400, detail="Text is required")
        return {
            "original": text,
            "corrected": text.lower().strip(),
            "foodon_uri": "CUSTOM_TEST",
            "similarity": 100,
            "confidence": "high",
            "suggestion": None
        }

    @app.get("/ingredients/autocomplete")
    async def autocomplete(prefix: str, user: User = Depends(get_current_user)):
        if len(prefix) < 2:
            return []
        # Return mock suggestions
        suggestions = [
            {"name": f"{prefix}око", "foodon_uri": "TEST_001", "label": f"{prefix}око", "similarity": 90}
        ]
        return suggestions

    return app


# Import Depends here to avoid circular import
from fastapi import Depends


@pytest.fixture(scope="function")
def client(test_app):
    """Create test client with overridden database."""
    with TestClient(test_app) as test_client:
        yield test_client


@pytest.fixture
def test_user(db_session):
    """Create a test user in database."""
    import uuid
    user = User(
        id=str(uuid.uuid4()),
        email="testuser@example.com",
        password_hash=hash_password("password123"),
        role="adult"
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def auth_token(test_user):
    """Generate auth token for test user."""
    return create_access_token({"sub": test_user.id})


@pytest.fixture
def auth_headers(auth_token):
    """Generate authorization headers."""
    return {"Authorization": f"Bearer {auth_token}"}


@pytest.fixture
def test_recipe(db_session):
    """Create a test recipe."""
    import uuid
    import json

    recipe_id = str(uuid.uuid4())
    recipe = Recipe(
        id=recipe_id,
        title="Test Recipe",
        category="Test Category",
        steps=json.dumps([{"text": "Step 1", "image": None}]),  # JSON string for SQLite
        difficulty="Easy"
    )
    db_session.add(recipe)
    db_session.commit()
    db_session.refresh(recipe)

    # Add ingredients (without foodon_uri - use normalized_name for matching)
    ingredients = [
        RecipeIngredient(
            recipe_id=recipe_id,
            name="молоко",
            normalized_name="молоко",
            quantity_grams=200.0
        ),
        RecipeIngredient(
            recipe_id=recipe_id,
            name="яйца",
            normalized_name="яйцо",
            quantity_grams=100.0
        ),
        RecipeIngredient(
            recipe_id=recipe_id,
            name="мука",
            normalized_name="мука",
            quantity_grams=150.0
        )
    ]

    for ing in ingredients:
        db_session.add(ing)
    db_session.commit()

    return recipe


@pytest.fixture
def ingredient_uris(db_session):
    """Populate ingredient_uris table."""
    uris = [
        IngredientUri(
            normalized_name="молоко",
            foodon_uri="FOODON_03301301",
            synonyms=["milk", "молочко"],
            foodon_label="milk",
            foodon_label_ru="молоко"
        ),
        IngredientUri(
            normalized_name="яйцо",
            foodon_uri="FOODON_03000004",
            synonyms=["яйца", "egg", "куриное яйцо"],
            foodon_label="egg",
            foodon_label_ru="яйцо"
        ),
        IngredientUri(
            normalized_name="мука",
            foodon_uri="FOODON_00001234",
            synonyms=["flour", "пшеничная мука"],
            foodon_label="flour",
            foodon_label_ru="мука"
        ),
        IngredientUri(
            normalized_name="соль",
            foodon_uri="FOODON_00002345",
            synonyms=["salt", "морская соль"],
            foodon_label="salt",
            foodon_label_ru="соль"
        )
    ]

    for uri in uris:
        db_session.add(uri)
    db_session.commit()

    return uris
