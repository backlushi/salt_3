"""
Иерархический матчинг ингредиентов.

Логика:
1. БАЗОВЫЙ продукт → может заменить любой ОБРАБОТАННЫЙ (яйца → яйца вареные, капуста → натёртая капуста)
2. ОБРАБОТАННЫЙ продукт → НЕ может заменить базовый в рецепте, требующем специфической обработки
3. СПЕЦИАЛЬНАЯ ОБРАБОТКА → требует точного совпадения (квашеная капуста ≠ капуста)

Пример:
- Инвентарь: "яйца", "яйца вареные"
- Рецепт требует "яйца" → OK (базовый есть)
- Рецепт требует "яйца вареные" → OK (обработанный есть)
- Рецепт требует "яйца жареные" → OK если есть "яйца" (можно пожарить)
- Рецепт требует "квашеная капуста" → FAIL если есть только "капуста" (нельзя быстро заквасить)
"""

from typing import Tuple, Optional
from fuzzywuzzy import fuzz
import re

# ============== ОПРЕДЕЛЕНИЯ ИЕРАРХИИ ==============

# Обработки, которые можно сделать из базового продукта (быстрые)
# Если рецепт требует такую обработку, базовый продукт подходит
DERIVABLE_PROCESSING = [
    "вареный", "варёный", "отварной",  # Можно сварить
    "жареный", "обжаренный",  # Можно пожарить
    "нарезанный", "нашинкованный", "натёртый", "натертый", "измельченный",  # Механическая обработка
    "очищенный", "чищеный",  # Чистка
    "сырой", "свежий",  # Состояние (можно использовать как есть)
    "размороженный", "талый",  # Разморозка
    "подсушенный", "сушеный",  # Сушка
    "тёплый", "холодный", "охлаждённый",  # Температура
]

# Обработки, которые НЕЛЬЗЯ быстро сделать
# Требуют точного совпадения - базовый продукт НЕ подходит
SPECIAL_PROCESSING = [
    "квашеный", "квашеная", "квашеное",  # Ферментация (дни)
    "маринованный", "маринованная",  # Маринование (часы-дни)
    "солёный", "солёная", "соленый",  # Засолка (часы-дни)
    "копчёный", "копченый", "копчёная",  # Копчение
    "вяленый", "вяленая",  # Вяление (дни)
    "консервированный",  # Консервация
    "сухой", "сушёный",  # Полная сушка (для грибов, фруктов)
    "замороженный", "мороженый",  # Требует морозилки и времени
    "ферментированный",  # Ферментация
    "пророщенный",  # Проращивание (дни)
    "топлёный", "топленый",  # Топление (молоко, масло - процесс)
]

# Словарь базовых ингредиентов для быстрого lookup
# Ключ: нормализованное имя производного, значение: базовый ингредиент
BASE_INGREDIENT_CACHE = {}


def extract_base_ingredient(normalized_name: str) -> Tuple[str, Optional[str]]:
    """
    Извлекает базовый ингредиент и модификатор.

    Returns:
        (base_ingredient, modifier)
        modifier = None если это уже базовый продукт
        modifier = "derivable" если это быстрая обработка
        modifier = "special" если это специальная обработка

    Examples:
        "яйцо вареный" → ("яйцо", "derivable")
        "капуста квашеный" → ("капуста", "special")
        "молоко" → ("молоко", None)
        "молоко топлёный" → ("молоко", "special")
    """
    words = normalized_name.lower().split()

    if len(words) == 1:
        return words[0], None

    # Ищем модификатор в словах
    base_words = []
    modifier_type = None

    for word in words:
        # Проверяем специальные обработки (приоритет)
        is_special = any(proc in word for proc in SPECIAL_PROCESSING)
        is_derivable = any(proc in word for proc in DERIVABLE_PROCESSING)

        if is_special:
            modifier_type = "special"
        elif is_derivable:
            if modifier_type != "special":  # Не перезаписываем special
                modifier_type = "derivable"
        else:
            base_words.append(word)

    base = ' '.join(base_words) if base_words else words[0]
    return base, modifier_type


def can_substitute(
    inventory_name: str,
    recipe_name: str,
    inventory_uri: Optional[str] = None,
    recipe_uri: Optional[str] = None,
    strict_special: bool = True
) -> Tuple[bool, str, int]:
    """
    Проверяет, может ли продукт из инвентаря заменить ингредиент рецепта.

    Args:
        inventory_name: Нормализованное имя продукта в инвентаре
        recipe_name: Нормализованное имя ингредиента в рецепте
        inventory_uri: FoodOn URI продукта (опционально)
        recipe_uri: FoodOn URI ингредиента (опционально)
        strict_special: Если True, специальные обработки требуют точного совпадения

    Returns:
        (can_substitute, reason, similarity_score)
        can_substitute: True если замена возможна
        reason: Объяснение решения
        similarity_score: 0-100 (для fuzzy matching)

    Examples:
        can_substitute("яйцо", "яйцо вареный") → (True, "base→derivable", 100)
        can_substitute("яйцо вареный", "яйцо") → (True, "exact_base", 85)
        can_substitute("капуста", "капуста квашеный") → (False, "special_required", 80)
        can_substitute("капуста квашеный", "капуста квашеный") → (True, "exact", 100)
    """
    inv_lower = inventory_name.lower().strip()
    rec_lower = recipe_name.lower().strip()

    # 1. ТОЧНОЕ СОВПАДЕНИЕ - всегда OK
    if inv_lower == rec_lower:
        return True, "exact", 100

    # 2. URI MATCH - наиболее надёжно
    if inventory_uri and recipe_uri and inventory_uri != "не найдено" and recipe_uri != "не найдено":
        if inventory_uri == recipe_uri:
            return True, "uri_match", 100

    # 3. Извлекаем базовые ингредиенты и модификаторы
    inv_base, inv_mod = extract_base_ingredient(inv_lower)
    rec_base, rec_mod = extract_base_ingredient(rec_lower)

    # 4. Fuzzy similarity между базовыми
    base_similarity = fuzz.token_set_ratio(inv_base, rec_base)

    # 5. СПЕЦИАЛЬНАЯ ОБРАБОТКА в рецепте - требует точного совпадения
    if rec_mod == "special" and strict_special:
        # Рецепт требует специальную обработку (квашеная капуста)
        # Инвентарь ДОЛЖЕН иметь ту же обработку
        if inv_mod != "special":
            return False, f"special_required:{rec_mod}", base_similarity

        # Оба special - проверяем что это одинаковая обработка
        inv_modifiers = [w for w in inv_lower.split() if any(p in w for p in SPECIAL_PROCESSING)]
        rec_modifiers = [w for w in rec_lower.split() if any(p in w for p in SPECIAL_PROCESSING)]

        if inv_modifiers != rec_modifiers:
            return False, f"different_special:{inv_modifiers} vs {rec_modifiers}", base_similarity

        # Специальные обработки совпадают
        return True, "special_match", 95

    # 6. DERIVABLE в рецепте - базовый продукт подходит
    if rec_mod == "derivable":
        # Рецепт требует быструю обработку (яйцо вареное, капуста нарезанная)
        if base_similarity >= 80:  # Базовые ингредиенты похожи
            if inv_mod is None:
                # Инвентарь имеет базовый продукт - OK (можно обработать)
                return True, "base→derivable", base_similarity
            elif inv_mod == "derivable":
                # Инвентарь имеет другую derivable обработку
                # Проверяем совместимость (вареное яйцо → жареное яйцо: сложно)
                # Упрощённо: разрешаем, если базы совпадают
                return True, "derivable→derivable", base_similarity
            elif inv_mod == "special":
                # Инвентарь имеет специальную обработку - НЕ подходит для derivable рецепта
                return False, "special_cant_downgrade", base_similarity

    # 7. БАЗОВЫЙ рецепт (без модификатора)
    if rec_mod is None:
        # Рецепт требует базовый продукт
        if base_similarity >= 80:
            if inv_mod is None:
                # Оба базовые - OK
                return True, "base→base", base_similarity
            elif inv_mod == "derivable":
                # Инвентарь имеет derivable - тоже OK (вареное яйцо можно использовать как яйцо)
                return True, "derivable→base", base_similarity - 5  # Небольшой штраф
            elif inv_mod == "special":
                # Инвентарь имеет специальную обработку
                # Квашеная капуста → капуста: можно, но не идеально
                return True, "special→base_degraded", base_similarity - 20

    # 8. FUZZY FALLBACK - если базовые ингредиенты достаточно похожи
    full_similarity = fuzz.token_set_ratio(inv_lower, rec_lower)
    if full_similarity >= 75:
        return True, f"fuzzy_{full_similarity}", full_similarity

    return False, "no_match", full_similarity


def batch_match_ingredients(
    inventory: list,
    recipe_ingredients: list,
    session=None
) -> dict:
    """
    Матчинг всех ингредиентов рецепта с инвентарём.

    Args:
        inventory: Список продуктов [{"normalized_name": ..., "quantity_grams": ..., "foodon_uri": ...}]
        recipe_ingredients: Список ингредиентов рецепта (аналогичная структура)
        session: SQLAlchemy session для URI lookup (опционально)

    Returns:
        {
            "available": [ингредиенты с полным количеством],
            "partial": [ингредиенты с частичным количеством],
            "missing": [недостающие ингредиенты],
            "match_details": [детали матчинга для каждого ингредиента]
        }
    """
    available = []
    partial = []
    missing = []
    match_details = []

    for ing in recipe_ingredients:
        ing_name = ing.get("normalized_name", "") or ing.get("name", "")
        ing_uri = ing.get("foodon_uri")
        ing_qty = ing.get("quantity_grams", 0)

        best_match = None
        best_score = 0
        best_reason = "no_match"

        for inv in inventory:
            inv_name = inv.get("normalized_name", "") or inv.get("name", "")
            inv_uri = inv.get("foodon_uri")
            inv_qty = inv.get("quantity_grams", 0)

            can_sub, reason, score = can_substitute(inv_name, ing_name, inv_uri, ing_uri)

            if can_sub and score > best_score:
                best_match = inv
                best_score = score
                best_reason = reason

        detail = {
            "ingredient": ing_name,
            "needed": ing_qty,
            "matched_product": best_match.get("normalized_name") if best_match else None,
            "match_reason": best_reason,
            "match_score": best_score
        }
        match_details.append(detail)

        if best_match:
            matched_qty = best_match.get("quantity_grams", 0)

            if matched_qty >= ing_qty:
                # Полное совпадение
                available.append({
                    **ing,
                    "available_quantity": matched_qty,
                    "match_reason": best_reason,
                    "match_score": best_score
                })
            else:
                # Частичное совпадение
                partial.append({
                    **ing,
                    "needed_quantity": ing_qty,
                    "available_quantity": matched_qty,
                    "shortage": ing_qty - matched_qty,
                    "match_reason": best_reason,
                    "match_score": best_score
                })
        else:
            missing.append(ing)

    return {
        "available": available,
        "partial": partial,
        "missing": missing,
        "match_details": match_details
    }


# ============== ТЕСТЫ ==============

if __name__ == "__main__":
    import sys
    if sys.platform == 'win32':
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')

    # Тестовые случаи
    test_cases = [
        # (inventory, recipe, expected_result)
        ("яйцо", "яйцо", True),  # Точное совпадение
        ("яйцо", "яйцо вареный", True),  # base -> derivable
        ("яйцо вареный", "яйцо", True),  # derivable -> base
        ("яйцо вареный", "яйцо жареный", True),  # derivable -> derivable (разные)
        ("капуста", "капуста нарезанный", True),  # base -> derivable
        ("капуста", "капуста квашеный", False),  # base -> special (FAIL!)
        ("капуста квашеный", "капуста квашеный", True),  # special -> special (exact)
        ("капуста квашеный", "капуста", True),  # special -> base (с понижением)
        ("молоко", "молоко топлёный", False),  # base -> special (топлёное = special)
        ("молоко топлёный", "молоко топлёный", True),  # special exact
    ]

    print("=== Тесты иерархического матчинга ===\n")
    for inv, rec, expected in test_cases:
        result, reason, score = can_substitute(inv, rec)
        status = "OK" if result == expected else "FAIL"
        print(f"[{status}] {inv:25} -> {rec:25} | result={result}, expected={expected} | reason={reason}, score={score}")
