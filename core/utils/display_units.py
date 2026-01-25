# core/utils/display_units.py
"""
Утилита для умного отображения количества ингредиентов.
Конвертирует граммы обратно в человекопонятные единицы.

UPDATED: Использует unit_conversion_v2 для единообразия.
"""
import re
from typing import Optional, Tuple

from core.utils.unit_conversion_v2 import UnitConverter, get_converter

# Создаем конвертер для обратной конвертации
_converter = get_converter()


def smart_display_quantity(
    quantity_grams: float,
    normalized_name: str,
    original_unit: Optional[str] = None
) -> str:
    """
    Умное отображение количества ингредиента.

    Использует UnitConverter v2 для единообразной обратной конвертации.

    Args:
        quantity_grams: Количество в граммах (из БД)
        normalized_name: Нормализованное название ингредиента
        original_unit: Оригинальная единица из рецепта (шт, ст.л., и т.д.)

    Returns:
        Строка для отображения: "2 шт", "3 ст.л.", "150 г"

    Examples:
        >>> smart_display_quantity(100, "яйцо", "шт")
        "2 шт"
        >>> smart_display_quantity(30, "масло растительное", "ст.л.")
        "2 ст.л."
        >>> smart_display_quantity(200, "мука", "г")
        "200 г"
    """
    result = _converter.to_display(quantity_grams, normalized_name, prefer_unit=original_unit)
    return result["formatted"]


def parse_quantity_input(text: str, ingredient_name: str = "") -> Tuple[float, str]:
    """
    Парсит пользовательский ввод количества и конвертирует в граммы.

    Использует UnitConverter v2 для полной поддержки всех единиц измерения.

    Args:
        text: Строка вида "2 шт", "100 г", "1.5 кг", "2 ст.л. муки"
        ingredient_name: Название ингредиента для штучной конвертации

    Returns:
        (quantity_grams, original_unit)

    Examples:
        >>> parse_quantity_input("2 шт", "яйцо")
        (100.0, "шт")  # 2 яйца * 50г
        >>> parse_quantity_input("100 г")
        (100.0, "г")
        >>> parse_quantity_input("1 банан")
        (120.0, "шт")
    """
    result = _converter.convert_and_parse(text + " " + ingredient_name if ingredient_name else text)
    return (result.quantity_grams, result.original_unit)
