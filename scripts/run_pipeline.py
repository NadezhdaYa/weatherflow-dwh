#!/usr/bin/env python3
"""
Main script to run the WeatherFlow DWH pipeline
"""

import os
import sys

# Добавляем корневую директорию проекта в Python path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

try:
    from src.weatherflow.orchestration.main_orchestrator import main
except ImportError as e:
    print(f"Import error: {e}")
    print("Current Python path:")
    for path in sys.path:
        print(f"  {path}")
    sys.exit(1)

if __name__ == "__main__":
    print("WeatherFlow DWH Pipeline Runner")
    print("=" * 40)
    main()