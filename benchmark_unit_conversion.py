"""
Benchmark для тестирования скорости конвертации единиц измерения.
Сравнивает 3 подхода: JSON dict, SQLite без индекса, SQLite с индексом.
"""
import json
import time
import sqlite3
from pathlib import Path

# ============================================================================
# 1. JSON Dictionary Approach (in-memory)
# ============================================================================

def load_units_json(json_path):
    """Загружает JSON в словарь (1 раз при старте)"""
    with open(json_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def convert_to_grams_dict(quantity: float, unit: str, units_dict: dict) -> float:
    """Конвертация через словарь O(1)"""
    unit_info = units_dict.get(unit)
    if not unit_info or unit_info.get('grams') is None:
        return quantity  # Если нет в словаре - возвращаем как есть

    return quantity * unit_info['grams']


# ============================================================================
# 2. SQLite без индекса
# ============================================================================

def create_sqlite_db_no_index(units_dict: dict, db_path: str):
    """Создаёт SQLite БД без индекса"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    cursor.execute("DROP TABLE IF EXISTS units")
    cursor.execute("""
        CREATE TABLE units (
            unit_name TEXT,
            grams REAL,
            count INTEGER,
            example_value TEXT,
            example_ingredient TEXT,
            notes TEXT
        )
    """)

    for unit, info in units_dict.items():
        cursor.execute("""
            INSERT INTO units VALUES (?, ?, ?, ?, ?, ?)
        """, (
            unit,
            info.get('grams'),
            info.get('count', 0),
            info.get('example_value', ''),
            info.get('example_ingredient', ''),
            info.get('notes', '')
        ))

    conn.commit()
    conn.close()


def convert_to_grams_sqlite_no_index(quantity: float, unit: str, conn) -> float:
    """Конвертация через SQLite без индекса - O(n) linear scan"""
    cursor = conn.cursor()
    cursor.execute("SELECT grams FROM units WHERE unit_name = ?", (unit,))
    result = cursor.fetchone()

    if result and result[0] is not None:
        return quantity * result[0]
    return quantity


# ============================================================================
# 3. SQLite С индексом
# ============================================================================

def create_sqlite_db_with_index(units_dict: dict, db_path: str):
    """Создаёт SQLite БД С индексом"""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    cursor.execute("DROP TABLE IF EXISTS units")
    cursor.execute("""
        CREATE TABLE units (
            unit_name TEXT PRIMARY KEY,
            grams REAL,
            count INTEGER,
            example_value TEXT,
            example_ingredient TEXT,
            notes TEXT
        )
    """)

    # Создаём индекс на unit_name
    cursor.execute("CREATE INDEX idx_unit_name ON units(unit_name)")

    for unit, info in units_dict.items():
        cursor.execute("""
            INSERT OR REPLACE INTO units VALUES (?, ?, ?, ?, ?, ?)
        """, (
            unit,
            info.get('grams'),
            info.get('count', 0),
            info.get('example_value', ''),
            info.get('example_ingredient', ''),
            info.get('notes', '')
        ))

    conn.commit()
    conn.close()


def convert_to_grams_sqlite_with_index(quantity: float, unit: str, conn) -> float:
    """Конвертация через SQLite с индексом - O(log n)"""
    cursor = conn.cursor()
    cursor.execute("SELECT grams FROM units WHERE unit_name = ?", (unit,))
    result = cursor.fetchone()

    if result and result[0] is not None:
        return quantity * result[0]
    return quantity


# ============================================================================
# Benchmark Runner
# ============================================================================

def benchmark():
    json_path = "recipe_units_analysis_improved.json"

    print("=" * 80)
    print("BENCHMARK: Unit Conversion Performance Test")
    print("=" * 80)

    # Загружаем JSON
    units_dict = load_units_json(json_path)
    print(f"\nLoaded {len(units_dict)} units from JSON")

    # Создаём тестовый набор конвертаций (100 ингредиентов)
    test_conversions = [
        (200, "г"),
        (1.5, "стакана"),
        (2, "ч.л."),
        (3, "ст.л."),
        (100, "мл"),
        (1, "зубчика"),
        (1, "пучок"),
        (0.5, "банка"),
        (1, "горсть"),
        (250, "г"),
    ] * 10  # 100 конвертаций

    iterations = 1000  # Повторяем 1000 раз для точности

    # ========================================================================
    # Test 1: JSON Dictionary
    # ========================================================================
    print("\n" + "-" * 80)
    print("Test 1: JSON Dictionary (in-memory)")
    print("-" * 80)

    start = time.perf_counter()
    for _ in range(iterations):
        for qty, unit in test_conversions:
            result = convert_to_grams_dict(qty, unit, units_dict)
    end = time.perf_counter()

    total_time_dict = (end - start) * 1000  # ms
    avg_time_dict = total_time_dict / (iterations * len(test_conversions))

    print(f"Total time: {total_time_dict:.2f} ms")
    print(f"Average per conversion: {avg_time_dict:.6f} ms ({avg_time_dict * 1000:.2f} us)")
    print(f"Throughput: {(iterations * len(test_conversions)) / (end - start):.0f} conversions/sec")

    # ========================================================================
    # Test 2: SQLite без индекса
    # ========================================================================
    print("\n" + "-" * 80)
    print("Test 2: SQLite WITHOUT Index")
    print("-" * 80)

    db_no_index = "units_no_index.db"
    create_sqlite_db_no_index(units_dict, db_no_index)
    conn_no_index = sqlite3.connect(db_no_index)

    start = time.perf_counter()
    for _ in range(iterations):
        for qty, unit in test_conversions:
            result = convert_to_grams_sqlite_no_index(qty, unit, conn_no_index)
    end = time.perf_counter()

    conn_no_index.close()

    total_time_no_index = (end - start) * 1000  # ms
    avg_time_no_index = total_time_no_index / (iterations * len(test_conversions))

    print(f"Total time: {total_time_no_index:.2f} ms")
    print(f"Average per conversion: {avg_time_no_index:.6f} ms ({avg_time_no_index * 1000:.2f} us)")
    print(f"Throughput: {(iterations * len(test_conversions)) / (end - start):.0f} conversions/sec")
    print(f"Slowdown vs dict: {avg_time_no_index / avg_time_dict:.1f}x")

    # ========================================================================
    # Test 3: SQLite С индексом
    # ========================================================================
    print("\n" + "-" * 80)
    print("Test 3: SQLite WITH Index")
    print("-" * 80)

    db_with_index = "units_with_index.db"
    create_sqlite_db_with_index(units_dict, db_with_index)
    conn_with_index = sqlite3.connect(db_with_index)

    start = time.perf_counter()
    for _ in range(iterations):
        for qty, unit in test_conversions:
            result = convert_to_grams_sqlite_with_index(qty, unit, conn_with_index)
    end = time.perf_counter()

    conn_with_index.close()

    total_time_with_index = (end - start) * 1000  # ms
    avg_time_with_index = total_time_with_index / (iterations * len(test_conversions))

    print(f"Total time: {total_time_with_index:.2f} ms")
    print(f"Average per conversion: {avg_time_with_index:.6f} ms ({avg_time_with_index * 1000:.2f} us)")
    print(f"Throughput: {(iterations * len(test_conversions)) / (end - start):.0f} conversions/sec")
    print(f"Slowdown vs dict: {avg_time_with_index / avg_time_dict:.1f}x")

    # ========================================================================
    # Summary
    # ========================================================================
    print("\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print(f"{'Method':<30} {'Avg Time (us)':<20} {'Relative Speed':<20}")
    print("-" * 80)
    print(f"{'JSON Dictionary':<30} {avg_time_dict * 1000:<20.2f} {'1.0x (baseline)':<20}")
    print(f"{'SQLite (no index)':<30} {avg_time_no_index * 1000:<20.2f} {f'{avg_time_no_index / avg_time_dict:.1f}x slower':<20}")
    print(f"{'SQLite (with index)':<30} {avg_time_with_index * 1000:<20.2f} {f'{avg_time_with_index / avg_time_dict:.1f}x slower':<20}")

    print("\n" + "=" * 80)
    print("RECOMMENDATION")
    print("=" * 80)

    if avg_time_dict * 1000 < 10:  # <10 microseconds
        print("[OK] JSON Dictionary is VERY FAST (<10us)")
        print("[OK] NO optimization needed for production")
        print("[OK] Use in-memory dict (load on server start)")
    elif avg_time_dict * 1000 < 100:  # <100 microseconds
        print("[OK] JSON Dictionary is fast enough (<100us)")
        print("[OK] Optimization not critical, but can add LRU cache")
    else:
        print("[WARNING] Conversion is slow (>100us)")
        print("[WARNING] Optimization recommended via LRU cache or indexing")

    print(f"\nFor recipe with 15 ingredients:")
    print(f"   - JSON dict: {avg_time_dict * 15 * 1000:.2f} us ({avg_time_dict * 15:.4f} ms)")
    print(f"   - SQLite (index): {avg_time_with_index * 15 * 1000:.2f} us ({avg_time_with_index * 15:.4f} ms)")

    # Cleanup
    import os
    os.remove(db_no_index)
    os.remove(db_with_index)


if __name__ == "__main__":
    benchmark()