# -*- coding: utf-8 -*-
"""
Migration Script: Fix quantity_grams in kitchen.db

This script fixes the data quality issue where quantity_grams was stored
as raw numbers instead of converted grams.

PROBLEM:
    "1 яйцо" was stored as quantity_grams=1.0 instead of 50.0
    "1 банан" was stored as quantity_grams=1.0 instead of 120.0
    "3 яйца" was stored as quantity_grams=3.0 instead of 150.0

SOLUTION:
    Analyze each ingredient, detect unit from quantity pattern,
    apply conversion using UnitConverter.

USAGE:
    cd attemp/Saltv1
    python migrations/fix_quantity_grams.py --dry-run  # Preview changes
    python migrations/fix_quantity_grams.py             # Apply changes

Author: Claude Code
Date: 2025-12-22
"""

import sys
import os
import sqlite3
import argparse
import logging
from datetime import datetime
from typing import List, Tuple, Dict

# Fix Windows console encoding
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# Add parent directory to path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from core.utils.unit_conversion_v2 import UnitConverter, ConversionResult

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class QuantityGramsFixer:
    """
    Fixes quantity_grams values in kitchen.db
    """

    # Patterns that indicate the value is raw count, not grams
    # These ingredients are typically counted in pieces (шт)
    PIECE_INGREDIENTS = {
        # Eggs
        "яйцо": 50.0,
        "яйца": 50.0,
        "яйца куриные": 50.0,
        "яйца вареные": 50.0,
        "яйца перепелиные": 10.0,
        # Fruits
        "банан": 120.0,
        "бананы": 120.0,
        "яблоко": 150.0,
        "яблоки": 150.0,
        "лимон": 100.0,
        "апельсин": 200.0,
        "груша": 150.0,
        "груши": 150.0,
        "киви": 75.0,
        "персик": 150.0,
        "манго": 300.0,
        "авокадо": 200.0,
        "гранат": 300.0,
        # Vegetables
        "лук": 75.0,
        "лук репчатый": 75.0,
        "луковица": 75.0,
        "лук красный": 75.0,
        "чеснок": 5.0,  # Per clove
        "зубчик чеснока": 5.0,
        "морковь": 75.0,
        "картофель": 100.0,
        "картошка": 100.0,
        "помидор": 100.0,
        "помидоры": 100.0,
        "помидоры черри": 15.0,  # Cherry tomatoes smaller
        "огурец": 100.0,
        "огурцы": 100.0,
        "перец болгарский": 150.0,
        "перец сладкий": 150.0,
        "кабачок": 300.0,
        "баклажан": 250.0,
        "свекла": 200.0,
        # Herbs (bunches)
        "базилик": 15.0,
        "базилик свежий": 15.0,
        "мята": 15.0,
        "укроп": 20.0,
        "петрушка": 20.0,
        "кинза": 20.0,
        "зелень": 20.0,
        # Other counted items
        "лаваш": 100.0,
        "лаваш тонкий": 100.0,
        "тортилья": 50.0,
        "булочка": 60.0,
        "хлеб": 30.0,  # per slice
        "листья салата": 10.0,
        "лист салата": 10.0,
    }

    def __init__(self, db_path: str = "kitchen.db"):
        self.db_path = db_path
        self.converter = UnitConverter()
        self.changes: List[Dict] = []
        self.stats = {
            "total_checked": 0,
            "needs_fix": 0,
            "already_correct": 0,
            "uncertain": 0
        }

    def connect(self) -> sqlite3.Connection:
        """Connect to database with UTF-8 support."""
        conn = sqlite3.connect(self.db_path)
        conn.text_factory = str
        return conn

    def analyze_ingredient(self, row: Tuple) -> Dict:
        """
        Analyze single ingredient and determine if fix is needed.

        Returns:
            {
                "id": int,
                "name": str,
                "normalized_name": str,
                "current_grams": float,
                "suggested_grams": float,
                "needs_fix": bool,
                "confidence": str,
                "reason": str
            }
        """
        ing_id, name, normalized_name, current_grams = row
        name_lower = (normalized_name or name).lower().strip()

        result = {
            "id": ing_id,
            "name": name,
            "normalized_name": normalized_name,
            "current_grams": current_grams,
            "suggested_grams": current_grams,
            "needs_fix": False,
            "confidence": "high",
            "reason": ""
        }

        # Skip if already looks correct (> 10g for non-spices)
        is_spice = any(s in name_lower for s in ["соль", "перец", "специ", "приправ", "ванил"])

        # Check if this is a "piece" ingredient with suspiciously low grams
        for piece_name, grams_per_piece in self.PIECE_INGREDIENTS.items():
            if piece_name in name_lower or name_lower in piece_name:
                # Heuristic: if current_grams < grams_per_piece and is small integer
                # it's likely a count, not grams
                if current_grams < grams_per_piece and current_grams == int(current_grams):
                    # This looks like a count (1, 2, 3 pieces)
                    suggested = current_grams * grams_per_piece
                    result["suggested_grams"] = suggested
                    result["needs_fix"] = True
                    result["reason"] = f"{int(current_grams)} шт x {grams_per_piece}g = {suggested}g"
                    return result
                elif current_grams >= grams_per_piece * 0.8:
                    # Already looks like grams
                    result["reason"] = "Already in grams"
                    return result

        # Check for spices with "по вкусу" or small amounts
        if is_spice and current_grams <= 1:
            result["reason"] = "Spice with small amount (correct)"
            return result

        # Check for items that should have higher quantities
        if current_grams < 10 and not is_spice:
            # Try to identify what unit this might be
            if current_grams == int(current_grams) and current_grams <= 5:
                # Likely a count - but of what?
                result["needs_fix"] = True
                result["confidence"] = "low"
                result["reason"] = f"Suspicious low value: {current_grams}g (might be count)"
                # Default to 50g per piece if unknown
                result["suggested_grams"] = current_grams * 50

        return result

    def scan_database(self) -> List[Dict]:
        """
        Scan all recipe ingredients and identify issues.
        """
        conn = self.connect()
        cursor = conn.cursor()

        logger.info("Scanning recipe_ingredients table...")

        cursor.execute("""
            SELECT id, name, normalized_name, quantity_grams
            FROM recipe_ingredients
            WHERE quantity_grams IS NOT NULL AND quantity_grams > 0
            ORDER BY quantity_grams ASC
        """)

        rows = cursor.fetchall()
        logger.info(f"Found {len(rows)} ingredients to analyze")

        for row in rows:
            self.stats["total_checked"] += 1
            analysis = self.analyze_ingredient(row)

            if analysis["needs_fix"]:
                self.stats["needs_fix"] += 1
                self.changes.append(analysis)
            else:
                self.stats["already_correct"] += 1

        conn.close()
        return self.changes

    def preview_changes(self):
        """Print preview of changes that will be made."""
        print("\n" + "=" * 80)
        print("MIGRATION PREVIEW: Fix quantity_grams")
        print("=" * 80)

        print(f"\nStats:")
        print(f"  Total checked: {self.stats['total_checked']}")
        print(f"  Needs fix: {self.stats['needs_fix']}")
        print(f"  Already correct: {self.stats['already_correct']}")

        if not self.changes:
            print("\n[OK] No changes needed!")
            return

        print(f"\nChanges to apply ({len(self.changes)} items):\n")

        # Group by confidence
        high_conf = [c for c in self.changes if c["confidence"] == "high"]
        low_conf = [c for c in self.changes if c["confidence"] == "low"]

        if high_conf:
            print("HIGH CONFIDENCE FIXES:")
            print("-" * 60)
            for c in high_conf[:20]:  # Show first 20
                print(f"  {c['name'][:30]:30} | {c['current_grams']:6.1f}g -> {c['suggested_grams']:6.1f}g | {c['reason']}")
            if len(high_conf) > 20:
                print(f"  ... and {len(high_conf) - 20} more")

        if low_conf:
            print("\nLOW CONFIDENCE (review manually):")
            print("-" * 60)
            for c in low_conf[:10]:
                print(f"  {c['name'][:30]:30} | {c['current_grams']:6.1f}g -> {c['suggested_grams']:6.1f}g | {c['reason']}")
            if len(low_conf) > 10:
                print(f"  ... and {len(low_conf) - 10} more")

    def apply_changes(self, dry_run: bool = True):
        """Apply the fixes to database."""
        if dry_run:
            self.preview_changes()
            print("\n[!]  DRY RUN - No changes applied")
            print("   Run without --dry-run to apply changes")
            return

        if not self.changes:
            print("[OK] No changes to apply")
            return

        # Backup first
        backup_path = f"kitchen.db.backup.{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        import shutil
        shutil.copy(self.db_path, backup_path)
        logger.info(f"Created backup: {backup_path}")

        conn = self.connect()
        cursor = conn.cursor()

        applied = 0
        for change in self.changes:
            if change["confidence"] == "high":
                cursor.execute("""
                    UPDATE recipe_ingredients
                    SET quantity_grams = ?
                    WHERE id = ?
                """, (change["suggested_grams"], change["id"]))
                applied += 1

        conn.commit()
        conn.close()

        print(f"\n[OK] Applied {applied} fixes (high confidence only)")
        print(f"   Skipped {len(self.changes) - applied} low confidence items")
        print(f"   Backup saved to: {backup_path}")


def main():
    parser = argparse.ArgumentParser(
        description="Fix quantity_grams values in kitchen.db"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview changes without applying"
    )
    parser.add_argument(
        "--db",
        default="kitchen.db",
        help="Database path (default: kitchen.db)"
    )

    args = parser.parse_args()

    fixer = QuantityGramsFixer(db_path=args.db)
    fixer.scan_database()
    fixer.apply_changes(dry_run=args.dry_run)


if __name__ == "__main__":
    main()
