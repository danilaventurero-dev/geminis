"""
Módulo de backtest para validación del modelo.
"""

from .config import BacktestConfig
from .engine import BacktestEngine
from .metrics import BacktestMetrics

__all__ = [
    'BacktestConfig',
    'BacktestEngine',
    'BacktestMetrics',
]
