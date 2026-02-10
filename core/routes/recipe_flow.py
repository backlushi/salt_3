# core/routes/recipe_flow.py
"""
Новые эндпоинты для flow рецептов:
- select recipe
- create shopping list (формирует список недостающих для order)
- order to store
- begin cook (показывает missing + полный список для ввода купленного)
- confirm_buy (купленное → сразу в инвентарь, БЕЗ вычитания)
- confirm_cooked (вычитает required_grams только при success=true)
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Dict, List, Optional
from datetime import datetime
from uuid import uuid4

# Database
from core.db.database import get_db
from core.db.user_model import User
from core.db.product_model import Product as ProductDB
from core.db.consumption_history_model import ConsumptionHistory
from core.db.shopping_list_model import UserShoppingList
from core.db.ingredient_uri_model import IngredientUri

# Services
from core.services.recipe_service import RecipeService
from core.services.shopping_service import ShoppingService
from core.services.product_service import ProductService

# Repositories
from core.repositories.recipe_repo import RecipeRepository
from core.repositories.product_repo import ProductRepository
from core.repositories.purchase_repo import PurchaseRepository

# Utils
from core.utils.auth import get_current_user
from core.utils.unit_conversion import convert_to_grams, get_smart_display_unit

import logging

logger = logging.getLogger(__name__)

# Инициализация
product_repo = ProductRepository()
purchase_repo = PurchaseRepository()
recipe_repo = RecipeRepository()
recipe_service = RecipeService(recipe_repo, product_repo, purchase_repo)
shopping_service = ShoppingService()
product_service = ProductService(product_repo)

router = APIRouter(prefix="/recipes", tags=["recipe_flow"])


# ==================== Pydantic Models ====================

class SelectRecipeRequest(BaseModel):
    """Запрос на выбор рецепта"""
    pass  # Только recipe_id из пути


class CreateShoppingListResponse(BaseModel):
    """Ответ на создание списка покупок"""
    shopping_list_id: int
    items_count: int
    store: str
    items: List[Dict]


class OrderRequest(BaseModel):
    """Запрос на заказ в магазин"""
    pass  # shopping_list_id из пути


class BoughtIngredient(BaseModel):
    """Купленный ингредиент

    ✅ UPDATED: Поддерживает оба варианта:
    - bought_grams (старый формат, для обратной совместимости)
    - bought_value (новый формат из begin_cook с умными единицами)

    ✅ FIX: ingredient_uri_id теперь Optional - может быть null если URI не найден
    """
    name: str
    normalized_name: str
    # Поддержка старого формата (bought_grams)
    bought_grams: Optional[float] = None
    bought_unit: str = "г"
    # Поддержка нового формата (bought_value - то же самое, что bought_grams)
    bought_value: Optional[float] = None  # ✅ Алиас для bought_grams
    ingredient_uri_id: Optional[int] = None  # ✅ FIX: Optional - может быть null!
    foodon_uri: str = ""

    def get_quantity(self) -> float:
        """Возвращает bought_value ИЛИ bought_grams (для совместимости)"""
        return self.bought_value if self.bought_value is not None else (self.bought_grams or 0.0)


class ConfirmBuyRequest(BaseModel):
    """Запрос на подтверждение купленного (добавить в инвентарь)"""
    # ✅ FIX: Flutter отправляет "bought_ingredients", backend ожидал "ingredients"
    # Поддерживаем оба варианта для обратной совместимости
    ingredients: Optional[List[BoughtIngredient]] = None
    bought_ingredients: Optional[List[BoughtIngredient]] = None


class ConfirmCookedRequest(BaseModel):
    """Запрос на подтверждение приготовления"""
    success: bool


# ==================== Endpoints ====================

@router.post("/{recipe_id}/select")
async def select_recipe(
    recipe_id: str,
    feed_type: str = "recommendations",  # "recommendations" или "best_matches"
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Выбрать рецепт - сделать его первым в указанной ленте.
    Устанавливает user.selected_recipe_id = recipe_id
    Устанавливает user.selected_feed = feed_type

    Args:
        recipe_id: ID рецепта
        feed_type: "recommendations" или "best_matches" - из какой ленты выбран
    """
    try:
        # Валидация feed_type
        if feed_type not in ["recommendations", "best_matches"]:
            raise HTTPException(
                status_code=400,
                detail="feed_type must be 'recommendations' or 'best_matches'"
            )

        # Проверяем существование рецепта
        recipe = await recipe_repo.get_by_id(recipe_id, db)
        if not recipe:
            raise HTTPException(status_code=404, detail="Recipe not found")

        # ✅ FIX: Перезагружаем пользователя в текущей сессии
        # current_user из get_current_user() привязан к другой сессии
        user = db.query(User).filter(User.id == current_user.id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        # Обновляем выбранный рецепт и ленту у пользователя
        user.selected_recipe_id = recipe_id
        user.selected_feed = feed_type  # ✅ NEW: Сохраняем из какой ленты выбран
        db.commit()
        db.refresh(user)

        logger.info(f"User {user.id} selected recipe {recipe_id} from feed {feed_type}")

        return {
            "status": "success",
            "message": "Recipe selected",
            "selected_recipe_id": recipe_id,
            "selected_feed": feed_type
        }

    except Exception as e:
        logger.error(f"Error selecting recipe: {e}")
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/unselect")
async def unselect_recipe(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Отменить выбор рецепта.
    Устанавливает user.selected_recipe_id = None
    """
    try:
        user = db.query(User).filter(User.id == current_user.id).first()
        if not user:
            raise HTTPException(status_code=404, detail="User not found")

        # Сбрасываем выбранный рецепт
        user.selected_recipe_id = None
        db.commit()
        db.refresh(user)

        logger.info(f"User {user.id} unselected recipe")

        return {
            "status": "success",
            "message": "Recipe unselected",
            "selected_recipe_id": None
        }

    except Exception as e:
        logger.error(f"Error unselecting recipe: {e}")
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{recipe_id}/create_shopping_list", response_model=CreateShoppingListResponse)
async def create_shopping_list(
    recipe_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    КНОПКА "НУЖНО ДОКУПИТЬ ПРОДУКТЫ":
    Создать список покупок из недостающих ингредиентов.
    Формирует список missing → отправляет в orders.
    Использует user.favorite_store для рекомендации магазина.
    """
    try:
        # Получаем рецепт
        recipe = await recipe_repo.get_by_id(recipe_id, db)
        if not recipe:
            raise HTTPException(status_code=404, detail="Recipe not found")

        # Получаем merged inventory для matching
        products = await product_repo.get_merged_inventory(current_user.id, db)

        # Вычисляем недостающие ингредиенты
        missing_ingredients = []
        for ing in recipe.ingredients:
            # Ищем текущее количество
            current_qty = 0.0
            for p in products:
                if p.normalized_name.lower() == ing.normalized_name.lower():
                    current_qty = p.quantity_grams
                    break

            # Если не хватает → добавляем в список покупок
            if current_qty < ing.quantity_grams:
                shortage = ing.quantity_grams - current_qty
                missing_ingredients.append({
                    "name": ing.name,
                    "normalized_name": ing.normalized_name,
                    "quantity": shortage,  # Только недостающее количество
                    "unit": "г",
                    "foodon_uri": ing.foodon_uri or ""
                })

        # Создаём список покупок
        store = current_user.favorite_store or "Пятёрочка"
        shopping_items = shopping_service.create_shopping_list_from_missing(
            db=db,
            user_id=current_user.id,
            recipe_id=recipe_id,
            missing_ingredients=missing_ingredients,
            store_suggestion=store
        )

        items_data = [
            {
                "id": item.id,
                "name": item.ingredient_name,
                "quantity": item.quantity_grams,
                "unit": "г",
                "store": item.store_suggestion
            }
            for item in shopping_items
        ]

        logger.info(f"Created shopping list for user {current_user.id}, recipe {recipe_id}: {len(shopping_items)} items")

        return CreateShoppingListResponse(
            shopping_list_id=shopping_items[0].id if shopping_items else 0,
            items_count=len(shopping_items),
            store=store,
            items=items_data
        )

    except Exception as e:
        logger.error(f"Error creating shopping list: {e}")
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/shopping_lists/{list_id}/order")
async def order_shopping_list(
    list_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Заказать список покупок в магазин.
    Логирует заказ в consumption_history со статусом 'ordered'.
    """
    try:
        # Получаем элементы списка покупок
        shopping_items = db.query(UserShoppingList).filter(
            UserShoppingList.user_id == current_user.id,
            UserShoppingList.id >= list_id,
            UserShoppingList.is_purchased == 0
        ).all()

        if not shopping_items:
            raise HTTPException(status_code=404, detail="Shopping list not found or empty")

        # Получаем recipe_id из первого элемента
        recipe_id = shopping_items[0].recipe_id
        if not recipe_id:
            raise HTTPException(status_code=400, detail="Shopping list not linked to recipe")

        # Получаем название рецепта
        recipe = await recipe_repo.get_by_id(recipe_id, db)
        recipe_title = recipe.title if recipe else "Unknown Recipe"

        # Логируем в историю
        history_entry = shopping_service.log_order_to_history(
            db=db,
            user_id=current_user.id,
            recipe_id=recipe_id,
            recipe_title=recipe_title,
            shopping_items=shopping_items
        )

        logger.info(f"Logged order to history: {history_entry.id} for user {current_user.id}")

        return {
            "status": "success",
            "message": "Order logged to history",
            "history_id": history_entry.id,
            "recipe_title": recipe_title,
            "items_count": len(shopping_items),
            "created_at": history_entry.consumed_at.isoformat()
        }

    except Exception as e:
        logger.error(f"Error ordering shopping list: {e}")
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{recipe_id}/begin_cook")
async def begin_cook(
    recipe_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    КНОПКА "ПРИГОТОВИТЬ":

    ✅ ОБНОВЛЕНО: Показывает ТОЛЬКО недостающие/отсутствующие ингредиенты.

    1. Бэк проверяет инвентарь и возвращает ТОЛЬКО то, чего не хватает или нет вообще
    2. Разделяет на 2 категории:
       - insufficient (!) - есть, но мало (current < required)
       - completely_missing (✗) - нет вообще (current = 0)
    3. Для каждого возвращает:
       - required_grams/required_unit - сколько нужно по рецепту
       - current_grams - сколько уже есть (для insufficient)
       - shortage - сколько не хватает
       - bought_grams/bought_unit - поля для ввода купленного

    Пользователь может пропустить ингредиент, если это "по вкусу" (bought_grams = 0).
    """
    try:
        # Получаем рецепт
        recipe = await recipe_repo.get_by_id(recipe_id, db)
        if not recipe:
            raise HTTPException(status_code=404, detail="Recipe not found")

        # Получаем merged inventory
        products = await product_repo.get_merged_inventory(current_user.id, db)

        # НОВАЯ ЛОГИКА: Собираем ТОЛЬКО недостающие
        insufficient = []       # ! - есть, но мало
        completely_missing = []  # ✗ - нет вообще

        for ing in recipe.ingredients:
            # Ищем текущее количество в инвентаре
            current_qty = 0.0
            for p in products:
                if p.normalized_name.lower() == ing.normalized_name.lower():
                    current_qty = p.quantity_grams
                    break

            # ✅ ПОКАЗЫВАЕМ ТОЛЬКО ЕСЛИ НЕ ХВАТАЕТ
            if current_qty < ing.quantity_grams:
                shortage = ing.quantity_grams - current_qty

                # ✅ УМНОЕ ОТОБРАЖЕНИЕ: автовыбор единицы (ст.л, ч.л, л, г)
                smart_required = get_smart_display_unit(ing.quantity_grams, ing.normalized_name)
                smart_shortage = get_smart_display_unit(shortage, ing.normalized_name)
                smart_current = get_smart_display_unit(current_qty, ing.normalized_name) if current_qty > 0 else None

                ingredient_data = {
                    "name": ing.name,
                    "normalized_name": ing.normalized_name,
                    # Хранение в граммах (эталон)
                    "required_grams": ing.quantity_grams,
                    "current_grams": current_qty,
                    "shortage_grams": shortage,
                    # Умное отображение (ст.л, ч.л, л, г)
                    "required_display": smart_required["formatted"],  # "1 ст.л."
                    "required_value": smart_required["value"],        # 1.0
                    "required_unit": smart_required["unit"],          # "ст.л."
                    "shortage_display": smart_shortage["formatted"],  # "0.5 ст.л."
                    "current_display": smart_current["formatted"] if smart_current else "0 г",
                    # Поля для ввода купленного
                    "foodon_uri": ing.foodon_uri or "",
                    "ingredient_uri_id": ing.ingredient_uri_id,
                    "bought_value": smart_shortage["value"],  # ✅ Предзаполнено shortage в умной единице
                    "bought_unit": smart_shortage["unit"]     # ✅ Умная единица (ст.л, ч.л, г)
                }

                # Разделяем на 2 категории
                if current_qty == 0:
                    completely_missing.append(ingredient_data)  # ✗ Нет вообще
                else:
                    insufficient.append(ingredient_data)  # ! Есть, но мало

        total_missing_count = len(insufficient) + len(completely_missing)

        logger.info(
            f"Begin cook for recipe {recipe_id}: "
            f"insufficient={len(insufficient)}, completely_missing={len(completely_missing)}"
        )

        # ✅ ДОБАВЛЕНО: Поле "missing" для совместимости с Flutter (объединяет insufficient + completely_missing)
        all_missing = insufficient + completely_missing

        # Если всё есть → можно сразу готовить
        if total_missing_count == 0:
            return {
                "status": "ready",
                "message": "Всё есть, начинаем готовить!",
                "recipe_id": recipe_id,
                "recipe_title": recipe.title,
                "insufficient": [],
                "completely_missing": [],
                "missing": [],  # ✅ Для совместимости
                "hint": ""
            }

        # Есть недостающие → показываем модал
        return {
            "status": "need_fill",
            "message": "Купили недостающее?",
            "recipe_id": recipe_id,
            "recipe_title": recipe.title,
            "insufficient": insufficient,  # ! - докупить (есть, но мало)
            "completely_missing": completely_missing,  # ✗ - купить (нет вообще)
            "missing": all_missing,  # ✅ СОВМЕСТИМОСТЬ: для старого Flutter кода
            "ingredients_to_fill": all_missing,  # ✅ FLUTTER ОЖИДАЕТ ЭТО ПОЛЕ!
            "hint": "💡 Заполните, сколько купили. Оставьте 0 если 'по вкусу' или пропустить."
        }

    except Exception as e:
        logger.error(f"Error in begin_cook: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{recipe_id}/confirm_buy")
async def confirm_buy(
    recipe_id: str,
    request: ConfirmBuyRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    ПРАВИЛЬНАЯ ЛОГИКА: Подтвердить купленное → СРАЗУ добавить в инвентарь (products).

    ✅ НЕ вычитает required_grams! Просто добавляет bought_grams в инвентарь.
    ✅ Вычитание произойдет только при confirm_cooked (если success=true).
    ✅ Купил больше → остаток автоматически остаётся в инвентаре.

    User может ввести в любых единицах (литры, штуки, стаканы, ст.л.),
    автоматически конвертируется в граммы через convert_to_grams().

    Request example:
    {
        "ingredients": [
            {
                "name": "молоко",
                "normalized_name": "молоко",
                "bought_grams": 1,  # quantity
                "bought_unit": "л",  # → 1000г
                "ingredient_uri_id": 123,
                "foodon_uri": "FOODON_xxx"
            }
        ]
    }
    """
    try:
        # Получаем рецепт (для валидации)
        recipe = await recipe_repo.get_by_id(recipe_id, db)
        if not recipe:
            raise HTTPException(status_code=404, detail="Recipe not found")

        # ✅ FIX: Поддерживаем оба варианта (ingredients или bought_ingredients)
        # CRITICAL: Use "is not None" instead of truthiness (empty list [] is falsy!)
        items = request.bought_ingredients if request.bought_ingredients is not None else request.ingredients

        # ✅ ЛОГИРОВАНИЕ: смотрим что пришло от Flutter
        logger.debug(f"confirm_buy request: bought_ingredients={request.bought_ingredients}, ingredients={request.ingredients}")
        logger.debug(f"confirm_buy items count: {len(items) if items is not None else 'None'}")

        # ✅ ИСПРАВЛЕНО: разрешаем пустой массив (пользователь пропустил все)
        if items is None:
            raise HTTPException(status_code=400, detail="Either 'ingredients' or 'bought_ingredients' must be provided")

        # Если пустой массив -> пользователь пропустил все, сразу возвращаем success
        if len(items) == 0:
            logger.info(f"confirm_buy: user skipped all ingredients for recipe {recipe_id}")
            return {
                "status": "skipped",
                "message": "Все ингредиенты пропущены",
                "recipe_id": recipe_id,
                "added_count": 0
            }

        added_count = 0

        for item in items:
            # ✅ Поддерживаем оба варианта: bought_value (новый) и bought_grams (старый)
            quantity = item.get_quantity()

            # Пропускаем, если пользователь не заполнил количество
            if not quantity or quantity <= 0:
                logger.debug(f"Skipped {item.name}: quantity is 0 or missing")
                continue

            # ✅ Конвертируем bought в граммы (любая единица → граммы)
            bought_qty_grams = convert_to_grams(
                quantity=quantity,
                unit=item.bought_unit,
                ingredient_name=item.normalized_name
            )

            logger.info(f"[UNIT_CONVERSION] {item.name}: {quantity} {item.bought_unit} -> {bought_qty_grams}g")

            # ✅ FIX: Ищем существующий продукт с fallback стратегией (как в confirm_cooked)
            existing_product = None

            # 1. По ingredient_uri_id (если есть)
            if item.ingredient_uri_id:
                existing_product = db.query(ProductDB).filter(
                    ProductDB.user_id == current_user.id,
                    ProductDB.ingredient_uri_id == item.ingredient_uri_id
                ).first()
                if existing_product:
                    logger.debug(f"[FOUND] {item.name} by ingredient_uri_id={item.ingredient_uri_id}")

            # 2. По foodon_uri через JOIN (fallback)
            if not existing_product and item.foodon_uri and item.foodon_uri != "не найдено":
                existing_product = db.query(ProductDB).join(
                    IngredientUri, ProductDB.ingredient_uri_id == IngredientUri.id
                ).filter(
                    ProductDB.user_id == current_user.id,
                    IngredientUri.foodon_uri == item.foodon_uri
                ).first()
                if existing_product:
                    logger.debug(f"[FOUND] {item.name} by foodon_uri={item.foodon_uri}")

            # 3. По normalized_name (последний fallback)
            if not existing_product and item.normalized_name:
                existing_product = db.query(ProductDB).filter(
                    ProductDB.user_id == current_user.id,
                    ProductDB.normalized_name == item.normalized_name
                ).first()
                if existing_product:
                    logger.debug(f"[FOUND] {item.name} by normalized_name={item.normalized_name}")

            if existing_product:
                # ✅ СУММИРУЕМ с существующим (не заменяем!)
                existing_product.quantity_grams += bought_qty_grams
                existing_product.last_updated = datetime.utcnow()
                logger.info(f"[UPDATE] {item.name}: added {bought_qty_grams}г to existing (new total: {existing_product.quantity_grams}г)")
            else:
                # ✅ FIX: Если ingredient_uri_id = None, пытаемся найти по normalized_name
                final_uri_id = item.ingredient_uri_id
                if not final_uri_id and item.normalized_name:
                    # Ищем IngredientUri по normalized_name
                    uri_record = db.query(IngredientUri).filter(
                        IngredientUri.normalized_name == item.normalized_name.lower()
                    ).first()
                    if uri_record:
                        final_uri_id = uri_record.id
                        logger.debug(f"[URI_FOUND] {item.name} -> ingredient_uri_id={final_uri_id}")

                # ✅ Создаём новый продукт
                new_product = ProductDB(
                    id=str(uuid4()),
                    ingredient_uri_id=final_uri_id,  # Может быть None или найденный ID
                    name=item.name,
                    normalized_name=item.normalized_name,
                    quantity_grams=bought_qty_grams,
                    unit="г",
                    zone="unassigned",  # Зона будет назначена позже
                    user_id=current_user.id,
                    created_at=datetime.utcnow(),
                    last_updated=datetime.utcnow(),
                    is_opened=False
                    # ✅ FIXED: Удалён foodon_uri (нет такого поля в Product, URI доступен через ingredient_uri связь)
                )
                db.add(new_product)
                logger.info(f"[ADD] {item.name}: added {bought_qty_grams}г to inventory (uri_id={final_uri_id})")

            added_count += 1

        # ✅ Сразу коммитим в БД (купленное → в инвентарь)
        db.commit()

        logger.info(f"Confirm buy for recipe {recipe_id}: {added_count} ingredients added to inventory")

        return {
            "status": "bought_confirmed",
            "message": f"Купленное добавлено в инвентарь ({added_count} продуктов)",
            "recipe_id": recipe_id,
            "added_count": added_count
        }

    except Exception as e:
        logger.error(f"Error in confirm_buy: {e}")
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{recipe_id}/confirm_cooked")
async def confirm_cooked(
    recipe_id: str,
    request: ConfirmCookedRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    ПРАВИЛЬНАЯ ЛОГИКА: Подтвердить приготовление рецепта.

    ✅ Если success=true: ВЫЧИТАЕТ required_grams из products (инвентарь)
    ✅ Если success=false: НИЧЕГО НЕ ТРОГАЕТ (купленное остаётся в инвентаре)

    Купленное УЖЕ в инвентаре (добавлено через confirm_buy).
    Здесь только вычитаем использованное количество (required_grams).

    ✅ Остатки (bought > required) автоматически остаются в инвентаре.
    """
    try:
        # Получаем рецепт
        recipe = await recipe_repo.get_by_id(recipe_id, db)
        if not recipe:
            raise HTTPException(status_code=404, detail="Recipe not found")

        # ✅ Если успешно → вычитаем required_grams из инвентаря
        if request.success:
            consumed_count = 0

            for ing in recipe.ingredients:
                # ✅ FIXED: Ищем продукт несколькими способами (fallback chain)
                product = None

                # 1. По ingredient_uri_id (если есть)
                if ing.ingredient_uri_id:
                    product = db.query(ProductDB).filter(
                        ProductDB.user_id == current_user.id,
                        ProductDB.ingredient_uri_id == ing.ingredient_uri_id
                    ).first()

                # 2. По foodon_uri через JOIN с IngredientUri (fallback)
                # ✅ FIX: Product НЕ имеет foodon_uri напрямую, используем JOIN
                if not product and ing.foodon_uri and ing.foodon_uri != "не найдено":
                    product = db.query(ProductDB).join(
                        IngredientUri, ProductDB.ingredient_uri_id == IngredientUri.id
                    ).filter(
                        ProductDB.user_id == current_user.id,
                        IngredientUri.foodon_uri == ing.foodon_uri
                    ).first()

                # 3. По normalized_name (последний fallback)
                if not product and ing.normalized_name:
                    product = db.query(ProductDB).filter(
                        ProductDB.user_id == current_user.id,
                        ProductDB.normalized_name == ing.normalized_name
                    ).first()

                if not product:
                    logger.warning(f"Product not found for ingredient {ing.name} "
                                   f"(uri_id={ing.ingredient_uri_id}, uri={ing.foodon_uri}, name={ing.normalized_name})")
                    continue

                # ✅ Вычитаем только required_grams (не всё bought!)
                old_qty = product.quantity_grams
                product.quantity_grams -= ing.quantity_grams

                logger.info(f"[CONSUME] {ing.name}: {old_qty}г - {ing.quantity_grams}г = {product.quantity_grams}г")

                # Если кончилось - удаляем продукт
                if product.quantity_grams <= 0:
                    db.delete(product)
                    logger.info(f"[DELETE] {ing.name}: quantity <= 0, removed from inventory")

                consumed_count += 1

            db.commit()
            logger.info(f"Consumed {consumed_count} ingredients for recipe {recipe_id}")

        # ✅ Если success=false → НЕ вычитаем (купленное остаётся)

        # Убираем selected_recipe_id
        # ✅ FIX: Получаем User из текущей сессии (current_user из другой сессии!)
        db_user = db.query(User).filter(User.id == current_user.id).first()
        if db_user and db_user.selected_recipe_id == recipe_id:
            db_user.selected_recipe_id = None
            db.commit()

        # Логируем в историю потребления
        history_entry = ConsumptionHistory(
            user_id=current_user.id,
            recipe_id=recipe_id,
            recipe_title=recipe.title,
            status="confirmed" if request.success else "cancelled",
            confirmed=1 if request.success else 0
        )
        db.add(history_entry)
        db.commit()
        db.refresh(history_entry)

        logger.info(f"Confirmed cooked for recipe {recipe_id}: success={request.success}")

        return {
            "status": "success",
            "message": "Приготовление завершено, продукты списаны" if request.success else "Приготовление отменено",
            "recipe_id": recipe_id,
            "success": request.success,
            "history_id": history_entry.id
        }

    except Exception as e:
        logger.error(f"Error in confirm_cooked: {e}")
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))
