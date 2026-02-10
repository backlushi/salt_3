# core/repositories/product_repo.py
# РАДИКАЛЬНО ПЕРЕПИСАНО: Fuzzy matching на всех уровнях как в поисковике
# ОПТИМИЗАЦИЯ: joinedload для ingredient_uri чтобы избежать N+1
# SRP: Используем foodon_lookup для поиска в онтологии
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import and_
from typing import List, Optional, Dict, Tuple
from datetime import datetime
from fuzzywuzzy import process, fuzz
from uuid import uuid4
import logging

from core.db.product_model import Product
from core.db.purchase_model import Purchase
from core.db.ingredient_uri_model import IngredientUri
from core.db.user_preference_model import UserPreference
from core.models.product import Product as ProductPydantic
from core.utils.foodon_lookup import lookup_foodon_uri

logger = logging.getLogger(__name__)

class ProductRepository:
    """Репозиторий для работы с продуктами через SQLAlchemy"""

    def load_uri_map(self, session: Session) -> Dict[str, Dict]:
        """Загрузка URI мапинга из таблицы ingredient_uris"""
        uri_map = {}
        uris = session.query(IngredientUri).all()
        for uri in uris:
            uri_map[uri.normalized_name] = {
                "foodon_uri": uri.foodon_uri,
                "synonyms": uri.synonyms or [],
                "foodon_label": uri.foodon_label,
                "foodon_label_ru": uri.foodon_label_ru
            }
        return uri_map

    def get_foodon_uri_fuzzy(self, name: str, session: Session, threshold: int = 75) -> Tuple[str, Optional[str], int]:
        """
        ПЕРЕПИСАНО: Fuzzy matching как в Google поисковике.
        Возвращает (foodon_uri, corrected_name, similarity_score).

        Порог 75% - толерантно к опечаткам: "лк репчаты" → "лук репчатый"
        """
        name_lower = name.lower().strip()

        # Шаг 1: Точное совпадение (100%)
        uri_exact = session.query(IngredientUri).filter(
            IngredientUri.normalized_name == name_lower
        ).first()
        if uri_exact:
            logger.debug(f"[EXACT MATCH 100%] {name} → {uri_exact.foodon_uri}")
            return uri_exact.foodon_uri, uri_exact.normalized_name, 100

        # Шаг 2: Точное совпадение в синонимах (100%)
        all_uris = session.query(IngredientUri).all()
        for uri_obj in all_uris:
            if uri_obj.synonyms:
                for syn in uri_obj.synonyms:
                    if syn.lower().strip() == name_lower:
                        logger.debug(f"[SYNONYM MATCH 100%] {name} → {syn} → {uri_obj.foodon_uri}")
                        return uri_obj.foodon_uri, syn, 100

        # Шаг 3: Fuzzy matching на normalized_name + synonyms (>= threshold)
        uri_map = self.load_uri_map(session)

        # Собираем все варианты для fuzzy поиска
        choices = []
        choice_to_uri = {}

        for normalized, data in uri_map.items():
            choices.append(normalized)
            choice_to_uri[normalized] = (data["foodon_uri"], normalized)

            if data.get("synonyms"):
                for syn in data["synonyms"]:
                    syn_lower = syn.lower().strip()
                    choices.append(syn_lower)
                    choice_to_uri[syn_lower] = (data["foodon_uri"], syn)

        if not choices:
            logger.warning(f"[NO MATCH] {name} - empty uri_map")
            return "не найдено", None, 0

        # Fuzzy search с token_set_ratio для лучшей обработки частичных совпадений
        match = process.extractOne(name_lower, choices, scorer=fuzz.token_set_ratio)

        if match and match[1] >= threshold:
            matched_text = match[0]
            similarity = match[1]
            foodon_uri, corrected_name = choice_to_uri[matched_text]
            logger.info(f"[FUZZY MATCH {similarity}%] {name} → {corrected_name} → {foodon_uri}")
            return foodon_uri, corrected_name, similarity

        logger.warning(f"[NO MATCH] {name} - best match only {match[1] if match else 0}%")
        return "не найдено", None, match[1] if match else 0

    def get_foodon_uri(self, name: str, session: Session) -> tuple[str, Optional[str]]:
        """Backward compatibility wrapper для get_foodon_uri_fuzzy"""
        uri, corrected, _ = self.get_foodon_uri_fuzzy(name, session, threshold=75)
        return uri, corrected

    def normalize_ingredient(self, text: str, session: Session) -> Dict:
        """
        НОВЫЙ МЕТОД: Нормализация ингредиента с fuzzy correction.
        Используется для автокоррекции после OCR/STT/ручного ввода.

        Возвращает:
        {
            "original": "лк репчаты",
            "corrected": "лук репчатый",
            "foodon_uri": "FOODON_12345",
            "similarity": 85,
            "confidence": "high|medium|low"
        }
        """
        uri, corrected, similarity = self.get_foodon_uri_fuzzy(text, session, threshold=60)

        confidence = "low"
        if similarity >= 90:
            confidence = "high"
        elif similarity >= 75:
            confidence = "medium"

        result = {
            "original": text,
            "corrected": corrected if corrected else text,
            "foodon_uri": uri,
            "similarity": similarity,
            "confidence": confidence,
            "suggestion": corrected if corrected and corrected.lower() != text.lower() else None
        }

        logger.debug(f"Normalized: {text} → {result}")
        return result

    def get_autocomplete_suggestions(self, prefix: str, session: Session, limit: int = 5) -> List[Dict]:
        """
        НОВЫЙ МЕТОД: Autocomplete suggestions для dropdown.
        Fuzzy поиск по prefix с сортировкой по similarity.

        Пример: "мол" → ["молоко", "молоко 3.2%", "молочный коктейль"]
        """
        if len(prefix) < 2:
            return []

        prefix_lower = prefix.lower().strip()
        uri_map = self.load_uri_map(session)

        # Собираем все варианты
        choices = []
        choice_to_data = {}

        for normalized, data in uri_map.items():
            choices.append(normalized)
            choice_to_data[normalized] = {
                "name": normalized,
                "foodon_uri": data["foodon_uri"],
                "label": data.get("foodon_label_ru") or data.get("foodon_label") or normalized
            }

            if data.get("synonyms"):
                for syn in data["synonyms"]:
                    syn_lower = syn.lower().strip()
                    choices.append(syn_lower)
                    choice_to_data[syn_lower] = {
                        "name": syn,
                        "foodon_uri": data["foodon_uri"],
                        "label": data.get("foodon_label_ru") or data.get("foodon_label") or syn
                    }

        # Fuzzy search с partial_ratio для autocomplete
        matches = process.extract(prefix_lower, choices, scorer=fuzz.partial_ratio, limit=limit * 2)

        # Фильтруем дубликаты по foodon_uri и берем топ N
        seen_uris = set()
        suggestions = []

        for matched_text, similarity in matches:
            if similarity < 60:  # Минимальный порог для autocomplete
                continue

            data = choice_to_data[matched_text]
            if data["foodon_uri"] not in seen_uris:
                seen_uris.add(data["foodon_uri"])
                suggestions.append({
                    "name": data["name"],
                    "foodon_uri": data["foodon_uri"],
                    "label": data["label"],
                    "similarity": similarity
                })

                if len(suggestions) >= limit:
                    break

        logger.debug(f"Autocomplete for '{prefix}': {len(suggestions)} suggestions")
        return suggestions

    async def get_merged_inventory(self, user_id: str, session: Session) -> List[ProductPydantic]:
        """
        Объединяет inventory + purchases в единый список продуктов.
        Группирует по normalized_name + foodon_uri, суммирует quantity_grams.

        ОПТИМИЗАЦИЯ: используем joinedload для ingredient_uri чтобы избежать N+1
        """
        # КРИТИЧЕСКАЯ ОПТИМИЗАЦИЯ: загружаем ingredient_uri сразу
        db_products = session.query(Product).options(
            joinedload(Product.ingredient_uri)
        ).filter(Product.user_id == user_id).all()

        db_purchases = session.query(Purchase).options(
            joinedload(Purchase.ingredient_uri)
        ).filter(Purchase.user_id == user_id).all()

        merged_dict = {}

        def _merge_product(p, is_purchase=False):
            foodon_uri = p.ingredient_uri.foodon_uri if p.ingredient_uri else "не найдено"
            key = (p.normalized_name, foodon_uri if foodon_uri != "не найдено" else None)
            p_unit = p.unit or 'г'
            p_orig_qty = getattr(p, 'original_quantity', None) or p.quantity_grams
            p_cf = getattr(p, 'conversion_factor', None) or 1.0

            if key in merged_dict:
                merged_dict[key]['quantity_grams'] += p.quantity_grams
                if merged_dict[key]['unit'] == p_unit:
                    # Одинаковые единицы — суммируем, conversion_factor остаётся
                    merged_dict[key]['original_quantity'] = (merged_dict[key].get('original_quantity') or 0) + p_orig_qty
                else:
                    # Разные единицы — показываем в граммах
                    merged_dict[key]['unit'] = 'г'
                    merged_dict[key]['conversion_factor'] = 1.0
                    merged_dict[key]['original_quantity'] = merged_dict[key]['quantity_grams']
            else:
                ts = p.created_at if is_purchase else p.last_updated
                merged_dict[key] = {
                    'id': p.id,
                    'name': p.name,
                    'normalized_name': p.normalized_name,
                    'quantity_grams': p.quantity_grams,
                    'original_quantity': p_orig_qty,
                    'conversion_factor': p_cf,
                    'unit': p_unit,
                    'foodon_uri': foodon_uri,
                    'zone': p.zone or 'unassigned',
                    'expiration_date': p.expiration_date,
                    'user_id': p.user_id,
                    'last_updated': ts.isoformat() if ts else None,
                    'is_opened': p.is_opened,
                    'opened_at': p.opened_at.date() if p.opened_at else None
                }

        for p in db_products:
            _merge_product(p, is_purchase=False)

        for p in db_purchases:
            _merge_product(p, is_purchase=True)

        products = []
        for data in merged_dict.values():
            products.append(ProductPydantic(**data))

        logger.debug(f"Merged inventory for user {user_id}: {len(products)} unique products")
        return products

    async def add(self, product: ProductPydantic, session: Session) -> Optional[str]:
        """Добавить продукт в инвентарь"""
        suggestion = None
        if not product.foodon_uri or product.foodon_uri == "не найдено":
            product.foodon_uri, suggestion = self.get_foodon_uri(product.name, session)

        # Получить или создать ingredient_uri_id
        ingredient_uri_id = self.get_or_create_ingredient_uri_id(
            product.normalized_name,
            product.foodon_uri,
            session
        )

        db_product = Product(
            id=product.id,
            ingredient_uri_id=ingredient_uri_id,
            name=product.name,
            normalized_name=product.normalized_name,
            quantity_grams=product.quantity_grams,
            original_quantity=product.original_quantity,
            conversion_factor=product.conversion_factor,
            unit=product.unit,
            zone=product.zone,
            expiration_date=product.expiration_date,
            user_id=product.user_id,
            last_updated=datetime.utcnow(),
            is_opened=product.is_opened,
            opened_at=product.opened_at
        )
        session.add(db_product)
        session.commit()
        session.refresh(db_product)
        logger.debug(f"Product added: {product.name}, foodon_uri: {product.foodon_uri}")
        return suggestion

    def get_or_create_ingredient_uri_id(self, normalized_name: str, foodon_uri: str, session: Session) -> int:
        """
        Получить или создать ingredient_uri_id для продукта.

        ВАЖНО: Если продукт не найден в библиотеке:
        1. Сначала пытаемся fuzzy match (может быть опечатка)
        2. Если не нашли → создаём CUSTOM_URI и добавляем в библиотеку

        Это расширяет библиотеку ingredient_uris постепенно!
        """
        from core.db.ingredient_uri_model import IngredientUri

        normalized_lower = normalized_name.lower().strip()

        # Шаг 1: Точное совпадение по normalized_name
        ing_uri = session.query(IngredientUri).filter(
            IngredientUri.normalized_name == normalized_lower
        ).first()

        if ing_uri:
            logger.debug(f"[EXACT] Found existing: {normalized_lower} → {ing_uri.foodon_uri}")
            return ing_uri.id

        # Шаг 2: Fuzzy match в существующей библиотеке (порог 85%)
        # Возможно пользователь ввёл с опечаткой, но продукт уже есть
        uri, corrected, similarity = self.get_foodon_uri_fuzzy(normalized_lower, session, threshold=85)

        if uri != "не найдено" and corrected:
            # Нашли похожий - используем его URI
            existing = session.query(IngredientUri).filter(
                IngredientUri.normalized_name == corrected.lower()
            ).first()

            if existing:
                # Добавляем как синоним к существующему
                if existing.synonyms is None:
                    existing.synonyms = []
                if normalized_lower not in [s.lower() for s in existing.synonyms]:
                    existing.synonyms = existing.synonyms + [normalized_name]
                    logger.info(f"[SYNONYM ADDED] '{normalized_name}' → existing '{corrected}' (URI: {existing.foodon_uri})")
                return existing.id

        # Шаг 3: Поиск в FoodOn онтологии (перевод + поиск)
        # Это ключевой шаг - ищем в онтологии ПЕРЕД созданием CUSTOM_URI
        foodon_result = lookup_foodon_uri(normalized_name, threshold=85)
        found_uri, found_label, english_translation, similarity = foodon_result

        final_uri = foodon_uri
        final_label = normalized_name
        final_label_ru = normalized_name

        if found_uri != "не найдено":
            # НАЙДЕНО в FoodOn! Используем настоящий URI
            final_uri = found_uri
            final_label = found_label or english_translation or normalized_name
            logger.info(f"[FOODON FOUND] {normalized_name} → {english_translation} → {final_uri} ({similarity}%)")
        elif not final_uri or final_uri == "не найдено":
            # Шаг 4: Не найден в FoodOn → создаём CUSTOM_URI
            import hashlib
            hash_hex = hashlib.md5(normalized_lower.encode()).hexdigest()[:12].upper()
            final_uri = f"CUSTOM_{hash_hex}"
            logger.info(f"[CUSTOM URI] {normalized_name} not in FoodOn → {final_uri}")

        new_ing_uri = IngredientUri(
            normalized_name=normalized_lower,
            foodon_uri=final_uri,
            foodon_label=final_label,
            foodon_label_ru=final_label_ru,
            synonyms=[]
        )
        session.add(new_ing_uri)
        session.flush()  # Получить ID без commit

        logger.info(f"[NEW ENTRY] Added to library: '{normalized_name}' → {final_uri}")
        return new_ing_uri.id

    async def get_by_group(self, user_id: str, session: Session) -> List[ProductPydantic]:
        """Получить все продукты пользователя (инвентарь)"""
        db_products = session.query(Product).filter(Product.user_id == user_id).all()
        products = []
        for p in db_products:
            foodon_uri = p.ingredient_uri.foodon_uri if p.ingredient_uri else "не найдено"
            products.append(ProductPydantic(
                id=p.id,
                name=p.name,
                normalized_name=p.normalized_name,
                quantity_grams=p.quantity_grams,
                unit=p.unit or "г",  # FIX: Return original unit from DB
                foodon_uri=foodon_uri,
                zone=p.zone,
                expiration_date=p.expiration_date,
                user_id=p.user_id,
                last_updated=p.last_updated.isoformat() if p.last_updated else None,
                is_opened=p.is_opened,
                opened_at=p.opened_at.date() if p.opened_at else None
            ))
        logger.debug(f"Retrieved {len(products)} products for user {user_id}")
        return products

    async def get_by_id(self, product_id: str, session: Session) -> Optional[ProductPydantic]:
        """Получить продукт по ID"""
        db_product = session.query(Product).filter(Product.id == product_id).first()
        if not db_product:
            logger.warning(f"Product {product_id} not found")
            return None
        foodon_uri = db_product.ingredient_uri.foodon_uri if db_product.ingredient_uri else "не найдено"
        return ProductPydantic(
            id=db_product.id,
            name=db_product.name,
            normalized_name=db_product.normalized_name,
            quantity_grams=db_product.quantity_grams,
            unit=db_product.unit or "г",  # FIX: Return original unit from DB
            foodon_uri=foodon_uri,
            zone=db_product.zone,
            expiration_date=db_product.expiration_date,
            user_id=db_product.user_id,
            last_updated=db_product.last_updated.isoformat() if db_product.last_updated else None,
            is_opened=db_product.is_opened,
            opened_at=db_product.opened_at.date() if db_product.opened_at else None
        )

    async def update(self, product: ProductPydantic, session: Session) -> Optional[str]:
        """Обновить продукт"""
        suggestion = None
        if not product.foodon_uri or product.foodon_uri == "не найдено":
            product.foodon_uri, suggestion = self.get_foodon_uri(product.name, session)

        db_product = session.query(Product).filter(Product.id == product.id).first()
        if not db_product:
            logger.error(f"Product {product.id} not found for update")
            raise ValueError(f"Product {product.id} not found")

        # Получить или создать ingredient_uri_id для обновления
        ingredient_uri_id = self.get_or_create_ingredient_uri_id(
            product.normalized_name,
            product.foodon_uri,
            session
        )

        db_product.name = product.name
        db_product.normalized_name = product.normalized_name
        db_product.quantity_grams = product.quantity_grams
        db_product.ingredient_uri_id = ingredient_uri_id
        db_product.zone = product.zone
        db_product.expiration_date = product.expiration_date
        db_product.last_updated = datetime.utcnow()
        db_product.is_opened = product.is_opened
        db_product.opened_at = product.opened_at

        session.commit()
        session.refresh(db_product)
        logger.debug(f"Product updated: {product.id}, name: {product.name}")
        return suggestion

    async def delete(self, product_id: str, session: Session):
        """Удалить продукт"""
        db_product = session.query(Product).filter(Product.id == product_id).first()
        if not db_product:
            logger.error(f"Product {product_id} not found for delete")
            raise ValueError(f"Product {product_id} not found")

        session.delete(db_product)
        session.commit()
        logger.debug(f"Product deleted: {product_id}")

    async def reconcile(self, user_id: str, new_products: List[dict], session: Session) -> dict:
        """
        FIXED: Smart reconcile with duplicate detection and merge logic.

        Returns:
        {
            "conflicts": [{"existing": {...}, "new": {...}, "suggested_action": "merge|replace"}],
            "added": [...],
            "updated": [...]
        }

        Логика:
        1. Для каждого нового продукта ищем дубликаты в существующих
        2. Дубликат = fuzzy match (>=80%) по normalized_name ИЛИ exact match по foodon_uri
        3. Если дубликат найден:
           - Если expiration_date разные → conflict (пользователь выбирает)
           - Если одинаковые → auto-merge (суммируем quantity)
        4. Если дубликат не найден → добавляем как новый
        """
        existing_products = session.query(Product).filter(Product.user_id == user_id).all()

        conflicts = []
        added_products = []
        updated_products = []

        for product_dict in new_products:
            new_product = ProductPydantic(**product_dict)

            # Получаем FoodOn URI если не задан
            if not new_product.foodon_uri or new_product.foodon_uri == "не найдено":
                new_product.foodon_uri, _ = self.get_foodon_uri(new_product.name, session)

            # Ищем дубликаты
            duplicate = None
            for existing in existing_products:
                # Получить foodon_uri через relationship
                existing_foodon_uri = existing.ingredient_uri.foodon_uri if existing.ingredient_uri else "не найдено"

                # Способ 1: Exact URI match
                if (new_product.foodon_uri != "не найдено" and
                    existing_foodon_uri != "не найдено" and
                    new_product.foodon_uri == existing_foodon_uri):
                    duplicate = existing
                    break

                # Способ 2: Fuzzy match по названию (>=80%)
                similarity = fuzz.token_set_ratio(
                    new_product.normalized_name.lower(),
                    existing.normalized_name.lower()
                )
                if similarity >= 80:
                    duplicate = existing
                    break

            if duplicate:
                # Проверяем срок годности
                existing_exp = duplicate.expiration_date.date() if duplicate.expiration_date else None
                new_exp = new_product.expiration_date.date() if new_product.expiration_date else None

                if existing_exp != new_exp:
                    # CONFLICT: разные сроки годности → требуется выбор пользователя
                    conflicts.append({
                        "existing": {
                            "id": duplicate.id,
                            "name": duplicate.name,
                            "quantity_grams": duplicate.quantity_grams,
                            "expiration_date": existing_exp.isoformat() if existing_exp else None,
                            "zone": duplicate.zone
                        },
                        "new": {
                            "name": new_product.name,
                            "quantity_grams": new_product.quantity_grams,
                            "expiration_date": new_exp.isoformat() if new_exp else None,
                            "zone": new_product.zone
                        },
                        "suggested_action": "merge"  # Рекомендуем суммировать
                    })
                else:
                    # AUTO-MERGE: одинаковые сроки → суммируем количество
                    duplicate.quantity_grams += new_product.quantity_grams
                    duplicate.last_updated = datetime.utcnow()

                    # Обновляем зону если новая не unassigned
                    if new_product.zone != "unassigned":
                        duplicate.zone = new_product.zone

                    updated_products.append({
                        "id": duplicate.id,
                        "name": duplicate.name,
                        "quantity_grams": duplicate.quantity_grams,
                        "action": "merged"
                    })
                    logger.info(f"Auto-merged: {duplicate.name} ({duplicate.quantity_grams}g)")
            else:
                # Новый продукт → добавляем
                # Получить или создать ingredient_uri_id
                ingredient_uri_id = self.get_or_create_ingredient_uri_id(
                    new_product.normalized_name,
                    new_product.foodon_uri,
                    session
                )

                db_product = Product(
                    id=new_product.id,
                    ingredient_uri_id=ingredient_uri_id,
                    name=new_product.name,
                    normalized_name=new_product.normalized_name,
                    quantity_grams=new_product.quantity_grams,
                    unit=new_product.unit,
                    zone=new_product.zone,
                    expiration_date=new_product.expiration_date,
                    user_id=user_id,
                    last_updated=datetime.utcnow(),
                    is_opened=new_product.is_opened,
                    opened_at=new_product.opened_at
                )
                session.add(db_product)
                added_products.append(new_product.model_dump(mode='json'))
                logger.info(f"Added new product: {new_product.name}")

        session.commit()

        logger.info(f"Reconcile summary - Added: {len(added_products)}, Updated: {len(updated_products)}, Conflicts: {len(conflicts)}")

        return {
            "conflicts": conflicts,
            "added": added_products,
            "updated": updated_products
        }

    def bulk_add_from_list(self, user_id: str, products_list: List[dict], session: Session) -> List[dict]:
        """
        Bulk add продуктов из list (типа из products_json или bought остатков).
        Нормализует, auto-zone из preference, add в db.
        Возвращает added для лога.
        """
        added = []
        for item in products_list:
            normalized = item.get('normalized_name', item['name'].lower())  # Простая нормализация, можно добавить pymorphy
            foodon_uri = self.get_foodon_uri_fuzzy(normalized, session)[0]
            zone = self.get_preferred_zone(user_id, normalized, session) or 'unassigned'
            quantity_grams = item['quantity_grams']
            if quantity_grams <= 0:
                continue  # Skip negative/zero

            # Получить или создать ingredient_uri_id
            ingredient_uri_id = self.get_or_create_ingredient_uri_id(
                normalized,
                foodon_uri,
                session
            )

            db_product = Product(
                id=str(uuid4()),
                ingredient_uri_id=ingredient_uri_id,
                name=item['name'],
                normalized_name=normalized,
                quantity_grams=quantity_grams,
                unit=item.get('unit', 'г'),
                zone=zone,
                expiration_date=None,  # Default, можно из item
                user_id=user_id,
                last_updated=datetime.utcnow(),
                is_opened=False,
                opened_at=None
            )
            session.add(db_product)
            added.append(db_product.__dict__)  # Для return, без Pydantic пока

        session.commit()
        logger.info(f"Bulk added {len(added)} products for user {user_id}")
        return added

    def get_preferred_zone(self, user_id: str, normalized: str, session: Session) -> Optional[str]:
        """Get zone из UserPreference если count >=5"""
        preference = session.query(UserPreference).filter(
            UserPreference.user_id == user_id,
            UserPreference.product_normalized_name == normalized
        ).first()
        if preference and preference.count >= 5:
            return preference.preferred_zone
        return None

    def get_all_by_user(self, user_id: str, session: Session) -> List[dict]:
        products = session.query(Product).filter(Product.user_id == user_id).all()
        result = []
        for p in products:
            d = p.__dict__
            d['probability'] = p.calculate_probability()
            d['quantity'] = d['quantity_grams']  # Front expect quantity
            d['unit'] = d.get('unit', 'г')  # Fallback
            result.append(d)
        return result