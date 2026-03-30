"""
Walk-Forward Backtester: Simula el pipeline de predicción en orden cronológico.

A diferencia de BacktestEngine (que carga picks post-hoc de value_picks),
WalkForwardBacktester recalcula el pipeline completo para cada partido
usando SOLO datos disponibles hasta la fecha del kickoff (sin look-ahead).

Orden: kickoff UTC ascendente.
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from src.backtest.config import BacktestConfig
from src.database_manager import DatabaseManager
from src.domain.services.lambda_calculator import LambdaCalculator
from src.domain.services.poisson_model import PoissonModel
from src.expected_goals_engine import ExpectedGoalsEngine
from src.league_statistics_service import LeagueStatisticsService
from src.pick_selector import PickSelector
from src.prediction_models import LambdaConfig, MatchPredictionRequest
from src.team_statistics_service import TeamStatisticsService

logger = logging.getLogger(__name__)


@dataclass
class WalkForwardPick:
    """Un pick generado durante walk-forward."""
    match_id: str
    match_date: datetime  # kickoff UTC
    home_team: str
    away_team: str
    league_name: str
    goal_line: float
    bet_type: str  # 'OVER' o 'UNDER'
    model_prob: float  # prob usada para decisión (raw si no hay calibrador, calibrada si hay)
    market_odds: float
    edge: float
    # Probabilidades separadas (raw vs calibrada)
    model_prob_raw: Optional[float] = None
    model_prob_calibrated: Optional[float] = None
    calibration_version: Optional[str] = None
    calibration_method: Optional[str] = None
    # Resultado real
    actual_home_goals: Optional[int] = None
    actual_away_goals: Optional[int] = None
    actual_total_goals: Optional[int] = None
    result: Optional[str] = None  # 'won', 'lost', 'void'
    profit_loss: Optional[float] = None
    # Lambdas para diagnóstico
    lambda_home: Optional[float] = None
    lambda_away: Optional[float] = None



@dataclass
class WalkForwardResult:
    """Resultado completo del walk-forward."""
    picks: List[WalkForwardPick] = field(default_factory=list)
    skipped_insufficient_data: int = 0
    skipped_no_odds: int = 0
    total_matches_evaluated: int = 0
    config: Optional[BacktestConfig] = None
    # Calibración
    calibration_enabled: bool = False
    calibration_metadata: Optional[Any] = None


class WalkForwardBacktester:
    """
    Backtester walk-forward que simula el proceso real de predicción.

    Ordena partidos por kickoff UTC y para cada uno:
    1. Calcula estadísticas usando SOLO partidos anteriores a T
    2. Ejecuta LambdaCalculator + PoissonModel + PickSelector
    3. Compara predicción con resultado real
    4. Registra el pick con su resultado

    NO usa datos futuros (sin look-ahead bias).
    """

    # Mínimo de partidos previos de un equipo para generar predicción
    MIN_PRIOR_MATCHES = 3

    def __init__(
        self,
        db: DatabaseManager,
        config: BacktestConfig,
        lambda_config: LambdaConfig = None,
        enable_calibration: bool = False,
        calibration_min_samples: int = 30,
    ):
        self.db = db
        self.config = config
        self.lambda_config = lambda_config or LambdaConfig()
        self.enable_calibration = enable_calibration
        self.calibration_min_samples = calibration_min_samples

    async def run(
        self,
        season: int,
        start_date: Optional[datetime] = None,
        league_ids: Optional[List[int]] = None,
    ) -> WalkForwardResult:
        """
        Ejecuta walk-forward backtesting.

        Args:
            season: Temporada a evaluar
            start_date: Fecha mínima de kickoff UTC para evaluar partidos
            league_ids: external_ids de ligas a incluir (None = todas)

        Returns:
            WalkForwardResult con todos los picks y métricas
        """
        result = WalkForwardResult(config=self.config)
        matches = await self._load_matches(season, league_ids)

        for match in matches:
            match_date = match["fecha"]

            # Filtrar por start_date si se proporcionó
            if start_date and match_date < start_date:
                continue

            result.total_matches_evaluated += 1

            # Verificar que hay odds disponibles
            if not self._has_odds(match):
                result.skipped_no_odds += 1
                continue

            # cutoff_date = kickoff del partido (solo datos anteriores)
            cutoff_date = match_date

            pick = await self._calculate_prediction_at_date(
                match, cutoff_date, season
            )

            if pick is None:
                result.skipped_insufficient_data += 1
                continue

            # Evaluar resultado real
            pick = self._evaluate_result(pick, match)
            result.picks.append(pick)

        # Aplicar calibración walk-forward si está habilitada
        if self.enable_calibration and result.picks:
            result = self._apply_walk_forward_calibration(result)

        logger.info(
            "Walk-forward completado: %d picks, %d skipped (datos), %d skipped (odds), %d evaluados, calibración=%s",
            len(result.picks),
            result.skipped_insufficient_data,
            result.skipped_no_odds,
            result.total_matches_evaluated,
            "ON" if self.enable_calibration else "OFF",
        )
        return result

    def _apply_walk_forward_calibration(
        self, result: WalkForwardResult
    ) -> WalkForwardResult:
        """
        Aplica calibración isotónica walk-forward a los picks.

        Para cada pick i, entrena el calibrador SOLO con picks [0..i-1]
        (datos estrictamente anteriores al kickoff del pick i).
        Esto garantiza cero leakage temporal.

        Almacena ambas probabilidades (raw y calibrada) en cada pick.
        El edge se recalcula con la probabilidad calibrada.
        """
        import numpy as np
        from src.domain.services.probability_calibrator import IsotonicCalibrator

        picks = result.picks
        calibrated_count = 0
        last_metadata = None

        for i, pick in enumerate(picks):
            # Guardar prob raw siempre
            pick.model_prob_raw = pick.model_prob

            if i < self.calibration_min_samples:
                # No hay suficientes datos previos para calibrar
                pick.model_prob_calibrated = None
                pick.calibration_version = None
                pick.calibration_method = None
                continue

            # Entrenar calibrador con picks ANTERIORES a este
            prior_picks = picks[:i]
            prior_probs = np.array([p.model_prob_raw for p in prior_picks])
            prior_outcomes = np.array([
                1.0 if p.result == "won" else 0.0 for p in prior_picks
            ])

            calibrator = IsotonicCalibrator(
                min_training_samples=self.calibration_min_samples
            )
            metadata = calibrator.fit(
                prior_probs, prior_outcomes,
                cutoff_date=pick.match_date,
            )

            if not calibrator.is_fitted:
                pick.model_prob_calibrated = None
                pick.calibration_version = None
                pick.calibration_method = None
                continue

            # Calibrar la probabilidad raw de este pick
            cal_prob = calibrator.predict(pick.model_prob_raw)
            pick.model_prob_calibrated = cal_prob
            pick.calibration_version = f"isotonic_v1_trained_until_{pick.match_date.strftime('%Y_%m_%d')}"
            pick.calibration_method = "isotonic"

            # Recalcular edge con probabilidad calibrada
            implied_prob = 1.0 / pick.market_odds
            pick.edge = cal_prob - implied_prob

            # Actualizar model_prob al calibrado para métricas downstream
            pick.model_prob = cal_prob

            calibrated_count += 1
            last_metadata = metadata

        result.calibration_enabled = True
        result.calibration_metadata = last_metadata

        logger.info(
            "Calibración walk-forward aplicada: %d/%d picks calibrados (min_samples=%d)",
            calibrated_count, len(picks), self.calibration_min_samples,
        )
        return result

        logger.info(
            "Walk-forward completado: %d picks, %d skipped (datos), %d skipped (odds), %d evaluados",
            len(result.picks),
            result.skipped_insufficient_data,
            result.skipped_no_odds,
            result.total_matches_evaluated,
        )
        return result

    async def _load_matches(
        self, season: int, league_ids: Optional[List[int]] = None
    ) -> List[Dict[str, Any]]:
        """
        Carga partidos FT ordenados por fecha UTC ascendente.

        Solo incluye partidos con:
        - status = 'FT'
        - mapping a API-Football
        - home_xg y away_xg no nulos (datos limpios de Sprint 1)

        Nota: El filtro xG aplica al partido TARGET que se evalúa,
        no a los partidos históricos usados para calcular estadísticas.
        """
        async with self.db._get_session() as session:
            from sqlalchemy import text

            league_filter = ""
            params: Dict[str, Any] = {"season": season}

            if league_ids:
                league_filter = "AND l.external_id = ANY(:league_ids)"
                params["league_ids"] = league_ids

            query = text(f"""
                SELECT
                    m.id, m.fecha, m.home_team, m.away_team,
                    m.home_goals, m.away_goals, m.home_xg, m.away_xg,
                    m.odds_over_25, m.odds_under_25, m.goal_line,
                    l.name as league_name, l.external_id as league_external_id,
                    m.league_id, m.home_team_id, m.away_team_id
                FROM matches m
                JOIN leagues l ON m.league_id = l.id
                INNER JOIN match_external_mappings mem
                    ON mem.internal_match_id = m.id AND mem.source = 'api_football'
                WHERE m.status = 'FT'
                AND l.season = :season
                AND m.home_xg IS NOT NULL AND m.away_xg IS NOT NULL
                {league_filter}
                ORDER BY m.fecha ASC
            """)

            rows = await session.execute(query, params)
            columns = rows.keys()
            return [dict(zip(columns, row)) for row in rows.fetchall()]

    async def _calculate_prediction_at_date(
        self,
        match: Dict[str, Any],
        cutoff_date: datetime,
        season: int,
    ) -> Optional[WalkForwardPick]:
        """
        Calcula predicción para un partido usando solo datos hasta cutoff_date.

        Crea instancias de TeamStatisticsService y LeagueStatisticsService
        y pasa reference_date=cutoff_date al ExpectedGoalsEngine para que
        las queries filtren fecha < cutoff_date.

        Returns:
            WalkForwardPick si se pudo generar predicción, None si datos insuficientes
        """
        home_team_id = match.get("home_team_id")
        away_team_id = match.get("away_team_id")
        league_id = match["league_id"]

        if not home_team_id or not away_team_id:
            logger.debug(
                "Sin team_ids para %s vs %s", match["home_team"], match["away_team"]
            )
            return None

        # Verificar mínimo de partidos previos
        prior_count = await self._count_prior_matches(
            home_team_id, away_team_id, league_id, cutoff_date, season
        )
        if prior_count < self.MIN_PRIOR_MATCHES:
            logger.debug(
                "Datos insuficientes (%d partidos) para %s vs %s",
                prior_count,
                match["home_team"],
                match["away_team"],
            )
            return None

        # Crear servicios con el mismo db
        team_stats = TeamStatisticsService(self.db)
        league_stats = LeagueStatisticsService(self.db)
        lambda_calc = LambdaCalculator(self.lambda_config)

        engine = ExpectedGoalsEngine(
            team_stats_service=team_stats,
            league_stats_service=league_stats,
            lambda_calculator=lambda_calc,
        )

        # Construir request con reference_date = cutoff
        request = MatchPredictionRequest(
            match_id=match["id"] if isinstance(match["id"], UUID) else UUID(str(match["id"])),
            home_team=match["home_team"],
            away_team=match["away_team"],
            home_team_id=home_team_id if isinstance(home_team_id, UUID) else UUID(str(home_team_id)),
            away_team_id=away_team_id if isinstance(away_team_id, UUID) else UUID(str(away_team_id)),
            league_id=league_id if isinstance(league_id, UUID) else UUID(str(league_id)),
            reference_date=cutoff_date,
            season=season,
        )

        xg_result = await engine.calculate_expected_goals(request)

        if xg_result.error_message or xg_result.expected_home_goals is None:
            logger.debug(
                "Error xG para %s vs %s: %s",
                match["home_team"],
                match["away_team"],
                xg_result.error_message,
            )
            return None

        lambda_home = xg_result.expected_home_goals
        lambda_away = xg_result.expected_away_goals

        # Calcular probabilidades Poisson para todas las líneas disponibles
        goal_line = float(match.get("goal_line") or 2.5)
        over_odds = float(match["odds_over_25"])
        under_odds = float(match["odds_under_25"])

        poisson_result = PoissonModel.calculate_with_market(
            lambda_home, lambda_away, goal_line, over_odds, under_odds,
            rho=self.lambda_config.rho_dixon_coles,
        )

        # Construir value bet dict para PickSelector
        stake = self.config.fixed_stake
        bet = {
            "match": f"{match['home_team']} vs {match['away_team']}",
            "match_id": str(match["id"]),
            "goal_line": goal_line,
            "bet_type": poisson_result.bet_type,
            "model_prob": (
                poisson_result.prob_over
                if poisson_result.bet_type == "OVER"
                else poisson_result.prob_under
            ),
            "odds": (
                over_odds if poisson_result.bet_type == "OVER" else under_odds
            ),
            "edge": poisson_result.edge,
            "stake": stake,
        }

        # Verificar filtros de calidad
        if not PickSelector.is_valid_pick(bet):
            return None

        model_prob = bet["model_prob"]
        market_odds = bet["odds"]
        edge = bet["edge"]

        return WalkForwardPick(
            match_id=str(match["id"]),
            match_date=match["fecha"],
            home_team=match["home_team"],
            away_team=match["away_team"],
            league_name=match["league_name"],
            goal_line=goal_line,
            bet_type=poisson_result.bet_type,
            model_prob=model_prob,
            market_odds=market_odds,
            edge=edge,
            model_prob_raw=model_prob,  # siempre guardar raw
            lambda_home=lambda_home,
            lambda_away=lambda_away,
        )

    def _evaluate_result(
        self, pick: WalkForwardPick, match: Dict[str, Any]
    ) -> WalkForwardPick:
        """Compara predicción con resultado real y calcula profit/loss."""
        home_goals = match["home_goals"]
        away_goals = match["away_goals"]

        if home_goals is None or away_goals is None:
            pick.result = "void"
            pick.profit_loss = 0.0
            return pick

        total_goals = home_goals + away_goals
        pick.actual_home_goals = home_goals
        pick.actual_away_goals = away_goals
        pick.actual_total_goals = total_goals

        threshold = int(pick.goal_line)  # 2.5 -> 2
        is_over = total_goals > threshold

        if pick.bet_type == "OVER":
            won = is_over
        else:
            won = not is_over

        stake = self.config.fixed_stake
        if won:
            pick.result = "won"
            pick.profit_loss = stake * (pick.market_odds - 1)
        else:
            pick.result = "lost"
            pick.profit_loss = -stake

        return pick

    def _has_odds(self, match: Dict[str, Any]) -> bool:
        """Verifica que el partido tenga odds disponibles."""
        return (
            match.get("odds_over_25") is not None
            and match.get("odds_under_25") is not None
            and float(match["odds_over_25"]) > 1.0
            and float(match["odds_under_25"]) > 1.0
        )

    async def _count_prior_matches(
        self,
        home_team_id,
        away_team_id,
        league_id,
        cutoff_date: datetime,
        season: int,
    ) -> int:
        """
        Cuenta el mínimo de partidos previos entre ambos equipos.

        Retorna el mínimo entre partidos del home y del away antes de cutoff.
        """
        async with self.db._get_session() as session:
            from sqlalchemy import text

            query = text("""
                SELECT
                    COUNT(*) FILTER (
                        WHERE home_team_id = :home_tid OR away_team_id = :home_tid
                    ) as home_count,
                    COUNT(*) FILTER (
                        WHERE home_team_id = :away_tid OR away_team_id = :away_tid
                    ) as away_count
                FROM matches
                WHERE league_id = :league_id
                AND fecha < :cutoff
                AND status = 'FT'
                AND home_goals IS NOT NULL
            """)

            result = await session.execute(query, {
                "home_tid": str(home_team_id),
                "away_tid": str(away_team_id),
                "league_id": league_id,
                "cutoff": cutoff_date,
            })
            row = result.fetchone()
            if not row:
                return 0
            return min(row[0], row[1])
