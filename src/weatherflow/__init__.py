"""
WeatherFlow DWH - Data pipeline for weather monitoring
"""

__version__ = '0.1.0'
__author__ = 'WeatherFlow Team'

# Import main functions for easier access
from .orchestration.main_orchestrator import main
from .visualization.dashboard import start_dashboard

__all__ = ['main', 'start_dashboard']