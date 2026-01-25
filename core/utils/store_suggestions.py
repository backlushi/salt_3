# core/utils/store_suggestions.py
"""
Эвристика для определения магазина по продукту.

Логика:
- Молочные продукты, свежее мясо -> VkusVill (качество)
- Овощи, фрукты, яйца -> Пятёрочка (доступность)
- Крупы, консервы, специи -> Магнит (низкие цены)
- Деликатесы, сыры -> VkusVill (премиум)
- Замороженные продукты -> Пятёрочка (ассортимент)
"""
import logging
from typing import Optional

logger = logging.getLogger(__name__)

# Словарь эвристик: категория → магазин
STORE_HEURISTICS = {
    # VkusVill - премиум, свежесть, молочка
    "молоко": "VkusVill",
    "кефир": "VkusVill",
    "йогурт": "VkusVill",
    "творог": "VkusVill",
    "сметана": "VkusVill",
    "сливки": "VkusVill",
    "мясо": "VkusVill",
    "курица": "VkusVill",
    "говядина": "VkusVill",
    "свинина": "VkusVill",
    "рыба": "VkusVill",
    "сыр": "VkusVill",
    "масло сливочное": "VkusVill",

    # Пятёрочка - овощи, фрукты, широкий ассортимент
    "картофель": "Пятёрочка",
    "морковь": "Пятёрочка",
    "лук": "Пятёрочка",
    "помидоры": "Пятёрочка",
    "огурцы": "Пятёрочка",
    "яблоко": "Пятёрочка",
    "банан": "Пятёрочка",
    "апельсин": "Пятёрочка",
    "яйца": "Пятёрочка",
    "хлеб": "Пятёрочка",
    "батон": "Пятёрочка",

    # Магнит - крупы, консервы, сухие продукты (низкие цены)
    "гречка": "Магнит",
    "рис": "Магнит",
    "макароны": "Магнит",
    "мука": "Магнит",
    "сахар": "Магнит",
    "соль": "Магнит",
    "масло растительное": "Магнит",
    "консервы": "Магнит",
    "горошек": "Магнит",
    "кукуруза": "Магнит",
    "фасоль": "Магнит",
}


def get_store_suggestion(ingredient_name: str, normalized_name: str, user_favorite_store: Optional[str] = None) -> str:
    """
    Определяет рекомендуемый магазин для ингредиента.

    Логика:
    1. Если есть exact match в STORE_HEURISTICS → возвращаем магазин из словаря
    2. Если есть partial match (слово содержится в названии) → возвращаем магазин
    3. Если есть favorite_store у пользователя → возвращаем его
    4. Иначе → возвращаем "Пятёрочка" (дефолт)

    Args:
        ingredient_name: Оригинальное название ингредиента
        normalized_name: Нормализованное название
        user_favorite_store: Любимый магазин пользователя (из anketa)

    Returns:
        Название магазина (VkusVill, Пятёрочка, Магнит)
    """
    # Нормализуем для поиска
    normalized_lower = normalized_name.lower()
    ingredient_lower = ingredient_name.lower()

    # Exact match
    if normalized_lower in STORE_HEURISTICS:
        store = STORE_HEURISTICS[normalized_lower]
        logger.debug(f"Exact match: {normalized_name} -> {store}")
        return store

    # Partial match (слово содержится в названии)
    for keyword, store in STORE_HEURISTICS.items():
        if keyword in normalized_lower or keyword in ingredient_lower:
            logger.debug(f"Partial match: {normalized_name} contains '{keyword}' -> {store}")
            return store

    # Fallback на любимый магазин пользователя
    if user_favorite_store:
        logger.debug(f"Using user favorite store: {user_favorite_store}")
        return user_favorite_store

    # Default
    logger.debug(f"No match, using default: Пятёрочка")
    return "Пятёрочка"


def get_store_link(store_name: str, ingredient_name: str) -> Optional[str]:
    """
    Генерирует ссылку на магазин с поиском по продукту.

    Args:
        store_name: Название магазина
        ingredient_name: Название ингредиента

    Returns:
        URL на страницу поиска в магазине
    """
    # URL шаблоны для магазинов
    STORE_URLS = {
        "VkusVill": f"https://vkusvill.ru/search/?text={ingredient_name}",
        "Пятёрочка": f"https://5ka.ru/search/?text={ingredient_name}",
        "Магнит": f"https://magnit.ru/search/?text={ingredient_name}",
    }

    url = STORE_URLS.get(store_name)
    logger.debug(f"Generated store link: {store_name} -> {url}")
    return url
