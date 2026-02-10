#!/usr/bin/env python3
"""Migration: Add original_quantity and conversion_factor columns to products and purchases tables."""
import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), "kitchen.db")

def _add_column_if_missing(cursor, table, column, col_type="FLOAT"):
    cursor.execute(f"PRAGMA table_info({table})")
    columns = [row[1] for row in cursor.fetchall()]
    if column not in columns:
        cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}")
        print(f"  Added {column} to {table}")
    else:
        print(f"  {table}.{column} already exists")

def migrate():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    for table in ["products", "purchases"]:
        print(f"Migrating {table}:")
        _add_column_if_missing(cursor, table, "original_quantity")
        _add_column_if_missing(cursor, table, "conversion_factor")

    conn.commit()
    conn.close()
    print("Migration complete!")

if __name__ == "__main__":
    migrate()
