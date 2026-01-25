# -*- coding: utf-8 -*-
"""
Unit Conversion Module v2.0

Comprehensive unit conversion for Russian kitchen recipes.
Converts ALL units to grams for consistent storage and recipe matching.

ARCHITECTURE:
- All quantities stored in DB as grams (base unit)
- Display layer converts back to human-friendly units
- Supports ingredient-specific conversions (1 яйцо = 50g, 1 банан = 120g)

UNIT HIERARCHY:
1. Ingredient-specific units (яйцо, банан, зубчик чеснока) - highest priority
2. Volume units (стакан, ложка) - with density multipliers
3. Weight units (г, кг) - direct conversion
4. Approximate units (щепотка, горсть, пучок)

USAGE:
    from core.utils.unit_conversion_v2 import UnitConverter

    converter = UnitConverter()
    grams = converter.to_grams(1, "шт", "яйцо")  # Returns 50.0
    display = converter.to_display(150, "яйцо")  # Returns "3 шт"
"""

import re
import logging
from typing import Optional, Tuple, Dict, List
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class ConversionResult:
    """Result of unit conversion"""
    quantity_grams: float
    original_quantity: float
    original_unit: str
    ingredient_name: str
    conversion_method: str  # 'ingredient_specific', 'volume', 'weight', 'approximate', 'passthrough'
    confidence: str  # 'high', 'medium', 'low'


class UnitConverter:
    """
    Comprehensive unit converter for Russian kitchen recipes.

    Design principles:
    - Everything stored in grams (base unit)
    - Ingredient-specific conversions take priority
    - Volume → weight conversions use average densities
    - Unknown units passed through with warning
    """

    # =========================================================================
    # INGREDIENT-SPECIFIC CONVERSIONS (Highest Priority)
    # Format: normalized_name -> (grams_per_unit, unit_name, is_spice)
    # =========================================================================
    INGREDIENT_UNITS: Dict[str, Tuple[float, str, bool]] = {
        # Eggs
        "яйцо": (50.0, "шт", False),
        "яйца": (50.0, "шт", False),
        "яйцо куриное": (50.0, "шт", False),
        "яйца куриные": (50.0, "шт", False),
        "яйцо вареное": (50.0, "шт", False),
        "яйца вареные": (50.0, "шт", False),
        "яйцо перепелиное": (10.0, "шт", False),
        "яйца перепелиные": (10.0, "шт", False),
        "белок яйца": (33.0, "шт", False),
        "желток яйца": (17.0, "шт", False),

        # Garlic
        "чеснок": (5.0, "зубч.", False),
        "зубчик чеснока": (5.0, "зубч.", False),
        "зубчики чеснока": (5.0, "зубч.", False),
        "головка чеснока": (36.0, "головка", False),

        # Onions
        "лук": (75.0, "шт", False),
        "лук репчатый": (75.0, "шт", False),
        "луковица": (75.0, "шт", False),
        "лук красный": (75.0, "шт", False),
        "лук белый": (75.0, "шт", False),
        "лук-шалот": (30.0, "шт", False),
        "лук зеленый": (20.0, "пучок", False),

        # Fruits
        "банан": (120.0, "шт", False),
        "бананы": (120.0, "шт", False),
        "яблоко": (150.0, "шт", False),
        "яблоки": (150.0, "шт", False),
        "лимон": (100.0, "шт", False),
        "апельсин": (200.0, "шт", False),
        "груша": (150.0, "шт", False),
        "авокадо": (200.0, "шт", False),
        "персик": (150.0, "шт", False),
        "киви": (75.0, "шт", False),

        # Vegetables
        "помидор": (100.0, "шт", False),
        "помидоры": (100.0, "шт", False),
        "томат": (100.0, "шт", False),
        "томаты": (100.0, "шт", False),
        "огурец": (100.0, "шт", False),
        "огурцы": (100.0, "шт", False),
        "морковь": (75.0, "шт", False),
        "картофель": (100.0, "шт", False),
        "картошка": (100.0, "шт", False),
        "перец болгарский": (150.0, "шт", False),
        "перец сладкий": (150.0, "шт", False),
        "кабачок": (300.0, "шт", False),
        "баклажан": (250.0, "шт", False),
        "свекла": (200.0, "шт", False),
        "капуста": (1500.0, "кочан", False),

        # Herbs (bunches/sprigs)
        "укроп": (20.0, "пучок", True),
        "пучок укропа": (20.0, "пучок", True),
        "петрушка": (20.0, "пучок", True),
        "пучок петрушки": (20.0, "пучок", True),
        "кинза": (20.0, "пучок", True),
        "базилик": (15.0, "пучок", True),
        "мята": (15.0, "пучок", True),
        "розмарин": (10.0, "веточка", True),
        "тимьян": (5.0, "веточка", True),
        "лавровый лист": (0.3, "шт", True),
    }

    # =========================================================================
    # WEIGHT UNITS (Direct Conversion)
    # =========================================================================
    WEIGHT_UNITS: Dict[str, float] = {
        "г": 1.0,
        "гр": 1.0,
        "грамм": 1.0,
        "граммов": 1.0,
        "кг": 1000.0,
        "килограмм": 1000.0,
        "килограммов": 1000.0,
    }

    # =========================================================================
    # VOLUME UNITS (Convert to ml, then to grams with density)
    # Default density = 1.0 (water), adjusted per ingredient
    # =========================================================================
    VOLUME_UNITS: Dict[str, float] = {
        # Milliliters (base volume unit)
        "мл": 1.0,
        "миллилитр": 1.0,
        "миллилитров": 1.0,

        # Liters
        "л": 1000.0,
        "литр": 1000.0,
        "литров": 1000.0,

        # Cups
        "стакан": 200.0,  # Russian standard cup = 200ml
        "стакана": 200.0,
        "стаканов": 200.0,

        # Spoons
        "ст.л.": 15.0,
        "ст. л.": 15.0,
        "столовая ложка": 15.0,
        "столовых ложек": 15.0,
        "ст.л": 15.0,

        "ч.л.": 5.0,
        "ч. л.": 5.0,
        "чайная ложка": 5.0,
        "чайных ложек": 5.0,
        "ч.л": 5.0,

        "десертная ложка": 10.0,
        "дес.л.": 10.0,
    }

    # =========================================================================
    # INGREDIENT-SPECIFIC DENSITY (for volume → grams conversion)
    # Format: normalized_name -> density (grams per ml)
    # =========================================================================
    INGREDIENT_DENSITY: Dict[str, float] = {
        # Liquids
        "вода": 1.0,
        "молоко": 1.03,
        "сливки": 1.01,
        "кефир": 1.03,
        "йогурт": 1.05,
        "сметана": 1.15,
        "масло растительное": 0.92,
        "масло подсолнечное": 0.92,
        "масло оливковое": 0.92,
        "уксус": 1.0,
        "вино": 0.99,
        "мед": 1.42,
        "сироп": 1.35,

        # Flour & Starch
        "мука": 0.55,  # 1 cup = 110g, 1ml = 0.55g
        "мука пшеничная": 0.55,
        "крахмал": 0.64,
        "крахмал картофельный": 0.64,
        "манка": 0.8,
        "панировочные сухари": 0.6,

        # Sugar & Salt
        "сахар": 0.85,  # 1 cup = 170g
        "сахарная пудра": 0.6,
        "соль": 1.2,  # 1 tsp = 6g
        "соль морская": 1.1,

        # Grains
        "рис": 0.9,  # 1 cup = 180g
        "гречка": 1.05,  # 1 cup = 210g
        "овсяные хлопья": 0.5,  # 1 cup = 100g
        "пшено": 0.88,
        "перловка": 0.92,

        # Powders & Spices
        "какао": 0.5,
        "какао порошок": 0.5,
        "кофе молотый": 0.45,
        "разрыхлитель": 0.6,
        "сода": 0.9,
        "дрожжи сухие": 0.6,
        "корица": 0.56,
        "перец черный": 0.5,
        "паприка": 0.45,

        # Dairy solids
        "масло сливочное": 0.91,
        "маргарин": 0.91,
        "творог": 0.9,
        "сыр тертый": 0.45,

        # Nuts & Seeds
        "орехи": 0.7,
        "миндаль": 0.72,
        "грецкие орехи": 0.65,
        "семечки": 0.6,
    }

    # =========================================================================
    # APPROXIMATE UNITS (щепотка, горсть, etc.)
    # =========================================================================
    APPROXIMATE_UNITS: Dict[str, Tuple[float, str]] = {
        # Pinches
        "щепотка": (0.3, "spice"),
        "щепоток": (0.3, "spice"),
        "по вкусу": (1.0, "spice"),  # Default to 1g for "по вкусу"

        # Handfuls
        "горсть": (50.0, "general"),
        "горсти": (50.0, "general"),

        # Bunches
        "пучок": (30.0, "herbs"),  # Default, overridden by INGREDIENT_UNITS
        "пучка": (30.0, "herbs"),

        # Cloves
        "зубчик": (5.0, "garlic"),
        "зубчика": (5.0, "garlic"),
        "зубч.": (5.0, "garlic"),
        "зубч": (5.0, "garlic"),

        # Heads
        "головка": (36.0, "garlic"),
        "головки": (36.0, "garlic"),

        # Slices/pieces
        "долька": (15.0, "general"),  # Depends on ingredient
        "дольки": (15.0, "general"),
        "кусочек": (30.0, "general"),
        "кусок": (50.0, "general"),
        "ломтик": (20.0, "general"),

        # Leaves
        "листик": (0.5, "herbs"),
        "листок": (0.5, "herbs"),
        "лист": (0.3, "spice"),  # e.g., лавровый лист

        # Generic pieces
        "шт": (100.0, "general"),  # Default, overridden by INGREDIENT_UNITS
        "шт.": (100.0, "general"),
        "штука": (100.0, "general"),
        "штуки": (100.0, "general"),
    }

    # =========================================================================
    # UNIT PATTERNS for parsing "2 ст.л. муки" from raw text
    # =========================================================================
    UNIT_PATTERNS: List[Tuple[str, str]] = [
        # Volume units (longer patterns first)
        (r"столовых?\s*ложк[аи]?", "ст.л."),
        (r"ст\.?\s*л\.?", "ст.л."),
        (r"чайных?\s*ложк[аи]?", "ч.л."),
        (r"ч\.?\s*л\.?", "ч.л."),
        (r"десертных?\s*ложк[аи]?", "дес.л."),
        (r"дес\.?\s*л\.?", "дес.л."),
        (r"стакан[аов]*", "стакан"),
        (r"литр[аов]*", "л"),
        (r"миллилитр[аов]*", "мл"),

        # Weight units
        (r"килограмм[аов]*", "кг"),
        (r"грамм[аов]*", "г"),
        (r"кг", "кг"),
        (r"гр?\.?", "г"),

        # Approximate units
        (r"щепот[окки]*", "щепотка"),
        (r"горст[ьией]*", "горсть"),
        (r"пучк[аов]*", "пучок"),
        (r"зубчик[аов]*", "зубчик"),
        (r"зубч\.?", "зубчик"),
        (r"головк[аи]*", "головка"),
        (r"дольк[аи]*", "долька"),
        (r"кусо[кчек]*", "кусок"),
        (r"ломтик[аов]*", "ломтик"),
        (r"лист[аиок]*", "лист"),
        (r"штук[аи]*", "шт"),
        (r"шт\.?", "шт"),

        # "По вкусу" pattern
        (r"по\s*вкусу", "по вкусу"),
    ]

    def __init__(self):
        """Initialize the converter with compiled regex patterns."""
        self._compiled_patterns = [
            (re.compile(pattern, re.IGNORECASE), unit)
            for pattern, unit in self.UNIT_PATTERNS
        ]

    def parse_quantity_unit(self, text: str) -> Tuple[float, str, str]:
        """
        Parse quantity and unit from raw text.

        Examples:
            "2 ст.л. муки" -> (2.0, "ст.л.", "муки")
            "1 яйцо" -> (1.0, "шт", "яйцо")
            "150 г сахара" -> (150.0, "г", "сахара")
            "по вкусу соли" -> (1.0, "по вкусу", "соли")

        Returns:
            (quantity, unit, remaining_text)
        """
        text = text.strip().lower()

        # Handle "по вкусу" first
        if "по вкусу" in text:
            remaining = re.sub(r"по\s*вкусу\s*", "", text).strip()
            return (1.0, "по вкусу", remaining)

        # Extract leading number
        quantity_match = re.match(r"^(\d+(?:[.,]\d+)?)\s*", text)
        if quantity_match:
            quantity = float(quantity_match.group(1).replace(",", "."))
            text = text[quantity_match.end():]
        else:
            quantity = 1.0

        # Find unit in text
        unit = "шт"  # Default unit
        for pattern, normalized_unit in self._compiled_patterns:
            match = pattern.search(text)
            if match:
                unit = normalized_unit
                text = pattern.sub("", text, count=1)
                break

        remaining = text.strip()
        return (quantity, unit, remaining)

    def to_grams(
        self,
        quantity: float,
        unit: str,
        ingredient_name: str = "",
        *,
        strict: bool = False
    ) -> ConversionResult:
        """
        Convert any quantity+unit to grams.

        Args:
            quantity: Numeric amount (e.g., 2)
            unit: Unit string (e.g., "ст.л.", "шт", "г")
            ingredient_name: Ingredient name for context (e.g., "мука", "яйцо")
            strict: If True, raise error on unknown units

        Returns:
            ConversionResult with quantity_grams and metadata

        Examples:
            to_grams(1, "шт", "яйцо") -> 50.0g
            to_grams(2, "ст.л.", "мука") -> 15.6g (2 * 15ml * 0.52 density)
            to_grams(1, "стакан", "молоко") -> 206g (200ml * 1.03 density)
            to_grams(150, "г", "") -> 150.0g
        """
        unit_lower = unit.lower().strip()
        ingredient_lower = ingredient_name.lower().strip() if ingredient_name else ""

        # =====================================================================
        # PRIORITY 1: Ingredient-specific units (яйцо -> 50g per шт)
        # =====================================================================
        if ingredient_lower in self.INGREDIENT_UNITS:
            grams_per_unit, default_unit, is_spice = self.INGREDIENT_UNITS[ingredient_lower]

            # If unit is generic (шт, шт.) or not specified, use ingredient-specific
            if unit_lower in ("шт", "шт.", "штука", "штуки", ""):
                return ConversionResult(
                    quantity_grams=quantity * grams_per_unit,
                    original_quantity=quantity,
                    original_unit=unit or default_unit,
                    ingredient_name=ingredient_name,
                    conversion_method="ingredient_specific",
                    confidence="high"
                )

        # Check if the ingredient name itself is a unit (e.g., "зубчик чеснока")
        for ing_name, (grams, unit_name, is_spice) in self.INGREDIENT_UNITS.items():
            if ing_name in ingredient_lower or ingredient_lower in ing_name:
                if unit_lower in ("шт", "шт.", "штука", "штуки", "", "зубчик", "головка", "пучок"):
                    return ConversionResult(
                        quantity_grams=quantity * grams,
                        original_quantity=quantity,
                        original_unit=unit or unit_name,
                        ingredient_name=ingredient_name,
                        conversion_method="ingredient_specific",
                        confidence="high"
                    )

        # =====================================================================
        # PRIORITY 2: Weight units (direct conversion)
        # =====================================================================
        if unit_lower in self.WEIGHT_UNITS:
            multiplier = self.WEIGHT_UNITS[unit_lower]
            return ConversionResult(
                quantity_grams=quantity * multiplier,
                original_quantity=quantity,
                original_unit=unit,
                ingredient_name=ingredient_name,
                conversion_method="weight",
                confidence="high"
            )

        # =====================================================================
        # PRIORITY 3: Volume units (convert via density)
        # =====================================================================
        if unit_lower in self.VOLUME_UNITS:
            ml_per_unit = self.VOLUME_UNITS[unit_lower]

            # Get density for ingredient (default 1.0 for water-like substances)
            density = 1.0
            for ing_key, ing_density in self.INGREDIENT_DENSITY.items():
                if ing_key in ingredient_lower or ingredient_lower in ing_key:
                    density = ing_density
                    break

            grams = quantity * ml_per_unit * density

            return ConversionResult(
                quantity_grams=grams,
                original_quantity=quantity,
                original_unit=unit,
                ingredient_name=ingredient_name,
                conversion_method="volume",
                confidence="medium" if density == 1.0 else "high"
            )

        # =====================================================================
        # PRIORITY 4: Approximate units (щепотка, горсть, etc.)
        # =====================================================================
        if unit_lower in self.APPROXIMATE_UNITS:
            grams_per_unit, category = self.APPROXIMATE_UNITS[unit_lower]

            # Override with ingredient-specific if available
            for ing_name, (ing_grams, ing_unit, is_spice) in self.INGREDIENT_UNITS.items():
                if ing_name in ingredient_lower:
                    grams_per_unit = ing_grams
                    break

            return ConversionResult(
                quantity_grams=quantity * grams_per_unit,
                original_quantity=quantity,
                original_unit=unit,
                ingredient_name=ingredient_name,
                conversion_method="approximate",
                confidence="medium"
            )

        # =====================================================================
        # FALLBACK: Unknown unit - passthrough with warning
        # =====================================================================
        if strict:
            raise ValueError(f"Unknown unit '{unit}' for ingredient '{ingredient_name}'")

        logger.warning(f"[PASSTHROUGH] Unknown unit '{unit}' for '{ingredient_name}', "
                      f"assuming quantity {quantity} is already in grams")

        return ConversionResult(
            quantity_grams=quantity,
            original_quantity=quantity,
            original_unit=unit or "г",
            ingredient_name=ingredient_name,
            conversion_method="passthrough",
            confidence="low"
        )

    def to_display(
        self,
        quantity_grams: float,
        ingredient_name: str = "",
        *,
        prefer_unit: Optional[str] = None
    ) -> Dict[str, any]:
        """
        Convert grams back to human-friendly display format.

        Args:
            quantity_grams: Amount in grams
            ingredient_name: Ingredient for context (e.g., "яйцо" -> display as "шт")
            prefer_unit: Preferred display unit (optional)

        Returns:
            {
                "value": 2.0,
                "unit": "шт",
                "formatted": "2 шт",
                "grams": 100.0
            }

        Examples:
            to_display(100, "яйцо") -> "2 шт"
            to_display(150, "мука") -> "1 стакан" or "10 ст.л."
            to_display(5, "соль") -> "1 ч.л."
        """
        ingredient_lower = ingredient_name.lower().strip() if ingredient_name else ""

        # =====================================================================
        # PRIORITY 1: Ingredient-specific units
        # =====================================================================
        for ing_name, (grams_per_unit, display_unit, is_spice) in self.INGREDIENT_UNITS.items():
            if ing_name in ingredient_lower or ingredient_lower in ing_name:
                value = quantity_grams / grams_per_unit
                value_rounded = round(value, 1) if value != int(value) else int(value)

                return {
                    "value": float(value_rounded),
                    "unit": display_unit,
                    "formatted": f"{value_rounded} {display_unit}",
                    "grams": quantity_grams
                }

        # =====================================================================
        # PRIORITY 2: Smart unit selection based on quantity
        # =====================================================================

        # Very small (< 5g) -> щепотка or ч.л.
        if quantity_grams < 5:
            if quantity_grams <= 1:
                return {
                    "value": round(quantity_grams / 0.3, 1),
                    "unit": "щепотка",
                    "formatted": f"{round(quantity_grams / 0.3)} щепотка" if quantity_grams >= 0.3 else "щепотка",
                    "grams": quantity_grams
                }
            else:
                value = quantity_grams / 5
                return {
                    "value": round(value, 1),
                    "unit": "ч.л.",
                    "formatted": f"{round(value, 1)} ч.л.",
                    "grams": quantity_grams
                }

        # Small (5-30g) -> ч.л. or ст.л.
        if quantity_grams < 30:
            value = quantity_grams / 5 if quantity_grams < 15 else quantity_grams / 15
            unit = "ч.л." if quantity_grams < 15 else "ст.л."
            value_rounded = round(value, 1) if value != int(value) else int(value)

            return {
                "value": float(value_rounded),
                "unit": unit,
                "formatted": f"{value_rounded} {unit}",
                "grams": quantity_grams
            }

        # Medium (30-300g) -> ст.л. or стакан
        if quantity_grams < 300:
            # Prefer ст.л. for amounts < 100g
            if quantity_grams < 100:
                value = quantity_grams / 15
                value_rounded = round(value, 1) if value != int(value) else int(value)
                return {
                    "value": float(value_rounded),
                    "unit": "ст.л.",
                    "formatted": f"{value_rounded} ст.л.",
                    "grams": quantity_grams
                }
            # Prefer стакан for amounts 100-300g
            else:
                value = quantity_grams / 200
                value_rounded = round(value, 1) if value != int(value) else int(value)

                # If close to whole cups, use cups
                if 0.8 <= value <= 2.5:
                    return {
                        "value": float(value_rounded),
                        "unit": "стакан",
                        "formatted": f"{value_rounded} стакан",
                        "grams": quantity_grams
                    }
                # Otherwise use grams
                return {
                    "value": round(quantity_grams),
                    "unit": "г",
                    "formatted": f"{round(quantity_grams)} г",
                    "grams": quantity_grams
                }

        # Large (300g-1kg) -> grams
        if quantity_grams < 1000:
            return {
                "value": round(quantity_grams),
                "unit": "г",
                "formatted": f"{round(quantity_grams)} г",
                "grams": quantity_grams
            }

        # Very large (>= 1kg) -> kg
        value = quantity_grams / 1000
        value_rounded = round(value, 2) if value != int(value) else int(value)

        return {
            "value": float(value_rounded),
            "unit": "кг",
            "formatted": f"{value_rounded} кг",
            "grams": quantity_grams
        }

    def convert_and_parse(self, raw_text: str) -> ConversionResult:
        """
        Parse raw ingredient text and convert to grams.

        Args:
            raw_text: Raw text like "2 ст.л. муки" or "3 яйца"

        Returns:
            ConversionResult with quantity_grams

        Examples:
            convert_and_parse("2 ст.л. муки") -> 15.6g
            convert_and_parse("3 яйца") -> 150g
            convert_and_parse("1 зубчик чеснока") -> 5g
        """
        quantity, unit, ingredient = self.parse_quantity_unit(raw_text)
        return self.to_grams(quantity, unit, ingredient)


# =========================================================================
# Module-level convenience functions
# =========================================================================
_converter = None


def get_converter() -> UnitConverter:
    """Get singleton converter instance."""
    global _converter
    if _converter is None:
        _converter = UnitConverter()
    return _converter


def to_grams(quantity: float, unit: str, ingredient_name: str = "") -> float:
    """Convert to grams (convenience function)."""
    result = get_converter().to_grams(quantity, unit, ingredient_name)
    return result.quantity_grams


def to_display(quantity_grams: float, ingredient_name: str = "") -> str:
    """Convert to display string (convenience function)."""
    result = get_converter().to_display(quantity_grams, ingredient_name)
    return result["formatted"]


def parse_and_convert(raw_text: str) -> float:
    """Parse and convert raw text to grams (convenience function)."""
    result = get_converter().convert_and_parse(raw_text)
    return result.quantity_grams


# =========================================================================
# Testing
# =========================================================================
if __name__ == "__main__":
    converter = UnitConverter()

    test_cases = [
        (1, "шт", "яйцо"),
        (3, "шт", "яйца куриные"),
        (1, "зубчик", "чеснок"),
        (1, "шт", "банан"),
        (2, "ст.л.", "мука"),
        (1, "стакан", "молоко"),
        (150, "г", "сахар"),
        (1, "щепотка", "соль"),
        (1, "пучок", "укроп"),
    ]

    print("=== Unit Conversion Tests ===\n")
    for qty, unit, ing in test_cases:
        result = converter.to_grams(qty, unit, ing)
        display = converter.to_display(result.quantity_grams, ing)
        print(f"{qty} {unit} {ing}:")
        print(f"  -> {result.quantity_grams}g ({result.conversion_method}, {result.confidence})")
        print(f"  -> Display: {display['formatted']}")
        print()
