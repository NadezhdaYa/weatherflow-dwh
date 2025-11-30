#!/usr/bin/env python3
"""
Unit tests for WeatherFlow DWH pipeline
"""

import unittest
import sqlite3
import os
import json
import tempfile
import pandas as pd
from unittest.mock import patch, MagicMock
import sys

# Добавляем путь к src для импорта модулей
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from weatherflow.database.schema import create_database_schema
from weatherflow.pipeline.extract import fetch_weather_data, save_raw_data_to_db
from weatherflow.pipeline.transform import raw_to_staging, staging_to_mart
from weatherflow.pipeline.load import load_to_staging, load_to_mart


class TestWeatherPipeline(unittest.TestCase):
    """Тесты для всего пайплайна погодных данных"""

    def setUp(self):
        """Настройка тестовой среды"""
        # Создаем временную базу данных для тестов
        self.test_db_fd, self.test_db_path = tempfile.mkstemp(suffix='.db')

        # Тестовые данные
        self.test_city = "Moscow"
        self.test_api_response = {
            "name": "Moscow",
            "main": {
                "temp": 15.5,
                "humidity": 65,
                "pressure": 1013
            },
            "wind": {
                "speed": 3.2
            },
            "weather": [
                {
                    "main": "Clouds",
                    "description": "overcast clouds"
                }
            ],
            "dt": 1700000000
        }

    def tearDown(self):
        """Очистка после тестов"""
        os.close(self.test_db_fd)
        os.unlink(self.test_db_path)

    def test_database_schema_creation(self):
        """Тест создания схемы базы данных"""
        # Создаем схему
        create_database_schema(self.test_db_path)

        # Проверяем, что таблицы созданы
        conn = sqlite3.connect(self.test_db_path)
        cursor = conn.cursor()

        # Проверяем существование таблиц
        cursor.execute("""
            SELECT name FROM sqlite_master 
            WHERE type='table' AND name IN ('raw_weather_data', 'stg_weather_data', 'fact_daily_weather')
        """)
        tables = cursor.fetchall()

        self.assertEqual(len(tables), 3, "Should create all three tables")

        # Проверяем структуру таблицы raw_weather_data
        cursor.execute("PRAGMA table_info(raw_weather_data)")
        raw_columns = [column[1] for column in cursor.fetchall()]
        expected_raw_columns = ['id', 'city_name', 'raw_json', 'processed', 'timestamp']
        self.assertListEqual(raw_columns, expected_raw_columns)

        conn.close()

    @patch('weatherflow.pipeline.extract.requests.get')
    def test_fetch_weather_data_success(self, mock_get):
        """Тест успешного получения данных из API"""
        # Настраиваем mock
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = self.test_api_response
        mock_get.return_value = mock_response

        # Вызываем функцию
        result = fetch_weather_data(self.test_city)

        # Проверяем результат
        self.assertEqual(result, self.test_api_response)
        mock_get.assert_called_once()

    @patch('weatherflow.pipeline.extract.requests.get')
    def test_fetch_weather_data_failure(self, mock_get):
        """Тест обработки ошибки API"""
        # Настраиваем mock для ошибки
        mock_get.side_effect = Exception("API Error")

        # Проверяем, что исключение пробрасывается
        with self.assertRaises(Exception):
            fetch_weather_data(self.test_city)

    def test_save_raw_data_to_db(self):
        """Тест сохранения сырых данных в базу"""
        # Сначала создаем схему
        create_database_schema(self.test_db_path)

        # Сохраняем тестовые данные
        save_raw_data_to_db(self.test_city, self.test_api_response, self.test_db_path)

        # Проверяем, что данные сохранились
        conn = sqlite3.connect(self.test_db_path)
        cursor = conn.cursor()

        cursor.execute("SELECT city_name, raw_json FROM raw_weather_data")
        result = cursor.fetchone()

        self.assertIsNotNone(result, "Data should be saved to database")
        self.assertEqual(result[0], self.test_city)

        # Проверяем, что JSON корректно сохранился
        saved_data = json.loads(result[1])
        self.assertEqual(saved_data, self.test_api_response)

        conn.close()

    def test_raw_to_staging_transformation(self):
        """Тест преобразования данных из RAW в STAGING"""
        # Создаем схему и тестовые данные
        create_database_schema(self.test_db_path)
        save_raw_data_to_db(self.test_city, self.test_api_response, self.test_db_path)

        # Выполняем преобразование
        raw_to_staging(self.test_db_path)

        # Проверяем результат в STAGING
        conn = sqlite3.connect(self.test_db_path)
        df = pd.read_sql_query("SELECT * FROM stg_weather_data", conn)
        conn.close()

        # Проверяем, что данные преобразованы корректно
        self.assertEqual(len(df), 1, "Should have one record in staging")
        self.assertEqual(df.iloc[0]['city_name'], self.test_city)
        self.assertEqual(df.iloc[0]['temperature_celsius'], 15.5)
        self.assertEqual(df.iloc[0]['humidity'], 65)
        self.assertEqual(df.iloc[0]['pressure_hpa'], 1013)
        self.assertEqual(df.iloc[0]['wind_speed_ms'], 3.2)
        self.assertEqual(df.iloc[0]['weather_condition'], "Clouds")

    def test_staging_to_mart_aggregation(self):
        """Тест агрегации данных из STAGING в MART"""
        # Создаем схему и тестовые данные в STAGING
        create_database_schema(self.test_db_path)

        conn = sqlite3.connect(self.test_db_path)
        cursor = conn.cursor()

        # Вставляем тестовые данные напрямую в STAGING
        test_staging_data = [
            ('Moscow', '2024-01-01 12:00:00', 10.0, 60, 1010, 2.0, 'Clouds'),
            ('Moscow', '2024-01-01 15:00:00', 12.0, 65, 1012, 3.0, 'Clouds'),
            ('Moscow', '2024-01-01 18:00:00', 8.0, 70, 1008, 1.5, 'Rain'),
            ('London', '2024-01-01 12:00:00', 5.0, 80, 1005, 4.0, 'Rain'),
        ]

        cursor.executemany("""
            INSERT INTO stg_weather_data 
            (city_name, timestamp, temperature_celsius, humidity, pressure_hpa, wind_speed_ms, weather_condition)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, test_staging_data)
        conn.commit()
        conn.close()

        # Выполняем агрегацию
        staging_to_mart(self.test_db_path)

        # Проверяем результат в MART
        conn = sqlite3.connect(self.test_db_path)
        df = pd.read_sql_query("SELECT * FROM fact_daily_weather ORDER BY city_name", conn)
        conn.close()

        # Проверяем агрегированные данные
        self.assertEqual(len(df), 2, "Should have aggregated data for 2 cities")

        # Проверяем данные для Moscow
        moscow_data = df[df['city_name'] == 'Moscow'].iloc[0]
        self.assertEqual(moscow_data['avg_temperature'], 10.0)  # (10+12+8)/3
        self.assertEqual(moscow_data['max_temperature'], 12.0)
        self.assertEqual(moscow_data['min_temperature'], 8.0)

        # Проверяем данные для London
        london_data = df[df['city_name'] == 'London'].iloc[0]
        self.assertEqual(london_data['avg_temperature'], 5.0)

    def test_complete_pipeline_integration(self):
        """Интеграционный тест полного пайплайна"""
        from weatherflow.pipeline.extract import main_extract
        from weatherflow.pipeline.transform import main_transform

        # Мокаем API вызовы
        with patch('weatherflow.pipeline.extract.fetch_weather_data') as mock_fetch:
            mock_fetch.return_value = self.test_api_response

            # Создаем схему
            create_database_schema(self.test_db_path)

            # Запускаем ETL процесс
            main_extract(db_path=self.test_db_path)
            main_transform(db_path=self.test_db_path)

            # Проверяем результаты во всех слоях
            conn = sqlite3.connect(self.test_db_path)

            # RAW слой
            raw_count = pd.read_sql_query("SELECT COUNT(*) as count FROM raw_weather_data", conn).iloc[0]['count']
            self.assertGreater(raw_count, 0, "RAW layer should have data")

            # STAGING слой
            staging_count = pd.read_sql_query("SELECT COUNT(*) as count FROM stg_weather_data", conn).iloc[0]['count']
            self.assertGreater(staging_count, 0, "STAGING layer should have data")

            # MART слой
            mart_count = pd.read_sql_query("SELECT COUNT(*) as count FROM fact_daily_weather", conn).iloc[0]['count']
            self.assertGreater(mart_count, 0, "MART layer should have data")

            conn.close()


class TestDataQuality(unittest.TestCase):
    """Тесты качества данных"""

    def setUp(self):
        self.test_db_fd, self.test_db_path = tempfile.mkstemp(suffix='.db')
        create_database_schema(self.test_db_path)

    def tearDown(self):
        os.close(self.test_db_fd)
        os.unlink(self.test_db_path)

    def test_data_validation(self):
        """Тест валидации данных"""
        from weatherflow.pipeline.load import validate_staging_data

        conn = sqlite3.connect(self.test_db_path)
        cursor = conn.cursor()

        # Добавляем тестовые данные
        test_data = [
            ('TestCity', '2024-01-01 12:00:00', 25.0, 60, 1010, 2.0, 'Clear'),
            ('TestCity', '2024-01-01 15:00:00', None, 65, 1012, 3.0, 'Clouds'),  # NULL temperature
            ('TestCity', '2024-01-01 18:00:00', 1000.0, 70, 1008, 1.5, 'Rain'),  # Invalid temperature
        ]

        cursor.executemany("""
            INSERT INTO stg_weather_data 
            (city_name, timestamp, temperature_celsius, humidity, pressure_hpa, wind_speed_ms, weather_condition)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, test_data)
        conn.commit()
        conn.close()

        # Проверяем валидацию
        validation_results = validate_staging_data(self.test_db_path)

        self.assertEqual(validation_results['total_records'], 3)
        self.assertEqual(validation_results['records_with_null_temp'], 1)
        self.assertEqual(validation_results['records_with_invalid_temp'], 1)
        self.assertLess(validation_results['data_quality_score'], 100.0)


if __name__ == '__main__':
    # Запуск тестов с подробным выводом
    unittest.main(verbosity=2)