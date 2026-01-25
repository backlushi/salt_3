#!/usr/bin/env python3
"""
Improved FoodOn mapping with:
- LOCAL translations dictionary (no API calls for common ingredients)
- Translation caching (JSON file)
- Retry logic with exponential backoff
- Resume capability after errors
- Configurable delay
"""
import json
import re
from rdflib import Graph, URIRef, RDFS, Namespace
from rdflib.namespace import SKOS
from collections import defaultdict
import sqlite3
from fuzzywuzzy import process, fuzz
import time
from uuid import uuid4
from pathlib import Path
import sys

# Configuration
DB_PATH = "kitchen.db"
FOODON_OWL = "ontologies/foodon.owl"
TRANSLATION_CACHE_PATH = "translation_cache.json"
OBO = Namespace("http://www.geneontology.org/formats/oboInOwl#")

# Параметры retry
MAX_RETRIES = 3  # 3 попытки
BASE_DELAY = 1.0  # 1 секунда между запросами
RETRY_DELAY = 3.0  # 3 секунды после ошибки

# Translation mode: 'argos' (offline), 'mymemory' (online), or 'local_only'
TRANSLATION_MODE = 'argos'  # Use offline argostranslate

# Initialize argostranslate (lazy loading)
_argos_translator = None

def get_argos_translator():
    """Lazy load argostranslate to avoid slow startup if not needed."""
    global _argos_translator
    if _argos_translator is None:
        try:
            import argostranslate.translate
            _argos_translator = argostranslate.translate
            print("   Argostranslate initialized (offline mode)")
        except ImportError:
            print("   WARNING: argostranslate not installed, falling back to MyMemory API")
            return None
    return _argos_translator

# ============================================================================
# LOCAL TRANSLATIONS DICTIONARY (~200 common Russian ingredients)
# This eliminates need for Google Translate API for most ingredients
# ============================================================================
LOCAL_TRANSLATIONS = {
    # Молочные продукты
    "молоко": "milk",
    "молоко 1": "milk 1 percent",
    "молоко 3.2": "milk 3.2 percent",
    "сливки": "cream",
    "сметана": "sour cream",
    "кефир": "kefir",
    "йогурт": "yogurt",
    "творог": "cottage cheese",
    "сыр": "cheese",
    "сыр твёрдый": "hard cheese",
    "сыр плавленый": "processed cheese",
    "масло сливочный": "butter",
    "масло сливочное": "butter",
    "масло": "oil",
    "масло растительный": "vegetable oil",
    "масло растительное": "vegetable oil",
    "масло оливковый": "olive oil",
    "масло оливковое": "olive oil",
    "масло подсолнечный": "sunflower oil",
    "масло подсолнечное": "sunflower oil",

    # Яйца
    "яйцо": "egg",
    "яйца": "eggs",
    "яйцо куриный": "chicken egg",
    "яйцо куриное": "chicken egg",
    "яйцо варёный": "boiled egg",
    "яйцо варёное": "boiled egg",
    "желток": "egg yolk",
    "белок": "egg white",

    # Мясо
    "мясо": "meat",
    "говядина": "beef",
    "свинина": "pork",
    "курица": "chicken",
    "куриный филе": "chicken fillet",
    "куриное филе": "chicken fillet",
    "куриный грудка": "chicken breast",
    "куриная грудка": "chicken breast",
    "куриный бедро": "chicken thigh",
    "индейка": "turkey",
    "баранина": "lamb",
    "фарш": "minced meat",
    "фарш говяжий": "beef mince",
    "фарш свиной": "pork mince",
    "бекон": "bacon",
    "ветчина": "ham",
    "колбаса": "sausage",
    "сосиска": "frankfurter",

    # Рыба и морепродукты
    "рыба": "fish",
    "лосось": "salmon",
    "сёмга": "salmon",
    "форель": "trout",
    "треска": "cod",
    "тунец": "tuna",
    "сельдь": "herring",
    "скумбрия": "mackerel",
    "креветка": "shrimp",
    "креветки": "shrimp",
    "кальмар": "squid",
    "мидия": "mussel",

    # Овощи
    "картофель": "potato",
    "картошка": "potato",
    "морковь": "carrot",
    "лук": "onion",
    "лук репчатый": "onion",
    "лук зелёный": "green onion",
    "лук зеленый": "green onion",
    "чеснок": "garlic",
    "помидор": "tomato",
    "помидоры": "tomatoes",
    "томат": "tomato",
    "огурец": "cucumber",
    "огурец свежий": "fresh cucumber",
    "огурцы": "cucumbers",
    "перец": "pepper",
    "перец болгарский": "bell pepper",
    "перец сладкий": "sweet pepper",
    "перец острый": "hot pepper",
    "перец чили": "chili pepper",
    "капуста": "cabbage",
    "капуста белокочанный": "white cabbage",
    "капуста белокочанная": "white cabbage",
    "капуста молодой": "young cabbage",
    "капуста молодая": "young cabbage",
    "капуста цветной": "cauliflower",
    "капуста цветная": "cauliflower",
    "брокколи": "broccoli",
    "баклажан": "eggplant",
    "кабачок": "zucchini",
    "тыква": "pumpkin",
    "свёкла": "beetroot",
    "свекла": "beetroot",
    "редис": "radish",
    "сельдерей": "celery",
    "шпинат": "spinach",
    "салат": "lettuce",
    "руккола": "arugula",
    "горошек": "peas",
    "горох": "peas",
    "фасоль": "beans",
    "фасоль красный консервированный": "canned red beans",
    "фасоль красная консервированная": "canned red beans",
    "кукуруза": "corn",
    "кукуруза консервированный": "canned corn",
    "кукуруза консервированная": "canned corn",
    "грибы": "mushrooms",
    "шампиньоны": "champignons",

    # Фрукты и ягоды
    "яблоко": "apple",
    "груша": "pear",
    "банан": "banana",
    "апельсин": "orange",
    "лимон": "lemon",
    "лайм": "lime",
    "грейпфрут": "grapefruit",
    "мандарин": "tangerine",
    "виноград": "grapes",
    "клубника": "strawberry",
    "малина": "raspberry",
    "черника": "blueberry",
    "смородина": "currant",
    "вишня": "cherry",
    "слива": "plum",
    "персик": "peach",
    "абрикос": "apricot",
    "арбуз": "watermelon",
    "дыня": "melon",
    "ананас": "pineapple",
    "манго": "mango",
    "киви": "kiwi",
    "авокадо": "avocado",
    "клюква": "cranberry",

    # Зелень и специи
    "укроп": "dill",
    "петрушка": "parsley",
    "кинза": "cilantro",
    "базилик": "basil",
    "мята": "mint",
    "лист мятый": "mint leaf",
    "розмарин": "rosemary",
    "тимьян": "thyme",
    "орегано": "oregano",
    "лавровый лист": "bay leaf",
    "корица": "cinnamon",
    "имбирь": "ginger",
    "куркума": "turmeric",
    "паприка": "paprika",
    "кориандр": "coriander",
    "тмин": "caraway",
    "гвоздика": "cloves",
    "мускатный орех": "nutmeg",
    "ваниль": "vanilla",
    "ванилин": "vanillin",

    # Крупы и макароны
    "рис": "rice",
    "гречка": "buckwheat",
    "овсянка": "oatmeal",
    "овсяный хлопья": "oat flakes",
    "овсяные хлопья": "oat flakes",
    "манка": "semolina",
    "пшено": "millet",
    "перловка": "pearl barley",
    "кускус": "couscous",
    "булгур": "bulgur",
    "макароны": "pasta",
    "спагетти": "spaghetti",
    "лапша": "noodles",

    # Мука и выпечка
    "мука": "flour",
    "мука пшеничный": "wheat flour",
    "мука пшеничная": "wheat flour",
    "крахмал": "starch",
    "дрожжи": "yeast",
    "разрыхлитель": "baking powder",
    "сода": "baking soda",
    "хлеб": "bread",
    "батон": "baguette",
    "булка": "bun",
    "сухари": "breadcrumbs",

    # Сладости
    "сахар": "sugar",
    "сахарный песок": "granulated sugar",
    "сахарная пудра": "powdered sugar",
    "мёд": "honey",
    "мед": "honey",
    "варенье": "jam",
    "джем": "jam",
    "джема": "jam",
    "шоколад": "chocolate",
    "какао": "cocoa",
    "какаопорошок": "cocoa powder",
    "какао порошок": "cocoa powder",

    # Орехи и семена
    "орех": "nut",
    "грецкий орех": "walnut",
    "миндаль": "almond",
    "фундук": "hazelnut",
    "арахис": "peanut",
    "арахисовый паста": "peanut butter",
    "арахисовая паста": "peanut butter",
    "кешью": "cashew",
    "фисташки": "pistachios",
    "кедровый орех": "pine nut",
    "семечки": "seeds",
    "семя подсолнечника": "sunflower seeds",
    "семя тыквы": "pumpkin seeds",
    "семя кунжута": "sesame seeds",
    "кунжут": "sesame",
    "семя льна": "flax seeds",
    "семя чиа": "chia seeds",

    # Соусы и приправы
    "соль": "salt",
    "перец чёрный": "black pepper",
    "перец черный": "black pepper",
    "майонез": "mayonnaise",
    "кетчуп": "ketchup",
    "горчица": "mustard",
    "соевый соус": "soy sauce",
    "уксус": "vinegar",
    "томатный паста": "tomato paste",
    "томатная паста": "tomato paste",
    "томатный соус": "tomato sauce",
    "сливочный соус": "cream sauce",

    # Напитки
    "вода": "water",
    "вода газировать": "sparkling water",
    "вода газированная": "sparkling water",
    "чай": "tea",
    "кофе": "coffee",
    "сок": "juice",
    "вино": "wine",
    "пиво": "beer",
    "водка": "vodka",
    "коньяк": "cognac",
    "ром": "rum",
    "джин": "gin",
    "джина": "gin",
    "тоник": "tonic",
    "лёд": "ice",
    "лед": "ice",

    # Консервы и прочее
    "консервы": "canned food",
    "тушёнка": "canned stew",
    "шпроты": "sprats",
    "оливки": "olives",
    "маслины": "black olives",
    "каперсы": "capers",
    "желатин": "gelatin",
    "агар": "agar",

    # ============================================================================
    # ДОПОЛНИТЕЛЬНЫЕ ПРОДУКТЫ (из Fallback логов)
    # ============================================================================

    # Соусы и приправы (расширенные)
    "соус цезарь": "caesar sauce",
    "соус терияки": "teriyaki sauce",
    "соус барбекю": "bbq sauce",
    "соус тартар": "tartar sauce",
    "соус песто": "pesto sauce",
    "соус сырный": "cheese sauce",
    "карри": "curry",
    "хмели сунели": "khmeli suneli",
    "приправа": "seasoning",
    "специя": "spice",
    "зелень": "greens",
    "зелень свежий": "fresh greens",

    # Выпечка и тесто
    "печенье": "cookies",
    "печение песочный": "shortbread cookies",
    "печенье песочное": "shortbread cookies",
    "лаваш": "lavash",
    "лаваш тонкий": "thin lavash",
    "лаваш армянский": "armenian lavash",
    "тесто": "dough",
    "тесто слоёный": "puff pastry",
    "тесто слоёное": "puff pastry",
    "тесто дрожжевой": "yeast dough",
    "тесто дрожжевое": "yeast dough",
    "тесто песочный": "shortcrust pastry",
    "тесто фило": "phyllo dough",
    "корж": "cake layer",

    # Молочные (расширенные)
    "сливка 33": "cream 33 percent",
    "сливки 33": "cream 33 percent",
    "сливки 20": "cream 20 percent",
    "сливки 10": "cream 10 percent",
    "молоко сгущённый": "condensed milk",
    "молоко сгущённое": "condensed milk",
    "молоко сгустить варёный": "boiled condensed milk",
    "молоко топлёный": "baked milk",
    "молоко топлёное": "baked milk",
    "молоко 25": "milk 2.5 percent",
    "ряженка": "ryazhenka",
    "простокваша": "soured milk",
    "сыр пармезан": "parmesan cheese",
    "сыр моцарелла": "mozzarella cheese",
    "сыр фета": "feta cheese",
    "сыр рикотта": "ricotta cheese",
    "сыр маскарпоне": "mascarpone cheese",
    "сыр сулугуни": "suluguni cheese",
    "сыр адыгейский": "adyghe cheese",
    "сыр полутвёрдый": "semi-hard cheese",
    "сыр творожный": "cream cheese",

    # Крупы (расширенные)
    "манка": "semolina",
    "манный крупа": "semolina",
    "манная крупа": "semolina",
    "крупа гречневый": "buckwheat groats",
    "крупа рисовый": "rice groats",
    "крупа пшённый": "millet groats",
    "крупа перловый": "pearl barley",
    "крупа ячневый": "barley groats",
    "крупа кукурузный": "corn grits",
    "киноа": "quinoa",
    "чечевица": "lentils",
    "нут": "chickpeas",

    # Мороженое и десерты
    "мороженое": "ice cream",
    "мороженое пломбир": "plombir ice cream",
    "мороженое ванильный": "vanilla ice cream",
    "мороженое шоколадный": "chocolate ice cream",
    "сироп": "syrup",
    "ягодный сироп": "berry syrup",
    "сироп кленовый": "maple syrup",
    "сироп шоколадный": "chocolate syrup",
    "взбитый сливки": "whipped cream",
    "взбитые сливки": "whipped cream",

    # Морепродукты (расширенные)
    "крабовый палочка": "crab sticks",
    "крабовые палочки": "crab sticks",
    "икра": "caviar",
    "икра красный": "red caviar",
    "икра красная": "red caviar",
    "икра чёрный": "black caviar",
    "осьминог": "octopus",
    "устрицы": "oysters",
    "морской коктейль": "seafood mix",
    "анчоусы": "anchovies",

    # Овощи (расширенные)
    "лист салат": "lettuce leaf",
    "лист салата": "lettuce leaf",
    "салат айсберг": "iceberg lettuce",
    "салат романо": "romaine lettuce",
    "капуста пекинский": "chinese cabbage",
    "капуста пекинская": "chinese cabbage",
    "капуста савойский": "savoy cabbage",
    "капуста краснокочанный": "red cabbage",
    "капуста квашеный": "sauerkraut",
    "капуста квашеная": "sauerkraut",
    "кукуруза молодой": "baby corn",
    "спаржа": "asparagus",
    "артишок": "artichoke",
    "цукини": "zucchini",
    "патиссон": "pattypan squash",
    "батат": "sweet potato",
    "топинамбур": "jerusalem artichoke",
    "пастернак": "parsnip",
    "репа": "turnip",
    "редька": "radish",
    "дайкон": "daikon",
    "фенхель": "fennel",
    "лук-порей": "leek",
    "шалот": "shallot",

    # Фрукты и ягоды (расширенные)
    "яблоко зелёный": "green apple",
    "яблоко зелёное": "green apple",
    "яблоко красный": "red apple",
    "груша конференция": "conference pear",
    "гранат": "pomegranate",
    "хурма": "persimmon",
    "инжир": "fig",
    "финики": "dates",
    "курага": "dried apricots",
    "изюм": "raisins",
    "чернослив": "prunes",
    "сухофрукты": "dried fruits",
    "цукаты": "candied fruits",
    "ежевика": "blackberry",
    "голубика": "blueberry",
    "крыжовник": "gooseberry",
    "облепиха": "sea buckthorn",
    "брусника": "lingonberry",
    "морошка": "cloudberry",
    "папайя": "papaya",
    "маракуйя": "passion fruit",
    "личи": "lychee",
    "кокос": "coconut",
    "кокосовый молоко": "coconut milk",
    "кокосовое молоко": "coconut milk",
    "кокосовый стружка": "coconut flakes",
    "кокосовая стружка": "coconut flakes",

    # Мясо (расширенные)
    "куриный окорочок": "chicken leg",
    "куриное крылышко": "chicken wing",
    "куриный фарш": "chicken mince",
    "свиной рёбрышко": "pork ribs",
    "свиные рёбрышки": "pork ribs",
    "свиной карбонад": "pork loin",
    "свиная шея": "pork neck",
    "говяжий вырезка": "beef tenderloin",
    "говяжья вырезка": "beef tenderloin",
    "говяжий стейк": "beef steak",
    "телятина": "veal",
    "кролик": "rabbit",
    "утка": "duck",
    "гусь": "goose",
    "перепел": "quail",
    "субпродукты": "offal",
    "печень": "liver",
    "печень куриный": "chicken liver",
    "сердце": "heart",
    "язык": "tongue",
    "почки": "kidneys",

    # Хлеб (расширенные)
    "хлеб белый": "white bread",
    "хлеб чёрный": "black bread",
    "хлеб ржаной": "rye bread",
    "хлеб бородинский": "borodinsky bread",
    "хлеб цельнозерновой": "whole grain bread",
    "багет": "baguette",
    "чиабатта": "ciabatta",
    "фокачча": "focaccia",
    "булочка": "bun",
    "круассан": "croissant",
    "тост": "toast",
    "гренки": "croutons",
    "панировочный сухарь": "breadcrumbs",
    "панировочные сухари": "breadcrumbs",

    # Напитки (расширенные)
    "сок апельсиновый": "orange juice",
    "сок яблочный": "apple juice",
    "сок томатный": "tomato juice",
    "сок гранатовый": "pomegranate juice",
    "морс": "mors",
    "компот": "compote",
    "квас": "kvass",
    "лимонад": "lemonade",
    "минеральный вода": "mineral water",
    "минеральная вода": "mineral water",
    "кокосовый вода": "coconut water",
    "кокосовая вода": "coconut water",
    "энергетик": "energy drink",
    "вермут": "vermouth",
    "ликёр": "liqueur",
    "виски": "whiskey",
    "текила": "tequila",
    "сидр": "cider",
    "шампанское": "champagne",
    "просекко": "prosecco",

    # Зелень и специи (расширенные)
    "лист лавровый": "bay leaf",
    "перец горошек": "peppercorns",
    "перец душистый": "allspice",
    "перец красный молотый": "ground red pepper",
    "чили хлопья": "chili flakes",
    "сушёный чеснок": "dried garlic",
    "сушёный лук": "dried onion",
    "сушёный укроп": "dried dill",
    "сушёная петрушка": "dried parsley",
    "прованский травы": "herbs de provence",
    "прованские травы": "herbs de provence",
    "итальянский травы": "italian herbs",
    "итальянские травы": "italian herbs",
    "шафран": "saffron",
    "кардамон": "cardamom",
    "бадьян": "star anise",
    "анис": "anise",
    "зира": "cumin",
    "сумах": "sumac",
    "пажитник": "fenugreek",
    "эстрагон": "tarragon",
    "шалфей": "sage",
    "майоран": "marjoram",
    "чабрец": "thyme",
    "душица": "oregano",
    "мелисса": "lemon balm",
    "лемонграсс": "lemongrass",

    # ============================================================================
    # ДОПОЛНИТЕЛЬНЫЕ ПРОДУКТЫ (из последних Fallback логов)
    # ============================================================================
    "кукурузный хлопья": "corn flakes",
    "кукурузные хлопья": "corn flakes",
    "хлопья кукурузный": "corn flakes",
    "рисовый хлопья": "rice flakes",
    "пшеничный хлопья": "wheat flakes",
    "мюсли": "muesli",
    "гранола": "granola",

    # Молочные дополнения
    "сливочный сыр": "cream cheese",
    "плавленый сыр": "processed cheese",
    "козий сыр": "goat cheese",
    "овечий сыр": "sheep cheese",
    "сыр с плесенью": "blue cheese",
    "дор блю": "dor blue cheese",
    "бри": "brie cheese",
    "камамбер": "camembert cheese",

    # Мясные дополнения
    "карбонат": "carbonade",
    "буженина": "baked ham",
    "пастрами": "pastrami",
    "прошутто": "prosciutto",
    "хамон": "jamon",
    "салями": "salami",
    "пепперони": "pepperoni",
    "чоризо": "chorizo",
    "сервелат": "cervelat",
    "докторский колбаса": "doctor sausage",
    "докторская колбаса": "doctor sausage",

    # Рыба дополнения
    "палтус": "halibut",
    "судак": "pike perch",
    "окунь": "perch",
    "карп": "carp",
    "щука": "pike",
    "сом": "catfish",
    "минтай": "pollock",
    "хек": "hake",
    "дорадо": "dorado",
    "сибас": "sea bass",
    "морской окунь": "sea bass",
    "рыбный филе": "fish fillet",
    "рыбное филе": "fish fillet",

    # Овощи дополнения
    "стручковый фасоль": "green beans",
    "стручковая фасоль": "green beans",
    "зелёный горошек": "green peas",
    "зеленый горошек": "green peas",
    "маш": "mung beans",
    "эдамаме": "edamame",
    "соя": "soy",
    "соевый бобы": "soybeans",
    "тофу": "tofu",
    "темпе": "tempeh",

    # Зелень дополнения
    "щавель": "sorrel",
    "крапива": "nettle",
    "черемша": "wild garlic",
    "зелёный лук": "green onion",
    "лук порей": "leek",
    "репчатый лук": "onion",

    # Грибы
    "белый гриб": "porcini mushroom",
    "белые грибы": "porcini mushrooms",
    "лисички": "chanterelles",
    "опята": "honey mushrooms",
    "маслята": "butter mushrooms",
    "вешенки": "oyster mushrooms",
    "шиитаке": "shiitake",
    "портобелло": "portobello",
    "трюфель": "truffle",

    # Соусы дополнения
    "бешамель": "bechamel",
    "голландез": "hollandaise",
    "тахини": "tahini",
    "хумус": "hummus",
    "гуакамоле": "guacamole",
    "сальса": "salsa",
    "аджика": "adjika",
    "ткемали": "tkemali",
    "наршараб": "narsharab",
    "васаби": "wasabi",
    "соус унаги": "unagi sauce",
    "соус ворчестер": "worcestershire sauce",
    "вустерширский соус": "worcestershire sauce",
    "табаско": "tabasco",
    "шрирача": "sriracha",
    "самбал": "sambal",

    # Выпечка дополнения
    "пирог": "pie",
    "пирожок": "pastry",
    "блин": "pancake",
    "блины": "pancakes",
    "оладьи": "fritters",
    "сырник": "cheese pancake",
    "сырники": "cheese pancakes",
    "запеканка": "casserole",
    "пудинг": "pudding",
    "суфле": "souffle",
    "безе": "meringue",
    "эклер": "eclair",
    "профитроли": "profiteroles",
    "тирамису": "tiramisu",
    "панакота": "panna cotta",
    "чизкейк": "cheesecake",
    "брауни": "brownie",
    "маффин": "muffin",
    "кекс": "cupcake",
    "бисквит": "sponge cake",
    "песочный тесто": "shortcrust pastry",
    "заварной крем": "custard cream",
    "сливочный крем": "buttercream",
    "глазурь": "icing",
    "помадка": "fondant",
    "марципан": "marzipan",
    "нуга": "nougat",
    "халва": "halva",
    "пахлава": "baklava",

    # Напитки дополнения
    "какао напиток": "cocoa drink",
    "горячий шоколад": "hot chocolate",
    "латте": "latte",
    "капучино": "cappuccino",
    "эспрессо": "espresso",
    "американо": "americano",
    "мокко": "mocha",
    "смузи": "smoothie",
    "милкшейк": "milkshake",
    "молочный коктейль": "milkshake",
    "фраппе": "frappe",
    "айс кофе": "iced coffee",
    "айс чай": "iced tea",
    "матча": "matcha",
    "ройбуш": "rooibos",
    "каркаде": "hibiscus tea",

    # Специи дополнения
    "смесь перцев": "mixed pepper",
    "чёрный перец молотый": "ground black pepper",
    "белый перец": "white pepper",
    "розовый перец": "pink pepper",
    "сычуаньский перец": "sichuan pepper",
    "кайенский перец": "cayenne pepper",
    "халапеньо": "jalapeno",
    "чипотле": "chipotle",
    "гарам масала": "garam masala",
    "карри порошок": "curry powder",
    "тандури": "tandoori",
    "рас эль ханут": "ras el hanout",
    "заатар": "za'atar",
    "дукка": "dukkah",
    "китайский пять специй": "chinese five spice",
}

# Fix Windows console encoding
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8', errors='ignore')

def normalize(text: str) -> str:
    """Нормализация текста для сравнения"""
    return re.sub(r'[^\w\s]', '', text.lower().replace("ё", "е")).strip()

def get_best_label(graph: Graph, uri: URIRef) -> str:
    """Получить лучший лейбл из онтологии"""
    for predicate in [RDFS.label, SKOS.prefLabel, OBO.hasExactSynonym]:
        for label in graph.objects(uri, predicate):
            if label:
                return str(label)
    return uri.split("/")[-1].replace("_", " ")

def load_translation_cache() -> dict:
    """Загрузить кэш переводов из файла"""
    cache_file = Path(TRANSLATION_CACHE_PATH)
    if cache_file.exists():
        try:
            with open(cache_file, 'r', encoding='utf-8') as f:
                cache = json.load(f)
            print(f"✅ Loaded {len(cache)} translations from cache")
            return cache
        except Exception as e:
            print(f"⚠️ Error loading cache: {e}")
    return {}

def save_translation_cache(cache: dict):
    """Сохранить кэш переводов в файл"""
    try:
        with open(TRANSLATION_CACHE_PATH, 'w', encoding='utf-8') as f:
            json.dump(cache, f, ensure_ascii=False, indent=2)
        print(f"💾 Saved {len(cache)} translations to cache")
    except Exception as e:
        print(f"⚠️ Error saving cache: {e}")

def translate_local(text: str):
    """Перевод через локальный словарь (без API). Returns str or None."""
    normalized = normalize(text)

    # 1. Exact match
    if normalized in LOCAL_TRANSLATIONS:
        return LOCAL_TRANSLATIONS[normalized]

    # 2. Fuzzy match в локальном словаре (порог 85%)
    match = process.extractOne(normalized, list(LOCAL_TRANSLATIONS.keys()), scorer=fuzz.token_set_ratio)
    if match and match[1] >= 85:
        return LOCAL_TRANSLATIONS[match[0]]

    return None  # Не найдено в локальном словаре


def translate_with_argos(text: str):
    """Translate using argostranslate (offline)."""
    translator = get_argos_translator()
    if translator is None:
        return None

    try:
        translated = translator.translate(text, 'ru', 'en')
        if translated and translated.lower() != text.lower():
            print(f"   [ARGOS] {text} → {translated}")
            return translated.lower()
        return None
    except Exception as e:
        print(f"   [ARGOS ERROR] {text}: {str(e)[:40]}")
        return None


def translate_with_mymemory(text: str, max_retries: int = MAX_RETRIES):
    """MyMemory translate - free, no key, stable (online fallback)."""
    import requests
    import urllib.parse

    encoded = urllib.parse.quote(text)
    url = f"https://api.mymemory.translated.net/get?q={encoded}&langpair=ru|en"

    for attempt in range(max_retries):
        try:
            print(f"   [MYMEMORY] {text}...", end=" ", flush=True)
            resp = requests.get(url, timeout=10)

            if resp.status_code == 200:
                data = resp.json()
                translated = data['responseData']['translatedText']

                if translated and translated.lower() != text.lower():
                    print(f"→ {translated}")
                    sys.stdout.flush()
                    time.sleep(BASE_DELAY)
                    return translated.lower()
                else:
                    print("(same text)")
                    return None
            else:
                print(f"HTTP {resp.status_code}")

        except Exception as e:
            print(f"ERROR: {str(e)[:40]}")
            if attempt < max_retries - 1:
                delay = RETRY_DELAY * (attempt + 1)
                print(f"   Retry in {delay}s...", flush=True)
                time.sleep(delay)

    print(f"   [MYMEMORY FAILED] '{text}'")
    return None


def translate_with_api(text: str, max_retries: int = MAX_RETRIES):
    """Universal translate function - uses configured TRANSLATION_MODE."""
    if TRANSLATION_MODE == 'local_only':
        return None
    elif TRANSLATION_MODE == 'argos':
        result = translate_with_argos(text)
        if result:
            return result
        # Fallback to mymemory if argos fails
        return translate_with_mymemory(text, max_retries)
    else:  # mymemory
        return translate_with_mymemory(text, max_retries)


def smart_translate(text: str, cache: dict) -> str:
    """
    Умный перевод с приоритетами:
    1. Локальный словарь (мгновенно)
    2. Кэш (мгновенно)
    3. MyMemory API (free, stable)
    4. Fallback на оригинал
    """
    normalized = normalize(text)

    # 1. Локальный словарь
    local_result = translate_local(text)
    if local_result:
        return local_result

    # 2. Кэш
    if normalized in cache:
        return cache[normalized]

    # 3. API (опционально)
    api_result = translate_with_api(text)
    if api_result:
        cache[normalized] = normalize(api_result)
        return normalize(api_result)

    # 4. Fallback - используем оригинал
    print(f"⚠️ No translation for '{text}', using original")
    return normalized

def main():
    print("=" * 80)
    print("FoodOn Mapping Tool (Improved with Offline Translation)")
    print("=" * 80)
    print(f"Local dictionary: {len(LOCAL_TRANSLATIONS)} entries")
    if TRANSLATION_MODE == 'argos':
        print(f"Translation: ARGOS (offline) with MyMemory fallback")
    elif TRANSLATION_MODE == 'mymemory':
        print(f"Translation: MyMemory API (online, delay={BASE_DELAY}s)")
    else:
        print(f"Translation: LOCAL_ONLY (no API calls)")

    # Загрузка кэша переводов
    translation_cache = load_translation_cache()

    # Загрузка FoodOn онтологии
    print("\n📚 Loading FoodOn OWL...")
    g = Graph()
    g.parse(FOODON_OWL, format="xml")
    print(f"✅ Loaded {len(g)} triples")

    # Построение маппинга URI → label
    uri_to_label = defaultdict(str)
    for s in g.subjects(RDFS.label, None):
        uri_to_label[str(s)] = get_best_label(g, s)
    print(f"✅ Loaded {len(uri_to_label)} labels")

    # Подключение к БД
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Получаем все ингредиенты без URI
    cursor.execute("SELECT DISTINCT normalized_name FROM ingredient_uris WHERE foodon_uri = 'не найдено'")
    unique_ings = [row[0] for row in cursor.fetchall() if row[0]]
    print(f"\n🔍 Found {len(unique_ings)} ingredients without FoodOn URI")

    if len(unique_ings) == 0:
        print("✅ All ingredients already have FoodOn URI!")
        conn.close()
        return

    # Переводим на английский (приоритет: локальный словарь → кэш → API)
    translations = {}
    local_hits = 0
    cache_hits = 0
    api_calls = 0

    print(f"\n🌐 Translating to English...")
    for i, ing in enumerate(unique_ings, 1):
        normalized_ing = normalize(ing)

        # 1. Локальный словарь (мгновенно)
        local_result = translate_local(ing)
        if local_result:
            translations[ing] = local_result
            local_hits += 1
            print(f"[{i}/{len(unique_ings)}] 📖 Local: {ing} → {local_result}")
            continue

        # 2. Кэш (мгновенно)
        if normalized_ing in translation_cache:
            translations[ing] = translation_cache[normalized_ing]
            cache_hits += 1
            print(f"[{i}/{len(unique_ings)}] 💾 Cached: {ing} → {translations[ing]}")
            continue

        # 3. API (медленно, с задержкой)
        api_result = translate_with_api(ing)
        if api_result:
            normalized_en = normalize(api_result)
            translations[ing] = normalized_en
            translation_cache[normalized_ing] = normalized_en
            api_calls += 1
            print(f"[{i}/{len(unique_ings)}] 🌐 API: {ing} → {normalized_en}")
            time.sleep(BASE_DELAY)

            # Сохраняем кэш каждые 10 API вызовов
            if api_calls % 10 == 0:
                save_translation_cache(translation_cache)
        else:
            # Fallback на оригинал
            translations[ing] = normalized_ing
            print(f"[{i}/{len(unique_ings)}] ⚠️ Fallback: {ing}")

    # Финальное сохранение кэша
    if api_calls > 0:
        save_translation_cache(translation_cache)

    print(f"\n📊 Translation stats: Local={local_hits}, Cache={cache_hits}, API={api_calls}")

    # Маппинг label → uri (нормализованный ключ)
    label_to_uri = {normalize(label): uri for uri, label in uri_to_label.items()}

    # Маппинг ингредиентов к FoodOn URI
    print(f"\n🔗 Mapping ingredients to FoodOn URIs...")
    updated_count = 0
    matched_count = 0
    custom_count = 0

    for i, ing in enumerate(unique_ings, 1):
        en_ing = translations.get(ing, ing)

        # Fuzzy matching с FoodOn labels
        match = process.extractOne(en_ing, list(label_to_uri.keys()), scorer=fuzz.token_set_ratio)

        if match and match[1] >= 85:
            # Match найден
            matched_label = match[0]
            uri = label_to_uri[matched_label]
            label = uri_to_label[uri]

            # Используем оригинальное название как label_ru (без API вызова)
            label_ru = ing

            cursor.execute("""
                UPDATE ingredient_uris
                SET foodon_uri = ?, foodon_label = ?, foodon_label_ru = ?
                WHERE normalized_name = ?
            """, (uri, label, label_ru, ing))

            updated_count += cursor.rowcount
            matched_count += 1
            print(f"[{i}/{len(unique_ings)}] ✅ Matched: {ing} → {label} ({match[1]}%)")

        else:
            # Match не найден - создаем CUSTOM_URI
            custom_uri = f"CUSTOM_{uuid4().hex[:12].upper()}"
            cursor.execute("""
                UPDATE ingredient_uris
                SET foodon_uri = ?, foodon_label = ?, foodon_label_ru = ?
                WHERE normalized_name = ?
            """, (custom_uri, ing, ing, ing))

            updated_count += cursor.rowcount
            custom_count += 1
            similarity = match[1] if match else 0
            print(f"[{i}/{len(unique_ings)}] 🆕 Custom URI: {ing} (best match: {similarity}%)")

    conn.commit()
    conn.close()

    # Статистика
    print("\n" + "=" * 80)
    print("📊 Mapping Results:")
    print(f"  Total processed: {len(unique_ings)}")
    print(f"  FoodOn matched: {matched_count} ({matched_count/len(unique_ings)*100:.1f}%)")
    print(f"  Custom URIs: {custom_count} ({custom_count/len(unique_ings)*100:.1f}%)")
    print(f"  DB records updated: {updated_count}")
    print(f"  Translation stats: Local={local_hits}, Cache={cache_hits}, API={api_calls}")
    print("=" * 80)
    print("✅ Mapping complete!")

if __name__ == '__main__':
    main()
