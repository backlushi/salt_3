# core/services/kbzhu_service.py
"""
Сервис расчёта КБЖУ через OpenRouter (Gemini 2.5 Flash).
Вызывается один раз при запуске (batch populate) или вручную через /admin/recipes/populate_kbzhu.
"""
import aiohttp
import asyncio
import json
import logging
import os
from typing import Optional

from sqlalchemy.orm import Session
from core.db.recipe_model import Recipe

logger = logging.getLogger(__name__)

OPENROUTER_KEY = os.getenv("OPENROUTER_KEY", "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")
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
MODEL = "google/gemini-2.5-flash"


async def _fetch_kbzhu_for_recipe(
    recipe_title: str,
    ingredients: list,  # list of {name, quantity_grams, unit}
    session_http: aiohttp.ClientSession,
) -> Optional[dict]:
    """
    Запрашивает у Gemini КБЖУ для рецепта.
    Возвращает {"calories": float, "protein": float, "fat": float, "carbs": float, "servings": int}
    """
    ing_text = "\n".join(
        f"- {ing['name']}: {ing.get('original_value') or ing['quantity_grams']} {ing.get('unit', 'г')}"
        for ing in ingredients
    )
    prompt = (
        f"Рецепт: {recipe_title}\n"
        f"Ингредиенты:\n{ing_text}\n\n"
        "Посчитай КБЖУ для ВСЕГО блюда (не на 100г). "
        "Ответь СТРОГО в JSON без пояснений:\n"
        '{"calories": <ккал>, "protein": <г белков>, "fat": <г жиров>, "carbs": <г углеводов>, "servings": <количество порций 2-6>}'
    )

    payload = {
        "model": MODEL,
        "max_tokens": 150,
        "messages": [{"role": "user", "content": prompt}],
    }
    headers = {
        "Authorization": f"Bearer {OPENROUTER_KEY}",
        "Content-Type": "application/json",
    }

    try:
        async with session_http.post(OPENROUTER_URL, json=payload, headers=headers, timeout=aiohttp.ClientTimeout(total=30)) as resp:
            if resp.status != 200:
                logger.warning(f"[KBZHU] OpenRouter HTTP {resp.status} for '{recipe_title}'")
                return None
            data = await resp.json()
            text = data["choices"][0]["message"]["content"].strip()
            # Очищаем markdown-блоки если есть
            if "```" in text:
                text = text.split("```")[1]
                if text.startswith("json"):
                    text = text[4:]
            result = json.loads(text)
            return {
                "calories": float(result.get("calories", 0)),
                "protein": float(result.get("protein", 0)),
                "fat": float(result.get("fat", 0)),
                "carbs": float(result.get("carbs", 0)),
                "servings": int(result.get("servings", 4)),
            }
    except Exception as e:
        logger.error(f"[KBZHU] Error for '{recipe_title}': {e}")
        return None


async def populate_kbzhu(db: Session, limit: int = 0, overwrite: bool = False) -> dict:
    """
    Batch-заполнение КБЖУ для всех рецептов у которых нет данных.

    Args:
        db: SQLAlchemy session
        limit: Макс количество рецептов (0 = все)
        overwrite: Перезаписывать уже заполненные

    Returns:
        {"processed": int, "skipped": int, "failed": int}
    """
    query = db.query(Recipe)
    if not overwrite:
        query = query.filter(Recipe.kbzhu_calories.is_(None))
    if limit > 0:
        query = query.limit(limit)
    recipes = query.all()

    logger.info(f"[KBZHU] Starting batch populate for {len(recipes)} recipes")

    processed = 0
    skipped = 0
    failed = 0

    async with aiohttp.ClientSession() as http:
        # Обрабатываем по 5 параллельно чтобы не перегрузить API
        semaphore = asyncio.Semaphore(5)

        async def process_one(recipe: Recipe):
            nonlocal processed, skipped, failed
            async with semaphore:
                if not recipe.ingredients:
                    skipped += 1
                    return

                ings = [
                    {
                        "name": ing.name,
                        "quantity_grams": ing.quantity_grams,
                        "unit": ing.unit or "г",
                        "original_value": ing.original_value,
                    }
                    for ing in recipe.ingredients
                ]

                result = await _fetch_kbzhu_for_recipe(recipe.title, ings, http)
                if result:
                    recipe.kbzhu_calories = result["calories"]
                    recipe.kbzhu_protein  = result["protein"]
                    recipe.kbzhu_fat      = result["fat"]
                    recipe.kbzhu_carbs    = result["carbs"]
                    recipe.kbzhu_servings = result["servings"]
                    processed += 1
                    logger.info(f"[KBZHU] ✓ {recipe.title}: {result['calories']:.0f} ккал")
                else:
                    failed += 1

                # Небольшая пауза между запросами
                await asyncio.sleep(0.3)

        tasks = [process_one(r) for r in recipes]
        await asyncio.gather(*tasks)

    # Сохраняем всё одним коммитом
    try:
        db.commit()
        logger.info(f"[KBZHU] Done: processed={processed}, skipped={skipped}, failed={failed}")
    except Exception as e:
        db.rollback()
        logger.error(f"[KBZHU] Commit failed: {e}")
        raise

    return {"processed": processed, "skipped": skipped, "failed": failed}