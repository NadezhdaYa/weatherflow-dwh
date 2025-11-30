# WeatherFlow DWH

Система мониторинга погоды с ETL-конвейером и интерактивным дашбордом.

## 🎯 О проекте

WeatherFlow DWH - это data-driven приложение для сбора, обработки и визуализации данных о погоде. Система автоматически извлекает данные из OpenWeatherMap API, преобразует их и загружает в многослойное хранилище данных.

## 🏗️ Архитектура
📥 Extract → OpenWeatherMap API
🗄️ Raw Layer → raw_weather_data (сырые JSON)
🔄 Transform → Очистка и парсинг
🗄️ Staging Layer → stg_weather_data (структурированные)
📈 Aggregate → Агрегация по дням
🗄️ Mart Layer → fact_daily_weather (витрина)
📊 Visualize → Dash дашборд


## 🚀 Быстрый старт

### Установка зависимостей

pip install -r requirements.txt

1. Настройка API ключа
2. Получите API ключ на OpenWeatherMap

Создайте файл .env:
OPENWEATHER_API_KEY=your_actual_api_key_here


## Запуск проекта

python scripts/run_pipeline.py

## 📁 Структура проекта

weatherflow-dwh/

├── config.py              # Конфигурация

├── config.json            # Настройки JSON

├── scripts/
│   └── run_pipeline.py    # Главный скрипт

├── src/weatherflow/

│   ├── database/          # Схема БД

│   ├── pipeline/          # ETL процессы

│   ├── orchestration/     # Оркестрация

│   └── visualization/     # Дашборд

├── tests/                 # Тесты

└── data/                  # База данных

## 🔧 Использование
### Запуск полного пайплайна

python scripts/run_pipeline.py

### Только ETL процесс

python -c "from src.weatherflow.orchestration.main_orchestrator import main; main()"

### Только дашборд

python -m src.weatherflow.visualization.dashboard

### Запуск тестов

python -m pytest tests/ -v

## 📊 Возможности
✅ Автоматический сбор данных с API

✅ Трехуровневое хранилище данных

✅ Валидация и очистка данных

✅ Агрегация по дням и городам

✅ Интерактивный дашборд

✅ Обработка ошибок и retry логика

✅ Тестовое покрытие

### 🛠️ Технологии
Python 3.8+ - основной язык

SQLite - база данных

Dash/Plotly - визуализация

OpenWeatherMap API - источник данных

pytest - тестирование

### 📈 Демонстрация
После запуска дашборд будет доступен по адресу: http://localhost:8050