#!/usr/bin/env python3
"""
Data extraction module for WeatherFlow DWH
"""

import requests
import sqlite3
import json
import logging
import os
import sys
import time

# Добавляем корневую директорию в путь для импорта config
project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, project_root)

import config

# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger('weatherflow.extract')


def get_db_path():
    """Get database path - standalone function"""
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    data_dir = os.path.join(project_root, 'data')
    os.makedirs(data_dir, exist_ok=True)
    return os.path.join(data_dir, 'weather.db')


def fetch_weather_data(city: str) -> dict:
    """
    Fetch weather data from OpenWeatherMap API

    Args:
        city: City name to get weather for

    Returns:
        Dictionary with weather data
    """
    if config.OPENWEATHER_API_KEY == 'bec2e6c2ddcf2c74a2c4f0f485dbf674':
        raise ValueError("OpenWeatherMap API key not configured")

    url = f"http://api.openweathermap.org/data/2.5/weather?q={city}&appid={config.OPENWEATHER_API_KEY}&units=metric"

    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        return response.json()

    except requests.exceptions.RequestException as e:
        logger.error(f"API request failed for {city}: {e}")
        raise


def save_raw_data_to_db(city: str, data: dict, db_path: str = None):
    """
    Save raw API response to database

    Args:
        city: City name
        data: Weather data dictionary
        db_path: Path to SQLite database
    """
    if db_path is None:
        db_path = get_db_path()

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    try:
        cursor.execute(
            "INSERT INTO raw_weather_data (city_name, raw_json) VALUES (?, ?)",
            (city, json.dumps(data))
        )
        conn.commit()
        logger.debug(f"Raw data saved for {city}")

    except sqlite3.Error as e:
        logger.error(f"Database error saving data for {city}: {e}")
        conn.rollback()
        raise

    finally:
        conn.close()


def main_extract(db_path: str = None):
    """
    Main extraction function - fetches data for all cities

    Args:
        db_path: Path to SQLite database
    """
    if db_path is None:
        db_path = get_db_path()

    success_count = 0
    error_count = 0

    print(f"Extracting weather data for {len(config.CITIES)} cities...")

    for city in config.CITIES:
        try:
            # Получаем данные из API
            data = fetch_weather_data(city)

            # Сохраняем в базу
            save_raw_data_to_db(city, data, db_path)

            success_count += 1
            temp = data['main']['temp']
            description = data['weather'][0]['description']
            print(f"✅ {city}: {temp}°C, {description}")

            # Задержка между запросами чтобы не превысить лимиты API
            time.sleep(1)

        except Exception as e:
            error_count += 1
            print(f"❌ {city}: {e}")
            continue

    print(f"\nExtraction completed: {success_count} successful, {error_count} errors")


if __name__ == "__main__":
    main_extract()