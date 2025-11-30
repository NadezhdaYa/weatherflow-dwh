#!/usr/bin/env python3
"""
Module for loading data into different layers of Data Warehouse.
"""

import sqlite3
import pandas as pd
import logging
from typing import List, Dict, Any, Optional
import os
import sys

# Добавляем путь для импорта
project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, project_root)

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger('weatherflow.load')


def get_db_path():
    """Get database path - standalone function"""
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    data_dir = os.path.join(project_root, 'data')
    os.makedirs(data_dir, exist_ok=True)
    return os.path.join(data_dir, 'weather.db')


def load_to_staging(
        data: List[Dict[str, Any]],
        db_path: str = None,
        batch_size: int = 100
) -> int:
    """
    Load transformed data into STAGING layer.
    """
    if db_path is None:
        db_path = get_db_path()

    if not data:
        logger.warning("No data to load into STAGING layer")
        return 0

    inserted_count = 0
    connection = None

    try:
        connection = sqlite3.connect(db_path)
        cursor = connection.cursor()

        # SQL для вставки данных
        insert_sql = """
        INSERT INTO stg_weather_data (
            city_name, timestamp, temperature_celsius, humidity, 
            pressure_hpa, wind_speed_ms, weather_condition
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """

        # Подготавливаем данные для вставки
        records = []
        for record in data:
            try:
                # Валидация обязательных полей
                if not all(key in record for key in ['city_name', 'timestamp', 'temperature_celsius']):
                    logger.warning(f"Skipping record with missing required fields: {record}")
                    continue

                # Преобразуем данные к нужным типам
                prepared_record = (
                    str(record['city_name']),
                    str(record['timestamp']),
                    float(record['temperature_celsius']) if record['temperature_celsius'] is not None else None,
                    int(record['humidity']) if record.get('humidity') is not None else None,
                    float(record['pressure_hpa']) if record.get('pressure_hpa') is not None else None,
                    float(record['wind_speed_ms']) if record.get('wind_speed_ms') is not None else None,
                    str(record.get('weather_condition', 'Unknown'))
                )
                records.append(prepared_record)

            except (ValueError, TypeError) as e:
                logger.error(f"Error preparing record {record}: {e}")
                continue

        # Вставляем данные батчами
        for i in range(0, len(records), batch_size):
            batch = records[i:i + batch_size]
            try:
                cursor.executemany(insert_sql, batch)
                inserted_count += len(batch)
                logger.info(f"Successfully loaded batch of {len(batch)} records to STAGING")

            except sqlite3.Error as e:
                logger.error(f"Error inserting batch to STAGING: {e}")
                continue

        connection.commit()
        logger.info(f"Total {inserted_count} records loaded into STAGING layer")

    except sqlite3.Error as e:
        logger.error(f"Database error while loading to STAGING: {e}")
        if connection:
            connection.rollback()
        raise

    finally:
        if connection:
            connection.close()

    return inserted_count


def load_to_mart(
        db_path: str = None,
        date_filter: Optional[str] = None
) -> int:
    """
    Load aggregated data from STAGING to MART layer.
    """
    if db_path is None:
        db_path = get_db_path()

    connection = None
    affected_count = 0

    try:
        connection = sqlite3.connect(db_path)
        cursor = connection.cursor()

        # Базовый SQL для агрегации данных
        base_aggregation_sql = """
        SELECT
            city_name,
            DATE(timestamp) as date,
            ROUND(AVG(temperature_celsius), 2) as avg_temperature,
            MAX(temperature_celsius) as max_temperature,
            MIN(temperature_celsius) as min_temperature,
            ROUND(AVG(humidity), 2) as avg_humidity,
            ROUND(AVG(pressure_hpa), 2) as avg_pressure,
            ROUND(AVG(wind_speed_ms), 2) as avg_wind_speed,
            COUNT(*) as measurements_count
        FROM stg_weather_data
        WHERE temperature_celsius IS NOT NULL
        """

        # Добавляем фильтр по дате если указан
        if date_filter:
            base_aggregation_sql += f" AND DATE(timestamp) = '{date_filter}'"

        # Завершаем SQL
        aggregation_sql = base_aggregation_sql + """
        GROUP BY city_name, DATE(timestamp)
        HAVING COUNT(*) > 0
        """

        # Выполняем агрегацию
        cursor.execute(aggregation_sql)
        aggregated_data = cursor.fetchall()

        if not aggregated_data:
            logger.info("No data to aggregate for MART layer")
            return 0

        # SQL для UPSERT в MART слой
        upsert_sql = """
        INSERT OR REPLACE INTO fact_daily_weather (
            city_name, date, avg_temperature, max_temperature, min_temperature,
            avg_humidity, avg_pressure, avg_wind_speed, measurements_count
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """

        # Подготавливаем данные для вставки
        mart_records = []
        for record in aggregated_data:
            try:
                prepared_record = (
                    str(record[0]),  # city_name
                    str(record[1]),  # date
                    float(record[2]) if record[2] is not None else None,
                    float(record[3]) if record[3] is not None else None,
                    float(record[4]) if record[4] is not None else None,
                    float(record[5]) if record[5] is not None else None,
                    float(record[6]) if record[6] is not None else None,
                    float(record[7]) if record[7] is not None else None,
                    int(record[8])
                )
                mart_records.append(prepared_record)

            except (ValueError, TypeError) as e:
                logger.error(f"Error preparing MART record {record}: {e}")
                continue

        # Выполняем UPSERT
        cursor.executemany(upsert_sql, mart_records)
        affected_count = cursor.rowcount

        connection.commit()
        logger.info(f"Successfully loaded {affected_count} records to MART layer")

    except sqlite3.Error as e:
        logger.error(f"Database error while loading to MART: {e}")
        if connection:
            connection.rollback()
        raise

    finally:
        if connection:
            connection.close()

    return affected_count


def cleanup_staging_data(
        db_path: str = None,
        days_to_keep: int = 7
) -> int:
    """
    Clean up old data from STAGING layer to save space.
    """
    if db_path is None:
        db_path = get_db_path()

    connection = None
    deleted_count = 0

    try:
        connection = sqlite3.connect(db_path)
        cursor = connection.cursor()

        # SQL для удаления старых данных
        delete_sql = """
        DELETE FROM stg_weather_data 
        WHERE timestamp < datetime('now', ?)
        """

        cursor.execute(delete_sql, (f'-{days_to_keep} days',))
        deleted_count = cursor.rowcount

        connection.commit()

        if deleted_count > 0:
            logger.info(f"Cleaned up {deleted_count} old records from STAGING layer")
        else:
            logger.info("No old records to clean up from STAGING layer")

        # Оптимизируем базу данных после удаления
        cursor.execute("VACUUM")

    except sqlite3.Error as e:
        logger.error(f"Database error during STAGING cleanup: {e}")
        if connection:
            connection.rollback()
        raise

    finally:
        if connection:
            connection.close()

    return deleted_count


def validate_staging_data(db_path: str = None) -> Dict[str, Any]:
    """
    Validate data quality in STAGING layer.
    """
    if db_path is None:
        db_path = get_db_path()

    connection = None
    validation_results = {
        'total_records': 0,
        'records_with_null_temp': 0,
        'records_with_invalid_temp': 0,
        'cities_count': 0,
        'date_range': {},
        'data_quality_score': 0.0
    }

    try:
        connection = sqlite3.connect(db_path)

        # Общее количество записей
        df_total = pd.read_sql_query("SELECT COUNT(*) as count FROM stg_weather_data", connection)
        validation_results['total_records'] = df_total.iloc[0]['count']

        if validation_results['total_records'] == 0:
            logger.warning("No data found in STAGING layer for validation")
            return validation_results

        # Записи с NULL температурой
        df_null_temp = pd.read_sql_query(
            "SELECT COUNT(*) as count FROM stg_weather_data WHERE temperature_celsius IS NULL",
            connection
        )
        validation_results['records_with_null_temp'] = df_null_temp.iloc[0]['count']

        # Записи с невалидной температурой
        df_invalid_temp = pd.read_sql_query("""
            SELECT COUNT(*) as count FROM stg_weather_data 
            WHERE temperature_celsius < -100 OR temperature_celsius > 100
        """, connection)
        validation_results['records_with_invalid_temp'] = df_invalid_temp.iloc[0]['count']

        # Количество уникальных городов
        df_cities = pd.read_sql_query("SELECT COUNT(DISTINCT city_name) as count FROM stg_weather_data", connection)
        validation_results['cities_count'] = df_cities.iloc[0]['count']

        # Диапазон дат
        df_date_range = pd.read_sql_query("""
            SELECT MIN(timestamp) as min_date, MAX(timestamp) as max_date 
            FROM stg_weather_data
        """, connection)
        validation_results['date_range'] = {
            'min': df_date_range.iloc[0]['min_date'],
            'max': df_date_range.iloc[0]['max_date']
        }

        # Расчет оценки качества данных
        total_records = validation_results['total_records']
        if total_records > 0:
            valid_records = total_records - (
                    validation_results['records_with_null_temp'] +
                    validation_results['records_with_invalid_temp']
            )
            validation_results['data_quality_score'] = round((valid_records / total_records) * 100, 2)

        logger.info(f"STAGING data validation completed: {validation_results['data_quality_score']}% quality score")

    except Exception as e:
        logger.error(f"Error during STAGING data validation: {e}")
        raise

    finally:
        if connection:
            connection.close()

    return validation_results


def get_mart_statistics(db_path: str = None) -> Dict[str, Any]:
    """
    Get statistics from MART layer for monitoring.
    """
    if db_path is None:
        db_path = get_db_path()

    connection = None
    stats = {}

    try:
        connection = sqlite3.connect(db_path)

        # Основная статистика
        queries = {
            'total_records': "SELECT COUNT(*) as count FROM fact_daily_weather",
            'cities_covered': "SELECT COUNT(DISTINCT city_name) as count FROM fact_daily_weather",
            'date_range': """
                SELECT MIN(date) as start_date, MAX(date) as end_date, 
                       JULIANDAY(MAX(date)) - JULIANDAY(MIN(date)) + 1 as days_covered
                FROM fact_daily_weather
            """,
            'recent_activity': """
                SELECT COUNT(*) as count 
                FROM fact_daily_weather 
                WHERE date >= date('now', '-7 days')
            """,
            'temperature_stats': """
                SELECT 
                    ROUND(AVG(avg_temperature), 2) as avg_temp,
                    ROUND(MIN(min_temperature), 2) as min_temp,
                    ROUND(MAX(max_temperature), 2) as max_temp
                FROM fact_daily_weather
            """
        }

        for key, query in queries.items():
            df = pd.read_sql_query(query, connection)
            stats[key] = df.iloc[0].to_dict()

        logger.info("MART layer statistics collected successfully")

    except Exception as e:
        logger.error(f"Error collecting MART statistics: {e}")
        raise

    finally:
        if connection:
            connection.close()

    return stats


def main_load_process(db_path: str = None, cleanup_days: int = 7) -> Dict[str, Any]:
    """
    Main function to execute complete loading process.
    """
    if db_path is None:
        db_path = get_db_path()

    results = {
        'staging_validation': {},
        'mart_loading': 0,
        'cleanup': 0,
        'mart_statistics': {}
    }

    try:
        logger.info("Starting complete loading process")

        # 1. Валидация данных в STAGING
        results['staging_validation'] = validate_staging_data(db_path)

        # 2. Загрузка данных в MART
        results['mart_loading'] = load_to_mart(db_path)

        # 3. Очистка старых данных из STAGING
        results['cleanup'] = cleanup_staging_data(db_path, cleanup_days)

        # 4. Сбор статистики из MART
        results['mart_statistics'] = get_mart_statistics(db_path)

        logger.info("Complete loading process finished successfully")

    except Exception as e:
        logger.error(f"Error during complete loading process: {e}")
        raise

    return results


if __name__ == "__main__":
    # Пример использования при прямом запуске модуля
    try:
        results = main_load_process()
        print("Loading process completed successfully:")
        print(f"- Data quality score: {results['staging_validation'].get('data_quality_score', 0)}%")
        print(f"- Records loaded to MART: {results['mart_loading']}")
        print(f"- Records cleaned from STAGING: {results['cleanup']}")
        print(f"- Cities in MART: {results['mart_statistics'].get('cities_covered', {}).get('count', 0)}")

    except Exception as e:
        print(f"Loading process failed: {e}")
        sys.exit(1)