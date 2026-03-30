"""
Métricas de backtest - cálculo de performance.
"""

from typing import List, Dict, Any
from collections import defaultdict
import math

from .config import BacktestConfig


class BacktestMetrics:
    """Métricas calculadas del backtest."""
    
    def __init__(self, picks: List[Dict[str, Any]], config: BacktestConfig, bankroll_history: List[float]):
        """
        Inicializar métricas.
        
        Args:
            picks: Lista de picks del backtest
            config: Configuración usada
            bankroll_history: Historial de bankroll
        """
        self.picks = picks
        self.config = config
        self.bankroll_history = bankroll_history
        
        # Calcular métricas
        self._calculate_metrics()
    
    def _calculate_metrics(self):
        """Calcular todas las métricas."""
        # Métricas básicas
        self.total_picks = len(self.picks)
        self.won_picks = len([p for p in self.picks if p['result'] == 'won'])
        self.lost_picks = len([p for p in self.picks if p['result'] == 'lost'])
        self.void_picks = len([p for p in self.picks if p['result'] == 'void'])
        
        # Hit rate
        decided_picks = self.won_picks + self.lost_picks
        self.hit_rate = self.won_picks / decided_picks if decided_picks > 0 else 0.0
        
        # Profit/Loss
        self.total_staked = sum(p['stake'] for p in self.picks)
        self.total_profit = sum(p.get('profit_loss', 0.0) for p in self.picks)
        
        # ROI
        self.roi = self.total_profit / self.total_staked if self.total_staked > 0 else 0.0
        
        # Yield (profit por pick)
        self.avg_profit_per_pick = self.total_profit / self.total_picks if self.total_picks > 0 else 0.0
        
        # CLV
        clv_picks = [p for p in self.picks if p.get('clv') is not None]
        self.avg_clv = sum(p['clv'] for p in clv_picks) / len(clv_picks) if clv_picks else 0.0
        
        # Edge promedio
        self.avg_edge = sum(p['edge'] for p in self.picks) / self.total_picks if self.total_picks > 0 else 0.0
        
        # Odds promedio
        self.avg_odds = sum(p['opening_odds'] for p in self.picks) / self.total_picks if self.total_picks > 0 else 0.0
        
        # Bankroll final
        self.final_bankroll = self.bankroll_history[-1] if self.bankroll_history else self.config.initial_bankroll
        self.bankroll_growth = (self.final_bankroll - self.config.initial_bankroll) / self.config.initial_bankroll
        
        # Drawdown máximo
        self.max_drawdown = self._calculate_max_drawdown()
        
        # Sharpe ratio (simplificado)
        self.sharpe_ratio = self._calculate_sharpe_ratio()
        
        # Métricas por liga
        self.metrics_by_league = self._calculate_metrics_by_league()
        
        # Distribución de edges
        self.edge_distribution = self._calculate_edge_distribution()
        
        # Consistencia
        self.is_consistent = self._check_consistency()
        
        # Validación del modelo
        self.is_valid = self._validate_model()
    
    def _calculate_max_drawdown(self) -> float:
        """Calcular drawdown máximo."""
        if len(self.bankroll_history) < 2:
            return 0.0
        
        peak = self.bankroll_history[0]
        max_dd = 0.0
        
        for value in self.bankroll_history:
            if value > peak:
                peak = value
            dd = (peak - value) / peak
            if dd > max_dd:
                max_dd = dd
        
        return max_dd
    
    def _calculate_sharpe_ratio(self) -> float:
        """Calcular Sharpe ratio simplificado."""
        if len(self.picks) < 2:
            return 0.0
        
        returns = [p.get('profit_loss', 0.0) / p['stake'] for p in self.picks]
        
        avg_return = sum(returns) / len(returns)
        
        variance = sum((r - avg_return) ** 2 for r in returns) / len(returns)
        std_dev = math.sqrt(variance)
        
        if std_dev == 0:
            return 0.0
        
        # Sharpe = (avg_return - risk_free_rate) / std_dev
        # Asumimos risk_free_rate = 0
        sharpe = avg_return / std_dev
        
        return sharpe
    
    def _calculate_metrics_by_league(self) -> Dict[str, Dict[str, Any]]:
        """Calcular métricas por liga."""
        leagues = defaultdict(list)
        
        for pick in self.picks:
            leagues[pick['competition']].append(pick)
        
        metrics = {}
        
        for league, league_picks in leagues.items():
            won = len([p for p in league_picks if p['result'] == 'won'])
            lost = len([p for p in league_picks if p['result'] == 'lost'])
            decided = won + lost
            
            total_staked = sum(p['stake'] for p in league_picks)
            total_profit = sum(p.get('profit_loss', 0.0) for p in league_picks)
            
            metrics[league] = {
                'picks': len(league_picks),
                'won': won,
                'lost': lost,
                'hit_rate': won / decided if decided > 0 else 0.0,
                'total_staked': total_staked,
                'total_profit': total_profit,
                'roi': total_profit / total_staked if total_staked > 0 else 0.0,
                'avg_edge': sum(p['edge'] for p in league_picks) / len(league_picks)
            }
        
        return metrics
    
    def _calculate_edge_distribution(self) -> Dict[str, int]:
        """Calcular distribución de edges."""
        distribution = {
            '5-8%': 0,
            '8-12%': 0,
            '12-20%': 0,
            '20%+': 0
        }
        
        for pick in self.picks:
            edge = pick['edge']
            if edge < 0.08:
                distribution['5-8%'] += 1
            elif edge < 0.12:
                distribution['8-12%'] += 1
            elif edge < 0.20:
                distribution['12-20%'] += 1
            else:
                distribution['20%+'] += 1
        
        return distribution
    
    def _check_consistency(self) -> bool:
        """Verificar si el profit es consistente."""
        if len(self.picks) < 100:
            return False
        
        # Dividir en 4 cuartiles
        chunk_size = len(self.picks) // 4
        chunks = [
            self.picks[i:i+chunk_size]
            for i in range(0, len(self.picks), chunk_size)
        ]
        
        # Calcular ROI de cada cuartil
        rois = []
        for chunk in chunks:
            if not chunk:
                continue
            staked = sum(p['stake'] for p in chunk)
            profit = sum(p.get('profit_loss', 0.0) for p in chunk)
            roi = profit / staked if staked > 0 else 0.0
            rois.append(roi)
        
        # Consistente si al menos 3 de 4 cuartiles son positivos
        positive_quarters = sum(1 for roi in rois if roi > 0)
        
        return positive_quarters >= 3
    
    def _validate_model(self) -> bool:
        """Validar si el modelo cumple los criterios."""
        # Criterios de validación
        criteria = {
            'min_picks': self.total_picks >= self.config.min_picks,
            'target_roi': self.roi >= self.config.target_roi,
            'positive_clv': self.avg_clv > 0,
            'consistent': self.is_consistent
        }
        
        # Modelo válido si cumple todos los criterios
        return all(criteria.values())
    
    def summary(self) -> str:
        """Generar resumen de métricas."""
        lines = [
            "="*80,
            "BACKTEST SUMMARY",
            "="*80,
            "",
            f"Total Picks: {self.total_picks}",
            f"Won: {self.won_picks} | Lost: {self.lost_picks} | Void: {self.void_picks}",
            f"Hit Rate: {self.hit_rate:.2%}",
            "",
            f"Total Staked: {self.total_staked:,.0f} CLP",
            f"Total Profit: {self.total_profit:+,.0f} CLP",
            f"ROI: {self.roi:.2%}",
            f"Avg Profit per Pick: {self.avg_profit_per_pick:+,.0f} CLP",
            "",
            f"Avg Edge: {self.avg_edge:.2%}",
            f"Avg CLV: {self.avg_clv:+.2%}",
            f"Avg Odds: {self.avg_odds:.2f}",
            "",
            f"Initial Bankroll: {self.config.initial_bankroll:,.0f} CLP",
            f"Final Bankroll: {self.final_bankroll:,.0f} CLP",
            f"Bankroll Growth: {self.bankroll_growth:+.2%}",
            f"Max Drawdown: {self.max_drawdown:.2%}",
            f"Sharpe Ratio: {self.sharpe_ratio:.2f}",
            "",
            f"Profit Consistency: {'✓ Yes' if self.is_consistent else '✗ No'}",
            f"Model Valid: {'✓ Yes' if self.is_valid else '✗ No'}",
            "",
            "="*80
        ]
        
        return "\n".join(lines)
