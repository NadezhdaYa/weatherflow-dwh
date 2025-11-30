#!/usr/bin/env python3
"""
Configuration module for WeatherFlow DWH
"""

import os
import json
import logging
from dotenv import load_dotenv

# Загружаем переменные окружения из .env файла
load_dotenv()

# Настройка логирования
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger('weatherflow.config')


def load_json_config(config_path: str = None):
    """
    Load configuration from JSON file
    """
    if config_path is None:
        config_path = os.path.join(os.path.dirname(__file__), 'config.json')

    if not os.path.exists(config_path):
        logger.warning(f"JSON config file not found at {config_path}")
        logger.info("Using default configuration")
        return get_default_config()

    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            config_data = json.load(f)
        logger.info(f"Configuration loaded from {config_path}")
        return config_data
    except Exception as e:
        logger.error(f"Error loading JSON config: {e}")
        return get_default_config()


def get_default_config():
    """Get default configuration"""
    return {
        "database": {
            "driver": "sqlite",
            "database_path": "./data/weather.db"
        },
        "api": {
            "provider": "openweathermap",
            "base_url": "https://api.openweathermap.org/data/2.5",
            "timeout": 30,
            "retry_attempts": 3
        },
        "cities": {
            "default_cities": [
                "Moscow", "London", "New York", "Tokyo", "Berlin",
                "Paris", "Sydney", "Beijing", "Dubai", "São Paulo"
            ],
            "city_groups": {
                "europe": ["Moscow", "London", "Berlin", "Paris", "Rome"],
                "asia": ["Tokyo", "Beijing", "Seoul", "Singapore", "Delhi"],
                "america": ["New York", "Los Angeles", "Toronto", "São Paulo", "Mexico City"],
                "test": ["Moscow", "London"]
            }
        },
        "etl": {
            "extract_batch_size": 10,
            "extract_delay": 1.0,
            "enable_data_validation": True,
            "staging_cleanup_days": 7,
            "load_batch_size": 100
        },
        "dashboard": {
            "host": "0.0.0.0",
            "port": 8050,
            "debug": False,
            "auto_open": False,
            "update_interval": 300000
        },
        "logging": {
            "level": "INFO",
            "format": "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
            "date_format": "%Y-%m-%d %H:%M:%S"
        }
    }


# Загружаем конфигурацию
CONFIG_DATA = load_json_config()

# Получаем API ключ из переменных окружения или конфига
OPENWEATHER_API_KEY = os.getenv('OPENWEATHER_API_KEY') or CONFIG_DATA.get('api', {}).get('api_key', 'bec2e6c2ddcf2c74a2c4f0f485dbf674')
DB_PATH = CONFIG_DATA['database']['database_path']
CITIES = CONFIG_DATA['cities']['default_cities']


def get_db_path():
    """Get database path from config"""
    db_path = CONFIG_DATA['database']['database_path']
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    return db_path


def get_cities(group: str = None):
    """Get cities list from config"""
    if group and group in CONFIG_DATA['cities'].get('city_groups', {}):
        return CONFIG_DATA['cities']['city_groups'][group]
    return CONFIG_DATA['cities']['default_cities']


# Validate configuration on import
if OPENWEATHER_API_KEY == 'bec2e6c2ddcf2c74a2c4f0f485dbf674':
    logger.warning("OpenWeatherMap API key not configured")