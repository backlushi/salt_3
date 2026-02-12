# core/repositories/recipe_repo.py
# РАДИКАЛЬНО ПЕРЕПИСАНО: SQLAlchemy Session вместо JSON файлов
# ОПТИМИЗАЦИЯ: joinedload для ingredient_uri + пагинация
from sqlalchemy.orm import Session, joinedload, contains_eager
from typing import List, Optional
import json
import logging

from core.db.recipe_model import Recipe, RecipeIngredient
from core.models.recipe import Recipe as RecipePydantic, RecipeIngredient as RecipeIngredientPydantic

logger = logging.getLogger(__name__)

class RecipeRepository:
    """Репозиторий для работы с рецептами через SQLAlchemy"""

    async def get_by_category(self, categories: List[str], session: Session, limit: Optional[int] = None) -> List[RecipePydantic]:
        """Получить рецепты по категориям (пустой список = все рецепты)

        Args:
            categories: Список категорий для фильтрации (пустой = все)
            session: SQLAlchemy session
            limit: Максимальное количество рецептов (None = все)
        """
        # КРИТИЧЕСКАЯ ОПТИМИЗАЦИЯ: загружаем ingredient_uri сразу, избегая N+1
        query = session.query(Recipe).options(
            joinedload(Recipe.ingredients).joinedload(RecipeIngredient.ingredient_uri)
        )

        if categories:
            query = query.filter(Recipe.category.in_(categories))

        # Применяем limit для пагинации
        if limit is not None:
            query = query.limit(limit)

        db_recipes = query.all()
        recipes = []

        for r in db_recipes:
            ingredients = []
            for ing in r.ingredients:
                # Access via relationship ingredient_uri
                foodon_uri = ing.ingredient_uri.foodon_uri if ing.ingredient_uri else "не найдено"
                synonyms = ing.ingredient_uri.synonyms if ing.ingredient_uri and ing.ingredient_uri.synonyms else []
                if isinstance(synonyms, str):
                    synonyms = json.loads(synonyms)
                foodon_label = ing.ingredient_uri.foodon_label if ing.ingredient_uri else ""
                foodon_label_ru = ing.ingredient_uri.foodon_label_ru if ing.ingredient_uri else ""

                ingredients.append(RecipeIngredientPydantic(
                    name=ing.name,
                    normalized_name=ing.normalized_name,
                    quantity_grams=ing.quantity_grams,
                    foodon_uri=foodon_uri,
                    synonyms=synonyms,
                    foodon_label=foodon_label,
                    foodon_label_ru=foodon_label_ru,
                    unit=ing.unit or "г",
                    ingredient_uri_id=ing.ingredient_uri_id
                ))

            # ИСПРАВЛЕНО: Преобразование tags из dict в string с обработкой ошибок
            tags_list = []
            if r.tags:
                try:
                    raw_tags = json.loads(r.tags) if isinstance(r.tags, str) else r.tags
                    if isinstance(raw_tags, list):
                        for tag in raw_tags:
                            if isinstance(tag, dict):
                                tag_value = tag.get('name', tag.get('slug', ''))
                                if tag_value:  # Добавляем только непустые значения
                                    tags_list.append(tag_value)
                            elif isinstance(tag, str):
                                tags_list.append(tag)
                            else:
                                tags_list.append(str(tag))
                    else:
                        logger.warning(f"Recipe {r.id}: tags is not a list, got {type(raw_tags)}")
                except json.JSONDecodeError as e:
                    logger.error(f"Recipe {r.id}: failed to parse tags - {e}")
                    tags_list = []

            recipes.append(RecipePydantic(
                id=r.id,
                title=r.title,
                category=r.category or "Без категории",
                ingredients=ingredients,
                steps=json.loads(r.steps) if isinstance(r.steps, str) else r.steps,
                difficulty=r.difficulty,
                cooktime=r.cooktime,
                tags=tags_list,
                note=r.note,
                image_url=r.image_url,
                meal_type=r.meal_type,
            ))

        logger.debug(f"Retrieved {len(recipes)} recipes")
        return recipes

    async def get_by_id(self, recipe_id: str, session: Session) -> Optional[RecipePydantic]:
        """Получить рецепт по ID"""
        # ОПТИМИЗАЦИЯ: загружаем ingredient_uri сразу
        db_recipe = session.query(Recipe).options(
            joinedload(Recipe.ingredients).joinedload(RecipeIngredient.ingredient_uri)
        ).filter(Recipe.id == recipe_id).first()

        if not db_recipe:
            logger.warning(f"Recipe {recipe_id} not found")
            return None

        ingredients = []
        for ing in db_recipe.ingredients:
            # Access via relationship ingredient_uri
            foodon_uri = ing.ingredient_uri.foodon_uri if ing.ingredient_uri else "не найдено"
            synonyms = ing.ingredient_uri.synonyms if ing.ingredient_uri and ing.ingredient_uri.synonyms else []
            if isinstance(synonyms, str):
                synonyms = json.loads(synonyms)
            foodon_label = ing.ingredient_uri.foodon_label if ing.ingredient_uri else ""
            foodon_label_ru = ing.ingredient_uri.foodon_label_ru if ing.ingredient_uri else ""

            ingredients.append(RecipeIngredientPydantic(
                name=ing.name,
                normalized_name=ing.normalized_name,
                quantity_grams=ing.quantity_grams,
                foodon_uri=foodon_uri,
                synonyms=synonyms,
                foodon_label=foodon_label,
                foodon_label_ru=foodon_label_ru,
                unit=ing.unit or "г",
                ingredient_uri_id=ing.ingredient_uri_id
            ))

        # ИСПРАВЛЕНО: Безопасный парсинг tags
        tags_list = []
        if db_recipe.tags:
            try:
                raw_tags = json.loads(db_recipe.tags) if isinstance(db_recipe.tags, str) else db_recipe.tags
                if isinstance(raw_tags, list):
                    for tag in raw_tags:
                        if isinstance(tag, dict):
                            tag_value = tag.get('name', tag.get('slug', ''))
                            if tag_value:
                                tags_list.append(tag_value)
                        elif isinstance(tag, str):
                            tags_list.append(tag)
                        else:
                            tags_list.append(str(tag))
                else:
                    logger.warning(f"Recipe {db_recipe.id}: tags is not a list, got {type(raw_tags)}")
            except json.JSONDecodeError as e:
                logger.error(f"Recipe {db_recipe.id}: failed to parse tags - {e}")
                tags_list = []

        return RecipePydantic(
            id=db_recipe.id,
            title=db_recipe.title,
            category=db_recipe.category or "Без категории",
            ingredients=ingredients,
            steps=json.loads(db_recipe.steps) if isinstance(db_recipe.steps, str) else db_recipe.steps,
            difficulty=db_recipe.difficulty,
            cooktime=db_recipe.cooktime,
            tags=tags_list,
            note=db_recipe.note,
            image_url=db_recipe.image_url,
            meal_type=db_recipe.meal_type,
        )
