# -*- coding: utf-8 -*-
"""
Script to update recipes with photos from CSV and remove recipes without photos.

This script:
1. Reads CSV file with recipe titles and photo URLs
2. Matches recipes by TITLE (not ID, since IDs differ)
3. Updates image_url for matched recipes
4. Deletes recipes that don't have photos
5. Deletes recipes marked as "Исключить"

Usage:
    python update_recipes_with_photos.py --dry-run  # Preview changes
    python update_recipes_with_photos.py            # Apply changes
"""

import csv
import sqlite3
import sys
import argparse
import shutil
from datetime import datetime

# Fix Windows console encoding
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8')

CSV_PATH = r'C:\Users\info\Downloads\recipes_for_moderation.csv'
DB_PATH = 'kitchen.db'


def read_csv():
    """Read CSV and get recipes with photos (by title)."""
    with_photo = {}  # title_lower -> photo_url
    excluded_titles = set()  # titles to exclude

    with open(CSV_PATH, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            title = row.get('Название рецепта', '').strip()
            title_lower = title.lower()
            photo_url = row.get('Новое фото URL (вставь сюда)', '').strip()
            notes = row.get('Примечания', '').strip()

            if not title:
                continue

            # Check if marked for exclusion
            if 'Исключить' in notes:
                excluded_titles.add(title_lower)
            # Check if has photo URL
            elif photo_url and photo_url.startswith('http'):
                with_photo[title_lower] = photo_url
            else:
                # No photo - treat as excluded
                excluded_titles.add(title_lower)

    return with_photo, excluded_titles


def apply_changes(dry_run=True):
    """Apply changes to database."""

    print('=' * 60)
    print('Recipe Photo Update Script (by Title)')
    print('=' * 60)

    # Read CSV
    with_photo, excluded_titles = read_csv()

    print(f'\nCSV Analysis:')
    print(f'  Recipes with photos: {len(with_photo)}')
    print(f'  Recipes excluded/no photo: {len(excluded_titles)}')

    # Connect to database
    conn = sqlite3.connect(DB_PATH)
    conn.text_factory = str
    cursor = conn.cursor()

    # Get database recipes
    cursor.execute('SELECT id, title FROM recipes')
    db_recipes = [(rid, title, title.lower().strip()) for rid, title in cursor.fetchall()]

    print(f'\nDatabase:')
    print(f'  Total recipes in DB: {len(db_recipes)}')

    # Categorize recipes
    to_update = []  # (id, title, photo_url)
    to_delete = []  # (id, title, reason)

    for recipe_id, title, title_lower in db_recipes:
        if title_lower in with_photo:
            to_update.append((recipe_id, title, with_photo[title_lower]))
        elif title_lower in excluded_titles:
            to_delete.append((recipe_id, title, 'marked excluded or no photo in CSV'))
        else:
            # Recipe in DB but not in CSV at all
            to_delete.append((recipe_id, title, 'not in CSV'))

    print(f'\nChanges:')
    print(f'  Recipes to UPDATE with photos: {len(to_update)}')
    print(f'  Recipes to DELETE: {len(to_delete)}')

    if dry_run:
        print('\n--- DRY RUN MODE ---')

        if to_delete:
            print(f'\nRecipes to DELETE ({len(to_delete)}):')
            for rid, title, reason in to_delete[:20]:
                print(f'  [-] {title[:50]}... ({reason})')
            if len(to_delete) > 20:
                print(f'  ... and {len(to_delete) - 20} more')

        if to_update:
            print(f'\nRecipes to UPDATE with photos ({len(to_update)}):')
            for rid, title, url in to_update[:10]:
                print(f'  [+] {title[:40]}... -> {url[:50]}...')
            if len(to_update) > 10:
                print(f'  ... and {len(to_update) - 10} more')

        print('\n[!] DRY RUN - No changes applied')
        print('    Run without --dry-run to apply changes')

        conn.close()
        return

    # Create backup
    backup_path = f'kitchen.db.backup.{datetime.now().strftime("%Y%m%d_%H%M%S")}'
    shutil.copy(DB_PATH, backup_path)
    print(f'\nBackup created: {backup_path}')

    # Delete recipes (and their ingredients)
    deleted_recipes = 0
    deleted_ingredients = 0

    for recipe_id, title, reason in to_delete:
        # Delete ingredients first
        cursor.execute('DELETE FROM recipe_ingredients WHERE recipe_id = ?', (recipe_id,))
        deleted_ingredients += cursor.rowcount

        # Delete recipe
        cursor.execute('DELETE FROM recipes WHERE id = ?', (recipe_id,))
        deleted_recipes += cursor.rowcount

    # Update photos
    updated = 0
    for recipe_id, title, photo_url in to_update:
        cursor.execute('UPDATE recipes SET image_url = ? WHERE id = ?', (photo_url, recipe_id))
        updated += cursor.rowcount

    conn.commit()

    # Verify results
    cursor.execute('SELECT COUNT(*) FROM recipes')
    final_count = cursor.fetchone()[0]

    cursor.execute('SELECT COUNT(*) FROM recipes WHERE image_url IS NOT NULL AND image_url != ""')
    with_photos_count = cursor.fetchone()[0]

    cursor.execute('SELECT COUNT(*) FROM recipe_ingredients')
    ingredients_count = cursor.fetchone()[0]

    conn.close()

    print('\n' + '=' * 60)
    print('RESULTS')
    print('=' * 60)
    print(f'Deleted recipes: {deleted_recipes}')
    print(f'Deleted ingredients: {deleted_ingredients}')
    print(f'Updated with photos: {updated}')
    print()
    print(f'Final recipe count: {final_count}')
    print(f'Recipes with photos: {with_photos_count}')
    print(f'Remaining ingredients: {ingredients_count}')
    print()
    print('[OK] Migration completed successfully!')


def main():
    parser = argparse.ArgumentParser(description='Update recipes with photos')
    parser.add_argument('--dry-run', action='store_true', help='Preview changes without applying')
    args = parser.parse_args()

    apply_changes(dry_run=args.dry_run)


if __name__ == '__main__':
    main()
