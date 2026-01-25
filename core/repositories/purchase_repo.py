# core/repositories/purchase_repo.py
# РАДИКАЛЬНО ПЕРЕПИСАНО: SQLAlchemy Session вместо JSON файлов
from sqlalchemy.orm import Session
from typing import List, Optional
from datetime import datetime
from uuid import uuid4
import logging

from core.db.purchase_model import Purchase
from core.models.product import Product as ProductPydantic

logger = logging.getLogger(__name__)

class PurchaseRepository:
    """Репозиторий для работы с буфером покупок (new_purchases)"""

    async def get_by_user(self, user_id: str, session: Session) -> List[dict]:
        """Получить все покупки из буфера для пользователя"""
        db_purchases = session.query(Purchase).filter(Purchase.user_id == user_id).all()
        purchases = []
        for p in db_purchases:
            purchases.append({
                "id": p.id,
                "name": p.name,
                "normalized_name": p.normalized_name,
                "quantity_grams": p.quantity_grams,
                "foodon_uri": p.foodon_uri or "не найдено",
                "zone": p.zone or "unassigned",
                "expiration_date": p.expiration_date.isoformat() if p.expiration_date else None,
                "user_id": p.user_id,
                "last_updated": p.created_at.isoformat() if p.created_at else None,
                "is_opened": p.is_opened,
                "opened_at": p.opened_at.isoformat() if p.opened_at else None
            })
        logger.debug(f"Retrieved {len(purchases)} purchases for user {user_id}")
        return purchases

    async def add(self, user_id: str, product: ProductPydantic, session: Session):
        """Добавить покупку в буфер"""
        product_id = str(uuid4())
        db_purchase = Purchase(
            id=product_id,
            name=product.name,
            normalized_name=product.normalized_name,
            quantity_grams=product.quantity_grams,
            foodon_uri=product.foodon_uri or "не найдено",
            zone=product.zone or "unassigned",
            expiration_date=product.expiration_date,
            user_id=user_id,
            created_at=datetime.utcnow(),
            is_opened=product.is_opened,
            opened_at=product.opened_at
        )
        session.add(db_purchase)
        session.commit()
        logger.info(f"Added purchase {product.name} for user {user_id}")

    async def get_by_id(self, product_id: str, session: Session) -> Optional[ProductPydantic]:
        """Получить покупку по ID"""
        db_purchase = session.query(Purchase).filter(Purchase.id == product_id).first()
        if not db_purchase:
            logger.warning(f"Purchase {product_id} not found")
            return None

        return ProductPydantic(
            id=db_purchase.id,
            name=db_purchase.name,
            normalized_name=db_purchase.normalized_name,
            quantity_grams=db_purchase.quantity_grams,
            foodon_uri=db_purchase.foodon_uri,
            zone=db_purchase.zone,
            expiration_date=db_purchase.expiration_date,
            user_id=db_purchase.user_id,
            last_updated=db_purchase.created_at.isoformat() if db_purchase.created_at else None,
            is_opened=db_purchase.is_opened,
            opened_at=db_purchase.opened_at
        )

    async def delete(self, product_id: str, session: Session):
        """Удалить покупку из буфера"""
        db_purchase = session.query(Purchase).filter(Purchase.id == product_id).first()
        if not db_purchase:
            logger.error(f"Purchase {product_id} not found for delete")
            raise ValueError(f"Purchase {product_id} not found")

        session.delete(db_purchase)
        session.commit()
        logger.info(f"Deleted purchase {product_id}")

    async def clear(self, user_id: str, session: Session):
        """Очистить весь буфер покупок пользователя"""
        session.query(Purchase).filter(Purchase.user_id == user_id).delete()
        session.commit()
        logger.info(f"Cleared purchases for user {user_id}")
