#!/usr/bin/env python
import sys
print("1. Starting import test...")

try:
    print("2. Importing FastAPI...")
    from fastapi import FastAPI
    print("   [OK] FastAPI OK")

    print("3. Importing database...")
    from core.db.database import get_db, init_db
    print("   [OK] Database OK")

    print("4. Importing models...")
    from core.db.user_model import User
    print("   [OK] User model OK")

    print("5. Importing repositories...")
    from core.repositories.product_repo import ProductRepository
    print("   [OK] Repositories OK")

    print("6. Importing services...")
    from core.services.notification_service import NotificationService
    print("   [OK] Services OK")

    print("7. Importing event handlers...")
    from core.utils.event_handlers import register_event_handlers
    print("   [OK] Event handlers OK")

    print("8. Testing register_event_handlers()...")
    register_event_handlers()
    print("   [OK] Event handlers registered OK")

    print("\n[SUCCESS] ALL IMPORTS SUCCESSFUL!")

except Exception as e:
    print(f"\n[ERROR] {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)