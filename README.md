# Соль на кухне

Indie-проект: приложение для учёта продуктов на кухне и подбора рецептов.

## Скачать

**[APK для Android](https://github.com/backlushi/salt_app/releases/download/v1.0.0/salt_app_v1.0.0.apk)**

## Что делает

- 455 рецептов с фото (до 30 минут готовки)
- Учёт продуктов — ручной и голосовой ввод
- Подбор рецептов по имеющимся ингредиентам
- Пошаговые карточки со свайпами
- Списание продуктов после приготовления
- Список покупок

## Стек

**Backend:** FastAPI, SQLite, SQLAlchemy
**Frontend:** Flutter, Riverpod

## Запуск

```bash
# Backend
pip install -r requirements.txt
uvicorn main:app --reload

# Frontend
cd frontend && flutter run
```

## Лицензия

MIT
