#!/usr/bin/env python3
"""
Main orchestrator for WeatherFlow DWH pipeline
"""

import os
import sys
import logging
from datetime import datetime

# Добавляем корневую директорию проекта в Python path
project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, project_root)

# Теперь импортируем наши модули
try:
    import config
    from src.weatherflow.database.schema import create_database_schema
    from src.weatherflow.pipeline.extract import main_extract
    from src.weatherflow.pipeline.transform import main_transform
    from src.weatherflow.visualization.dashboard import start_dashboard
except ImportError as e:
    print(f"Import error: {e}")
    print("Please make sure all modules are properly installed")
    sys.exit(1)

# Настройка логирования из конфига - используем CONFIG_DATA
logging.basicConfig(
    level=getattr(logging, config.CONFIG_DATA['logging']['level']),
    format=config.CONFIG_DATA['logging']['format'],
    datefmt=config.CONFIG_DATA['logging']['date_format']
)
logger = logging.getLogger('weatherflow.orchestrator')


def check_api_key():
    """Check if API key is configured"""
    if config.OPENWEATHER_API_KEY == 'your_api_key_here':
        print("\n⚠️  WARNING: OpenWeatherMap API key not configured!")
        print("Please do one of the following:")
        print("1. Set OPENWEATHER_API_KEY environment variable")
        print("2. Create config.json file with API settings")
        print("\nYou can get a free API key from: https://openweathermap.org/api")
        return False
    return True


def add_sample_data():
    """Add sample data for demonstration when API key is not available"""
    import sqlite3
    import json
    from datetime import datetime, timedelta
    import random

    db_path = config.get_db_path()

    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # Используем города из конфига
        cities = config.get_cities('test') if hasattr(config, 'get_cities') else ["Moscow", "London", "New York"]

        # Генерируем данные за последние 7 дней
        for day_offset in range(7):
            current_date = datetime.now() - timedelta(days=day_offset)

            for city_name in cities:
                # Генерируем разные данные для каждого города и дня
                base_temp = {
                    "Moscow": 15,
                    "London": 12,
                    "New York": 18,
                    "Tokyo": 22,
                    "Berlin": 14
                }.get(city_name, 15)

                temp = round(base_temp + random.uniform(-5, 5), 1)
                humidity = random.randint(50, 90)
                pressure = random.randint(1000, 1020)
                wind_speed = round(random.uniform(1, 8), 1)
                conditions = ["Clear", "Clouds", "Rain", "Snow"]
                condition = random.choice(conditions)

                # Создаем timestamp для конкретного времени
                timestamp = current_date.replace(
                    hour=random.randint(0, 23),
                    minute=random.randint(0, 59),
                    second=random.randint(0, 59)
                )

                sample_data = {
                    "name": city_name,
                    "main": {"temp": temp, "humidity": humidity, "pressure": pressure},
                    "wind": {"speed": wind_speed},
                    "weather": [{"main": condition, "description": f"{condition.lower()} conditions"}],
                    "dt": int(timestamp.timestamp())
                }

                # Добавляем в RAW слой
                cursor.execute(
                    "INSERT INTO raw_weather_data (city_name, raw_json) VALUES (?, ?)",
                    (city_name, json.dumps(sample_data))
                )

        conn.commit()
        conn.close()
        print(f"✅ Sample data added successfully for {len(cities)} cities over 7 days")

    except Exception as e:
        print(f"❌ Error adding sample data: {e}")


def main():
    """Main orchestration function"""
    print("=" * 50)
    print("WeatherFlow DWH Pipeline")
    print("=" * 50)
    print(f"Using configuration from: {os.path.join(project_root, 'config.json')}")

    # Проверяем API ключ
    if not check_api_key():
        response = input("\nDo you want to continue without API key? (y/n): ")
        if response.lower() != 'y':
            print("Exiting...")
            return

    print(f"Pipeline started at: {datetime.now()}")

    try:
        # 1. Создание схемы БД
        print("\n🚀 Step 1: Creating database schema...")
        create_database_schema()

        # 2. Загрузка данных (только если API ключ есть)
        if config.OPENWEATHER_API_KEY != 'bec2e6c2ddcf2c74a2c4f0f485dbf674':
            print("\n📥 Step 2: Extracting data from API...")
            main_extract()
        else:
            print("\n⏭️  Step 2: Skipping data extraction (no API key)")
            # Добавляем тестовые данные для демонстрации
            print("Adding sample data for demonstration...")
            add_sample_data()

        # 3. Преобразование данных
        print("\n🔄 Step 3: Transforming data...")
        main_transform()

        print("\n✅ Pipeline completed successfully!")

        # 4. Запуск дашборда
        print("\n📊 Starting dashboard...")
        dashboard_config = config.CONFIG_DATA['dashboard']
        print(f"Dashboard will be available at: http://{dashboard_config['host']}:{dashboard_config['port']}")
        print("Press Ctrl+C to stop the dashboard")

        try:
            start_dashboard(
                host=dashboard_config['host'],
                port=dashboard_config['port'],
                debug=dashboard_config['debug']
            )
        except KeyboardInterrupt:
            print("\n✅ Dashboard stopped by user")
        except Exception as e:
            print(f"❌ Error starting dashboard: {e}")
            print("💡 You can manually start the dashboard later with:")
            print("   python -m src.weatherflow.visualization.dashboard")

    except Exception as e:
        logger.error(f"Pipeline failed with error: {e}")
        print(f"\n❌ Pipeline failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()