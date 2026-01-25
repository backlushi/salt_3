# TODO

## Frontend (Flutter)

### KitchenScreen (В процессе)
- [ ] Настроить координаты зон под реальную картинку кухни (требует тестирования)
- [ ] Добавить анимации для buffer mode transitions
- [ ] Добавить haptic feedback при тапе по зонам

### Future Features
- [ ] Интеграция с Google Sheets для модератора (управление продуктами/рецептами)
- [ ] Улучшить формат JSON файлов для удобного парсинга
- [ ] Добавить экспорт инвентаря в CSV/Excel

## Backend (FastAPI)

### Post-MVP
- [ ] Fix Docker setup for deployment
- [ ] Add dataset parsing for VisionService
- [ ] Implement RetailAPI with real VkusVill/Pyaterochka APIs
- [ ] Add Firebase integration for NotificationService
- [ ] Add voice integration for Yandex.Station (post-MVP)
- [ ] Enhance tests for edge cases (empty JSONs, invalid inputs)

## Documentation
- [x] Обновить CLAUDE.md с логом изменений (2025-12-18)
- [ ] Добавить README для Flutter проекта
- [ ] Документировать API endpoints для модератора

## Known Issues
- [ ] 401 ошибка после перезапуска приложения (нужно перелогиниться) - не баг, а особенность JWT токенов