# core/services/user_service.py
# РАДИКАЛЬНО ПЕРЕПИСАНО: SQLAlchemy Session
from sqlalchemy.orm import Session
from typing import Optional, Dict, List
from uuid import uuid4
import logging

from core.models.user import User
from core.repositories.user_repo import UserRepository
from core.utils.auth import hash_password
from core.db.recipe_model import Recipe
from core.db.user_model import User as UserDB

logger = logging.getLogger(__name__)

class UserService:
    def __init__(self, user_repo: UserRepository):
        self.user_repo = user_repo

    async def get_by_id(self, user_id: str, session: Session) -> Optional[User]:
        """Получить пользователя по ID"""
        user = await self.user_repo.get_by_id(user_id, session)
        if user:
            logger.debug(f"User found by ID: {user_id}")
        else:
            logger.error(f"User not found by ID: {user_id}")
        return user

    async def get_by_email(self, email: str, session: Session) -> Optional[User]:
        """Получить пользователя по email"""
        user = await self.user_repo.get_by_email(email, session)
        if user:
            logger.debug(f"User found by email: {email}")
        else:
            logger.error(f"User not found by email: {email}")
        return user

    async def create_user(self, email: str, password: str, session: Session, role: str = "adult"):
        """Создать нового пользователя"""
        user = User(
            id=str(uuid4()),
            email=email,
            password_hash=hash_password(password),
            role=role
        )
        await self.user_repo.create(user, session)
        logger.info(f"Created user: {email}, ID: {user.id}")
        return user

    def update_settings(user_id: str, settings: Dict, session: Session):
        user = self.get_by_id(user_id, session)
        user.age = settings.get('age')
        user.favorite_store = settings.get('favorite_store')
        user.delivery_method = settings.get('delivery_method')
        session.commit()

    async def add_favorite(self, user_id: str, recipe_id: str, session: Session) -> Dict:
        """
        Add recipe to user's favorites.
        Returns {"status": "success"} or {"status": "already_exists"}
        """
        try:
            # Get user DB object (not Pydantic model)
            user_db = session.query(UserDB).filter(UserDB.id == user_id).first()
            if not user_db:
                logger.error(f"User {user_id} not found")
                return {"status": "error", "detail": "User not found"}

            # Get recipe
            recipe = session.query(Recipe).filter(Recipe.id == recipe_id).first()
            if not recipe:
                logger.error(f"Recipe {recipe_id} not found")
                return {"status": "error", "detail": "Recipe not found"}

            # Check if already in favorites
            if recipe in user_db.favorites:
                logger.info(f"Recipe {recipe_id} already in favorites for user {user_id}")
                return {"status": "already_exists"}

            # Add to favorites
            user_db.favorites.append(recipe)
            session.commit()

            logger.info(f"Added recipe {recipe_id} to favorites for user {user_id}")
            return {"status": "success", "recipe_id": recipe_id}

        except Exception as e:
            logger.error(f"Error adding favorite: {e}")
            session.rollback()
            return {"status": "error", "detail": str(e)}

    async def remove_favorite(self, user_id: str, recipe_id: str, session: Session) -> Dict:
        """
        Remove recipe from user's favorites.
        Returns {"status": "success"} or {"status": "not_found"}
        """
        try:
            # Get user DB object
            user_db = session.query(UserDB).filter(UserDB.id == user_id).first()
            if not user_db:
                logger.error(f"User {user_id} not found")
                return {"status": "error", "detail": "User not found"}

            # Get recipe
            recipe = session.query(Recipe).filter(Recipe.id == recipe_id).first()
            if not recipe:
                logger.error(f"Recipe {recipe_id} not found")
                return {"status": "error", "detail": "Recipe not found"}

            # Check if in favorites
            if recipe not in user_db.favorites:
                logger.info(f"Recipe {recipe_id} not in favorites for user {user_id}")
                return {"status": "not_found"}

            # Remove from favorites
            user_db.favorites.remove(recipe)
            session.commit()

            logger.info(f"Removed recipe {recipe_id} from favorites for user {user_id}")
            return {"status": "success", "recipe_id": recipe_id}

        except Exception as e:
            logger.error(f"Error removing favorite: {e}")
            session.rollback()
            return {"status": "error", "detail": str(e)}

    async def get_favorites(self, user_id: str, session: Session) -> List[Dict]:
        """
        Get user's favorite recipes.
        Returns list of recipes with their ingredients.
        """
        try:
            # Get user DB object
            user_db = session.query(UserDB).filter(UserDB.id == user_id).first()
            if not user_db:
                logger.error(f"User {user_id} not found")
                return []

            # Get favorites with ingredients
            favorites = []
            for recipe in user_db.favorites:
                favorites.append({
                    "id": recipe.id,
                    "title": recipe.title,
                    "category": recipe.category,
                    "difficulty": recipe.difficulty,
                    "cooktime": recipe.cooktime,
                    "image_url": recipe.image_url,
                    "ingredients": [
                        {
                            "name": ing.name,
                            "quantity_grams": ing.quantity_grams,
                            "unit": ing.unit
                        }
                        for ing in recipe.ingredients
                    ]
                })

            logger.info(f"Retrieved {len(favorites)} favorites for user {user_id}")
            return favorites

        except Exception as e:
            logger.error(f"Error getting favorites: {e}")
            return []
