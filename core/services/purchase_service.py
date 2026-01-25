# core/services/purchase_service.py
# РАДИКАЛЬНО ПЕРЕПИСАНО: SQLAlchemy Session + UnitConverter v2
from sqlalchemy.orm import Session
import logging
from datetime import datetime, date
from uuid import uuid4
from fastapi import HTTPException
from pymorphy3 import MorphAnalyzer

from core.models.product import Product
from core.repositories.purchase_repo import PurchaseRepository
from core.utils.unit_conversion_v2 import UnitConverter

logger = logging.getLogger(__name__)

class PurchaseService:
    def __init__(self, purchase_repo: PurchaseRepository):
        self.purchase_repo = purchase_repo
        self.morph = MorphAnalyzer()
        self.converter = UnitConverter()

    def convert_to_grams(self, ingredient_name: str, amount: float, unit: str) -> float:
        """
        Конвертация единиц измерения в граммы с использованием UnitConverter v2.

        Поддерживает:
        - Штучные продукты (1 яйцо -> 50г, 1 банан -> 120г)
        - Объемные единицы (1 ст.л. муки -> 7.8г)
        - Приблизительные единицы (1 щепотка -> 0.3г)
        """
        result = self.converter.to_grams(amount, unit, ingredient_name)
        logger.debug(f"Converted {amount} {unit} {ingredient_name} -> {result.quantity_grams}g "
                    f"(method: {result.conversion_method}, confidence: {result.confidence})")
        return result.quantity_grams

    async def create_purchase_from_input(self, item: dict, user_id: str, session: Session) -> Product:
        """Создать покупку из пользовательского ввода"""
        try:
            normalized = self.morph.parse(item["name"].lower())[0].normal_form
            logger.debug(f"Processing purchase: {item['name']}, normalized: {normalized}")

            # FoodOn URI будет определен позже при переносе в инвентарь
            foodon_uri = "не найдено"

            quantity_grams = self.convert_to_grams(normalized, item["quantity"], item["unit"])
            if quantity_grams <= 0 and item["unit"] not in ["г", "кг", "мл", "л"]:
                logger.warning(f"Invalid quantity for {item['name']}: {item['quantity']} {item['unit']}")
                raise HTTPException(status_code=400, detail="Quantity must be positive or valid unit")

            expiration_date = None
            if item.get("expiration_date"):
                try:
                    expiration_date = date.fromisoformat(item["expiration_date"])
                except ValueError:
                    logger.warning(f"Invalid expiration date format: {item['expiration_date']}")
                    raise HTTPException(status_code=400, detail="Invalid expiration date format")

            purchase = Product(
                id=str(uuid4()),
                name=item["name"],
                normalized_name=normalized,
                quantity_grams=quantity_grams,
                unit=item.get("unit", "г"),  # Сохраняем оригинальную единицу измерения
                foodon_uri=foodon_uri,
                zone="unassigned",
                expiration_date=expiration_date,
                user_id=user_id,
                last_updated=datetime.utcnow().isoformat(),
                is_opened=False,
                opened_at=None
            )

            await self.purchase_repo.add(user_id, purchase, session)
            logger.debug(f"Created purchase: {purchase.name}")
            return purchase

        except Exception as e:
            logger.error(f"Error in create_purchase_from_input: {str(e)}")
            raise HTTPException(status_code=500, detail=f"Failed to create purchase: {str(e)}")
