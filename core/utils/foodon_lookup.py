"""
FoodOn Lookup Module - SRP модуль для поиска FoodOn URI.

Гибридный подход:
1. Кэш (ingredient_uris в DB)
2. Перевод RU → EN (LOCAL_TRANSLATIONS → argostranslate)
3. Поиск в FoodOn онтологии (lazy load)
4. CUSTOM_URI только если в FoodOn реально нет

Используется в product_repo.py при добавлении продуктов в инвентарь.
"""
import logging
import re
import sys
from pathlib import Path
from typing import Optional, Tuple, Dict
from collections import defaultdict
from fuzzywuzzy import process, fuzz

logger = logging.getLogger(__name__)

# Paths
PROJECT_ROOT = Path(__file__).parent.parent.parent  # Saltv1
# foodon.owl: C:\Users\info\PycharmProjects\Pythonclaudebash\attemp\ontologies\foodon.owl
FOODON_OWL_PATH = PROJECT_ROOT.parent / "ontologies" / "foodon.owl"

# Singleton для онтологии (lazy loading)
_foodon_loaded = False
_uri_to_label: Dict[str, str] = {}
_label_to_uri: Dict[str, str] = {}

# Импортируем LOCAL_TRANSLATIONS и функции перевода из mapping_recipe_improved
sys.path.insert(0, str(PROJECT_ROOT))
try:
    from mapping_recipe_improved import (
        LOCAL_TRANSLATIONS,
        translate_local,
        translate_with_api,
        normalize
    )
    _translation_available = True
    logger.info(f"Loaded LOCAL_TRANSLATIONS: {len(LOCAL_TRANSLATIONS)} entries")
except ImportError as e:
    logger.warning(f"Could not import from mapping_recipe_improved: {e}")
    _translation_available = False
    LOCAL_TRANSLATIONS = {}

    def normalize(text: str) -> str:
        return re.sub(r'[^\w\s]', '', text.lower().replace("ё", "е")).strip()

    def translate_local(text: str) -> Optional[str]:
        return None

    def translate_with_api(text: str) -> Optional[str]:
        return None


def _load_foodon_ontology() -> bool:
    """
    Lazy load FoodOn ontology (один раз при первом обращении).
    Возвращает True если успешно загружено.
    """
    global _foodon_loaded, _uri_to_label, _label_to_uri

    if _foodon_loaded:
        return True

    if not FOODON_OWL_PATH.exists():
        logger.warning(f"FoodOn ontology not found at {FOODON_OWL_PATH}")
        return False

    try:
        from rdflib import Graph, RDFS, Namespace
        from rdflib.namespace import SKOS

        OBO = Namespace("http://www.geneontology.org/formats/oboInOwl#")

        logger.info(f"Loading FoodOn ontology from {FOODON_OWL_PATH}...")
        g = Graph()
        g.parse(str(FOODON_OWL_PATH), format="xml")
        logger.info(f"Loaded {len(g)} triples")

        # Build URI → label mapping
        _uri_to_label = defaultdict(str)
        for s in g.subjects(RDFS.label, None):
            label = None
            for pred in [RDFS.label, SKOS.prefLabel, OBO.hasExactSynonym]:
                for lbl in g.objects(s, pred):
                    if lbl:
                        label = str(lbl)
                        break
                if label:
                    break
            if not label:
                label = str(s).split("/")[-1].replace("_", " ")
            _uri_to_label[str(s)] = label

        # Build label → URI mapping (normalized keys)
        _label_to_uri = {normalize(label): uri for uri, label in _uri_to_label.items()}

        _foodon_loaded = True
        logger.info(f"FoodOn ready: {len(_uri_to_label)} URIs, {len(_label_to_uri)} labels")
        return True

    except Exception as e:
        logger.error(f"Failed to load FoodOn ontology: {e}")
        return False


def search_in_foodon(english_name: str, threshold: int = 85) -> Optional[Tuple[str, str, int]]:
    """
    Поиск в FoodOn онтологии по английскому названию.

    Args:
        english_name: Название ингредиента на английском
        threshold: Порог fuzzy matching (по умолчанию 85%)

    Returns:
        Tuple(foodon_uri, foodon_label, similarity) или None если не найдено
    """
    if not _load_foodon_ontology():
        return None

    if not _label_to_uri:
        return None

    normalized_en = normalize(english_name)

    # Exact match first (быстрый путь)
    if normalized_en in _label_to_uri:
        uri = _label_to_uri[normalized_en]
        label = _uri_to_label.get(uri, english_name)
        logger.info(f"[FOODON EXACT] {english_name} → {uri}")
        return (uri, label, 100)

    # Fuzzy match
    match = process.extractOne(normalized_en, list(_label_to_uri.keys()), scorer=fuzz.token_set_ratio)

    if match and match[1] >= threshold:
        matched_label = match[0]
        uri = _label_to_uri[matched_label]
        label = _uri_to_label.get(uri, matched_label)
        similarity = match[1]
        logger.info(f"[FOODON FUZZY {similarity}%] {english_name} → {label} → {uri}")
        return (uri, label, similarity)

    logger.debug(f"[FOODON NOT FOUND] {english_name} (best: {match[1] if match else 0}%)")
    return None


def translate_to_english(russian_text: str) -> Optional[str]:
    """
    Перевод с русского на английский.
    Приоритет: LOCAL_TRANSLATIONS → argostranslate → mymemory
    """
    if not _translation_available:
        logger.warning("Translation not available")
        return None

    # 1. Локальный словарь (мгновенно, 589 записей)
    local_result = translate_local(russian_text)
    if local_result:
        logger.debug(f"[TRANSLATE LOCAL] {russian_text} → {local_result}")
        return local_result

    # 2. API (argostranslate offline → mymemory fallback)
    api_result = translate_with_api(russian_text)
    if api_result:
        logger.debug(f"[TRANSLATE API] {russian_text} → {api_result}")
        return api_result

    return None


def lookup_foodon_uri(russian_name: str, threshold: int = 85) -> Tuple[str, Optional[str], Optional[str], int]:
    """
    ГЛАВНАЯ ФУНКЦИЯ: Полный поиск FoodOn URI для русского ингредиента.

    Цепочка:
    1. Переводим RU → EN
    2. Ищем в FoodOn онтологии
    3. Возвращаем результат

    Args:
        russian_name: Название ингредиента на русском
        threshold: Порог fuzzy matching

    Returns:
        Tuple(foodon_uri, foodon_label, english_translation, similarity)
        - foodon_uri: URI или "не найдено"
        - foodon_label: Английский label из онтологии
        - english_translation: Перевод на английский
        - similarity: Процент совпадения (0-100)
    """
    # Step 1: Translate to English
    english = translate_to_english(russian_name)

    if not english:
        logger.warning(f"[LOOKUP] Could not translate '{russian_name}'")
        return ("не найдено", None, None, 0)

    # Step 2: Search in FoodOn
    result = search_in_foodon(english, threshold)

    if result:
        uri, label, similarity = result
        logger.info(f"[LOOKUP OK] {russian_name} → {english} → {label} ({similarity}%)")
        return (uri, label, english, similarity)

    logger.info(f"[LOOKUP MISS] {russian_name} → {english} → not in FoodOn")
    return ("не найдено", None, english, 0)


def get_stats() -> Dict:
    """Статистика модуля."""
    return {
        "translation_available": _translation_available,
        "local_translations_count": len(LOCAL_TRANSLATIONS),
        "foodon_loaded": _foodon_loaded,
        "foodon_uris": len(_uri_to_label) if _foodon_loaded else 0,
        "foodon_labels": len(_label_to_uri) if _foodon_loaded else 0,
        "owl_path": str(FOODON_OWL_PATH),
        "owl_exists": FOODON_OWL_PATH.exists()
    }


# Preload check (не загружаем онтологию, только проверяем наличие)
if FOODON_OWL_PATH.exists():
    logger.info(f"FoodOn ontology available at {FOODON_OWL_PATH}")
else:
    logger.warning(f"FoodOn ontology NOT FOUND at {FOODON_OWL_PATH}")
