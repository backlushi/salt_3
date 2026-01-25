#!/usr/bin/env python3
"""
ПОЛНАЯ ПЕРЕСБОРКА БАЗЫ ДАННЫХ РЕЦЕПТОВ

Pipeline:
1. Читаем оригинальные JSON файлы (источник истины)
2. Сохраняем ОБА представления:
   - original_value + unit (человеческое: "2 шт.", "щепотка")
   - quantity_grams (нормализованное для расчётов)
3. Корректная конвертация с проверкой единиц измерения
4. Сохраняем ВСЕ фото (из steps и poster)

Принцип: данные в БД = каноничные, конвертация = скрытая магия внутри системы.
"""
import json
import re
import sqlite3
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from uuid import uuid4
from datetime import datetime

# Fix Windows console encoding
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# ============== КОНФИГУРАЦИЯ ==============

JSON_DIR = Path(r'C:\Users\info\PycharmProjects\Pythonclaudebash\russian-recipes-parser\storage\recipes')
DB_PATH = Path(r'C:\Users\info\PycharmProjects\Pythonclaudebash\attemp\Saltv1\kitchen.db')
MAX_RECIPES = 500

# Фильтры рецептов (из ТЗ)
SLOW_COOKING_VERBS = r'мариноват|мариновать|тушит|тушить|томит|томить'
PREFERRED_KEYWORDS = r'десерт|смузи|шакшук|овсянк|салат|быстр|прост|легк'

# ============== КОНСТАНТЫ КОНВЕРТАЦИИ ==============

# Вес одной штуки для штучных продуктов (граммы)
PIECE_WEIGHTS = {
    # Яйца
    "яйцо": 50.0,
    "яйцо куриный": 50.0,
    "яйцо перепелиный": 10.0,

    # Овощи
    "луковица": 75.0,
    "лук репчатый": 75.0,
    "головка чеснок": 36.0,
    "зубчик чеснок": 5.0,
    "зубок чеснок": 5.0,
    "долька чеснок": 5.0,
    "огурец": 100.0,
    "помидор": 120.0,
    "томат": 120.0,
    "морковь": 75.0,
    "картофель": 100.0,
    "картофелина": 100.0,
    "картошка": 100.0,
    "перец болгарский": 150.0,
    "кабачок": 300.0,
    "баклажан": 250.0,

    # Фрукты
    "яблоко": 150.0,
    "банан": 120.0,
    "апельсин": 180.0,
    "лимон": 100.0,
    "авокадо": 150.0,
    "киви": 75.0,
    "персик": 150.0,
    "груша": 150.0,

    # Зелень (пучок)
    "пучок укроп": 20.0,
    "пучок петрушка": 20.0,
    "пучок кинза": 20.0,
    "пучок зелень": 30.0,
    "пучок лук зеленый": 50.0,
    "веточка укроп": 3.0,
    "веточка петрушка": 3.0,

    # Прочее
    "ломтик хлеб": 30.0,
    "кусок хлеб": 40.0,
}

# Конвертация объёмных единиц в граммы (общие)
VOLUME_TO_GRAMS = {
    # Ложки
    "ст.л.": 15.0,
    "ст.л": 15.0,
    "ст. л.": 15.0,
    "ст. л": 15.0,
    "столовая ложка": 15.0,
    "ст. ложка": 15.0,

    "ч.л.": 5.0,
    "ч.л": 5.0,
    "ч. л.": 5.0,
    "ч. л": 5.0,
    "чайная ложка": 5.0,
    "ч. ложка": 5.0,

    "дес.л.": 10.0,
    "дес. л.": 10.0,
    "десертная ложка": 10.0,

    # Стаканы
    "стакан": 200.0,
    "ст.": 200.0,

    # Щепотки
    "щепотка": 0.5,
    "щеп.": 0.5,
    "щепоть": 0.5,

    # Вес
    "г": 1.0,
    "гр": 1.0,
    "гр.": 1.0,
    "грамм": 1.0,
    "граммов": 1.0,
    "кг": 1000.0,
    "кг.": 1000.0,
    "килограмм": 1000.0,

    # Объём (примерно = вес для воды/молока)
    "мл": 1.0,
    "мл.": 1.0,
    "миллилитр": 1.0,
    "л": 1000.0,
    "л.": 1000.0,
    "литр": 1000.0,
}

# Специфичные конверсии для продуктов (ложки имеют разный вес)
INGREDIENT_SPECIFIC = {
    "мука": {"ст.л.": 15.0, "ч.л.": 5.0, "стакан": 130.0},
    "мука пшеничный": {"ст.л.": 15.0, "ч.л.": 5.0, "стакан": 130.0},
    "сахар": {"ст.л.": 25.0, "ч.л.": 8.0, "стакан": 200.0},
    "сахарный песок": {"ст.л.": 25.0, "ч.л.": 8.0, "стакан": 200.0},
    "соль": {"ст.л.": 30.0, "ч.л.": 10.0},
    "соль поваренный": {"ст.л.": 30.0, "ч.л.": 10.0},
    "сода": {"ч.л.": 7.0},
    "сода пищевой": {"ч.л.": 7.0},
    "разрыхлитель": {"ч.л.": 4.0},
    "крахмал": {"ст.л.": 12.0, "ч.л.": 4.0},
    "какао": {"ст.л.": 10.0, "ч.л.": 3.0},
    "какао порошок": {"ст.л.": 10.0, "ч.л.": 3.0},
    "мед": {"ст.л.": 30.0, "ч.л.": 10.0},
    "мёд": {"ст.л.": 30.0, "ч.л.": 10.0},
    "масло растительный": {"ст.л.": 17.0, "ч.л.": 5.0},
    "масло подсолнечный": {"ст.л.": 17.0, "ч.л.": 5.0},
    "масло оливковый": {"ст.л.": 17.0, "ч.л.": 5.0},
    "масло сливочный": {"ст.л.": 20.0, "ч.л.": 7.0},
    "сметана": {"ст.л.": 25.0, "ч.л.": 10.0},
    "майонез": {"ст.л.": 25.0, "ч.л.": 8.0},
    "молоко": {"стакан": 250.0, "ст.л.": 18.0},
    "вода": {"стакан": 250.0, "ст.л.": 18.0},
    "кефир": {"стакан": 250.0},
    "йогурт": {"стакан": 250.0},
    "рис": {"стакан": 230.0},
    "рис сухой": {"стакан": 230.0},
    "гречка": {"стакан": 210.0},
    "гречневый крупа": {"стакан": 210.0},
    "овсянка": {"стакан": 100.0},
    "овсяный хлопья": {"стакан": 100.0},
    "манка": {"стакан": 200.0},
    "манный крупа": {"стакан": 200.0},
}

# ============== ИНИЦИАЛИЗАЦИЯ МОРФОЛОГИИ ==============

try:
    import pymorphy3
    morph = pymorphy3.MorphAnalyzer()
    HAS_MORPH = True
except ImportError:
    print("[WARN] pymorphy3 not installed, using simple normalization")
    HAS_MORPH = False


def normalize_name(name: str) -> str:
    """Нормализация имени ингредиента через морфологию"""
    words = re.sub(r'[^\w\s]', '', name.lower().replace('ё', 'е')).split()
    if not words:
        return name.lower()

    if HAS_MORPH:
        return ' '.join(morph.parse(word)[0].normal_form for word in words if word)
    else:
        return ' '.join(words)


def normalize_unit(unit: Optional[str]) -> str:
    """Нормализация единицы измерения"""
    if not unit:
        return "г"
    return unit.lower().strip()


def is_piece_unit(unit: str) -> bool:
    """Проверка: это штуки?"""
    piece_patterns = ('шт', 'штук', 'штуки', 'штука', 'долька', 'долек', 'зубчик',
                      'зубок', 'головка', 'головок', 'пучок', 'пучка', 'веточка',
                      'ломтик', 'кусок', 'кусочек')
    unit_lower = unit.lower().strip().rstrip('.')
    return any(p in unit_lower for p in piece_patterns)


def is_weight_unit(unit: str) -> bool:
    """Проверка: это граммы/кг?"""
    return unit.lower().strip().rstrip('.') in ('г', 'гр', 'грамм', 'граммов', 'кг', 'килограмм')


def is_volume_unit(unit: str) -> bool:
    """Проверка: это мл/л?"""
    return unit.lower().strip().rstrip('.') in ('мл', 'миллилитр', 'миллилитров', 'л', 'литр', 'литров')


def parse_value(value_str: Optional[str]) -> float:
    """Парсинг значения (поддержка дробей и диапазонов)"""
    if not value_str:
        return 0.0

    value_str = str(value_str).strip()

    # Обработка дробей типа "1/2"
    if '/' in value_str:
        parts = value_str.split('/')
        try:
            return float(parts[0]) / float(parts[1])
        except (ValueError, ZeroDivisionError):
            return 0.0

    # Обработка диапазонов типа "2-3" (берём первое)
    if '-' in value_str:
        value_str = value_str.split('-')[0]

    # Извлекаем число
    numbers = re.findall(r'\d+\.?\d*', value_str)
    if numbers:
        return float(numbers[0])

    return 0.0


def convert_to_grams(
    value: Optional[str],
    unit: Optional[str],
    ingredient_name: str,
    normalized_name: str
) -> Tuple[float, str]:
    """
    КЛЮЧЕВАЯ ФУНКЦИЯ: Конвертация в граммы с ПРОВЕРКОЙ единицы измерения.

    Returns:
        (quantity_grams, conversion_note)
    """
    quantity = parse_value(value)
    if quantity == 0:
        return 0.0, "zero_value"

    unit_norm = normalize_unit(unit)

    # 1. УЖЕ В ГРАММАХ - возвращаем как есть
    if is_weight_unit(unit_norm):
        multiplier = 1000.0 if 'кг' in unit_norm else 1.0
        return quantity * multiplier, "weight_direct"

    # 2. МИЛЛИЛИТРЫ/ЛИТРЫ - примерно равны граммам
    if is_volume_unit(unit_norm):
        multiplier = 1000.0 if 'л' == unit_norm.rstrip('.') else 1.0
        return quantity * multiplier, "volume_approx"

    # 3. ШТУКИ - ищем в PIECE_WEIGHTS
    if is_piece_unit(unit_norm):
        # Пробуем полное normalized_name
        if normalized_name in PIECE_WEIGHTS:
            return quantity * PIECE_WEIGHTS[normalized_name], f"piece:{normalized_name}"

        # Пробуем первое слово (базовый ингредиент)
        base = normalized_name.split()[0] if ' ' in normalized_name else normalized_name
        if base in PIECE_WEIGHTS:
            return quantity * PIECE_WEIGHTS[base], f"piece:{base}"

        # Пробуем комбинацию unit + base (для "пучок укроп", "зубчик чеснок")
        for pattern, weight in PIECE_WEIGHTS.items():
            if pattern.startswith(unit_norm.split()[0]) or base in pattern:
                return quantity * weight, f"piece_pattern:{pattern}"

        # Fallback для неизвестных штучных: 100г
        return quantity * 100.0, "piece_unknown_100g"

    # 4. ЛОЖКИ/СТАКАНЫ - проверяем специфичные конверсии
    # Сначала ищем unit_norm в нормализованной форме
    unit_key = unit_norm.rstrip('.')

    # Специфичные для ингредиента
    if normalized_name in INGREDIENT_SPECIFIC:
        ing_conv = INGREDIENT_SPECIFIC[normalized_name]
        for key in [unit_norm, unit_key, unit_norm + '.']:
            if key in ing_conv:
                return quantity * ing_conv[key], f"specific:{normalized_name}:{key}"

    # Пробуем базовый ингредиент
    base = normalized_name.split()[0] if ' ' in normalized_name else normalized_name
    if base in INGREDIENT_SPECIFIC:
        ing_conv = INGREDIENT_SPECIFIC[base]
        for key in [unit_norm, unit_key, unit_norm + '.']:
            if key in ing_conv:
                return quantity * ing_conv[key], f"specific:{base}:{key}"

    # 5. ОБЩИЕ КОНВЕРСИИ
    for key in [unit_norm, unit_key, unit_norm + '.']:
        if key in VOLUME_TO_GRAMS:
            return quantity * VOLUME_TO_GRAMS[key], f"general:{key}"

    # 6. "ПО ВКУСУ" и подобные
    if any(x in unit_norm for x in ['вкус', 'желани']):
        return 1.0, "by_taste"

    # 7. FALLBACK - считаем как граммы с предупреждением
    return quantity, f"unknown_unit:{unit_norm}"


# ============== ФИЛЬТРЫ РЕЦЕПТОВ ==============

def extract_cooktime_minutes(cooktime_str: Optional[str]) -> int:
    """Извлекает время готовки в минутах"""
    if not cooktime_str:
        return 999

    numbers = re.findall(r'\d+', cooktime_str)
    if not numbers:
        return 999

    minutes = int(numbers[0])
    if 'час' in cooktime_str.lower():
        minutes *= 60

    return minutes


def should_skip_recipe(recipe_data: dict) -> Tuple[bool, str]:
    """Проверка: пропустить рецепт?"""
    # Фильтр по времени (<=30 мин)
    cooktime = extract_cooktime_minutes(recipe_data.get('cooktime'))
    if cooktime > 30:
        return True, f"cooktime={cooktime}min"

    # Фильтр по медленным глаголам
    instruction_text = ' '.join(
        step.get('text', '').lower()
        for step in recipe_data.get('instruction', [])
    )
    if re.search(SLOW_COOKING_VERBS, instruction_text):
        return True, "slow_cooking_verbs"

    return False, ""


def calculate_priority(recipe_data: dict) -> float:
    """Расчёт приоритета рецепта для сортировки"""
    title = recipe_data.get('title', '').lower()
    tags = ' '.join(tag.get('name', '').lower() for tag in recipe_data.get('tags', []))

    keyword_bonus = 100 if re.search(PREFERRED_KEYWORDS, title + ' ' + tags) else 0
    cooktime_score = max(0, 100 - extract_cooktime_minutes(recipe_data.get('cooktime')))

    return keyword_bonus + cooktime_score


# ============== РАБОТА С БД ==============

def init_database(conn: sqlite3.Connection):
    """Создаёт/обновляет схему базы данных"""
    cursor = conn.cursor()

    # Удаляем старые данные
    cursor.execute("DELETE FROM recipe_ingredients")
    cursor.execute("DELETE FROM recipes")
    cursor.execute("DELETE FROM ingredient_uris")

    # Проверяем/добавляем колонки в recipe_ingredients
    cursor.execute("PRAGMA table_info(recipe_ingredients)")
    columns = {col[1] for col in cursor.fetchall()}

    if 'conversion_note' not in columns:
        cursor.execute("ALTER TABLE recipe_ingredients ADD COLUMN conversion_note VARCHAR")

    conn.commit()
    print("[DB] Таблицы очищены, схема обновлена")


def get_or_create_uri(conn: sqlite3.Connection, normalized_name: str) -> int:
    """Получить или создать запись в ingredient_uris"""
    cursor = conn.cursor()

    cursor.execute(
        "SELECT id FROM ingredient_uris WHERE normalized_name = ?",
        (normalized_name,)
    )
    row = cursor.fetchone()

    if row:
        return row[0]

    cursor.execute(
        "INSERT INTO ingredient_uris (normalized_name, foodon_uri) VALUES (?, 'не найдено') RETURNING id",
        (normalized_name,)
    )
    return cursor.fetchone()[0]


def insert_recipe(conn: sqlite3.Connection, recipe_data: dict, json_path: str) -> Optional[str]:
    """Вставляет рецепт и его ингредиенты"""
    cursor = conn.cursor()

    title = recipe_data.get('title', '').strip()
    if not title:
        return None

    # Проверка дубликата
    cursor.execute("SELECT id FROM recipes WHERE title = ?", (title,))
    if cursor.fetchone():
        return None

    recipe_id = str(uuid4())

    # Собираем данные рецепта
    steps = json.dumps(recipe_data.get('instruction', []), ensure_ascii=False)
    category = recipe_data.get('category', 'Прочее')
    difficulty = recipe_data.get('difficulty', 'Низкая')
    cooktime = recipe_data.get('cooktime')
    poster = recipe_data.get('poster')  # Главное фото
    tags = json.dumps(recipe_data.get('tags', []), ensure_ascii=False)
    note = recipe_data.get('note')

    # Определяем, десерт ли это
    is_dessert = ('десерт' in (category or '').lower() or
                  'выпечка' in (category or '').lower())

    # Вставляем рецепт
    cursor.execute("""
        INSERT INTO recipes (id, title, category, steps, difficulty, cooktime, tags, note, image_url, is_dessert)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (recipe_id, title, category, steps, difficulty, cooktime, tags, note, poster, is_dessert))

    # Обрабатываем ингредиенты
    ing_stats = {'total': 0, 'converted': 0, 'skipped': 0}

    for ing_group in recipe_data.get('ingredients', []):
        for ing in ing_group.get('list', []):
            name = ing.get('name', '').strip()

            # Пропускаем "по вкусу" без значения
            if not name or len(name) < 2:
                continue
            if ing.get('amount') == 'по вкусу' and not ing.get('value'):
                ing_stats['skipped'] += 1
                continue

            ing_stats['total'] += 1

            # Нормализуем
            normalized_name = normalize_name(name)
            original_value = ing.get('value') or ing.get('amount') or ''
            original_unit = ing.get('type') or ''

            # Конвертируем
            quantity_grams, conversion_note = convert_to_grams(
                original_value, original_unit, name, normalized_name
            )

            if quantity_grams > 0:
                ing_stats['converted'] += 1

            # Получаем URI
            uri_id = get_or_create_uri(conn, normalized_name)

            # Вставляем ингредиент
            cursor.execute("""
                INSERT INTO recipe_ingredients
                (recipe_id, ingredient_uri_id, name, quantity_grams, unit, original_value, normalized_name, conversion_note)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (recipe_id, uri_id, name, quantity_grams, original_unit, original_value, normalized_name, conversion_note))

    return recipe_id


# ============== ГЛАВНЫЙ PIPELINE ==============

def main():
    print("=" * 70)
    print("ПЕРЕСБОРКА БАЗЫ ДАННЫХ РЕЦЕПТОВ")
    print(f"Источник: {JSON_DIR}")
    print(f"База данных: {DB_PATH}")
    print(f"Лимит: {MAX_RECIPES} рецептов")
    print("=" * 70)

    if not JSON_DIR.exists():
        print(f"[ERROR] JSON директория не найдена: {JSON_DIR}")
        sys.exit(1)

    if not DB_PATH.exists():
        print(f"[ERROR] База данных не найдена: {DB_PATH}")
        sys.exit(1)

    # Подключаемся к БД
    conn = sqlite3.connect(DB_PATH)

    # Инициализируем схему
    init_database(conn)

    # Собираем JSON файлы
    json_files = list(JSON_DIR.glob('*/*.json'))
    print(f"\n[SCAN] Найдено JSON файлов: {len(json_files)}")

    # Фильтруем и сортируем рецепты
    recipes_with_priority = []
    skipped_reasons = {}

    for json_file in json_files:
        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)

            skip, reason = should_skip_recipe(data)
            if skip:
                skipped_reasons[reason] = skipped_reasons.get(reason, 0) + 1
                continue

            priority = calculate_priority(data)
            recipes_with_priority.append((priority, data, str(json_file)))

        except Exception as e:
            print(f"[ERROR] {json_file}: {e}")

    print(f"[FILTER] Прошли фильтр: {len(recipes_with_priority)}")
    print(f"[FILTER] Пропущено: {sum(skipped_reasons.values())}")
    for reason, count in sorted(skipped_reasons.items(), key=lambda x: -x[1]):
        print(f"         - {reason}: {count}")

    # Сортируем по приоритету
    recipes_with_priority.sort(key=lambda x: x[0], reverse=True)
    recipes_to_import = recipes_with_priority[:MAX_RECIPES]

    # Импортируем
    print(f"\n[IMPORT] Импорт {len(recipes_to_import)} рецептов...")

    inserted = 0
    conversion_stats = {}

    for priority, data, json_path in recipes_to_import:
        recipe_id = insert_recipe(conn, data, json_path)
        if recipe_id:
            inserted += 1
            if inserted % 50 == 0:
                print(f"  ... {inserted} рецептов импортировано")
                conn.commit()

    conn.commit()

    # Статистика конверсий
    print(f"\n[STATS] Статистика конверсий:")
    cursor = conn.cursor()
    cursor.execute("""
        SELECT conversion_note, COUNT(*) as cnt
        FROM recipe_ingredients
        GROUP BY conversion_note
        ORDER BY cnt DESC
        LIMIT 15
    """)
    for row in cursor.fetchall():
        print(f"         {row[0]:30} : {row[1]}")

    # Проверяем проблемные конверсии
    print(f"\n[CHECK] Проверка потенциальных проблем:")

    # Яйца
    cursor.execute("""
        SELECT name, original_value, unit, quantity_grams, conversion_note
        FROM recipe_ingredients
        WHERE normalized_name LIKE '%яйц%' AND unit LIKE '%шт%'
        LIMIT 5
    """)
    print("  Яйца (шт.):")
    for row in cursor.fetchall():
        expected = parse_value(row[1]) * 50
        status = "OK" if abs(row[3] - expected) < 1 else f"WARN: expected {expected}"
        print(f"    {row[0]:20} {row[1]:5} {row[2]:5} -> {row[3]:8.1f}g ({row[4]}) {status}")

    # Капуста
    cursor.execute("""
        SELECT name, original_value, unit, quantity_grams, conversion_note
        FROM recipe_ingredients
        WHERE normalized_name LIKE '%капуст%' AND unit = 'г'
        LIMIT 5
    """)
    print("  Капуста (г):")
    for row in cursor.fetchall():
        expected = parse_value(row[1])
        status = "OK" if abs(row[3] - expected) < 1 else f"WARN: expected {expected}"
        print(f"    {row[0]:20} {row[1]:5} {row[2]:5} -> {row[3]:8.1f}g ({row[4]}) {status}")

    conn.close()

    print(f"\n{'=' * 70}")
    print(f"ГОТОВО! Импортировано рецептов: {inserted}")
    print(f"{'=' * 70}")


if __name__ == '__main__':
    main()
