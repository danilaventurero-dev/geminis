"""
Configuración para el sistema de backtest.
"""

from dataclasses import dataclass
from typing import List, Optional


@dataclass
class BacktestConfig:
    """Configuración de parámetros para backtest."""
    
    # Filtros de picks
    edge_min: float = 0.10  # 10% mínimo
    edge_max: Optional[float] = None  # Sin límite superior por defecto
    
    # Filtros de cuotas
    odds_min: float = 1.50
    odds_max: float = 3.50
    
    # Filtros de probabilidad
    prob_min: float = 0.45  # 45% mínimo
    
    # Filtros de líneas de gol
    goal_lines: Optional[List[float]] = None  # None = todas las líneas
    
    # Filtros de ligas
    allowed_leagues: Optional[List[str]] = None  # None = todas las ligas
    
    # Gestión de bankroll
    stake_type: str = "fixed"  # "fixed" o "kelly"
    fixed_stake: float = 5000.0  # CLP
    kelly_fraction: float = 0.25  # 25% del Kelly completo (conservador)
    initial_bankroll: float = 100000.0  # CLP
    
    # Período de backtest
    start_date: Optional[str] = None  # YYYY-MM-DD
    end_date: Optional[str] = None  # YYYY-MM-DD
    
    # Criterios de validación
    min_picks: int = 500  # Mínimo de picks para validar
    target_roi: float = 0.03  # 3% ROI objetivo
    
    def __post_init__(self):
        """Validar configuración."""
        if self.edge_min < 0 or self.edge_min > 1:
            raise ValueError("edge_min debe estar entre 0 y 1")
        
        if self.odds_min <= 1.0:
            raise ValueError("odds_min debe ser mayor a 1.0")
        
        if self.odds_max <= self.odds_min:
            raise ValueError("odds_max debe ser mayor a odds_min")
        
        if self.prob_min < 0 or self.prob_min > 1:
            raise ValueError("prob_min debe estar entre 0 y 1")
        
        if self.stake_type not in ["fixed", "kelly"]:
            raise ValueError("stake_type debe ser 'fixed' o 'kelly'")
        
        if self.kelly_fraction <= 0 or self.kelly_fraction > 1:
            raise ValueError("kelly_fraction debe estar entre 0 y 1")
    
    def to_dict(self) -> dict:
        """Convertir configuración a diccionario."""
        return {
            'edge_min': self.edge_min,
            'edge_max': self.edge_max,
            'odds_min': self.odds_min,
            'odds_max': self.odds_max,
            'prob_min': self.prob_min,
            'goal_lines': self.goal_lines,
            'allowed_leagues': self.allowed_leagues,
            'stake_type': self.stake_type,
            'fixed_stake': self.fixed_stake,
            'kelly_fraction': self.kelly_fraction,
            'initial_bankroll': self.initial_bankroll,
            'start_date': self.start_date,
            'end_date': self.end_date,
            'min_picks': self.min_picks,
            'target_roi': self.target_roi
        }
    
    @classmethod
    def from_dict(cls, config_dict: dict) -> 'BacktestConfig':
        """Crear configuración desde diccionario."""
        return cls(**config_dict)
    
    def __str__(self) -> str:
        """Representación en string de la configuración."""
        lines = [
            "Backtest Configuration:",
            f"  Edge: {self.edge_min:.1%} - {self.edge_max:.1%}" if self.edge_max else f"  Edge: >= {self.edge_min:.1%}",
            f"  Odds: {self.odds_min:.2f} - {self.odds_max:.2f}",
            f"  Probability: >= {self.prob_min:.1%}",
            f"  Goal Lines: {self.goal_lines if self.goal_lines else 'All'}",
            f"  Leagues: {len(self.allowed_leagues) if self.allowed_leagues else 'All'}",
            f"  Stake: {self.stake_type.upper()} ({self.fixed_stake:,.0f} CLP)" if self.stake_type == "fixed" else f"  Stake: KELLY ({self.kelly_fraction:.1%} fraction)",
            f"  Bankroll: {self.initial_bankroll:,.0f} CLP",
            f"  Period: {self.start_date or 'All'} to {self.end_date or 'Now'}",
            f"  Min Picks: {self.min_picks}",
            f"  Target ROI: {self.target_roi:.1%}"
        ]
        return "\n".join(lines)


# Configuraciones predefinidas

DEFAULT_CONFIG = BacktestConfig()

CONSERVATIVE_CONFIG = BacktestConfig(
    edge_min=0.08,  # 8% mínimo
    odds_min=1.60,
    odds_max=2.50,
    prob_min=0.50,  # 50% mínimo
    goal_lines=[1.5, 2.5],  # Solo líneas estándar
    stake_type="fixed",
    fixed_stake=5000.0
)

AGGRESSIVE_CONFIG = BacktestConfig(
    edge_min=0.05,  # 5% mínimo
    odds_min=1.40,
    odds_max=5.00,
    prob_min=0.40,  # 40% mínimo
    goal_lines=None,  # Todas las líneas
    stake_type="kelly",
    kelly_fraction=0.25
)

HIGH_CONFIDENCE_CONFIG = BacktestConfig(
    edge_min=0.10,  # 10% mínimo
    odds_min=1.70,
    odds_max=2.80,
    prob_min=0.55,  # 55% mínimo
    goal_lines=[2.5],  # Solo GL 2.5
    allowed_leagues=[
        "UEFA Champions League",
        "UEFA Europa League",
        "La Liga",
        "Ligue 1"
    ],
    stake_type="fixed",
    fixed_stake=5000.0
)
