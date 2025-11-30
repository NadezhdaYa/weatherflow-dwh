#!/usr/bin/env python3
"""
Database schema creation and management
"""

import sqlite3
import os
import logging

# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger('weatherflow.database')


def get_db_path():
    """Get database path - standalone function to avoid import issues"""
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    data_dir = os.path.join(project_root, 'data')
    os.makedirs(data_dir, exist_ok=True)
    return os.path.join(data_dir, 'weather.db')


def create_database_schema(db_path: str = None):
    """
    Create database schema with all required tables

    Args:
        db_path: Path to SQLite database. If None, uses default path.
    """
    if db_path is None:
        db_path = get_db_path()

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    try:
        # Сырой слой - храним оригинальные JSON ответы от API
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS raw_weather_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                city_name TEXT NOT NULL,
                raw_json TEXT NOT NULL,
                processed BOOLEAN DEFAULT 0,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Буферный слой - структурированные и очищенные данные
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS stg_weather_data (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                city_name TEXT NOT NULL,
                timestamp DATETIME NOT NULL,
                temperature_celsius REAL,
                humidity INTEGER,
                pressure_hpa REAL,
                wind_speed_ms REAL,
                weather_condition TEXT,
                load_time DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')

        # Витрина данных - агрегированные по дням данные
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS fact_daily_weather (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                city_name TEXT NOT NULL,
                date DATE NOT NULL,
                avg_temperature REAL,
                max_temperature REAL,
                min_temperature REAL,
                avg_humidity REAL,
                avg_pressure REAL,
                avg_wind_speed REAL,
                measurements_count INTEGER,
                UNIQUE(city_name, date)
            )
        ''')

        # Создаем индексы для улучшения производительности
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_raw_city ON raw_weather_data(city_name)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_raw_processed ON raw_weather_data(processed)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_stg_city_time ON stg_weather_data(city_name, timestamp)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_fact_city_date ON fact_daily_weather(city_name, date)')

        conn.commit()
        logger.info(f"Database schema created successfully at {db_path}")

        # Проверяем существование таблиц
        cursor.execute("""
            SELECT name FROM sqlite_master 
            WHERE type='table' AND name IN ('raw_weather_data', 'stg_weather_data', 'fact_daily_weather')
        """)
        tables = cursor.fetchall()
        logger.info(f"Created tables: {[table[0] for table in tables]}")

    except sqlite3.Error as e:
        logger.error(f"Error creating database schema: {e}")
        conn.rollback()
        raise

    finally:
        conn.close()


def check_database_health(db_path: str = None) -> bool:
    """
    Check database health and table structure

    Args:
        db_path: Path to SQLite database

    Returns:
        Boolean indicating database health
    """
    if db_path is None:
        db_path = get_db_path()

    if not os.path.exists(db_path):
        logger.warning(f"Database file does not exist: {db_path}")
        return False

    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # Проверяем существование всех таблиц
        required_tables = ['raw_weather_data', 'stg_weather_data', 'fact_daily_weather']
        cursor.execute("""
            SELECT name FROM sqlite_master 
            WHERE type='table' AND name IN (?, ?, ?)
        """, required_tables)

        existing_tables = [row[0] for row in cursor.fetchall()]

        if len(existing_tables) != len(required_tables):
            missing_tables = set(required_tables) - set(existing_tables)
            logger.warning(f"Missing tables: {missing_tables}")
            return False

        logger.info("Database health check passed")
        return True

    except sqlite3.Error as e:
        logger.error(f"Database health check failed: {e}")
        return False

    finally:
        if 'conn' in locals():
            conn.close()


if __name__ == "__main__":
    # Создаем схему при прямом запуске
    create_database_schema()
    print("Database schema created successfully!")