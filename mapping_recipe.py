import json
import re
from rdflib import Graph, URIRef, RDFS, Namespace
from rdflib.namespace import SKOS
from collections import defaultdict
import sqlite3
from deep_translator import GoogleTranslator
from fuzzywuzzy import process, fuzz  # ← Вот это было пропущено!
import time  # Для задержки, чтобы не банили
from uuid import uuid4

DB_PATH = "kitchen.db"
FOODON_OWL = "ontologies/foodon.owl"
OBO = Namespace("http://www.geneontology.org/formats/oboInOwl#")

def normalize(text: str) -> str:
    return re.sub(r'[^\w\s]', '', text.lower().replace("ё", "е")).strip()

def get_best_label(graph: Graph, uri: URIRef) -> str:
    for predicate in [RDFS.label, SKOS.prefLabel, OBO.hasExactSynonym]:
        for label in graph.objects(uri, predicate):
            if label:
                return str(label)
    return uri.split("/")[-1].replace("_", " ")

# Два отдельных транслятора: ru→en и en→ru
translator_ru_to_en = GoogleTranslator(source='ru', target='en')
translator_en_to_ru = GoogleTranslator(source='en', target='ru')

print("Loading FoodOn OWL...")
g = Graph()
g.parse(FOODON_OWL, format="xml")
print(f"Тройка загружено: {len(g)}")

uri_to_label = defaultdict(str)
for s in g.subjects(RDFS.label, None):
    uri_to_label[str(s)] = get_best_label(g, s)

print(f"Загружено меток: {len(uri_to_label)}")

conn = sqlite3.connect(DB_PATH)
cursor = conn.cursor()

# Получаем все без URI
cursor.execute("SELECT DISTINCT normalized_name FROM ingredient_uris WHERE foodon_uri = 'не найдено'")
unique_ings = [row[0] for row in cursor.fetchall() if row[0]]
print(f"Найдено уникальных без URI: {len(unique_ings)}")

# Переводим на английский с обработкой ошибок и задержкой
translations = {}
print("Перевод на английский...")
for i, ing in enumerate(unique_ings, 1):
    try:
        en_text = translator_ru_to_en.translate(ing)
        translations[ing] = normalize(en_text)
    except Exception as e:
        print(f"Ошибка перевода '{ing}': {e}")
        translations[ing] = ing  # fallback на оригинал
    time.sleep(1.2)  # Задержка против бана Google

# Маппинг label → uri (нормализованный ключ)
label_to_uri = {normalize(label): uri for uri, label in uri_to_label.items()}

print("Маппинг...")
updated_count = 0
for ing in unique_ings:
    en_ing = translations.get(ing, ing)
    match = process.extractOne(en_ing, list(label_to_uri.keys()), scorer=fuzz.token_set_ratio)

    if match and match[1] >= 85:
        matched_label = match[0]
        uri = label_to_uri[matched_label]
        label = uri_to_label[uri]
        try:
            label_ru = translator_en_to_ru.translate(label)
        except Exception:
            label_ru = label  # fallback
        cursor.execute("""
            UPDATE ingredient_uris 
            SET foodon_uri = ?, foodon_label = ?, foodon_label_ru = ?
            WHERE normalized_name = ?
        """, (uri, label, label_ru, ing))
        updated_count += cursor.rowcount
        print(f"Обновлено FoodOn для '{ing}': {uri}")

    else:          # ← Импорт можно вынести наверх файла
        custom_uri = f"CUSTOM_{uuid4().hex[:12].upper()}"
        cursor.execute("""
            UPDATE ingredient_uris 
            SET foodon_uri = ?, foodon_label = ?, foodon_label_ru = ?
            WHERE normalized_name = ?
        """, (custom_uri, ing, ing, ing))
        updated_count += cursor.rowcount
        print(f"Добавлен CUSTOM_URI для '{ing}': {custom_uri}")

conn.commit()
conn.close()
print(f"Mapping complete! Обновлено записей: {updated_count}")