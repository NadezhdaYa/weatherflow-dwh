#!/usr/bin/env python3
"""
Dashboard for weather data visualization with port conflict handling
"""

import dash
from dash import dcc, html
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import sqlite3
import pandas as pd
import os
import sys
import socket
import time

# Добавляем путь для импорта
project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
sys.path.insert(0, project_root)


def get_db_path():
    """Get database path"""
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    data_dir = os.path.join(project_root, 'data')
    os.makedirs(data_dir, exist_ok=True)
    return os.path.join(data_dir, 'weather.db')


def is_port_in_use(port: int) -> bool:
    """Check if port is already in use"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(('localhost', port))
            return False
        except socket.error:
            return True


def find_available_port(start_port: int = 8050, max_attempts: int = 10) -> int:
    """Find an available port starting from start_port"""
    for port in range(start_port, start_port + max_attempts):
        if not is_port_in_use(port):
            return port
    raise Exception(f"No available ports found in range {start_port}-{start_port + max_attempts - 1}")


def load_weather_data():
    """Load weather data from database"""
    try:
        db_path = get_db_path()
        conn = sqlite3.connect(db_path)

        # Загружаем данные из витрины
        df_daily = pd.read_sql_query("""
            SELECT city_name, date, avg_temperature, max_temperature, min_temperature,
                   avg_humidity, avg_pressure, avg_wind_speed, measurements_count
            FROM fact_daily_weather 
            ORDER BY date DESC 
            LIMIT 100
        """, conn)

        # Загружаем последние данные из staging для текущей погоды
        df_current = pd.read_sql_query("""
            SELECT city_name, timestamp, temperature_celsius, humidity, 
                   pressure_hpa, wind_speed_ms, weather_condition
            FROM stg_weather_data 
            WHERE timestamp >= datetime('now', '-1 hour')
            ORDER BY timestamp DESC
        """, conn)

        conn.close()
        return df_daily, df_current

    except Exception as e:
        print(f"Error loading data: {e}")
        return pd.DataFrame(), pd.DataFrame()


def create_dashboard():
    """Create and configure Dash application"""
    app = dash.Dash(__name__, title="WeatherFlow DWH Dashboard")

    # Загружаем данные
    df_daily, df_current = load_weather_data()

    if not df_daily.empty:
        # Создаем график температур
        fig_temperature = px.line(
            df_daily,
            x='date',
            y='avg_temperature',
            color='city_name',
            title='📈 Average Temperature by Day',
            labels={'avg_temperature': 'Temperature (°C)', 'date': 'Date', 'city_name': 'City'},
            template='plotly_white'
        )
        fig_temperature.update_layout(height=400)

        # Создаем график влажности
        fig_humidity = px.line(
            df_daily,
            x='date',
            y='avg_humidity',
            color='city_name',
            title='💧 Average Humidity by Day',
            labels={'avg_humidity': 'Humidity (%)', 'date': 'Date', 'city_name': 'City'},
            template='plotly_white'
        )
        fig_humidity.update_layout(height=400)

        # Текущая погода
        if not df_current.empty:
            current_weather = df_current.groupby('city_name').first().reset_index()
            current_cards = []

            for _, row in current_weather.iterrows():
                card = html.Div([
                    html.H4(row['city_name']),
                    html.P(f"🌡️ {row['temperature_celsius']:.1f}°C"),
                    html.P(f"💧 {row['humidity']}% humidity"),
                    html.P(f"💨 {row['wind_speed_ms']:.1f} m/s wind"),
                    html.P(f"☁️ {row['weather_condition']}")
                ], style={
                    'border': '1px solid #ddd',
                    'padding': '10px',
                    'margin': '5px',
                    'borderRadius': '5px',
                    'backgroundColor': '#f9f9f9'
                })
                current_cards.append(card)
        else:
            current_cards = [html.P("No current weather data available")]

        # Статистика
        stats = html.Div([
            html.H3("📊 Data Statistics"),
            html.P(f"🏙️ Cities monitored: {df_daily['city_name'].nunique()}"),
            html.P(f"📅 Days of data: {df_daily['date'].nunique()}"),
            html.P(f"📈 Total records: {len(df_daily)}"),
            html.P(f"📅 Date range: {df_daily['date'].min()} to {df_daily['date'].max()}")
        ], style={
            'border': '1px solid #ddd',
            'padding': '15px',
            'margin': '10px 0',
            'borderRadius': '5px',
            'backgroundColor': '#f0f8ff'
        })

        app.layout = html.Div([
            html.H1("🌤️ WeatherFlow DWH Dashboard",
                    style={'textAlign': 'center', 'color': '#2c3e50', 'marginBottom': '30px'}),

            html.Div([
                html.H2("🌍 Current Weather", style={'color': '#34495e'}),
                html.Div(current_cards, style={'display': 'flex', 'flexWrap': 'wrap', 'justifyContent': 'center'})
            ], style={'margin': '20px', 'padding': '15px', 'backgroundColor': '#ecf0f1', 'borderRadius': '10px'}),

            stats,

            html.Div([
                dcc.Graph(id='temperature-graph', figure=fig_temperature)
            ], style={'margin': '20px 0'}),

            html.Div([
                dcc.Graph(id='humidity-graph', figure=fig_humidity)
            ], style={'margin': '20px 0'}),

            html.Footer([
                html.P("WeatherFlow DWH - Real-time Weather Monitoring System",
                       style={'textAlign': 'center', 'color': '#7f8c8d', 'marginTop': '30px'})
            ])
        ], style={'padding': '20px', 'fontFamily': 'Arial, sans-serif'})

    else:
        app.layout = html.Div([
            html.H1("🌤️ WeatherFlow DWH Dashboard",
                    style={'textAlign': 'center', 'color': '#2c3e50'}),
            html.Div([
                html.H2("No Data Available", style={'textAlign': 'center', 'color': '#e74c3c'}),
                html.P("Please run the ETL pipeline first to generate data.",
                       style={'textAlign': 'center', 'fontSize': '18px'}),
                html.P("Run: python scripts/run_pipeline.py",
                       style={'textAlign': 'center', 'fontSize': '16px', 'fontFamily': 'monospace'})
            ], style={'textAlign': 'center', 'margin': '50px'})
        ])

    return app


def start_dashboard(host='0.0.0.0', port=8050, debug=False):
    """Start the dashboard server with port conflict handling"""

    # Проверяем доступность порта
    if is_port_in_use(port):
        print(f"⚠️  Port {port} is already in use. Looking for available port...")
        try:
            port = find_available_port(port)
            print(f"✅ Using available port: {port}")
        except Exception as e:
            print(f"❌ {e}")
            print("💡 Please close other applications using ports 8050-8060 or restart your computer")
            return

    app = create_dashboard()

    print("=" * 50)
    print("🌐 WeatherFlow DWH Dashboard")
    print("=" * 50)
    print(f"📍 Local: http://localhost:{port}")
    print(f"🌍 Network: http://{host}:{port}")
    print("🛑 Press Ctrl+C to stop the server")
    print("=" * 50)

    try:
        # Совместимость с разными версиями Dash
        dash_version = getattr(dash, '__version__', '1.0.0')

        if dash_version >= '2.0.0':
            app.run(host=host, port=port, debug=debug)
        else:
            app.run_server(host=host, port=port, debug=debug)

    except KeyboardInterrupt:
        print("\n✅ Dashboard stopped by user")
    except Exception as e:
        print(f"❌ Error starting dashboard: {e}")
        print("💡 Try updating Dash: pip install dash --upgrade")


if __name__ == "__main__":
    start_dashboard()