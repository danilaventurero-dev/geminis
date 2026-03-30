"""
Motor de backtest - ejecuta simulaciones históricas.
"""

import asyncio
from typing import List, Dict, Any, Optional
from datetime import datetime
from sqlalchemy import text
import structlog

from ..database_manager import DatabaseManager
from .config import BacktestConfig
from .metrics import BacktestMetrics

logger = structlog.get_logger()


class BacktestEngine:
    """Motor de backtest para validación del modelo."""
    
    def __init__(self, db: DatabaseManager, config: BacktestConfig):
        """
        Inicializar motor de backtest.
        
        Args:
            db: Gestor de base de datos
            config: Configuración del backtest
        """
        self.db = db
        self.config = config
        self.picks: List[Dict[str, Any]] = []
        self.metrics: Optional[BacktestMetrics] = None
    
    async def load_historical_picks(self) -> List[Dict[str, Any]]:
        """
        Cargar picks históricos desde la base de datos.
        
        Returns:
            Lista de picks históricos
        """
        logger.info("Loading historical picks", config=str(self.config))
        
        # Construir query con filtros
        filters = []
        params = {}
        
        # Filtro de edge
        filters.append("edge >= :edge_min")
        params['edge_min'] = self.config.edge_min
        
        if self.config.edge_max:
            filters.append("edge <= :edge_max")
            params['edge_max'] = self.config.edge_max
        
        # Filtro de odds
        filters.append("opening_odds >= :odds_min")
        filters.append("opening_odds <= :odds_max")
        params['odds_min'] = self.config.odds_min
        params['odds_max'] = self.config.odds_max
        
        # Filtro de probabilidad
        filters.append("model_probability >= :prob_min")
        params['prob_min'] = self.config.prob_min
        
        # Filtro de goal lines
        if self.config.goal_lines:
            placeholders = ','.join([f':gl_{i}' for i in range(len(self.config.goal_lines))])
            filters.append(f"goal_line IN ({placeholders})")
            for i, gl in enumerate(self.config.goal_lines):
                params[f'gl_{i}'] = gl
        
        # Filtro de ligas
        if self.config.allowed_leagues:
            placeholders = ','.join([f':league_{i}' for i in range(len(self.config.allowed_leagues))])
            filters.append(f"competition IN ({placeholders})")
            for i, league in enumerate(self.config.allowed_leagues):
                params[f'league_{i}'] = league
        
        # Filtro de fechas
        if self.config.start_date:
            filters.append("match_date >= :start_date")
            params['start_date'] = self.config.start_date
        
        if self.config.end_date:
            filters.append("match_date <= :end_date")
            params['end_date'] = self.config.end_date
        
        # Solo picks con resultado
        filters.append("result IS NOT NULL")
        
        where_clause = " AND ".join(filters)
        
        query = text(f"""
            SELECT 
                id,
                match_id,
                home_team,
                away_team,
                competition,
                match_date,
                goal_line,
                bet_type,
                xg_home,
                xg_away,
                xg_total,
                opening_odds,
                closing_odds,
                model_probability,
                market_probability,
                edge,
                stake,
                result,
                profit_loss,
                clv,
                created_at
            FROM value_picks
            WHERE {where_clause}
            ORDER BY match_date ASC
        """)
        
        async with self.db._get_session() as session:
            result = await session.execute(query, params)
            rows = result.fetchall()
        
        picks = []
        for row in rows:
            picks.append({
                'id': row[0],
                'match_id': row[1],
                'home_team': row[2],
                'away_team': row[3],
                'competition': row[4],
                'match_date': row[5],
                'goal_line': float(row[6]),
                'bet_type': row[7],
                'xg_home': float(row[8]) if row[8] else None,
                'xg_away': float(row[9]) if row[9] else None,
                'xg_total': float(row[10]) if row[10] else None,
                'opening_odds': float(row[11]),
                'closing_odds': float(row[12]) if row[12] else None,
                'model_probability': float(row[13]),
                'market_probability': float(row[14]) if row[14] else None,
                'edge': float(row[15]),
                'stake': float(row[16]),
                'result': row[17],
                'profit_loss': float(row[18]) if row[18] else None,
                'clv': float(row[19]) if row[19] else None,
                'created_at': row[20]
            })
        
        logger.info("Historical picks loaded", count=len(picks))
        
        return picks
    
    def calculate_kelly_stake(self, pick: Dict[str, Any], bankroll: float) -> float:
        """
        Calcular stake usando criterio de Kelly.
        
        Kelly = (p * odds - 1) / (odds - 1)
        
        Args:
            pick: Información del pick
            bankroll: Bankroll actual
            
        Returns:
            Stake calculado
        """
        p = pick['model_probability']
        odds = pick['opening_odds']
        
        # Kelly completo
        kelly = (p * odds - 1) / (odds - 1)
        
        # Aplicar fracción de Kelly (conservador)
        kelly_fraction = kelly * self.config.kelly_fraction
        
        # Limitar a máximo 5% del bankroll
        kelly_fraction = min(kelly_fraction, 0.05)
        
        # Stake mínimo de 1000 CLP
        stake = max(bankroll * kelly_fraction, 1000.0)
        
        return stake
    
    async def run(self) -> BacktestMetrics:
        """
        Ejecutar backtest completo.
        
        Returns:
            Métricas del backtest
        """
        logger.info("Starting backtest", config=str(self.config))
        
        # Cargar picks históricos
        self.picks = await self.load_historical_picks()
        
        if len(self.picks) < self.config.min_picks:
            logger.warning(
                "Insufficient picks for backtest",
                picks_found=len(self.picks),
                min_required=self.config.min_picks
            )
        
        # Simular apuestas
        bankroll = self.config.initial_bankroll
        bankroll_history = [bankroll]
        
        for pick in self.picks:
            # Calcular stake según configuración
            if self.config.stake_type == "kelly":
                stake = self.calculate_kelly_stake(pick, bankroll)
                pick['stake'] = stake
            else:
                stake = self.config.fixed_stake
            
            # Aplicar resultado
            if pick['result'] == 'won':
                profit = stake * (pick['opening_odds'] - 1)
                bankroll += profit
                pick['profit_loss'] = profit
            elif pick['result'] == 'lost':
                bankroll -= stake
                pick['profit_loss'] = -stake
            else:  # void
                pick['profit_loss'] = 0.0
            
            bankroll_history.append(bankroll)
        
        # Calcular métricas
        self.metrics = BacktestMetrics(self.picks, self.config, bankroll_history)
        
        logger.info(
            "Backtest completed",
            total_picks=len(self.picks),
            roi=f"{self.metrics.roi:.2%}",
            profit=f"{self.metrics.total_profit:,.0f} CLP"
        )
        
        return self.metrics
