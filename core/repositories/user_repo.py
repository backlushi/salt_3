# core/repositories/user_repo.py
# РАДИКАЛЬНО ПЕРЕПИСАНО: SQLAlchemy Session вместо JSON файлов
from sqlalchemy.orm import Session
from typing import Optional
import logging

from core.db.user_model import User
from core.models.user import User as UserPydantic

logger = logging.getLogger(__name__)

class UserRepository:
    """Репозиторий для работы с пользователями через SQLAlchemy"""

    async def get_by_id(self, user_id: str, session: Session) -> Optional[UserPydantic]:
        """Получить пользователя по ID"""
        db_user = session.query(User).filter(User.id == user_id).first()
        if not db_user:
            logger.warning(f"User not found by ID: {user_id}")
            return None

        return UserPydantic(
            id=db_user.id,
            email=db_user.email,
            password_hash=db_user.password_hash,
            role=db_user.role
        )

    async def get_by_email(self, email: str, session: Session) -> Optional[UserPydantic]:
        """Получить пользователя по email"""
        db_user = session.query(User).filter(User.email == email).first()
        if not db_user:
            logger.warning(f"User not found by email: {email}")
            return None

        return UserPydantic(
            id=db_user.id,
            email=db_user.email,
            password_hash=db_user.password_hash,
            role=db_user.role
        )

    async def create(self, user: UserPydantic, session: Session):
        """Создать нового пользователя"""
        db_user = User(
            id=user.id,
            email=user.email,
            password_hash=user.password_hash,
            role=user.role
        )
        session.add(db_user)
        session.commit()
        session.refresh(db_user)
        logger.info(f"Created user: {user.email}, ID: {user.id}")
