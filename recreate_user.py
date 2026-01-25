#!/usr/bin/env python3
"""
Пересоздание тестового пользователя с правильным хэшем пароля.
"""
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from core.db.database import SessionLocal
from core.db.user_model import User
from core.utils.auth import hash_password
from uuid import uuid4
from sqlalchemy import text
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def recreate_user():
    """Удалить старого пользователя и создать нового"""
    session = SessionLocal()

    try:
        # Удалить старого пользователя
        old_user = session.query(User).filter(User.email == "newuser@example.com").first()
        if old_user:
            logger.info(f"Deleting old user: {old_user.id}")

            # ВАЖНО: Удалить все зависимые записи сначала
            user_id = old_user.id

            # Удалить event_logs
            session.execute(text("DELETE FROM event_logs WHERE user_id = :user_id"), {"user_id": user_id})

            # Удалить products
            session.execute(text("DELETE FROM products WHERE user_id = :user_id"), {"user_id": user_id})

            # Удалить purchases
            session.execute(text("DELETE FROM purchases WHERE user_id = :user_id"), {"user_id": user_id})

            # Удалить consumption_history
            session.execute(text("DELETE FROM consumption_history WHERE user_id = :user_id"), {"user_id": user_id})

            # Удалить scheduled_notifications
            session.execute(text("DELETE FROM scheduled_notifications WHERE user_id = :user_id"), {"user_id": user_id})

            # Удалить user_shopping_list
            session.execute(text("DELETE FROM user_shopping_list WHERE user_id = :user_id"), {"user_id": user_id})

            # Удалить user_preferences
            session.execute(text("DELETE FROM user_preferences WHERE user_id = :user_id"), {"user_id": user_id})

            # Удалить user_favorites
            session.execute(text("DELETE FROM user_favorites WHERE user_id = :user_id"), {"user_id": user_id})

            # Теперь можно удалить пользователя
            session.delete(old_user)
            session.commit()

        # Создать нового с правильным хэшем
        new_user = User(
            id=str(uuid4()),
            email="newuser@example.com",
            password_hash=hash_password("password123"),
            role="adult"
        )

        session.add(new_user)
        session.commit()
        session.refresh(new_user)

        logger.info(f"✅ Created new user:")
        logger.info(f"   ID: {new_user.id}")
        logger.info(f"   Email: {new_user.email}")
        logger.info(f"   Password: password123")
        logger.info(f"   Hash: {new_user.password_hash[:50]}...")

        return new_user

    except Exception as e:
        logger.error(f"Error recreating user: {e}")
        session.rollback()
        raise
    finally:
        session.close()

if __name__ == "__main__":
    recreate_user()
    print("\n✅ User recreated successfully!")
    print("Test credentials:")
    print("  Email: newuser@example.com")
    print("  Password: password123")