# core/services/recipe_service.py
# РАДИКАЛЬНО ПЕРЕПИСАНО: Merged inventory + Fallback рецепты + Hierarchical matching + Embeddings
from sqlalchemy.orm import Session
from typing import List, Dict, Optional
from fuzzywuzzy import fuzz
import logging

from core.repositories.product_repo import ProductRepository
from core.repositories.purchase_repo import PurchaseRepository
from core.repositories.recipe_repo import RecipeRepository
from core.db.ingredient_uri_model import IngredientUri
from core.db.shopping_list_model import UserShoppingList
from core.db.event_log_model import EventLog
from core.models.product import Product as ProductPydantic
from core.utils.display_units import smart_display_quantity  # FIX: Умная конвертация
from core.utils.ingredient_hierarchy import can_substitute  # NEW: Иерархический матчинг


logger = logging.getLogger(__name__)


def match_ingredient_hierarchical(
    product_name: str,
    ingredient_name: str,
    product_uri: str = None,
    ingredient_uri: str = None
) -> tuple:
    """
    Иерархический матчинг с учётом обработки продуктов.

    Логика:
    1. Базовый продукт может заменить derivable (яйцо -> яйцо вареное)
    2. Специальная обработка требует точного совпадения (квашеная капуста ≠ капуста)

    Returns:
        (is_match, reason, similarity_score)
    """
    # Пробуем новую иерархическую логику
    can_sub, reason, score = can_substitute(
        product_name, ingredient_name,
        product_uri, ingredient_uri
    )

    if can_sub:
        return True, reason, score

    # Fallback на fuzzy matching для совместимости
    fuzzy_score = fuzz.token_set_ratio(product_name.lower(), ingredient_name.lower())
    if fuzzy_score >= 70:
        return True, f"fuzzy_fallback_{fuzzy_score}", fuzzy_score

    return False, "no_match", fuzzy_score


def enrich_ingredient_display(ing_dict: dict) -> dict:
    """
    Добавляет display_quantity к словарю ингредиента.

    ВАЖНО: Если есть original_value - используем его напрямую!
    Это гарантирует точное отображение (2 зубчика, 3 ст.л.) без
    погрешностей обратной конвертации.

    Args:
        ing_dict: Словарь ингредиента из model_dump()

    Returns:
        Словарь с добавленным display_quantity
    """
    original_value = ing_dict.get('original_value')
    unit = ing_dict.get('unit', '')

    # ПРИОРИТЕТ: используем original_value когда он есть
    if original_value and str(original_value).strip():
        # Форматируем: "2 зубчика", "3 ст.л.", "200 г"
        ing_dict['display_quantity'] = f"{original_value} {unit}".strip()
    else:
        # Fallback на smart_display_quantity только если нет original_value
        ing_dict['display_quantity'] = smart_display_quantity(
            quantity_grams=ing_dict.get('quantity_grams', 0),
            normalized_name=ing_dict.get('normalized_name', ''),
            original_unit=unit
        )

    return ing_dict


def _calc_score(available: list, partial_available: list, total_ingredients: int, n_products: int) -> float:
    """
    Улучшенный scoring: 40% покрытие рецепта + 60% утилизация продуктов пользователя.

    Логика: рецепт, который использует БОЛЬШЕ продуктов из инвентаря пользователя,
    ранжируется выше — даже если он покрывает рецепт не на 100%.

    Пример:
        Пользователь имеет: помидоры, оливки, фета, масло, салат (5 продуктов)
        Греческий салат (8 ингр., 4 совпадения):
            recipe_coverage = 4/8 = 0.50
            user_coverage   = 4/5 = 0.80
            score = 0.50*0.4 + 0.80*0.6 = 0.68
        Брускетта (2 ингр., 2 совпадения):
            recipe_coverage = 2/2 = 1.00
            user_coverage   = 2/5 = 0.40
            score = 1.00*0.4 + 0.40*0.6 = 0.64
        → Греческий салат ранжируется выше ✓
    """
    if total_ingredients == 0:
        return 0.0

    matched = len(available) + len(partial_available) * 0.5
    recipe_coverage = matched / total_ingredients
    user_coverage = matched / max(n_products, 1) if n_products > 0 else 0.0

    return recipe_coverage * 0.4 + user_coverage * 0.6


class RecipeService:
    def __init__(self, recipe_repo: RecipeRepository, product_repo: ProductRepository, purchase_repo: PurchaseRepository):
        self.recipe_repo = recipe_repo
        self.product_repo = product_repo
        self.purchase_repo = purchase_repo

    def load_uri_map(self, session: Session) -> Dict:
        """Загрузка URI мапинга из таблицы ingredient_uris"""
        uri_map = {}
        uris = session.query(IngredientUri).all()
        for uri in uris:
            uri_map[uri.normalized_name] = {
                "foodon_uri": uri.foodon_uri,
                "synonyms": uri.synonyms or [],
                "foodon_label": uri.foodon_label,
                "foodon_label_ru": uri.foodon_label_ru
            }
        return uri_map

    def get_foodon_uri(self, name: str, session: Session) -> str:
        """Получить FoodOn URI с fuzzy matching через ILIKE"""
        name_lower = name.lower()

        # Точное совпадение
        uri_exact = session.query(IngredientUri).filter(
            IngredientUri.normalized_name == name_lower
        ).first()
        if uri_exact:
            return uri_exact.foodon_uri

        # Поиск в синонимах
        all_uris = session.query(IngredientUri).all()
        for uri_obj in all_uris:
            if uri_obj.synonyms:
                for syn in uri_obj.synonyms:
                    if syn.lower() == name_lower:
                        return uri_obj.foodon_uri

        return "не найдено"

    async def get_fallback_recipes(self, limit: int, session: Session) -> List[Dict]:
        """
        НОВЫЙ: Fallback рецепты (популярные/простые) когда инвентарь пустой.
        Приоритет: простые -> салаты -> остальное.

        ОПТИМИЗАЦИЯ: загружаем только limit*3 рецептов вместо всех 500
        """
        # Загружаем больше чем нужно для фильтрации, но не все
        all_recipes = await self.recipe_repo.get_by_category([], session, limit=limit * 10)

        # Приоритизация
        simple_recipes = [r for r in all_recipes if r.difficulty and "прост" in r.difficulty.lower()]
        salad_recipes = [r for r in all_recipes if "салат" in r.category.lower()]
        other_recipes = [r for r in all_recipes if r not in simple_recipes and r not in salad_recipes]

        fallback_list = (simple_recipes + salad_recipes + other_recipes)[:limit]

        logger.info(f"Fallback recipes: {len(fallback_list)} (simple:{len(simple_recipes)}, salad:{len(salad_recipes)})")

        # ИСПРАВЛЕНО: Безопасное преобразование с обработкой ошибок
        result = []
        for r in fallback_list:
            try:
                recipe_dict = r.model_dump() if hasattr(r, 'model_dump') else r.__dict__
                # КРИТИЧНО: Добавляем display_quantity ко ВСЕМ ингредиентам
                recipe_dict['ingredients'] = [
                    enrich_ingredient_display(ing.model_dump() if hasattr(ing, 'model_dump') else ing.__dict__)
                    for ing in r.ingredients
                ]
                recipe_dict['available'] = []
                recipe_dict['partial_available'] = []
                recipe_dict['missing'] = [enrich_ingredient_display(ing.model_dump() if hasattr(ing, 'model_dump') else ing.__dict__) for ing in r.ingredients]
                recipe_dict['canCook'] = False
                recipe_dict['canCookPartial'] = False
                result.append(recipe_dict)
            except Exception as e:
                logger.error(f"Error converting recipe {r.id}: {e}")
                continue

        return result

    async def get_recipe_feeds(self, user_id: str, session: Session) -> Dict[str, List[Dict]]:
        """
        2-feed система для главного экрана.

        Returns:
        {
            "recommendations": [...],  # Feed 1: Random/популярные (3 рецепта)
            "best_matches": [...],     # Feed 2: Best ingredient matches (3 рецепта)
            "selected_recipe_id": "..."  # ID выбранного рецепта (для зелёного выделения)
        }

        Если инвентарь пустой:
        - recommendations: fallback простые/салаты (3)
        - best_matches: fallback другие рецепты (3)

        Если инвентарь есть:
        - recommendations: Random 3 из всех рецептов
        - best_matches: Top 2-4 по score (Top-1 показан во вкладке "Сегодня")

        ВАЖНО: Каждый рецепт имеет флаг "isSelected" для зелёного выделения.
        Выбранный рецепт ставится ПЕРВЫМ в feed для удобного доступа.
        """
        import random
        from core.db.user_model import User
        from core.db.consumption_history_model import ConsumptionHistory

        # ✅ FIX: Получаем user для selected_recipe_id и selected_feed
        user = session.query(User).filter(User.id == user_id).first()
        selected_recipe_id = user.selected_recipe_id if user else None
        selected_feed = user.selected_feed if user else None  # ✅ NEW: из какой ленты выбран

        # ✅ NEW: Получаем историю потребления для временной маркировки "Готово" (24 часа)
        consumption_map = {}
        consumption_history = session.query(ConsumptionHistory).filter(
            ConsumptionHistory.user_id == user_id,
            ConsumptionHistory.status == "confirmed"
        ).order_by(ConsumptionHistory.consumed_at.desc()).all()

        for ch in consumption_history:
            # Сохраняем последнее consumed_at для каждого рецепта
            if ch.recipe_id not in consumption_map:
                consumption_map[ch.recipe_id] = ch.consumed_at.isoformat() if ch.consumed_at else None

        products = await self.product_repo.get_merged_inventory(user_id, session)

        # ОПТИМИЗАЦИЯ: загружаем только 50 рецептов для fallback, 100 для scoring
        recipe_limit = 50 if len(products) == 0 else 100
        all_recipes = await self.recipe_repo.get_by_category([], session, limit=recipe_limit)

        # СЛУЧАЙ 1: Пустой инвентарь -> fallback feeds
        if len(products) == 0:
            logger.info("Empty inventory -> returning 2 fallback feeds")

            # Разделяем рецепты на категории
            simple_recipes = [r for r in all_recipes if r.difficulty and "прост" in r.difficulty.lower()]
            salad_recipes = [r for r in all_recipes if "салат" in r.category.lower()]
            other_recipes = [r for r in all_recipes if r not in simple_recipes and r not in salad_recipes]

            # ✅ ИСПРАВЛЕНО: Если есть selected, найти его и добавить первым
            selected_recipe_obj = None
            if selected_recipe_id:
                selected_recipe_obj = next((r for r in all_recipes if r.id == selected_recipe_id), None)

            # Feed 1: Простые + салаты (mix) - это "recommendations"
            feed1_pool = simple_recipes + salad_recipes
            # Исключаем selected из pool
            if selected_recipe_obj and selected_recipe_obj in feed1_pool:
                feed1_pool.remove(selected_recipe_obj)
            random.shuffle(feed1_pool)
            feed1_recipes = feed1_pool[:2]  # Берём 2 вместо 3
            # ✅ FIX: Добавляем selected ТОЛЬКО если он из этой ленты
            if selected_recipe_obj and selected_feed == "recommendations":
                feed1_recipes = [selected_recipe_obj] + feed1_recipes

            # Feed 2: Другие рецепты - это "best_matches"
            feed2_pool = other_recipes if other_recipes else all_recipes[3:6]
            # Исключаем selected из pool
            if selected_recipe_obj and selected_recipe_obj in feed2_pool:
                feed2_pool.remove(selected_recipe_obj)
            random.shuffle(feed2_pool)
            feed2_recipes = feed2_pool[:2]  # Берём 2 вместо 3
            # ✅ FIX: Добавляем selected ТОЛЬКО если он из этой ленты
            if selected_recipe_obj and selected_feed == "best_matches":
                feed2_recipes = [selected_recipe_obj] + feed2_recipes

            # Конвертируем в dict с canCook=false + isSelected
            feed1_result = []
            for r in feed1_recipes:
                recipe_dict = r.model_dump()
                recipe_dict['available'] = []
                recipe_dict['partial_available'] = []
                recipe_dict['missing'] = [enrich_ingredient_display(ing.model_dump()) for ing in r.ingredients]
                recipe_dict['canCook'] = False
                recipe_dict['canCookPartial'] = False
                recipe_dict['isSelected'] = (r.id == selected_recipe_id)  # ✅ Флаг выделения
                recipe_dict['consumedAt'] = consumption_map.get(r.id)  # ✅ NEW: Для маркировки "Готово" (24ч)
                feed1_result.append(recipe_dict)

            feed2_result = []
            for r in feed2_recipes:
                recipe_dict = r.model_dump()
                recipe_dict['available'] = []
                recipe_dict['partial_available'] = []
                recipe_dict['missing'] = [enrich_ingredient_display(ing.model_dump()) for ing in r.ingredients]
                recipe_dict['canCook'] = False
                recipe_dict['canCookPartial'] = False
                recipe_dict['isSelected'] = (r.id == selected_recipe_id)  # ✅ Флаг выделения
                recipe_dict['consumedAt'] = consumption_map.get(r.id)  # ✅ NEW: Для маркировки "Готово" (24ч)
                feed2_result.append(recipe_dict)

            return {
                "recommendations": feed1_result,
                "best_matches": feed2_result,
                "selected_recipe_id": selected_recipe_id  # ✅ Для Flutter
            }

        # СЛУЧАЙ 2: Инвентарь есть -> random + best matches
        logger.info(f"Inventory has {len(products)} products -> returning random + scored feeds")

        # ✅ ИСПРАВЛЕНО: Если есть selected, найти его и добавить первым
        selected_recipe_obj = None
        if selected_recipe_id:
            selected_recipe_obj = next((r for r in all_recipes if r.id == selected_recipe_id), None)

        # Feed 1: Random рецепты - это "recommendations"
        random_pool = list(all_recipes)
        # Исключаем selected из pool
        if selected_recipe_obj and selected_recipe_obj in random_pool:
            random_pool.remove(selected_recipe_obj)
        random_recipes = random.sample(random_pool, min(2, len(random_pool)))  # Берём 2 вместо 3
        # ✅ FIX: Добавляем selected ТОЛЬКО если он из этой ленты
        if selected_recipe_obj and selected_feed == "recommendations":
            random_recipes = [selected_recipe_obj] + random_recipes

        # Feed 2: Top по score (используем логику из recommend_recipes)
        scored_recipes = []
        for recipe in all_recipes:
            available = []
            partial_available = []
            missing = []

            for ing in recipe.ingredients:
                ing_uri = ing.foodon_uri or self.get_foodon_uri(ing.normalized_name, session)

                matched = False
                partial_matched = False

                for p in products:
                    p_uri = p.foodon_uri or self.get_foodon_uri(p.name, session)

                    # HIERARCHICAL MATCHING: учитывает base->derivable и special обработки
                    is_same_ingredient, match_reason, match_score = match_ingredient_hierarchical(
                        p.normalized_name, ing.normalized_name, p_uri, ing_uri
                    )

                    if is_same_ingredient:
                        if p.quantity_grams >= ing.quantity_grams:
                            ing_data = enrich_ingredient_display(ing.model_dump())
                            ing_data['available_quantity'] = p.quantity_grams
                            ing_data['match_reason'] = match_reason  # NEW: для отладки
                            available.append(ing_data)
                            matched = True
                            break
                        elif p.quantity_grams > 0:
                            ing_data = enrich_ingredient_display(ing.model_dump())
                            ing_data['needed_quantity'] = ing.quantity_grams
                            ing_data['available_quantity'] = p.quantity_grams
                            ing_data['shortage'] = ing.quantity_grams - p.quantity_grams
                            ing_data['match_reason'] = match_reason  # NEW: для отладки
                            partial_available.append(ing_data)
                            partial_matched = True
                            break

                if not matched and not partial_matched:
                    missing.append(enrich_ingredient_display(ing.model_dump()))

            # Score calculation (improved: 40% recipe coverage + 60% user utilization)
            total_ingredients = len(recipe.ingredients)
            score = _calc_score(available, partial_available, total_ingredients, len(products))

            can_cook = len(missing) == 0
            can_cook_partial = len(missing) == 0 or (len(partial_available) > 0 and len(missing) < total_ingredients * 0.3)

            scored_recipes.append({
                "recipe": recipe,
                "score": score,
                "available": available,
                "partial_available": partial_available,
                "missing": missing,
                "canCook": can_cook,
                "canCookPartial": can_cook_partial
            })

        # Sort by score and take top 2-4 (skip first - it's shown in "Сегодня" tab)
        scored_recipes.sort(key=lambda x: x["score"], reverse=True)
        best_match_recipes = scored_recipes[1:4]  # Skip top-1, take top-2, top-3, top-4

        # Конвертируем Feed 1 (random) - упрощенно без scoring + isSelected
        feed1_result = []
        for r in random_recipes:
            recipe_dict = r.model_dump()
            recipe_dict['available'] = []
            recipe_dict['partial_available'] = []
            recipe_dict['missing'] = [enrich_ingredient_display(ing.model_dump()) for ing in r.ingredients]
            recipe_dict['canCook'] = False
            recipe_dict['canCookPartial'] = False
            recipe_dict['isSelected'] = (r.id == selected_recipe_id)  # ✅ Флаг выделения
            recipe_dict['consumedAt'] = consumption_map.get(r.id)  # ✅ NEW: Для маркировки "Готово" (24ч)
            feed1_result.append(recipe_dict)

        # Конвертируем Feed 2 (best matches) - с полным scoring + isSelected
        # ✅ FIX: Добавляем selected ТОЛЬКО если он из этой ленты
        if selected_recipe_obj and selected_feed == "best_matches":
            best_match_recipes = [r for r in best_match_recipes if r["recipe"].id != selected_recipe_id][:2]
            # Добавляем selected ПЕРВЫМ
            selected_scored = next((r for r in scored_recipes if r["recipe"].id == selected_recipe_id), None)
            if selected_scored:
                best_match_recipes = [selected_scored] + best_match_recipes
            else:
                # Если selected не в scored (странная ситуация), добавляем с пустым scoring
                best_match_recipes = [{
                    "recipe": selected_recipe_obj,
                    "available": [],
                    "partial_available": [],
                    "missing": [enrich_ingredient_display(ing.model_dump()) for ing in selected_recipe_obj.ingredients],
                    "canCook": False,
                    "canCookPartial": False
                }] + best_match_recipes

        feed2_result = [
            r["recipe"].model_dump() | {
                "available": r["available"],
                "partial_available": r["partial_available"],
                "missing": r["missing"],
                "canCook": r["canCook"],
                "canCookPartial": r["canCookPartial"],
                "isSelected": (r["recipe"].id == selected_recipe_id),  # ✅ Флаг выделения
                "consumedAt": consumption_map.get(r["recipe"].id)  # ✅ NEW: Для маркировки "Готово" (24ч)
            }
            for r in best_match_recipes
        ]

        return {
            "recommendations": feed1_result,
            "best_matches": feed2_result,
            "selected_recipe_id": selected_recipe_id  # ✅ Для Flutter
        }

    async def recommend_recipes(self, user_id: str, limit: int, session: Session, use_fallback: bool = True, allow_partial: bool = True, meal_type: str = None) -> List[Dict]:
        """
        ПЕРЕПИСАНО: Рекомендации на основе MERGED inventory + PARTIAL QUANTITY matching.

        Partial matching: если нужно 150g, а есть 100g -> partial_available (можно готовить с предупреждением).
        Fuzzy matching: tolerance 70% для опечаток/синонимов.
        НОВОЕ: Исключает недавно приготовленные рецепты (за последние 24 часа).
        """
        from datetime import datetime, timedelta
        from core.db.consumption_history_model import ConsumptionHistory

        logger.debug(f"Recommending recipes for user {user_id}, limit: {limit}, use_fallback: {use_fallback}, allow_partial: {allow_partial}")

        # НОВОЕ: Получаем ID рецептов приготовленных за последние 24 часа
        yesterday = datetime.utcnow() - timedelta(hours=24)
        recent_cooked = session.query(ConsumptionHistory.recipe_id).filter(
            ConsumptionHistory.user_id == user_id,
            ConsumptionHistory.status == "confirmed",
            ConsumptionHistory.consumed_at >= yesterday
        ).all()
        recently_cooked_ids = {r.recipe_id for r in recent_cooked}
        if recently_cooked_ids:
            logger.debug(f"Excluding {len(recently_cooked_ids)} recently cooked recipes")

        # КЛЮЧЕВОЕ ИЗМЕНЕНИЕ: Используем merged inventory
        products = await self.product_repo.get_merged_inventory(user_id, session)
        logger.debug(f"Merged inventory: {len(products)} products")

        # Fallback если пусто
        if len(products) == 0 and use_fallback:
            logger.info(f"Empty inventory -> returning fallback recipes")
            return await self.get_fallback_recipes(limit, session)

        # ОПТИМИЗАЦИЯ: загружаем только 100 рецептов вместо всех 500
        all_recipes = await self.recipe_repo.get_by_category([], session, limit=100)

        # НОВОЕ: Исключаем недавно приготовленные
        recipes = [r for r in all_recipes if r.id not in recently_cooked_ids]

        # НОВОЕ: Фильтр по meal_type (breakfast, lunch, dinner, dessert)
        # Обед и ужин взаимозаменяемы — это основные блюда
        if meal_type:
            if meal_type in ('lunch', 'dinner'):
                # Обед/ужин: показываем оба + NULL (без тега)
                recipes = [r for r in recipes if r.meal_type in ('lunch', 'dinner') or r.meal_type is None]
            else:
                # Завтрак/десерт: только свой тег + NULL
                recipes = [r for r in recipes if r.meal_type == meal_type or r.meal_type is None]
            logger.debug(f"Filtered by meal_type={meal_type}: {len(recipes)} recipes")

        scored_recipes = []
        for recipe in recipes:
            available = []
            partial_available = []  # НОВОЕ: частично доступные
            missing = []

            for ing in recipe.ingredients:
                ing_uri = ing.foodon_uri or self.get_foodon_uri(ing.normalized_name, session)

                matched = False
                partial_matched = False

                for p in products:
                    p_uri = p.foodon_uri or self.get_foodon_uri(p.name, session)

                    # HIERARCHICAL MATCHING: учитывает base->derivable и special обработки
                    is_same_ingredient, match_reason, match_score = match_ingredient_hierarchical(
                        p.normalized_name, ing.normalized_name, p_uri, ing_uri
                    )

                    if is_same_ingredient:
                        # Полное совпадение по количеству
                        if p.quantity_grams >= ing.quantity_grams:
                            ing_data = enrich_ingredient_display(ing.model_dump())
                            ing_data['available_quantity'] = p.quantity_grams
                            ing_data['match_reason'] = match_reason
                            available.append(ing_data)
                            matched = True
                            break
                        # Partial match (есть, но меньше нужного)
                        elif allow_partial and p.quantity_grams > 0:
                            ing_data = enrich_ingredient_display(ing.model_dump())
                            ing_data['needed_quantity'] = ing.quantity_grams
                            ing_data['available_quantity'] = p.quantity_grams
                            ing_data['shortage'] = ing.quantity_grams - p.quantity_grams
                            ing_data['match_reason'] = match_reason
                            partial_available.append(ing_data)
                            partial_matched = True
                            break

                if not matched and not partial_matched:
                    missing.append(enrich_ingredient_display(ing.model_dump()))

            # Подсчет score (улучшенный: 40% покрытие рецепта + 60% утилизация продуктов)
            total_ingredients = len(recipe.ingredients)
            score = _calc_score(available, partial_available, total_ingredients, len(products))

            can_cook = len(missing) == 0
            can_cook_partial = len(missing) == 0 or (len(partial_available) > 0 and len(missing) < total_ingredients * 0.3)  # <= 30% missing

            scored_recipes.append({
                "recipe": recipe,
                "score": score,
                "available": available,
                "partial_available": partial_available,
                "missing": missing,
                "canCook": can_cook,
                "canCookPartial": can_cook_partial
            })

        # --- Hybrid scoring: ingredient-matching + TF-IDF embeddings ---
        from core.services.embedding_service import embedding_service
        pool_ids = [r["recipe"].id for r in scored_recipes]
        emb_rankings = {
            item["recipe_id"]: item["embedding_score"]
            for item in embedding_service.rank_recipes(
                [p.model_dump() for p in products],
                top_n=len(pool_ids),
                recipe_ids_pool=pool_ids,
            )
        }

        # Финальный score = 70% ingredient-match + 30% embedding similarity
        for r in scored_recipes:
            ing_score = r["score"]
            emb_score = emb_rankings.get(r["recipe"].id, 0.0)
            r["final_score"] = ing_score * 0.7 + emb_score * 0.3

        scored_recipes.sort(key=lambda x: x["final_score"], reverse=True)

        results = []
        for r in scored_recipes[:limit]:
            recipe_dict = r["recipe"].model_dump()
            # КРИТИЧНО: Добавляем display_quantity ко ВСЕМ ингредиентам
            recipe_dict['ingredients'] = [
                enrich_ingredient_display(ing.model_dump()) for ing in r["recipe"].ingredients
            ]
            recipe_dict['available'] = r["available"]
            recipe_dict['partial_available'] = r["partial_available"]
            recipe_dict['missing'] = r["missing"]
            recipe_dict['canCook'] = r["canCook"]
            recipe_dict['canCookPartial'] = r["canCookPartial"]
            # КБЖУ
            recipe_dict['kbzhu_calories'] = r["recipe"].kbzhu_calories
            recipe_dict['kbzhu_protein']  = r["recipe"].kbzhu_protein
            recipe_dict['kbzhu_fat']      = r["recipe"].kbzhu_fat
            recipe_dict['kbzhu_carbs']    = r["recipe"].kbzhu_carbs
            recipe_dict['kbzhu_servings'] = r["recipe"].kbzhu_servings
            results.append(recipe_dict)

        return results

    async def choose_dish_of_the_day(self, user_id: str, session: Session) -> Dict:
        """Выбрать блюдо дня (без fallback)"""
        recommendations = await self.recommend_recipes(user_id, 1, session, use_fallback=False)
        if not recommendations:
            fallback = await self.get_fallback_recipes(1, session)
            return fallback[0] if fallback else {}
        return recommendations[0]

    async def get_recipe_of_the_day(self, user_id: str, session: Session) -> Dict:
        """
        НОВЫЙ: Блюдо дня с фильтрацией по ТЗ.

        Фильтры:
        1. Cooktime <30 минут
        2. Исключить слова: "тушить час", "варить", "запекать", "томить", "мариновать"
        3. Каждый 3-й рецепт - десерт

        Логика:
        - Получаем рецепты matching инвентарю (merged)
        - Применяем фильтры
        - Если (index % 3 == 2) -> выбираем десерт из filtered
        - Иначе -> выбираем из filtered обычных
        """
        import random
        from datetime import datetime

        EXCLUDE_WORDS = ["тушить час", "варить", "запекать", "томить", "мариновать"]

        # Получаем все рецепты с инвентарём
        recommendations = await self.recommend_recipes(user_id, limit=50, session=session, use_fallback=False)

        # Fallback если пусто
        if not recommendations:
            logger.info("Empty inventory -> fallback recipes for today")
            # ОПТИМИЗАЦИЯ: загружаем только 20 рецептов вместо всех
            all_recipes = await self.recipe_repo.get_by_category([], session, limit=20)
            recommendations = [
                r.model_dump() | {"available": [], "missing": [], "canCook": False, "canCookPartial": False}
                for r in all_recipes[:10]
            ]

        # Фильтр 1: Время <30 мин
        filtered = []
        for r in recommendations:
            cooktime_str = r.get('cooktime') or ""

            # Парсим cooktime (может быть "25 мин", "30-40 мин", "1 час 20 мин", etc)
            try:
                if 'час' in cooktime_str.lower():
                    # Если есть "час" -> точно >30 мин
                    continue

                # Извлекаем первую цифру
                import re
                match = re.search(r'(\d+)', cooktime_str)
                if match:
                    minutes = int(match.group(1))
                    if minutes >= 30:
                        continue  # Пропускаем >=30 мин
                else:
                    # Если не смогли распарсить -> пропускаем для безопасности
                    continue
            except Exception as e:
                logger.warning(f"Failed to parse cooktime '{cooktime_str}': {e}")
                continue

            # Фильтр 2: Исключаем слова
            steps_text = " ".join([s.get('text', '') for s in r.get('steps', [])] if isinstance(r.get('steps'), list) else [])
            if any(word.lower() in steps_text.lower() for word in EXCLUDE_WORDS):
                logger.debug(f"Excluded recipe '{r.get('title')}' - contains forbidden word")
                continue

            filtered.append(r)

        if not filtered:
            logger.warning("No recipes passed filters -> returning first available")
            return recommendations[0] if recommendations else {}

        # Логика "каждый третий десерт"
        # Используем текущий день как index для детерминированного выбора
        day_of_year = datetime.utcnow().timetuple().tm_yday

        if day_of_year % 3 == 2:  # Каждый 3-й день
            # Ищем десерты из filtered (используем is_dessert флаг если есть, иначе fallback на category/title)
            dessert_recipes = [
                r for r in filtered
                if r.get('is_dessert') == True or
                   'десерт' in r.get('category', '').lower() or
                   'десерт' in r.get('title', '').lower()
            ]

            if dessert_recipes:
                selected = random.choice(dessert_recipes)
                logger.info(f"Selected dessert for today: {selected.get('title')}")
                return selected
            else:
                logger.info("No desserts in filtered -> fallback to normal")

        # Обычный выбор (не десерт)
        selected = random.choice(filtered)
        logger.info(f"Selected recipe for today: {selected.get('title')}")
        return selected

    async def generate_shopping_for_recipe(self, recipe_id: str, user_id: str, session: Session, save_to_db: bool = False) -> List[Dict]:
        """
        FIXED: Добавлен параметр save_to_db.

        Динамический список покупок для рецепта с store_suggestion.
        Использует merged inventory для определения недостающих.

        Args:
            recipe_id: ID рецепта
            user_id: ID пользователя
            session: SQLAlchemy session
            save_to_db: Если True - сохраняет в user_shopping_list (для кнопки "Заказать")
                       Если False - только возвращает список (для просмотра)
        """
        from core.utils.store_suggestions import get_store_suggestion, get_store_link
        from core.db.user_model import User as UserModel

        recipe = await self.recipe_repo.get_by_id(recipe_id, session)
        if not recipe:
            logger.error(f"Recipe {recipe_id} not found")
            return []

        # Получаем любимый магазин пользователя для fallback
        user = session.query(UserModel).filter(UserModel.id == user_id).first()
        user_favorite_store = user.favorite_store if user else None

        products = await self.product_repo.get_merged_inventory(user_id, session)
        shopping_list = []

        for ing in recipe.ingredients:
            ing_uri = ing.foodon_uri or self.get_foodon_uri(ing.normalized_name, session)
            match = next((p for p in products if p.foodon_uri == ing_uri and p.quantity_grams >= ing.quantity_grams), None)

            if not match:
                # Определяем рекомендуемый магазин
                store = get_store_suggestion(ing.name, ing.normalized_name, user_favorite_store)
                store_link = get_store_link(store, ing.name)

                # FIXED: Сохраняем ТОЛЬКО если save_to_db=True (кнопка "Заказать")
                if save_to_db:
                    shopping_item = UserShoppingList(
                        user_id=user_id,
                        recipe_id=recipe_id,
                        ingredient_name=ing.name,
                        normalized_name=ing.normalized_name,
                        quantity_grams=ing.quantity_grams,
                        unit=ing.unit or "г",
                        foodon_uri=ing_uri,
                        is_purchased=0,
                        store_suggestion=store
                    )
                    session.add(shopping_item)

                shopping_list.append({
                    "name": ing.name,
                    "normalized_name": ing.normalized_name,
                    "quantity_grams": ing.quantity_grams,
                    "unit": ing.unit or "г",
                    "display_quantity": smart_display_quantity(ing.quantity_grams, ing.normalized_name, ing.unit),
                    "original_value": ing.original_value,
                    "foodon_uri": ing_uri,
                    "recipe_id": recipe_id,
                    "recipe_title": recipe.title,
                    "store_suggestion": store
                })

        if save_to_db:
            session.commit()
            logger.info(f"SAVED shopping list for recipe {recipe_id}: {len(shopping_list)} items")
        else:
            logger.info(f"Generated (not saved) shopping list for recipe {recipe_id}: {len(shopping_list)} items")

        return shopping_list

    async def rate_recipe(self, user_id: str, recipe_id: str, rating: int, session: Session):
        if rating < 1 or rating > 5:
            raise HTTPException(400, "Rating 1-5")
        event = EventLog(user_id=user_id, event_type="recipe_rated", params={"recipe_id": recipe_id, "rating": rating})
        session.add(event)
        session.commit()
        return {"status": "rated"}

    async def get_recipe_with_matching(self, recipe_id: str, user_id: str, session: Session) -> Dict:
        """
        НОВЫЙ: Получить рецепт с полным матчингом ингредиентов.

        Возвращает dict с полями:
        - id, title, category, steps, difficulty, cooktime, image_url, ingredients
        - available: [ингредиенты с полным количеством]
        - partial_available: [ингредиенты с частичным количеством]
        - missing: [недостающие ингредиенты]
        - canCook: bool (все ингредиенты есть)
        - canCookPartial: bool (можно готовить с недостающими <=30%)

        Это КЛЮЧЕВОЙ метод для recipe_detail_screen.dart!
        """
        logger.debug(f"Getting recipe {recipe_id} with matching for user {user_id}")

        # Шаг 1: Получить рецепт
        recipe = await self.recipe_repo.get_by_id(recipe_id, session)
        if not recipe:
            return None

        # Шаг 2: Получить merged inventory (inventory + purchases)
        products = await self.product_repo.get_merged_inventory(user_id, session)
        logger.debug(f"Merged inventory: {len(products)} products for matching")

        # Шаг 3: Матчинг ингредиентов (та же логика что в recommend_recipes)
        available = []
        partial_available = []
        missing = []

        for ing in recipe.ingredients:
            ing_uri = ing.foodon_uri or self.get_foodon_uri(ing.normalized_name, session)

            matched = False
            partial_matched = False

            for p in products:
                p_uri = p.foodon_uri or self.get_foodon_uri(p.name, session)

                # HIERARCHICAL MATCHING: учитывает base->derivable и special обработки
                is_same_ingredient, match_reason, match_score = match_ingredient_hierarchical(
                    p.normalized_name, ing.normalized_name, p_uri, ing_uri
                )

                if is_same_ingredient:
                    logger.debug(f"Hierarchical match: {p.normalized_name} -> {ing.normalized_name} ({match_reason}, {match_score}%)")

                    # Полное совпадение по количеству
                    if p.quantity_grams >= ing.quantity_grams:
                        ing_data = enrich_ingredient_display(ing.model_dump())
                        ing_data['available_quantity'] = p.quantity_grams
                        ing_data['match_reason'] = match_reason
                        available.append(ing_data)
                        matched = True
                        break
                    # Частичное совпадение (есть, но мало)
                    elif p.quantity_grams > 0:
                        ing_data = enrich_ingredient_display(ing.model_dump())
                        ing_data['needed_quantity'] = ing.quantity_grams
                        ing_data['available_quantity'] = p.quantity_grams
                        ing_data['shortage'] = ing.quantity_grams - p.quantity_grams
                        ing_data['match_reason'] = match_reason
                        partial_available.append(ing_data)
                        partial_matched = True
                        break

            # Если не нашли совпадений -> missing
            if not matched and not partial_matched:
                missing.append(enrich_ingredient_display(ing.model_dump()))

        # Шаг 4: Вычислить canCook и canCookPartial
        total_ingredients = len(recipe.ingredients)
        can_cook = len(missing) == 0 and len(partial_available) == 0
        can_cook_partial = len(missing) == 0 or (len(partial_available) > 0 and len(missing) < total_ingredients * 0.3)

        # Шаг 5: Собрать полный результат
        result = recipe.model_dump()

        # КРИТИЧНО: Добавляем display_quantity ко ВСЕМ ингредиентам для фронтенда
        # Фронтенд показывает result['ingredients'], а не available/missing
        result['ingredients'] = [
            enrich_ingredient_display(ing.model_dump()) for ing in recipe.ingredients
        ]

        result['available'] = available
        result['partial_available'] = partial_available
        result['missing'] = missing
        result['canCook'] = can_cook
        result['canCookPartial'] = can_cook_partial

        logger.info(
            f"Recipe {recipe_id} matching complete: "
            f"available={len(available)}/{total_ingredients}, "
            f"partial={len(partial_available)}, "
            f"missing={len(missing)}, "
            f"canCook={can_cook}, canCookPartial={can_cook_partial}"
        )

        return result

    def parse_from_json(self, json_data: dict, session: Session):
        """
        Parse vkuso-like JSON to Recipe + Ingredients.
        NO FILTERING here - this is for manual /recipes/parse endpoint.
        Filters applied только в parse_recipes.py script.

        Returns: tuple(Recipe, List[RecipeIngredient])
        """
        from uuid import uuid4
        import json as json_lib
        import pymorphy3
        from core.db.recipe_model import Recipe
        from core.db.recipe_ingredient_model import RecipeIngredient

        morph = pymorphy3.MorphAnalyzer()
        recipe_id = str(uuid4())

        # Create Recipe
        recipe = Recipe(
            id=recipe_id,
            title=json_data['title'],
            category=json_data.get('category', 'Прочее'),
            steps=json_lib.dumps(json_data.get('instruction', []), ensure_ascii=False),
            difficulty=json_data.get('difficulty', 'Низкая')
        )

        # Parse ingredients
        ingredients = []
        for ing_group in json_data.get('ingredients', []):
            for ing in ing_group.get('list', []):
                # Skip "по вкусу"
                if ing.get('amount') == 'по вкусу' or not ing.get('value'):
                    continue

                # Normalize name via pymorphy3
                name = ing['name'].strip()
                words = name.lower().split()
                normalized_words = []
                for word in words:
                    parsed = morph.parse(word)[0]
                    normalized_words.append(parsed.normal_form)
                normalized_name = ' '.join(normalized_words)

                # Convert to grams
                try:
                    value = ing.get('value', '1')
                    if value and '-' in str(value):
                        value = value.split('-')[0]

                    qty = float(value)
                    unit = ing.get('type', 'г')

                    # Simple conversion
                    if unit in ['кг']:
                        qty *= 1000
                    elif unit in ['л']:
                        qty *= 1000
                    # Оставляем граммы как есть
                except:
                    qty = 1.0

                # Get FoodOn URI with fuzzy matching
                foodon_uri = self.get_foodon_uri(normalized_name, session)

                ingredients.append(RecipeIngredient(
                    id=str(uuid4()),
                    recipe_id=recipe_id,
                    name=name,
                    normalized_name=normalized_name,
                    quantity_grams=qty,
                    foodon_uri=foodon_uri,
                    synonyms=json_lib.dumps([])
                ))

        return recipe, ingredients

    async def get_next_recipes(
        self,
        user_id: str,
        feed_type: str,
        excluded_ids: set,
        limit: int,
        session: Session
    ) -> List[Dict]:
        """
        НОВЫЙ: Подгрузка дополнительных рецептов для бесконечного скролла.

        Args:
            user_id: ID пользователя
            feed_type: "recommendations" или "best_matches"
            excluded_ids: Set рецептов, которые уже показаны (исключить из результата)
            limit: Количество новых рецептов для загрузки
            session: SQLAlchemy session

        Returns:
            Список рецептов в формате как в get_recipe_feeds()
        """
        import random

        logger.debug(f"get_next_recipes: feed={feed_type}, exclude={len(excluded_ids)} recipes, limit={limit}")

        # Получаем merged inventory для scoring
        products = await self.product_repo.get_merged_inventory(user_id, session)

        # Загружаем рецепты (больше чем limit чтобы было из чего выбирать после exclude)
        all_recipes = await self.recipe_repo.get_by_category([], session, limit=50 + len(excluded_ids))

        # Исключаем уже показанные
        available_recipes = [r for r in all_recipes if r.id not in excluded_ids]

        if not available_recipes:
            logger.info("No more recipes available after exclusions")
            return []

        result = []

        if feed_type == "recommendations":
            # Для recommendations - случайный выбор
            random.shuffle(available_recipes)
            selected = available_recipes[:limit]

            for r in selected:
                recipe_dict = r.model_dump()
                recipe_dict['available'] = []
                recipe_dict['partial_available'] = []
                recipe_dict['missing'] = [enrich_ingredient_display(ing.model_dump()) for ing in r.ingredients]
                recipe_dict['canCook'] = False
                recipe_dict['canCookPartial'] = False
                recipe_dict['isSelected'] = False
                result.append(recipe_dict)

        elif feed_type == "best_matches":
            # Для best_matches - scoring по инвентарю
            scored_recipes = []

            for recipe in available_recipes:
                available = []
                partial_available = []
                missing = []

                for ing in recipe.ingredients:
                    ing_uri = ing.foodon_uri or self.get_foodon_uri(ing.normalized_name, session)
                    matched = False
                    partial_matched = False

                    for p in products:
                        p_uri = p.foodon_uri or self.get_foodon_uri(p.name, session)

                        # HIERARCHICAL MATCHING
                        is_same_ingredient, match_reason, match_score = match_ingredient_hierarchical(
                            p.normalized_name, ing.normalized_name, p_uri, ing_uri
                        )

                        if is_same_ingredient:
                            if p.quantity_grams >= ing.quantity_grams:
                                ing_data = enrich_ingredient_display(ing.model_dump())
                                ing_data['available_quantity'] = p.quantity_grams
                                ing_data['match_reason'] = match_reason
                                available.append(ing_data)
                                matched = True
                                break
                            elif p.quantity_grams > 0:
                                ing_data = enrich_ingredient_display(ing.model_dump())
                                ing_data['needed_quantity'] = ing.quantity_grams
                                ing_data['available_quantity'] = p.quantity_grams
                                ing_data['shortage'] = ing.quantity_grams - p.quantity_grams
                                ing_data['match_reason'] = match_reason
                                partial_available.append(ing_data)
                                partial_matched = True
                                break

                    if not matched and not partial_matched:
                        missing.append(enrich_ingredient_display(ing.model_dump()))

                # Score (улучшенный: 40% покрытие рецепта + 60% утилизация продуктов)
                total_ingredients = len(recipe.ingredients)
                score = _calc_score(available, partial_available, total_ingredients, len(products))

                can_cook = len(missing) == 0
                can_cook_partial = len(missing) == 0 or (len(partial_available) > 0 and len(missing) < total_ingredients * 0.3)

                scored_recipes.append({
                    "recipe": recipe,
                    "score": score,
                    "available": available,
                    "partial_available": partial_available,
                    "missing": missing,
                    "canCook": can_cook,
                    "canCookPartial": can_cook_partial
                })

            # Сортируем по score и берём топ
            scored_recipes.sort(key=lambda x: x["score"], reverse=True)

            for r in scored_recipes[:limit]:
                recipe_dict = r["recipe"].model_dump()
                recipe_dict['available'] = r["available"]
                recipe_dict['partial_available'] = r["partial_available"]
                recipe_dict['missing'] = r["missing"]
                recipe_dict['canCook'] = r["canCook"]
                recipe_dict['canCookPartial'] = r["canCookPartial"]
                recipe_dict['isSelected'] = False
                result.append(recipe_dict)

        logger.info(f"get_next_recipes: returning {len(result)} recipes")
        return result
