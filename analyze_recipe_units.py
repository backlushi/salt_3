"""
Анализатор единиц измерения из рецептов.
Сканирует все рецепты в russian-recipes-parser и находит уникальные единицы.
"""
import json
import os
from collections import Counter
from pathlib import Path

# Путь к рецептам
RECIPES_PATH = r"C:\Users\info\PycharmProjects\Pythonclaudebash\russian-recipes-parser\storage\recipes"

def extract_units_from_recipes():
    """Извлекает все уникальные единицы измерения из рецептов"""

    all_units = Counter()
    unit_examples = {}  # Примеры использования каждой единицы

    recipes_processed = 0

    # Проходим по всем подпапкам
    for folder in Path(RECIPES_PATH).iterdir():
        if not folder.is_dir():
            continue

        # Ищем JSON файлы рецептов
        for recipe_file in folder.glob("*.json"):
            try:
                with open(recipe_file, 'r', encoding='utf-8') as f:
                    recipe_data = json.load(f)

                # Извлекаем ингредиенты
                ingredients_groups = recipe_data.get('ingredients', [])

                for group in ingredients_groups:
                    ingredient_list = group.get('list', [])

                    for ing in ingredient_list:
                        unit_type = ing.get('type', '').strip() if ing.get('type') else ''
                        value = ing.get('value', '').strip() if ing.get('value') else ''
                        name = ing.get('name', '').strip() if ing.get('name') else ''

                        if unit_type:  # Пропускаем пустые
                            all_units[unit_type] += 1

                            # Сохраняем пример (первое вхождение)
                            if unit_type not in unit_examples:
                                unit_examples[unit_type] = {
                                    'example_value': value,
                                    'example_ingredient': name,
                                    'recipe': recipe_file.stem
                                }

                recipes_processed += 1

            except Exception as e:
                # Пропускаем файлы с ошибками
                pass

    return all_units, unit_examples, recipes_processed


def safe_print(text):
    """Безопасный print для Windows консоли"""
    try:
        print(text)
    except UnicodeEncodeError:
        # Консоль не поддерживает UTF-8 - пропускаем
        pass


def main():
    safe_print("=" * 80)
    safe_print("Analyzing recipe units...")
    safe_print(f"Path: {RECIPES_PATH}\n")

    # Извлекаем единицы
    all_units, unit_examples, total_recipes = extract_units_from_recipes()

    safe_print(f"Processed recipes: {total_recipes}")
    safe_print(f"Found unique units: {len(all_units)}\n")

    # Сортируем по частоте использования
    sorted_units = sorted(all_units.items(), key=lambda x: x[1], reverse=True)

    # ГЛАВНОЕ - СОХРАНЯЕМ JSON СРАЗУ!
    units_template = {}

    for unit, count in sorted_units:
        example = unit_examples.get(unit, {})

        units_template[unit] = {
            "grams": None,  # ← Заполнить вручную!
            "count": count,
            "example_value": example.get('example_value', ''),
            "example_ingredient": example.get('example_ingredient', ''),
            "notes": ""  # Для комментариев
        }

    # Сохраняем в JSON
    output_file = "recipe_units_analysis.json"
    try:
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(units_template, f, ensure_ascii=False, indent=2)
        safe_print("=" * 80)
        safe_print(f"[SUCCESS] File saved: {output_file}")
        safe_print(f"Total units: {len(units_template)}")
        safe_print("=" * 80)
    except Exception as e:
        print(f"[ERROR] Failed to save JSON: {e}")
        return

    # Теперь выводим статистику (если консоль поддерживает)
    safe_print("\nTOP-50 MOST COMMON UNITS:\n")

    for i, (unit, count) in enumerate(sorted_units[:50], 1):
        example = unit_examples.get(unit, {})
        example_val = example.get('example_value', '')
        example_ing = example.get('example_ingredient', '')

        safe_print(f"{i:2}. {unit:20} | count: {count:4} | example: {example_val} {unit} ({example_ing})")

    # Показываем "проблемные" единицы (которых нет в const.py)
    safe_print("\n" + "=" * 80)
    safe_print("NON-STANDARD UNITS (need attention):\n")

    # Стандартные единицы из const.py
    standard_units = {'г', 'кг', 'мл', 'л', 'шт', 'шт.', 'ст.л.', 'ст. л.', 'ч.л.', 'ч. л.',
                     'стакан', 'щепотка', 'зубчик', 'по вкусу'}

    non_standard = []
    for unit, count in sorted_units:
        if unit.lower() not in {s.lower() for s in standard_units}:
            non_standard.append((unit, count))

    for i, (unit, count) in enumerate(non_standard[:30], 1):
        example = unit_examples.get(unit, {})
        safe_print(f"{i:2}. '{unit}' ({count} times) - "
              f"example: {example.get('example_ingredient', '')} "
              f"{example.get('example_value', '')} {unit}")

    safe_print(f"\nTotal non-standard units: {len(non_standard)}")
    safe_print("=" * 80)


if __name__ == "__main__":
    main()