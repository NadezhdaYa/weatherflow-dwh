#!/usr/bin/env python3
"""
Module for data transformation between DWH layers.
"""

import sqlite3
import json
import logging
from typing import List, Dict, Any
import os
import sys

# Добавляем путь для импорта модулей
project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, project_root)

# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger('weatherflow.transform')


def get_db_path():
    """Get database path - standalone function"""
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    data_dir = os.path.join(project_root, 'data')
    os.makedirs(data_dir, exist_ok=True)
    return os.path.join(data_dir, 'weather.db')


def parse_raw_json(raw_json: str) -> Dict[str, Any]:
    """
    Parse raw JSON data from API response.

    Args:
        raw_json: JSON string from raw_weather_data

    Returns:
        Parsed weather data dictionary
    """
    try:
        data = json.loads(raw_json)

        # Извлекаем и преобразуем нужные поля
        parsed_data = {
            'city_name': data.get('name', 'Unknown'),
            'timestamp': data.get('dt'),  # UNIX timestamp
            'temperature_celsius': data.get('main', {}).get('temp'),
            'humidity': data.get('main', {}).get('humidity'),
            'pressure_hpa': data.get('main', {}).get('pressure'),
            'wind_speed_ms': data.get('wind', {}).get('speed'),
            'weather_condition': data.get('weather', [{}])[0].get('main', 'Unknown')
        }

        # Конвертируем timestamp в читаемый формат
        if parsed_data['timestamp']:
            from datetime import datetime
            parsed_data['timestamp'] = datetime.fromtimestamp(
                parsed_data['timestamp']
            ).strftime('%Y-%m-%d %H:%M:%S')

        return parsed_data

    except (json.JSONDecodeError, KeyError, ValueError) as e:
        logger.error(f"Error parsing raw JSON: {e}")
        return {}


def raw_to_staging(db_path: str = None) -> int:
    """
    Transform data from RAW layer to STAGING layer.

    Args:
        db_path: Path to SQLite database

    Returns:
        Number of successfully processed records
    """
    if db_path is None:
        db_path = get_db_path()

    connection = None
    processed_count = 0

    try:
        connection = sqlite3.connect(db_path)
        cursor = connection.cursor()

        # Получаем сырые данные, которые еще не обрабатывались
        cursor.execute("""
            SELECT city_name, raw_json 
            FROM raw_weather_data 
            WHERE processed = 0 OR processed IS NULL
        """)
        raw_records = cursor.fetchall()

        if not raw_records:
            logger.info("No new raw data to process")
            return 0

        # Парсим и подготавливаем данные для STAGING
        staging_data = []
        for city_name, raw_json in raw_records:
            parsed_data = parse_raw_json(raw_json)
            if parsed_data:
                staging_data.append(parsed_data)

        # Загружаем в STAGING слой
        if staging_data:
            from weatherflow.pipeline.load import load_to_staging
            processed_count = load_to_staging(staging_data, db_path)

            # Помечаем обработанные записи в RAW слое
            if processed_count > 0:
                cursor.execute("""
                    UPDATE raw_weather_data 
                    SET processed = 1 
                    WHERE processed = 0 OR processed IS NULL
                """)
                connection.commit()

        logger.info(f"Transformed {processed_count} records from RAW to STAGING")

    except sqlite3.Error as e:
        logger.error(f"Database error during RAW to STAGING transformation: {e}")
        if connection:
            connection.rollback()
        raise

    finally:
        if connection:
            connection.close()

    return processed_count


def staging_to_mart(db_path: str = None, date_filter: str = None) -> int:
    """
    Transform data from STAGING layer to MART layer.

    Args:
        db_path: Path to SQLite database
        date_filter: Specific date to process

    Returns:
        Number of affected records in MART layer
    """
    if db_path is None:
        db_path = get_db_path()

    try:
        from weatherflow.pipeline.load import load_to_mart
        # Используем функцию из load.py для загрузки в MART
        affected_count = load_to_mart(db_path, date_filter)
        logger.info(f"Transformed data from STAGING to MART: {affected_count} records affected")

        return affected_count

    except Exception as e:
        logger.error(f"Error during STAGING to MART transformation: {e}")
        raise


def main_transform(db_path: str = None):
    """
    Main transformation function that processes both transformations.

    Args:
        db_path: Path to SQLite database. If None, uses default path.
    """
    if db_path is None:
        db_path = get_db_path()

    try:
        print("Starting data transformation process...")

        # 1. RAW -> STAGING
        print("Step 1: Transforming RAW to STAGING...")
        staging_count = raw_to_staging(db_path)
        print(f"Transformed {staging_count} records to STAGING layer")

        # 2. STAGING -> MART
        print("Step 2: Transforming STAGING to MART...")
        mart_count = staging_to_mart(db_path)
        print(f"Transformed data to MART layer: {mart_count} records affected")

        print("Data transformation completed successfully!")

    except Exception as e:
        print(f"Transformation process failed: {e}")
        raise


if __name__ == "__main__":
    main_transform()