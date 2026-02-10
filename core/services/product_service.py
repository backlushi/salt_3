# core/services/product_service.py
# РАДИКАЛЬНО ПЕРЕПИСАНО: SQLAlchemy Session + запоминание зон
from sqlalchemy.orm import Session
from sqlalchemy import and_
import logging
from datetime import datetime, date
from typing import Optional
from uuid import uuid4
from fastapi import HTTPException
from pymorphy3 import MorphAnalyzer

from core.models.product import Product
from core.repositories.product_repo import ProductRepository
from core.db.user_preference_model import UserPreference
from core.utils.unit_conversion_v2 import to_grams as convert_to_grams  # v2: ingredient-specific

logger = logging.getLogger(__name__)

class ProductService:
    def __init__(self, product_repo: ProductRepository):
        self.product_repo = product_repo
        self.morph = MorphAnalyzer()

    def update_zone_preference(self, user_id: str, normalized_name: str, zone: str, session: Session):
        """
        Запоминание зон: инкремент count в user_preferences.
        Если count >= 5, автоматически предлагаем эту зону для продукта.
        """
        preference = session.query(UserPreference).filter(
            and_(
                UserPreference.user_id == user_id,
                UserPreference.product_normalized_name == normalized_name,
                UserPreference.preferred_zone == zone
            )
        ).first()

        if preference:
            preference.count += 1
            logger.debug(f"Incremented zone preference for {normalized_name} in {zone}: count={preference.count}")
        else:
            preference = UserPreference(
                user_id=user_id,
                product_normalized_name=normalized_name,
                preferred_zone=zone,
                count=1
            )
            session.add(preference)
            logger.debug(f"Created new zone preference for {normalized_name} in {zone}")

        session.commit()

    def get_auto_zone(self, user_id: str, normalized_name: str, session: Session) -> Optional[str]:
        """
        Получить автоматическую зону для продукта, если count >= 5.
        Возвращает зону с максимальным count.
        """
        preferences = session.query(UserPreference).filter(
            and_(
                UserPreference.user_id == user_id,
                UserPreference.product_normalized_name == normalized_name,
                UserPreference.count >= 5
            )
        ).order_by(UserPreference.count.desc()).all()

        if preferences:
            auto_zone = preferences[0].preferred_zone
            logger.debug(f"Auto-zone for {normalized_name}: {auto_zone} (count={preferences[0].count})")
            return auto_zone

        return None

    async def create_product_from_input(self, item: dict, user_id: str, session: Session) -> Product:
        """Создать продукт из пользовательского ввода с автоматическим определением зоны"""
        try:
            normalized = self.morph.parse(item["name"].lower())[0].normal_form
            logger.debug(f"Processing product: {item['name']}, normalized: {normalized}")

            # Получаем FoodOn URI из репозитория (через таблицу ingredient_uris)
            foodon_uri, suggestion = self.product_repo.get_foodon_uri(item["name"], session)
            if foodon_uri == "не найдено":
                logger.warning(f"Product {item['name']} not found in ontology, normalized: {normalized}")

            # UPDATED: Use universal unit conversion helper (supports л, шт, ст.л., etc.)
            quantity_grams = convert_to_grams(
                quantity=item["quantity"],
                unit=item["unit"],
                ingredient_name=normalized
            )

            if quantity_grams <= 0:
                logger.warning(f"Invalid quantity for {item['name']}: {item['quantity']} {item['unit']}")
                raise HTTPException(status_code=400, detail="Quantity must be positive")

            # Вычисляем conversion_factor: сколько грамм в одной единице
            # display_quantity = quantity_grams / conversion_factor (всегда динамически)
            input_quantity = item.get("quantity", 0)
            if input_quantity and input_quantity > 0:
                cf = quantity_grams / input_quantity
            else:
                cf = 1.0

            logger.debug(f"[UNIT_CONVERSION] {item['name']}: {item['quantity']} {item['unit']} → {quantity_grams}г (cf={cf})")

            expiration_date = None
            if item.get("expiration_date"):
                try:
                    expiration_date = date.fromisoformat(item["expiration_date"])
                except ValueError:
                    logger.warning(f"Invalid expiration date format: {item['expiration_date']}")
                    raise HTTPException(status_code=400, detail="Invalid expiration date format")

            # Автоматическое определение зоны или использование указанной
            zone = item.get("zone")
            if not zone or zone == "unassigned":
                auto_zone = self.get_auto_zone(user_id, normalized, session)
                if auto_zone:
                    zone = auto_zone
                    logger.info(f"Auto-assigned zone {zone} for {item['name']}")
                else:
                    zone = "unassigned"

            product = Product(
                id=str(uuid4()),
                name=item["name"],
                normalized_name=normalized,
                quantity_grams=quantity_grams,
                original_quantity=input_quantity,  # Оригинальное количество до конвертации
                conversion_factor=cf,  # Грамм на единицу (для динамического display)
                unit=item.get("unit", "г"),  # Сохраняем оригинальную единицу измерения
                foodon_uri=foodon_uri,
                zone=zone,
                expiration_date=expiration_date,
                user_id=user_id,
                last_updated=datetime.utcnow().isoformat(),
                is_opened=False,
                opened_at=None
            )

            # Обновляем счетчик зон (если зона указана)
            if zone and zone != "unassigned":
                self.update_zone_preference(user_id, normalized, zone, session)

            logger.debug(f"Created product: {product.name}, zone: {product.zone}")
            return product

        except Exception as e:
            logger.error(f"Error in create_product_from_input: {str(e)}")
            raise HTTPException(status_code=500, detail=f"Failed to create product: {str(e)}")
