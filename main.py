# main.py
# РАДИКАЛЬНО ПЕРЕПИСАНО: SQLAlchemy Session с dependency injection
import sys
from pathlib import Path
from fastapi import APIRouter, FastAPI, HTTPException, Depends, status, UploadFile, File  # FIXED #7: Added UploadFile, File
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from contextlib import asynccontextmanager
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List, Optional, Annotated, Dict
import logging
from jose import JWTError
from pymorphy3 import MorphAnalyzer
from core.db.database import get_db, init_db
from core.db.user_model import User  # FIXED: Import User SQLAlchemy model
from core.db.product_model import Product  # SQLAlchemy model for database
from core.models.product import Product as ProductSchema  # Pydantic model for API
from core.repositories.product_repo import ProductRepository
from core.repositories.purchase_repo import PurchaseRepository
from core.repositories.recipe_repo import RecipeRepository
from core.repositories.user_repo import UserRepository
from core.services.recipe_service import RecipeService
from core.services.user_service import UserService
from core.services.notification_service import NotificationService
from core.services.consumption_service import ConsumptionService
from core.services.product_service import ProductService
from core.services.purchase_service import PurchaseService
from core.services.kbzhu_service import populate_kbzhu
from core.services.embedding_service import embedding_service
from core.utils.auth import verify_password, create_access_token, create_refresh_token, verify_jwt_token, verify_refresh_token, oauth2_scheme, get_current_user
from core.models.user import UserSettings
from core.services.recipe_service import RecipeService
from core.db.event_log_model import EventLog
from core.routes.recipe_flow import router as recipe_flow_router
from contextlib import asynccontextmanager
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from core.utils.display_units import smart_display_quantity  # FIX: Умная конвертация единиц
import traceback
import uuid
from datetime import datetime

# Добавляем корень проекта в sys.path
BASE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE_DIR))

# Configure logging (INFO in production, DEBUG if DEBUG env var is set)
import os
_log_level = logging.DEBUG if os.getenv("DEBUG", "false").lower() == "true" else logging.INFO
logging.basicConfig(
    level=_log_level,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler("uvicorn.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

def _run_db_migrations():
    """Добавляет новые колонки в существующую БД без потери данных."""
    import sqlite3
    db_path = BASE_DIR / "kitchen.db"
    if not db_path.exists():
        return  # Новая БД — init_db() создаст всё
    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()
    cur.execute("PRAGMA table_info(recipes)")
    existing = {row[1] for row in cur.fetchall()}
    new_cols = [
        ("kbzhu_calories", "REAL"),
        ("kbzhu_protein",  "REAL"),
        ("kbzhu_fat",      "REAL"),
        ("kbzhu_carbs",    "REAL"),
        ("kbzhu_servings", "INTEGER"),
        ("embedding",      "TEXT"),
    ]
    for col, typ in new_cols:
        if col not in existing:
            cur.execute(f"ALTER TABLE recipes ADD COLUMN {col} {typ}")
            logger.info(f"[MIGRATION] Added column recipes.{col}")
    conn.commit()
    conn.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting application")

    # DB migrations (safe ALTER TABLE)
    _run_db_migrations()

    # Initialize database tables
    init_db()
    logger.info("Database initialized via SQLAlchemy")

    # TF-IDF embeddings — обучаем на всех рецептах
    try:
        from core.db.database import SessionLocal
        with SessionLocal() as db:
            embedding_service.fit(db)
        logger.info("[EMBEDDING] TF-IDF embedding service ready")
    except Exception as e:
        logger.warning(f"[EMBEDDING] Failed to fit embeddings: {e}")

    # Event handlers
    from core.utils.event_handlers import register_event_handlers
    register_event_handlers()
    logger.info("Event handlers registered")

    await notification_service.start()
    yield
    await notification_service.shutdown()
    logger.info("Shutting down")
# Глобальные сервисы (без БД зависимостей)
morph = MorphAnalyzer()
notification_service = NotificationService()

# Инициализация репозиториев и сервисов
product_repo = ProductRepository()
purchase_repo = PurchaseRepository()
recipe_repo = RecipeRepository()
user_repo = UserRepository()
recipe_service = RecipeService(recipe_repo, product_repo, purchase_repo)
consumption_service = ConsumptionService(product_repo, recipe_repo, notification_service)
product_service = ProductService(product_repo)
purchase_service = PurchaseService(purchase_repo)
user_service = UserService(user_repo)

# Production mode: DEBUG from env, default False
DEBUG_MODE = os.getenv("DEBUG", "false").lower() == "true"
app = FastAPI(
    debug=DEBUG_MODE,
    lifespan=lifespan,
    title="Salt Kitchen API",
    version="2.0",
    docs_url="/docs" if DEBUG_MODE else None,
    redoc_url="/redoc" if DEBUG_MODE else None
)


@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    logger.error(f"Unhandled exception: {exc}", exc_info=True)
    # В production не отправляем traceback клиенту (security)
    content = {"detail": str(exc)}
    if DEBUG_MODE:
        traceback.print_exc()
        content["traceback"] = traceback.format_exc()
    return JSONResponse(status_code=500, content=content)

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc):
    logger.error(f"Validation error: {exc}")
    return JSONResponse(
        status_code=422,
        content={"detail": exc.errors()},
    )

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="static"), name="static")


# Pydantic models
class ProductInput(BaseModel):
    name: str
    quantity: float
    unit: str
    zone: Optional[str] = None
    expiration_date: Optional[str] = None

class ReceiptItem(BaseModel):
    name: str
    quantity: float
    unit: str
    original_amount: Optional[str] = None
    is_spice: Optional[bool] = False

class RegisterRequest(BaseModel):
    email: str
    password: str

class RefreshRequest(BaseModel):
    refresh_token: str

class LoginRequest(BaseModel):
    email: str
    password: str

class MoveToInventoryInput(BaseModel):
    product_id: str
    zone: str
class RateRequest(BaseModel):
    rating: int

# get_current_user is now imported from core.utils.auth

@app.get("/")
async def root():
    return {
        "message": "Salt Kitchen API",
        "version": "2.0 - SQLAlchemy",
        "documentation": "/docs"
    }

@app.get("/openapi.json")
async def get_openapi():
    return app.openapi()

@app.get("/docs", include_in_schema=False)
async def custom_swagger_ui_html():
    try:
        return FileResponse("static/index.html")
    except Exception as e:
        logger.error(f"Error serving /docs: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Error serving docs: {str(e)}")

router = APIRouter(prefix="/auth", tags=["auth"])
@router.post("/login/json")
async def login(request: LoginRequest, db: Session = Depends(get_db)):
    logger.debug(f"Login attempt for email: {request.email}")

    user = await UserRepository().get_by_email(request.email, db)
    if not user or not verify_password(request.password, user.password_hash):
        logger.error(f"Login failed for email: {request.email}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token({"sub": user.id})
    refresh_token = create_refresh_token({"sub": user.id})
    logger.debug(f"Login successful for user: {user.id}")

    db.add(EventLog(
        user_id=user.id,
        event_type="login_success",
        params={"method": "json"}
    ))
    db.commit()

    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "user_id": user.id
    }

@router.post("/refresh")
async def refresh_token(request: RefreshRequest, db: Session = Depends(get_db)):
    payload = verify_refresh_token(request.refresh_token)
    if not payload:
        raise HTTPException(401, "Invalid refresh token")

    # BACKWARD COMPATIBILITY: Fix для старых токенов с вложенным "sub"
    user_id = payload.get("sub")
    if isinstance(user_id, dict):
        # Старый баговый формат: {"sub": {"sub": "user_id"}}
        user_id = user_id.get("sub")
        logger.warning(f"Old token format detected, extracted user_id: {user_id}")

    if not user_id:
        raise HTTPException(401, "Invalid token payload")

    user = await UserRepository().get_by_id(user_id, db)
    if not user:
        raise HTTPException(403, "User not found or deactivated")

    # Создаём новый access_token с правильным форматом
    access_token = create_access_token({"sub": user.id})

    db.add(EventLog(
        user_id=user.id,
        event_type="refresh_token_used",
        params={}
    ))
    db.commit()

    return {"access_token": access_token, "token_type": "bearer"}

# AUTHENTICATION ENDPOINTS
@app.post("/auth/register")
async def register(request: RegisterRequest, db: Session = Depends(get_db)):
    logger.debug(f"Registering user with email: {request.email}")
    existing_user = await user_service.get_by_email(request.email, db)
    if existing_user:
        logger.error(f"Email already registered: {request.email}")
        raise HTTPException(status_code=400, detail="Email already registered")

    user = await user_service.create_user(request.email, request.password, db)
    access_token = create_access_token({"sub": user.id})
    refresh_token = create_refresh_token({"sub": user.id})
    logger.debug(f"User registered: {user.id}")
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "user_id": user.id
    }

@app.post("/recipes/parse")
async def parse_recipe(recipe_json: Dict, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """
    Parse и добавить рецепт из JSON формата vkuso.ru.

    Input: {
        "title": "...",
        "category": "...",
        "difficulty": "...",
        "cooktime": "...",
        "instruction": [{text, image}],
        "ingredients": [{"list": [{name, value, type}]}]
    }

    Returns: {"status": "inserted", "id": "recipe_id"}
    """
    logger.debug(f"Parsing recipe from JSON for user {user.id}")

    # Parse JSON to Recipe + Ingredients
    recipe, ingredients = recipe_service.parse_from_json(recipe_json, db)

    # Add recipe to database
    db.add(recipe)
    db.commit()
    db.refresh(recipe)

    # Add ingredients to database
    for ing in ingredients:
        db.add(ing)
    db.commit()

    logger.info(f"Recipe {recipe.id} ({recipe.title}) inserted with {len(ingredients)} ingredients")
    return {"status": "inserted", "id": recipe.id, "title": recipe.title}

# RECIPE ENDPOINTS
@app.get("/recipes/feeds")
async def get_recipe_feeds(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    НОВЫЙ ENDPOINT: 2-feed система для главного экрана.

    Возвращает:
    {
        "recommendations": [...],  # Feed 1: Random/популярные (3 рецепта)
        "best_matches": [...]      # Feed 2: Best ingredient matches (3 рецепта)
    }

    Если инвентарь пустой:
    - recommendations: fallback простые/салаты
    - best_matches: fallback другие рецепты

    Если инвентарь есть:
    - recommendations: Random 3 из всех рецептов
    - best_matches: Top 3 по score (availability)
    """
    logger.debug(f"Fetching 2-feed recipes for user: {user.id}")
    feeds = await recipe_service.get_recipe_feeds(user.id, db)
    return feeds

@app.get("/recipes/recommend")
async def recommend_recipes(limit: int = 5, meal_type: str = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    logger.debug(f"Fetching recommendations for user: {user.id}, meal_type: {meal_type}")
    recipes = await recipe_service.recommend_recipes(user.id, limit, db, meal_type=meal_type)
    return recipes

@app.get("/recipes/dish_of_the_day")
async def dish_of_the_day(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    logger.debug(f"Fetching dish of the day for user: {user.id}")
    recipe = await recipe_service.choose_dish_of_the_day(user.id, db)
    return recipe

@app.get("/recipes/today")
async def recipe_of_the_day(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    НОВЫЙ ENDPOINT: Рецепт дня с фильтрацией по ТЗ.

    Фильтры:
    - Cooktime <30 мин
    - Исключение слов: "тушить час", "варить", "запекать", "томить", "мариновать"
    - Каждый 3-й день - десерт

    Возвращает:
    {
        "id": "...",
        "title": "...",
        "cooktime": "...",
        "steps": [...],
        "available": [...],
        "missing": [...],
        "canCook": bool,
        "canCookPartial": bool
    }
    """
    logger.debug(f"Fetching recipe of the day for user: {user.id}")
    recipe = await recipe_service.get_recipe_of_the_day(user.id, db)
    return recipe

@app.get("/recipes/{recipe_id}/details")
async def get_recipe_details(recipe_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    ИСПРАВЛЕНО: Теперь возвращает рецепт с ПОЛНЫМ МАТЧИНГОМ ингредиентов.

    Возвращает:
    - available: список доступных ингредиентов
    - partial_available: список частично доступных (с shortage)
    - missing: список недостающих ингредиентов
    - canCook: bool (все ингредиенты есть)
    - canCookPartial: bool (можно готовить с <=30% missing)

    ЭТО КРИТИЧНО ДЛЯ recipe_detail_screen.dart!
    """
    logger.debug(f"Fetching recipe {recipe_id} with ingredient matching for user {user.id}")

    # КЛЮЧЕВОЕ ИЗМЕНЕНИЕ: Используем новый метод с матчингом
    recipe = await recipe_service.get_recipe_with_matching(recipe_id, user.id, db)

    if not recipe:
        logger.warning(f"Recipe {recipe_id} not found")
        raise HTTPException(status_code=404, detail="Recipe not found")

    # recipe уже dict с полями available/partial/missing
    return recipe

@app.get("/recipes/next")
async def get_next_recipes(
    feed: str = "recommendations",
    exclude: str = "",
    limit: int = 1,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    НОВЫЙ ENDPOINT: Подгрузка следующих рецептов при свайпе.

    Используется для бесконечного скролла в Flutter.

    Параметры:
    - feed: "recommendations" или "best_matches" (какой фид обновлять)
    - exclude: comma-separated список recipe_id которые уже показаны (например "id1,id2,id3")
    - limit: сколько новых рецептов загрузить (по умолчанию 1)

    Возвращает:
    [
        {
            "id": "...",
            "title": "...",
            "available": [...],
            "missing": [...],
            "canCook": bool,
            ...
        }
    ]
    """
    logger.debug(f"Loading next {limit} recipes for feed '{feed}', excluding: {exclude}")

    # Парсим excluded IDs
    excluded_ids = set(exclude.split(",")) if exclude else set()

    # Получаем рецепты с учетом исключений
    recipes = await recipe_service.get_next_recipes(
        user_id=user.id,
        feed_type=feed,
        excluded_ids=excluded_ids,
        limit=limit,
        session=db
    )

    return recipes

@app.get("/recipes/{recipe_id}/shopping_list")
async def generate_shopping_list(recipe_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    Просмотр недостающих ингредиентов для рецепта.

    НЕ СОХРАНЯЕТ в БД! Только для отображения в recipe_detail_screen.
    Для сохранения используйте POST /recipes/{recipe_id}/create_shopping_list
    """
    logger.debug(f"Viewing (not saving) shopping list for recipe {recipe_id}, user {user.id}")
    shopping_list = await recipe_service.generate_shopping_for_recipe(recipe_id, user.id, db, save_to_db=False)
    return shopping_list

@app.post("/recipes/{recipe_id}/rate")
async def rate_recipe(recipe_id: str, request: RateRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    НОВЫЙ ENDPOINT: Оценка рецепта (1-5 звезд).

    Логирует событие recipe_rated в EventLog для аналитики.
    При рейтинге 5 автоматически добавляет в избранное.
    """
    logger.debug(f"Rating recipe {recipe_id} with {request.rating} stars by user {user.id}")

    # FIXED #2: Добавляем EventLog для аналитики (match front rating dialog)
    db.add(EventLog(
        user_id=user.id,
        event_type="recipe_rated",
        params={"recipe_id": recipe_id, "rating": request.rating}
    ))
    db.commit()

    result = await recipe_service.rate_recipe(user.id, recipe_id, request.rating, db)

    # AUTO-ADD TO FAVORITES: При рейтинге 5 автоматически добавляем в избранное
    if request.rating == 5:
        try:
            await user_service.add_favorite(user.id, recipe_id, db)
            logger.info(f"Auto-added recipe {recipe_id} to favorites (rating=5)")
            result["added_to_favorites"] = True
        except Exception as e:
            logger.warning(f"Could not auto-add to favorites: {e}")
            result["added_to_favorites"] = False

    return result

# FAVORITES ENDPOINTS
@app.post("/favorites/{recipe_id}")
async def add_to_favorites(recipe_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    Add recipe to user's favorites.
    """
    logger.debug(f"Adding recipe {recipe_id} to favorites for user {user.id}")
    result = await user_service.add_favorite(user.id, recipe_id, db)

    if result["status"] == "error":
        raise HTTPException(status_code=404, detail=result["detail"])

    return result

@app.delete("/favorites/{recipe_id}")
async def remove_from_favorites(recipe_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    Remove recipe from user's favorites.
    """
    logger.debug(f"Removing recipe {recipe_id} from favorites for user {user.id}")
    result = await user_service.remove_favorite(user.id, recipe_id, db)

    if result["status"] == "error":
        raise HTTPException(status_code=404, detail=result["detail"])

    return result

@app.get("/favorites")
async def get_favorites(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    Get user's favorite recipes.
    Returns list of recipes with ingredients.
    """
    logger.debug(f"Fetching favorites for user {user.id}")
    favorites = await user_service.get_favorites(user.id, db)
    return favorites

# INVENTORY ENDPOINTS
@app.get("/inventory")
async def get_inventory(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    UPDATED: Теперь включает probability для каждого продукта.
    probability = 1 - (days_since_last_updated / 7)
    """
    logger.debug(f"Fetching inventory for user: {user.id}")
    products = await product_repo.get_by_group(user.id, db)
    zones = {}
    for p in products:
        zone = p.zone or "unassigned"
        product_dict = p.model_dump(mode='json')
        # Расчёт и добавление вероятности
        product_dict['probability'] = p.calculate_probability()
        zones.setdefault(zone, []).append(product_dict)
    return zones

@app.get("/inventory/merged")
async def get_merged_inventory(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    НОВЫЙ ENDPOINT: Объединенный инвентарь (inventory + purchases merged).
    Группирует по normalized_name + foodon_uri, суммирует quantity_grams.
    Возвращает словарь по зонам для совместимости с Flutter.
    """
    logger.debug(f"Fetching merged inventory for user: {user.id}")
    products = await product_repo.get_merged_inventory(user.id, db)

    # ✅ FIX: Group by zones for Flutter compatibility
    zones = {}
    for p in products:
        zone = p.zone or "unassigned"
        product_dict = p.model_dump(mode='json')
        zones.setdefault(zone, []).append(product_dict)

    return zones

@app.post("/ingredients/normalize")
async def normalize_ingredient(data: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    НОВЫЙ ENDPOINT: Fuzzy нормализация ингредиента.
    Используется после OCR/STT/ручного ввода для автокоррекции.

    Input: {"text": "лк репчаты"}
    Output: {
        "original": "лк репчаты",
        "corrected": "лук репчатый",
        "foodon_uri": "FOODON_12345",
        "similarity": 85,
        "confidence": "medium",
        "suggestion": "лук репчатый"
    }
    """
    text = data.get("text", "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Text is required")

    result = product_repo.normalize_ingredient(text, db)
    logger.debug(f"Normalized '{text}' → {result}")
    return result

@app.get("/ingredients/autocomplete")
async def autocomplete_ingredients(prefix: str, limit: int = 5, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    НОВЫЙ ENDPOINT: Autocomplete suggestions для dropdown.

    Query params: ?prefix=мол&limit=5
    Output: [
        {"name": "молоко", "foodon_uri": "FOODON_xxx", "label": "Молоко коровье", "similarity": 95},
        {"name": "молоко 3.2%", "foodon_uri": "FOODON_yyy", "label": "Молоко 3.2%", "similarity": 90}
    ]
    """
    if len(prefix) < 2:
        return []

    suggestions = product_repo.get_autocomplete_suggestions(prefix, db, limit)
    logger.debug(f"Autocomplete '{prefix}' → {len(suggestions)} suggestions")
    return suggestions


@app.get("/ingredients/library")
async def get_ingredients_library(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    include_custom: bool = True,
    limit: int = 500
):
    """
    НОВЫЙ ENDPOINT: Просмотр библиотеки ingredient_uris.

    Полезно для:
    - Отладки: какие продукты есть в библиотеке
    - Статистики: сколько FoodOn vs CUSTOM URI
    - Экспорта: для расширения словаря

    Query params:
    - include_custom: включать CUSTOM_* URI (default: true)
    - limit: максимум записей (default: 500)

    Output:
    {
        "stats": {
            "total": 250,
            "foodon_count": 180,
            "custom_count": 70,
            "with_synonyms": 45
        },
        "items": [
            {"normalized_name": "молоко", "foodon_uri": "FOODON_xxx", "synonyms": ["milk"], "label_ru": "молоко"},
            ...
        ]
    }
    """
    from core.db.ingredient_uri_model import IngredientUri

    query = db.query(IngredientUri)

    if not include_custom:
        query = query.filter(~IngredientUri.foodon_uri.startswith("CUSTOM_"))

    all_uris = query.limit(limit).all()

    # Статистика
    total = len(all_uris)
    foodon_count = sum(1 for u in all_uris if not u.foodon_uri.startswith("CUSTOM_"))
    custom_count = total - foodon_count
    with_synonyms = sum(1 for u in all_uris if u.synonyms and len(u.synonyms) > 0)

    items = []
    for uri in all_uris:
        items.append({
            "normalized_name": uri.normalized_name,
            "foodon_uri": uri.foodon_uri,
            "synonyms": uri.synonyms or [],
            "label": uri.foodon_label,
            "label_ru": uri.foodon_label_ru
        })

    logger.info(f"Library stats: total={total}, foodon={foodon_count}, custom={custom_count}")

    return {
        "stats": {
            "total": total,
            "foodon_count": foodon_count,
            "custom_count": custom_count,
            "with_synonyms": with_synonyms
        },
        "items": items
    }


@app.post("/ingredients/library/add-synonym")
async def add_synonym_to_library(
    data: dict,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    НОВЫЙ ENDPOINT: Добавить синоним к существующему ингредиенту.

    Используется для ручного расширения библиотеки.

    Request body:
    {
        "normalized_name": "молоко",
        "synonym": "молочко"
    }
    """
    from core.db.ingredient_uri_model import IngredientUri

    normalized_name = data.get("normalized_name", "").lower().strip()
    synonym = data.get("synonym", "").strip()

    if not normalized_name or not synonym:
        raise HTTPException(status_code=400, detail="normalized_name and synonym are required")

    uri_record = db.query(IngredientUri).filter(
        IngredientUri.normalized_name == normalized_name
    ).first()

    if not uri_record:
        raise HTTPException(status_code=404, detail=f"Ingredient '{normalized_name}' not found in library")

    if uri_record.synonyms is None:
        uri_record.synonyms = []

    if synonym.lower() not in [s.lower() for s in uri_record.synonyms]:
        uri_record.synonyms = uri_record.synonyms + [synonym]
        db.commit()
        logger.info(f"Added synonym '{synonym}' to '{normalized_name}'")
        return {"message": f"Synonym '{synonym}' added to '{normalized_name}'", "synonyms": uri_record.synonyms}
    else:
        return {"message": f"Synonym '{synonym}' already exists", "synonyms": uri_record.synonyms}


@app.post("/inventory/add")
async def add_product(product_input: ProductInput, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    UPDATED: Публикует событие PRODUCT_ADDED для обновления preferences.
    """
    logger.debug(f"Adding product: {product_input.name}")
    product = await product_service.create_product_from_input(product_input.model_dump(mode='json'), user.id, db)
    await product_repo.add(product, db)
    logger.info(f"Product added: {product.name}")

    # Publish event для обновления user preferences
    from core.utils.events import EventBus
    await EventBus.publish(EventBus.PRODUCT_ADDED, {
        "user_id": user.id,
        "product_id": product.id,
        "normalized_name": product.normalized_name,
        "zone": product.zone,
        "db_session": db
    })

    return {"message": f"Product {product.name} added successfully"}

@app.put("/inventory/{product_id}")
async def update_product(product_id: str, product_input: ProductInput, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    UPDATED: Публикует событие ZONE_CHANGED если зона изменилась.
    """
    logger.debug(f"Updating product {product_id}")
    existing_product = await product_repo.get_by_id(product_id, db)
    if not existing_product or existing_product.user_id != user.id:
        raise HTTPException(status_code=404, detail="Product not found or access denied")

    old_zone = existing_product.zone

    updated_product = await product_service.create_product_from_input(product_input.model_dump(mode='json'), user.id, db)
    updated_product.id = product_id
    await product_repo.update(updated_product, db)
    logger.info(f"Product updated: {updated_product.name}")

    # Publish ZONE_CHANGED event если зона изменилась
    if old_zone != updated_product.zone:
        from core.utils.events import EventBus
        await EventBus.publish(EventBus.ZONE_CHANGED, {
            "user_id": user.id,
            "product_id": product_id,
            "normalized_name": updated_product.normalized_name,
            "old_zone": old_zone,
            "new_zone": updated_product.zone,
            "db_session": db
        })

    return {"message": f"Product {updated_product.name} updated successfully"}

@app.delete("/inventory/{product_id}")
async def delete_product(product_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    logger.debug(f"Deleting product {product_id}")
    product = await product_repo.get_by_id(product_id, db)
    if not product or product.user_id != user.id:
        raise HTTPException(status_code=404, detail="Product not found or access denied")

    await product_repo.delete(product_id, db)
    logger.debug(f"Product {product_id} deleted")
    return {"message": "Product deleted successfully"}

@app.post("/inventory/reconcile")
async def reconcile_inventory(products: List[ProductInput], user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    UPDATED: Smart reconcile с обнаружением дубликатов.

    Returns:
    {
        "conflicts": [{"existing": {...}, "new": {...}, "suggested_action": "merge"}],
        "added": [...],
        "updated": [...],
        "message": "..."
    }

    Если conflicts не пустой - frontend должен показать диалог с выбором действия.
    """
    logger.debug(f"Reconciling inventory for user: {user.id}")
    new_products = [await product_service.create_product_from_input(p.model_dump(mode='json'), user.id, db) for p in products]
    result = await product_repo.reconcile(user.id, [p.model_dump(mode='json') for p in new_products], db)

    message = f"Added: {len(result['added'])}, Updated: {len(result['updated'])}"
    if result['conflicts']:
        message += f", Conflicts: {len(result['conflicts'])} (требуется выбор пользователя)"

    logger.info(f"Reconciled inventory for user {user.id} - {message}")

    return {
        "conflicts": result['conflicts'],
        "added": result['added'],
        "updated": result['updated'],
        "message": message
    }

class SetRemainingItem(BaseModel):
    name: str
    quantity_grams: float

@app.post("/inventory/set_remaining")
async def set_remaining_inventory(
    items: List[SetRemainingItem],
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Устанавливает (перезаписывает) остатки продуктов после готовки.
    В отличие от /inventory/reconcile (который добавляет), этот endpoint УСТАНАВЛИВАЕТ значение.
    Используется из экрана завершения готовки (простой режим).
    """
    updated = []
    deleted = []
    for item in items:
        normalized = item.name.lower().strip()
        product = db.query(Product).filter(
            Product.user_id == user.id,
            Product.normalized_name == normalized
        ).first()
        if not product:
            # Fallback: поиск по имени (без нормализации)
            product = db.query(Product).filter(
                Product.user_id == user.id,
                Product.name.ilike(f"%{item.name}%")
            ).first()
        if product:
            if item.quantity_grams <= 0:
                # Удаляем продукт — нулевые значения засоряют инвентарь
                # (показывают "частично", хотя продукта нет)
                db.delete(product)
                deleted.append(product.normalized_name or product.name)
            else:
                product.quantity_grams = item.quantity_grams
                product.last_updated = datetime.utcnow()
                updated.append(product.normalized_name or product.name)
        elif item.quantity_grams > 0:
            # Продукт не найден, но пользователь указал остаток > 0.
            # Такое бывает когда confirm_cooked(success=true) уже удалил продукт
            # (qty стало 0), но пользователь сказал что что-то всё же осталось.
            # Воссоздаём продукт с указанным остатком.
            new_product = Product(
                id=str(uuid.uuid4()),
                name=normalized,
                normalized_name=normalized,
                quantity_grams=item.quantity_grams,
                zone="unassigned",
                user_id=user.id,
                last_updated=datetime.utcnow(),
            )
            db.add(new_product)
            updated.append(normalized)
            logger.info(f"[SET_REMAINING] Re-created product '{normalized}' with {item.quantity_grams}g (was deleted by confirm_cooked)")
    db.commit()
    logger.info(f"Set remaining for user {user.id}: {len(updated)} updated, {len(deleted)} deleted / {len(items)} total")
    return {"status": "ok", "updated": updated, "deleted": deleted, "total": len(items)}

@app.post("/inventory/from_receipt")
async def upload_receipt(file: UploadFile = File(...), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    НОВЫЙ ENDPOINT (FIX #7): Загрузка чека для OCR парсинга.

    STUB: Возвращает mock данные для bulk_add в product_repo.
    В будущем: интеграция с OCR API (Tesseract, Google Vision, Yandex OCR).

    Returns: {
        "items": [
            {"name": "Молоко", "quantity": 1.0, "unit": "л"},
            {"name": "Хлеб", "quantity": 1.0, "unit": "шт"},
            ...
        ],
        "status": "stub",
        "message": "OCR integration pending"
    }
    """
    logger.debug(f"Receipt upload by user {user.id}, file: {file.filename}")

    # STUB: Mock OCR result (replace с real OCR API)
    mock_items = [
        {"name": "Молоко", "quantity": 1.0, "unit": "л"},
        {"name": "Хлеб белый", "quantity": 1.0, "unit": "шт"},
        {"name": "Яйца", "quantity": 10.0, "unit": "шт"},
        {"name": "Картофель", "quantity": 2.0, "unit": "кг"}
    ]

    logger.info(f"OCR stub returned {len(mock_items)} items from receipt")
    return {"items": mock_items, "status": "stub", "message": "OCR integration pending"}

# PURCHASE (BUFFER) ENDPOINTS
@app.get("/new_purchases/{user_id}")
async def get_new_purchases(user_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user_id != user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    purchases = await purchase_repo.get_by_user(user_id, db)
    logger.debug(f"New purchases for user {user_id}: {len(purchases)}")
    return purchases

@app.post("/new_purchases/add")
async def add_to_new_purchases(product: ProductInput, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    purchase = await purchase_service.create_purchase_from_input(product.model_dump(mode='json'), user.id, db)
    logger.info(f"Added to new purchases: {purchase.name}")
    return {"message": "Purchase added successfully"}

@app.post("/new_purchases/add/receipt")
async def add_from_receipt(items: List[ReceiptItem], user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    logger.debug(f"Adding {len(items)} items from receipt")
    added_purchases = []
    for item in items:
        try:
            purchase = await purchase_service.create_purchase_from_input(item.model_dump(mode='json'), user.id, db)
            added_purchases.append(purchase.name)
        except Exception as e:
            logger.warning(f"Failed to add {item.name}: {e}")

    logger.info(f"Added {len(added_purchases)} purchases from receipt")
    return {"message": f"Purchases added: {len(added_purchases)}", "added": added_purchases}

@app.post("/new_purchases/move_to_inventory")
async def move_to_inventory(data: MoveToInventoryInput, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    logger.debug(f"Moving product {data.product_id} to inventory zone {data.zone}")
    purchase = await purchase_repo.get_by_id(data.product_id, db)
    if not purchase or purchase.user_id != user.id:
        raise HTTPException(status_code=404, detail="Purchase not found or access denied")
    product = Product(**purchase.model_dump(mode='json'))
    product.zone = data.zone
    await product_repo.add(product, db)
    await purchase_repo.delete(data.product_id, db)
    logger.info(f"Moved product {data.product_id} to zone {data.zone}")
    return {"message": f"Product {product.name} moved to zone {data.zone}"}

@app.delete("/new_purchases/single/{product_id}")
async def delete_single_purchase(product_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    logger.debug(f"Deleting purchase {product_id}")
    purchase = await purchase_repo.get_by_id(product_id, db)
    if not purchase or purchase.user_id != user.id:
        raise HTTPException(status_code=404, detail="Purchase not found or access denied")

    await purchase_repo.delete(product_id, db)
    logger.info(f"Deleted purchase {product_id}")
    return {"message": "Purchase deleted successfully"}

@app.delete("/new_purchases/{user_id}")
async def clear_new_purchases(user_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user_id != user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    await purchase_repo.clear(user_id, db)
    return {"message": "New purchases cleared"}

# CONSUMPTION ENDPOINTS
@app.get("/recipes/history/{user_id}")
async def get_recipe_history(user_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user_id != user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    history = await consumption_service.get_history(user_id, db)
    result = [
        {
            "recipe_id": h["recipe_id"],
            "title": h["recipe_title"],
            "status": h.get("status", "confirmed"),
            "date": h["consumed_at"]
        }
        for h in history
    ]
    return result

@app.post("/recipes/{recipe_id}/consume")
async def consume_recipe(recipe_id: str, data: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    UPDATED: Публикует событие RECIPE_COMPLETED после успешного consume.
    Также публикует PRODUCT_USED для каждого использованного ингредиента.
    """
    logger.debug(f"Consuming recipe {recipe_id} for user: {user.id}")
    confirm = data.get("confirm", False)
    result = await consumption_service.consume_recipe(recipe_id, user.id, confirm, db)

    # Если confirm=True - рецепт завершён, публикуем события
    if confirm and result.get("status") == "success":
        from core.utils.events import EventBus

        # Get recipe details для title
        recipe = await recipe_repo.get_by_id(recipe_id, db)

        # Publish RECIPE_COMPLETED
        await EventBus.publish(EventBus.RECIPE_COMPLETED, {
            "user_id": user.id,
            "recipe_id": recipe_id,
            "recipe_title": recipe.title if recipe else "Unknown",
            "db_session": db
        })

        # Publish PRODUCT_USED для каждого ингредиента (если есть в result)
        used_ingredients = result.get("used_ingredients", [])
        for ing in used_ingredients:
            await EventBus.publish(EventBus.PRODUCT_USED, {
                "product_id": ing.get("product_id"),
                "quantity_used": ing.get("quantity_used"),
                "db_session": db
            })

    return result

@app.post("/recipes/{recipe_id}/confirm_consumption")
async def confirm_consumption(recipe_id: str, data: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    logger.debug(f"Confirming consumption of recipe {recipe_id}")
    confirmed = data.get("confirmed", False)
    await consumption_service.confirm_consumption(user.id, recipe_id, confirmed, db)
    return {"message": "Consumption confirmed"}

# USER SETTINGS ENDPOINTS
@app.get("/user/settings")
async def get_user_settings(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    НОВЫЙ ENDPOINT: Получить настройки пользователя (anketa).

    Returns:
    {
        "age": int,
        "favorite_store": str,
        "delivery_method": str,
        "theme": str,
        "recipe_display_mode": str
    }
    """
    logger.debug(f"Fetching settings for user: {user.id}")
    return {
        "age": user.age,
        "favorite_store": user.favorite_store or "Пятёрочка",
        "delivery_method": user.delivery_method or "доставка",
        "theme": user.theme or "system",
        "recipe_display_mode": user.recipe_display_mode or "single",
        "selected_recipe_id": user.selected_recipe_id  # FIXED #4: Добавлен для match front
    }

@app.put("/user/settings")
async def update_user_settings(settings: UserSettings, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    НОВЫЙ ENDPOINT: Обновить настройки пользователя.

    Input:
    {
        "age": 25,
        "favorite_store": "Магнит",
        "delivery_method": "самовывоз",
        "theme": "dark",
        "recipe_display_mode": "three"
    }

    Поля опциональны - обновляются только переданные.
    """
    logger.debug(f"Updating settings for user: {user.id}")

    # Обновляем только переданные поля
    if settings.age is not None:
        user.age = settings.age
    if settings.favorite_store is not None:
        user.favorite_store = settings.favorite_store
    if settings.delivery_method is not None:
        user.delivery_method = settings.delivery_method
    if settings.theme is not None:
        user.theme = settings.theme
    if settings.recipe_display_mode is not None:
        user.recipe_display_mode = settings.recipe_display_mode
    # FIXED #5: Добавлено обновление selected_recipe_id
    if settings.selected_recipe_id is not None:
        user.selected_recipe_id = settings.selected_recipe_id

    db.commit()
    db.refresh(user)

    logger.info(f"Settings updated for user {user.id}")
    return {"message": "Settings updated successfully", "settings": {
        "age": user.age,
        "favorite_store": user.favorite_store,
        "delivery_method": user.delivery_method,
        "theme": user.theme,
        "recipe_display_mode": user.recipe_display_mode,
        "selected_recipe_id": user.selected_recipe_id  # FIXED #5: Добавлено в response
    }}

# SHOPPING LIST ENDPOINTS

@app.post("/recipes/{recipe_id}/create_shopping_list")
async def create_shopping_list(recipe_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    FIXED: Создать и СОХРАНИТЬ список покупок для рецепта.
    Вызывается при нажатии "Заказать" в recipe_detail_screen.

    ВАЖНО: save_to_db=True - сохраняет в user_shopping_list!
    """
    logger.info(f"Creating and SAVING shopping list for recipe {recipe_id}, user {user.id}")
    shopping_list = await recipe_service.generate_shopping_for_recipe(recipe_id, user.id, db, save_to_db=True)
    return {"status": "success", "items_count": len(shopping_list), "items": shopping_list}


@app.get("/shopping_list/{user_id}")
async def get_shopping_list(user_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    ПЕРЕПИСАНО: Получить список покупок СГРУППИРОВАННЫЙ ПО РЕЦЕПТАМ.

    Возвращает только те продукты, которые были явно добавлены через кнопку "Заказать".

    Структура ответа:
    [
      {
        "recipe_id": "xxx",
        "recipe_title": "Яичница в хлебе",
        "created_at": "2025-01-10T12:00:00",
        "items_count": 3,
        "items": [
          {"id": 1, "name": "яйца", "display_quantity": "2 шт", ...},
          ...
        ]
      }
    ]
    """
    if user_id != user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    logger.debug(f"Fetching shopping list for user: {user_id}")

    from core.db.shopping_list_model import UserShoppingList
    from core.db.recipe_model import Recipe
    from collections import defaultdict

    # Получаем ВСЕ элементы (включая купленные) для отображения прогресса
    items = db.query(UserShoppingList).filter(
        UserShoppingList.user_id == user_id
    ).order_by(UserShoppingList.created_at.desc()).all()

    # Группируем по recipe_id
    grouped = defaultdict(list)
    recipe_meta = {}  # Храним мета-данные рецепта (title, created_at)

    for item in items:
        recipe_id = item.recipe_id or "unknown"

        # Получаем название рецепта (один раз на рецепт)
        if recipe_id not in recipe_meta:
            recipe = db.query(Recipe).filter(Recipe.id == recipe_id).first()
            recipe_meta[recipe_id] = {
                "recipe_title": recipe.title if recipe else "Неизвестный рецепт",
                "created_at": item.created_at  # Берём дату первого элемента
            }

        # Умное отображение количества
        unit = item.unit or "г"
        display_qty = smart_display_quantity(
            quantity_grams=item.quantity_grams,
            normalized_name=item.normalized_name,
            original_unit=unit
        )

        grouped[recipe_id].append({
            "id": item.id,
            "name": item.ingredient_name,
            "normalized_name": item.normalized_name,
            "quantity_grams": item.quantity_grams,
            "unit": unit,
            "display_quantity": display_qty,
            "foodon_uri": item.foodon_uri,
            "is_purchased": item.is_purchased,
            "store_suggestion": item.store_suggestion
        })

    # Формируем итоговый список, сортированный по дате (новые сверху)
    result = []
    for recipe_id, items_list in grouped.items():
        meta = recipe_meta.get(recipe_id, {})
        result.append({
            "recipe_id": recipe_id,
            "recipe_title": meta.get("recipe_title", "Неизвестный рецепт"),
            "created_at": meta.get("created_at").isoformat() if meta.get("created_at") else None,
            "items_count": len(items_list),
            "items": items_list
        })

    # Сортируем по дате создания (новые первыми)
    result.sort(key=lambda x: x["created_at"] or "", reverse=True)

    logger.info(f"Shopping list for user {user_id}: {len(result)} recipes, {sum(r['items_count'] for r in result)} items total")
    return result


@app.patch("/shopping_list/item/{item_id}")
async def update_shopping_list_item(item_id: int, data: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    Обновить статус покупки элемента списка.

    Body: {"is_purchased": 0 или 1}
    """
    from core.db.shopping_list_model import UserShoppingList

    item = db.query(UserShoppingList).filter(UserShoppingList.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")

    if item.user_id != user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    is_purchased = data.get("is_purchased", 0)
    item.is_purchased = is_purchased
    db.commit()

    logger.debug(f"Shopping list item {item_id} updated: is_purchased={is_purchased}")
    return {"status": "success", "item_id": item_id, "is_purchased": is_purchased}


@app.delete("/shopping_list/recipe/{recipe_id}")
async def delete_shopping_list_by_recipe(recipe_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    Удалить все элементы списка покупок для конкретного рецепта.
    """
    from core.db.shopping_list_model import UserShoppingList

    deleted = db.query(UserShoppingList).filter(
        UserShoppingList.user_id == user.id,
        UserShoppingList.recipe_id == recipe_id
    ).delete()

    db.commit()

    logger.info(f"Deleted {deleted} shopping list items for recipe {recipe_id}, user {user.id}")
    return {"status": "success", "deleted_count": deleted}


@app.get("/shopping_list/{user_id}/share")
async def get_shopping_list_share_text(user_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    Генерирует форматированный текст списка покупок для отправки в Telegram.

    Возвращает:
    {
        "text": "🛒 Список покупок\n📌 Рецепт: ...",
        "items_count": 5,
        "recipes_count": 2
    }
    """
    if user_id != user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    from core.db.shopping_list_model import UserShoppingList
    from core.db.recipe_model import Recipe
    from collections import defaultdict

    # Получаем все непокупленные элементы
    items = db.query(UserShoppingList).filter(
        UserShoppingList.user_id == user_id,
        UserShoppingList.is_purchased == 0
    ).order_by(UserShoppingList.created_at.desc()).all()

    if not items:
        return {"text": "Список покупок пуст", "items_count": 0, "recipes_count": 0}

    # Группируем по recipe_id
    grouped = defaultdict(list)
    recipe_titles = {}

    for item in items:
        recipe_id = item.recipe_id or "unknown"

        if recipe_id not in recipe_titles:
            recipe = db.query(Recipe).filter(Recipe.id == recipe_id).first()
            recipe_titles[recipe_id] = recipe.title if recipe else "Разное"

        unit = item.unit or "г"
        display_qty = smart_display_quantity(
            quantity_grams=item.quantity_grams,
            normalized_name=item.normalized_name,
            original_unit=unit
        )

        grouped[recipe_id].append({
            "name": item.ingredient_name,
            "display_quantity": display_qty
        })

    # Формируем текст
    lines = ["🛒 Список покупок", ""]

    for recipe_id, items_list in grouped.items():
        title = recipe_titles.get(recipe_id, "Разное")
        if title != "Разное":
            lines.append(f"📌 {title}:")

        for item in items_list:
            lines.append(f"  • {item['name']} — {item['display_quantity']}")
        lines.append("")

    lines.append("📱 Отправлено из Salt App")

    return {
        "text": "\n".join(lines),
        "items_count": len(items),
        "recipes_count": len(grouped)
    }


# METRICS ENDPOINTS
@app.post("/metrics/log")
async def log_event(data: dict, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    НОВЫЙ ENDPOINT: Логирование пользовательских событий для метрик.

    Input:
    {
        "event_type": "recipe_opened" | "store_link_clicked" | "product_added" | etc,
        "params": {
            "recipe_id": "...",
            "recipe_title": "...",
            "store_name": "Пятёрочка",
            ...
        }
    }

    События:
    - recipe_opened
    - recipe_steps_opened (начал готовить)
    - recipe_completed
    - store_link_clicked
    - product_added
    - product_from_receipt
    - zone_changed
    - shopping_list_generated
    - notification_shown
    - notification_clicked
    """
    from core.db.event_log_model import EventLog

    event_type = data.get("event_type")
    params = data.get("params", {})

    if not event_type:
        raise HTTPException(status_code=400, detail="event_type is required")

    event_log = EventLog(
        user_id=user.id,
        event_type=event_type,
        params=params
    )

    db.add(event_log)
    db.commit()

    logger.info(f"Event logged: {event_type} for user {user.id}")
    return {"message": "Event logged successfully"}

@app.get("/metrics/stats/{user_id}")
async def get_user_stats(user_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    НОВЫЙ ENDPOINT: Получить статистику событий пользователя.

    Returns:
    {
        "total_events": int,
        "by_type": {
            "recipe_opened": 25,
            "store_link_clicked": 10,
            ...
        },
        "recent_events": [...]
    }
    """
    from core.db.event_log_model import EventLog
    from sqlalchemy import func

    if user_id != user.id:
        raise HTTPException(status_code=403, detail="Access denied")

    # Общее количество событий
    total_events = db.query(EventLog).filter(EventLog.user_id == user_id).count()

    # Группировка по типу
    events_by_type = db.query(EventLog.event_type, func.count(EventLog.id)).filter(
        EventLog.user_id == user_id
    ).group_by(EventLog.event_type).all()

    by_type = {event_type: count for event_type, count in events_by_type}

    # Последние 10 событий
    recent_events = db.query(EventLog).filter(EventLog.user_id == user_id).order_by(
        EventLog.created_at.desc()
    ).limit(10).all()

    recent_list = [
        {
            "event_type": e.event_type,
            "params": e.params,
            "created_at": e.created_at.isoformat()
        }
        for e in recent_events
    ]

    logger.debug(f"Stats for user {user_id}: {total_events} events")
    return {
        "total_events": total_events,
        "by_type": by_type,
        "recent_events": recent_list
    }


# ==================== Metrics Endpoint ====================

@app.post("/metrics")
async def log_metrics(
    data: Dict,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    ✅ FIX: Endpoint для логирования метрик из Flutter.
    Заглушка для analytics - просто логирует событие и возвращает 200 OK.

    Example request:
    {
        "event_type": "recipe_viewed",
        "recipe_id": "123",
        "timestamp": "2025-12-29T17:56:48.008Z"
    }
    """
    event_type = data.get("event_type", "unknown")
    logger.info(f"[METRICS] User {user.id}: {event_type} - {data}")

    # Можно сохранить в EventLog если нужно
    # event = EventLog(
    #     user_id=user.id,
    #     event_type=event_type,
    #     metadata=data
    # )
    # db.add(event)
    # db.commit()

    return {
        "status": "success",
        "message": "Metric logged"
    }


# ─────────────────────────────────────────────
# КБЖУ — batch populate (admin endpoint)
# ─────────────────────────────────────────────
class KbzhuPopulateRequest(BaseModel):
    limit: int = 0          # 0 = все рецепты
    overwrite: bool = False # True = перезаписывать уже заполненные

@app.post("/admin/recipes/populate_kbzhu")
async def admin_populate_kbzhu(
    req: KbzhuPopulateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Batch-заполнение КБЖУ через OpenRouter/Gemini для всех рецептов.
    Работает в фоне — вернёт статус задачи.
    """
    result = await populate_kbzhu(db, limit=req.limit, overwrite=req.overwrite)
    # Обновляем embeddings после заполнения КБЖУ
    try:
        embedding_service.fit(db)
    except Exception as e:
        logger.warning(f"[EMBEDDING] Re-fit failed after kbzhu: {e}")
    return result


@app.get("/recipes/{recipe_id}/kbzhu")
async def get_recipe_kbzhu(
    recipe_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Возвращает КБЖУ конкретного рецепта (на порцию и на всё блюдо)."""
    from core.db.recipe_model import Recipe as RecipeDB
    recipe = db.query(RecipeDB).filter(RecipeDB.id == recipe_id).first()
    if not recipe:
        raise HTTPException(status_code=404, detail="Recipe not found")

    servings = recipe.kbzhu_servings or 4
    return {
        "recipe_id": recipe_id,
        "title": recipe.title,
        "servings": servings,
        "per_serving": {
            "calories": round(recipe.kbzhu_calories / servings, 1) if recipe.kbzhu_calories else None,
            "protein":  round(recipe.kbzhu_protein  / servings, 1) if recipe.kbzhu_protein  else None,
            "fat":      round(recipe.kbzhu_fat       / servings, 1) if recipe.kbzhu_fat      else None,
            "carbs":    round(recipe.kbzhu_carbs     / servings, 1) if recipe.kbzhu_carbs    else None,
        },
        "total": {
            "calories": recipe.kbzhu_calories,
            "protein":  recipe.kbzhu_protein,
            "fat":      recipe.kbzhu_fat,
            "carbs":    recipe.kbzhu_carbs,
        }
    }


@app.get("/recipes/{recipe_id}/similar")
async def get_similar_recipes(
    recipe_id: str,
    limit: int = 5,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Похожие рецепты по TF-IDF эмбеддингам."""
    similar = embedding_service.get_similar_recipes(recipe_id, top_n=limit)
    if not similar:
        return []

    from core.db.recipe_model import Recipe as RecipeDB
    result = []
    for item in similar:
        r = db.query(RecipeDB).filter(RecipeDB.id == item["recipe_id"]).first()
        if r:
            result.append({
                "id": r.id,
                "title": r.title,
                "image_url": r.image_url,
                "cooktime": r.cooktime,
                "similarity": round(item["similarity"], 3),
                "kbzhu_calories": r.kbzhu_calories,
            })
    return result


# IMPORTANT: Include routers AFTER all endpoint definitions
app.include_router(router)  # Auth router
app.include_router(recipe_flow_router)  # Recipe flow router (begin_cook, confirm_buy, confirm_cooked)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",  # FIXED: Слушаем на всех интерфейсах для доступа из Android-эмулятора (10.0.2.2)
        port=8000,
        log_level="debug",
        reload=True
    )
