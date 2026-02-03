"""
FoodOn Lookup Module - ГИБРИДНЫЙ подход.

Цепочка поиска URI:
1. Кэш (ingredient_uris в DB) - мгновенно
2. LOCAL_TRANSLATIONS → поиск в FoodOn онтологии (lazy load)
3. Если не найден → CUSTOM_URI

БЕЗ зависимости от mapping_recipe_improved.py (убран argostranslate/MyMemory API).
FoodOn онтология загружается из локального файла ontologies/foodon.owl.

Используется в product_repo.py при добавлении продуктов в инвентарь.
"""
import logging
import re
import hashlib
from pathlib import Path
from typing import Optional, Tuple, Dict
from collections import defaultdict
from fuzzywuzzy import process, fuzz

logger = logging.getLogger(__name__)

# Paths
PROJECT_ROOT = Path(__file__).parent.parent.parent  # Saltv1
FOODON_OWL_PATH = PROJECT_ROOT / "ontologies" / "foodon.owl"

# Fallback path (корень attemp)
if not FOODON_OWL_PATH.exists():
    FOODON_OWL_PATH = PROJECT_ROOT.parent / "ontologies" / "foodon.owl"

# Singleton для онтологии (lazy loading)
_foodon_loaded = False
_uri_to_label: Dict[str, str] = {}
_label_to_uri: Dict[str, str] = {}


# ============================================================================
# ВСТРОЕННЫЕ ПЕРЕВОДЫ (топ-150 ингредиентов)
# Заменяет mapping_recipe_improved.py - без внешних API
# ============================================================================
LOCAL_TRANSLATIONS = {
    # Молочные продукты
    "молоко": "milk",
    "молоко 1": "milk",
    "молоко 3.2": "milk",
    "сливки": "cream",
    "сметана": "sour cream",
    "кефир": "kefir",
    "йогурт": "yogurt",
    "творог": "cottage cheese",
    "сыр": "cheese",
    "сыр твёрдый": "hard cheese",
    "сыр плавленый": "processed cheese",
    "масло сливочное": "butter",
    "масло": "oil",
    "масло растительное": "vegetable oil",
    "масло оливковое": "olive oil",
    "масло подсолнечное": "sunflower oil",

    # Яйца
    "яйцо": "egg",
    "яйца": "eggs",
    "яйцо куриное": "chicken egg",
    "яйцо куриное столовое": "chicken egg",
    "желток": "egg yolk",
    "белок": "egg white",

    # Мясо
    "мясо": "meat",
    "говядина": "beef",
    "свинина": "pork",
    "курица": "chicken",
    "куриное филе": "chicken fillet",
    "куриная грудка": "chicken breast",
    "куриное бедро": "chicken thigh",
    "индейка": "turkey",
    "баранина": "lamb",
    "фарш": "ground meat",
    "фарш говяжий": "ground beef",
    "фарш свиной": "ground pork",
    "колбаса": "sausage",
    "сосиски": "sausages",
    "ветчина": "ham",
    "бекон": "bacon",

    # Рыба и морепродукты
    "рыба": "fish",
    "лосось": "salmon",
    "сёмга": "salmon",
    "треска": "cod",
    "тунец": "tuna",
    "сельдь": "herring",
    "скумбрия": "mackerel",
    "форель": "trout",
    "креветки": "shrimp",
    "кальмар": "squid",
    "мидии": "mussels",

    # Овощи
    "картофель": "potato",
    "картошка": "potato",
    "морковь": "carrot",
    "лук": "onion",
    "лук репчатый": "onion",
    "лук зелёный": "green onion",
    "лук красный": "red onion",
    "чеснок": "garlic",
    "помидор": "tomato",
    "помидоры": "tomatoes",
    "томаты": "tomatoes",
    "огурец": "cucumber",
    "огурцы": "cucumbers",
    "перец": "pepper",
    "перец болгарский": "bell pepper",
    "перец сладкий": "sweet pepper",
    "капуста": "cabbage",
    "капуста белокочанная": "white cabbage",
    "брокколи": "broccoli",
    "цветная капуста": "cauliflower",
    "баклажан": "eggplant",
    "кабачок": "zucchini",
    "цуккини": "zucchini",
    "тыква": "pumpkin",
    "свёкла": "beet",
    "редис": "radish",
    "редька": "radish",
    "сельдерей": "celery",
    "авокадо": "avocado",

    # Зелень
    "зелень": "greens",
    "петрушка": "parsley",
    "укроп": "dill",
    "кинза": "cilantro",
    "базилик": "basil",
    "мята": "mint",
    "салат": "lettuce",
    "руккола": "arugula",
    "шпинат": "spinach",

    # Грибы
    "грибы": "mushrooms",
    "шампиньоны": "champignon mushrooms",
    "белые грибы": "porcini mushrooms",
    "лисички": "chanterelle mushrooms",

    # Фрукты и ягоды
    "яблоко": "apple",
    "яблоки": "apples",
    "банан": "banana",
    "апельсин": "orange",
    "лимон": "lemon",
    "лайм": "lime",
    "грейпфрут": "grapefruit",
    "мандарин": "tangerine",
    "виноград": "grape",
    "клубника": "strawberry",
    "малина": "raspberry",
    "черника": "blueberry",
    "голубика": "blueberry",
    "смородина": "currant",
    "вишня": "cherry",
    "черешня": "sweet cherry",
    "персик": "peach",
    "абрикос": "apricot",
    "слива": "plum",
    "груша": "pear",
    "арбуз": "watermelon",
    "дыня": "melon",
    "ананас": "pineapple",
    "манго": "mango",
    "киви": "kiwi",
    "гранат": "pomegranate",
    "хурма": "persimmon",
    "изюм": "raisins",
    "курага": "dried apricots",
    "чернослив": "prunes",
    "финики": "dates",

    # Крупы и макароны
    "рис": "rice",
    "рис длиннозёрный": "long grain rice",
    "гречка": "buckwheat",
    "гречневая крупа": "buckwheat",
    "овсянка": "oatmeal",
    "овсяные хлопья": "oat flakes",
    "пшено": "millet",
    "перловка": "barley",
    "манка": "semolina",
    "кускус": "couscous",
    "булгур": "bulgur",
    "киноа": "quinoa",
    "макароны": "pasta",
    "спагетти": "spaghetti",
    "лапша": "noodles",
    "вермишель": "vermicelli",
    "пенне": "penne",
    "фузилли": "fusilli",

    # Хлеб и выпечка
    "хлеб": "bread",
    "хлеб белый": "white bread",
    "хлеб чёрный": "black bread",
    "хлеб ржаной": "rye bread",
    "батон": "baguette",
    "булочка": "bun",
    "лаваш": "lavash",
    "тортилья": "tortilla",
    "сухари": "breadcrumbs",

    # Мука и выпечка
    "мука": "flour",
    "мука пшеничная": "wheat flour",
    "мука ржаная": "rye flour",
    "мука кукурузная": "corn flour",
    "крахмал": "starch",
    "крахмал картофельный": "potato starch",
    "крахмал кукурузный": "corn starch",
    "дрожжи": "yeast",
    "дрожжи сухие": "dry yeast",
    "разрыхлитель": "baking powder",
    "сода": "baking soda",

    # Специи и приправы
    "соль": "salt",
    "соль морская": "sea salt",
    "сахар": "sugar",
    "сахар коричневый": "brown sugar",
    "сахарная пудра": "powdered sugar",
    "перец чёрный": "black pepper",
    "перец чёрный молотый": "ground black pepper",
    "перец красный": "red pepper",
    "перец красный молотый": "ground red pepper",
    "паприка": "paprika",
    "корица": "cinnamon",
    "имбирь": "ginger",
    "куркума": "turmeric",
    "кориандр": "coriander",
    "тмин": "caraway",
    "зира": "cumin",
    "карри": "curry",
    "орегано": "oregano",
    "розмарин": "rosemary",
    "тимьян": "thyme",
    "чабрец": "thyme",
    "лавровый лист": "bay leaf",
    "гвоздика": "cloves",
    "мускатный орех": "nutmeg",
    "ваниль": "vanilla",
    "ванилин": "vanillin",

    # Соусы и заправки
    "горчица": "mustard",
    "майонез": "mayonnaise",
    "кетчуп": "ketchup",
    "соевый соус": "soy sauce",
    "уксус": "vinegar",
    "уксус яблочный": "apple cider vinegar",
    "уксус бальзамический": "balsamic vinegar",
    "томатная паста": "tomato paste",
    "аджика": "adjika",
    "хрен": "horseradish",
    "васаби": "wasabi",

    # Бобовые
    "фасоль": "beans",
    "фасоль белая": "white beans",
    "фасоль красная": "red beans",
    "горох": "peas",
    "чечевица": "lentils",
    "нут": "chickpeas",

    # Орехи и семена
    "орехи": "nuts",
    "грецкий орех": "walnut",
    "миндаль": "almond",
    "арахис": "peanut",
    "кешью": "cashew",
    "фундук": "hazelnut",
    "фисташки": "pistachios",
    "кедровые орехи": "pine nuts",
    "семечки подсолнуха": "sunflower seeds",
    "семена кунжута": "sesame seeds",
    "кунжут": "sesame",
    "семена льна": "flax seeds",
    "семена чиа": "chia seeds",

    # Сладости
    "шоколад": "chocolate",
    "шоколад тёмный": "dark chocolate",
    "шоколад молочный": "milk chocolate",
    "какао": "cocoa",
    "какао-порошок": "cocoa powder",
    "мёд": "honey",
    "варенье": "jam",
    "джем": "jam",
    "сгущёнка": "condensed milk",
    "сгущённое молоко": "condensed milk",
    "желатин": "gelatin",

    # Напитки
    "вода": "water",
    "чай": "tea",
    "кофе": "coffee",
    "сок": "juice",
    "сок апельсиновый": "orange juice",
    "сок яблочный": "apple juice",
    "молоко кокосовое": "coconut milk",
    "сливки кокосовые": "coconut cream",
    "вино": "wine",
    "вино белое": "white wine",
    "вино красное": "red wine",
    "пиво": "beer",
    "коньяк": "cognac",
    "ром": "rum",

    # Консервы
    "консервированные помидоры": "canned tomatoes",
    "консервированная кукуруза": "canned corn",
    "консервированный горошек": "canned peas",
    "оливки": "olives",
    "маслины": "black olives",
    "каперсы": "capers",
    "анчоусы": "anchovies",
}


def normalize(text: str) -> str:
    """Нормализация текста: lowercase, remove punctuation, replace ё→е"""
    return re.sub(r'[^\w\s]', '', text.lower().replace("ё", "е")).strip()


def translate_local(russian_text: str) -> Optional[str]:
    """
    Перевод из локального словаря (мгновенно, без API).
    Поддерживает fuzzy matching для вариаций написания.
    """
    normalized = normalize(russian_text)

    # Точное совпадение
    if normalized in LOCAL_TRANSLATIONS:
        return LOCAL_TRANSLATIONS[normalized]

    # Fuzzy match в словаре (порог 85%)
    match = process.extractOne(normalized, list(LOCAL_TRANSLATIONS.keys()), scorer=fuzz.token_set_ratio)
    if match and match[1] >= 85:
        return LOCAL_TRANSLATIONS[match[0]]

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
        logger.debug(f"[FOODON EXACT] {english_name} → {uri}")
        return (uri, label, 100)

    # Fuzzy match
    match = process.extractOne(normalized_en, list(_label_to_uri.keys()), scorer=fuzz.token_set_ratio)

    if match and match[1] >= threshold:
        matched_label = match[0]
        uri = _label_to_uri[matched_label]
        label = _uri_to_label.get(uri, matched_label)
        similarity = match[1]
        logger.debug(f"[FOODON FUZZY {similarity}%] {english_name} → {label} → {uri}")
        return (uri, label, similarity)

    logger.debug(f"[FOODON NOT FOUND] {english_name} (best: {match[1] if match else 0}%)")
    return None


def generate_custom_uri(name: str) -> str:
    """Генерация CUSTOM_URI для неизвестных ингредиентов"""
    normalized = normalize(name)
    hash_hex = hashlib.md5(normalized.encode('utf-8')).hexdigest()[:12].upper()
    return f"CUSTOM_{hash_hex}"


def lookup_foodon_uri(russian_name: str, threshold: int = 85) -> Tuple[str, Optional[str], Optional[str], int]:
    """
    ГЛАВНАЯ ФУНКЦИЯ: Гибридный поиск FoodOn URI для русского ингредиента.

    Цепочка:
    1. Переводим RU → EN (локальный словарь)
    2. Ищем в FoodOn онтологии
    3. Если не найден → генерируем CUSTOM_URI

    Args:
        russian_name: Название ингредиента на русском
        threshold: Порог fuzzy matching

    Returns:
        Tuple(foodon_uri, foodon_label, english_translation, similarity)
        - foodon_uri: FoodOn URI или CUSTOM_*
        - foodon_label: Английский label из онтологии
        - english_translation: Перевод на английский
        - similarity: Процент совпадения (0-100)
    """
    # Step 1: Translate to English (локальный словарь)
    english = translate_local(russian_name)

    if not english:
        # Не нашли перевод - сразу CUSTOM_URI
        custom_uri = generate_custom_uri(russian_name)
        logger.info(f"[CUSTOM URI - NO TRANSLATION] {russian_name} → {custom_uri}")
        return (custom_uri, None, None, 0)

    # Step 2: Search in FoodOn
    result = search_in_foodon(english, threshold)

    if result:
        uri, label, similarity = result
        logger.info(f"[FOODON OK] {russian_name} → {english} → {label} ({similarity}%)")
        return (uri, label, english, similarity)

    # Step 3: Не найден в FoodOn → CUSTOM_URI
    custom_uri = generate_custom_uri(russian_name)
    logger.info(f"[CUSTOM URI - NOT IN FOODON] {russian_name} → {english} → {custom_uri}")
    return (custom_uri, None, english, 0)


def get_stats() -> Dict:
    """Статистика модуля."""
    return {
        "translation_available": True,
        "local_translations_count": len(LOCAL_TRANSLATIONS),
        "foodon_loaded": _foodon_loaded,
        "foodon_uris": len(_uri_to_label) if _foodon_loaded else 0,
        "foodon_labels": len(_label_to_uri) if _foodon_loaded else 0,
        "owl_path": str(FOODON_OWL_PATH),
        "owl_exists": FOODON_OWL_PATH.exists()
    }


# Startup check (не загружаем онтологию, только проверяем наличие)
if FOODON_OWL_PATH.exists():
    logger.info(f"FoodOn ontology available at {FOODON_OWL_PATH}")
else:
    logger.warning(f"FoodOn ontology NOT FOUND at {FOODON_OWL_PATH}")

logger.info(f"FoodOn Lookup Module initialized (HYBRID mode)")
logger.info(f"Local translations: {len(LOCAL_TRANSLATIONS)} entries")
