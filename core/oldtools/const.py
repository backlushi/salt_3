# const.py
APPROXIMATE_UNITS = {
         "головка чеснока": {"quantity_grams": 36.0, "is_spice": False},
         "зубчик чеснока": {"quantity_grams": 5.0, "is_spice": False},
         "яйцо": {"quantity_grams": 50.0, "is_spice": False},  # Из твоего JSON
         "яйцо_белок": {"quantity_grams": 23.0, "is_spice": False},
         "яйцо_желток": {"quantity_grams": 20.0, "is_spice": False},
         "луковица": {"quantity_grams": 75.0, "is_spice": False},  # Из твоего JSON
         "огурец": {"quantity_grams": 100.0, "is_spice": False},
         "помидор": {"quantity_grams": 100.0, "is_spice": False},
         "морковь": {"quantity_grams": 75.0, "is_spice": False},
         "картофель": {"quantity_grams": 100.0, "is_spice": False},
         "капуста": {"quantity_grams": 1500.0, "is_spice": False},
         "пучок укропа": {"quantity_grams": 20.0, "is_spice": True},
         "пучок петрушки": {"quantity_grams": 20.0, "is_spice": True},
         "щепотка соли": {"quantity_grams": 7.0, "is_spice": True},  # Из таблицы
         "щепотка перца": {"quantity_grams": 0.3, "is_spice": True},
}

UNIT_CONVERSIONS = {
         "tsp": 5.0,  # Чайная ложка
         "tbsp": 15.0,  # Столовая ложка
         "cup": 240.0,  # Стакан
         "кг": 1000.0,
         "г": 1.0,
         "мл": 1.0,
         "л": 1000.0,
         "ст.л.": 15.0,
         "ч.л.": 5.0,
         "щепотка": 0.3,
         "стакан": 240.0,
         "шт": 100.0
     }

INGREDIENT_CONVERSIONS = {
         "мука_пшеничная": {"cup": 120.0, "tbsp": 7.8, "tsp": 2.6},
         "сахар": {"cup": 200.0, "tbsp": 12.6, "tsp": 4.2},
         "соль": {"cup": 320.0, "tbsp": 30.0, "tsp": 10.0},  # Из таблицы
         "гречка": {"cup": 210.0, "tbsp": 13.0, "tsp": 4.0},
         "овсяные_хлопья": {"cup": 100.0, "tbsp": 6.4, "tsp": 2.1},
         "рис_сухой": {"cup": 178.0, "tbsp": 11.1, "tsp": 3.7},
         "вода": {"cup": 250.0, "tbsp": 18.0, "tsp": 5.0},
         "молоко": {"cup": 245.0, "tbsp": 15.0, "tsp": 5.0},
         "масло_растительное": {"cup": 218.0, "tbsp": 10.0, "tsp": 4.0},  # Из таблицы
         "сливки": {"cup": 245.0, "tbsp": 14.2, "tsp": 4.7},
         "уксус": {"cup": 240.0, "tbsp": 15.0, "tsp": 5.0},
         "сода": {"tbsp": 20.0, "tsp": 7.0},  # Из таблицы
         "какао_порошок": {"tbsp": 25.0, "tsp": 8.0},
         "разрыхлитель": {"tbsp": 10.0, "tsp": 4.0},
         "сухие_дрожжи": {"tbsp": 10.0, "tsp": 3.5},
         "свежие_дрожжи": {"tbsp": 30.0, "tsp": 10.0},
         "сливочное_масло": {"tbsp": 25.0, "tsp": 10.0},
         "сметана": {"tbsp": 30.0, "tsp": 10.0},
         "майонез": {"tbsp": 20.0, "tsp": 10.0},
         "арахис_очищенный": {"cup": 175.0, "tbsp": 25.0, "tsp": 8.0},
         "варенье": {"cup": 330.0, "tbsp": 50.0, "tsp": 17.0}
     }