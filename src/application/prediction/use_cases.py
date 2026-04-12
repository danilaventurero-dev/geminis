"""
Use cases for the prediction pipeline migration.

The goal is to keep API-Football usage efficient by fetching odds once per
league and reusing them for all matches in the same batch.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Awaitable, Callable, Dict, List, Optional, Protocol
from uuid import UUID

from src.odds_extractor import OddsExtractor
from src.timezone_utils import get_chile_today
from src.workflow.models import OddsData


def _select_best_line(lines: List['PredictionLineResult']) -> Optional['PredictionLineResult']:
    """
    Seleccionar el mejor pick de una lista de líneas usando criterios de calidad.
    
    Criterios (mismos que PickSelector):
    - Edge >= 10%
    - Odds entre 1.50 y 3.50
    - Probabilidad >= 45%
    
    Desempates:
    1. Mayor EV
    2. Mayor edge
    3. Mayor probabilidad
    4. Línea más estándar (2.5 > 1.5 > 3.5 > 0.5 > 4.5)
    """
    STANDARD_LINES = [2.5, 1.5, 3.5, 0.5, 4.5]
    
    def _line_score(line: PredictionLineResult) -> tuple:
        # Returns (is_valid, ev, edge, prob, line_score)
        edge = line.value_edge or 0
        odds = line.over_odds if line.value_bet_type == 'over' else line.under_odds
        prob = line.model_prob_over if line.value_bet_type == 'over' else line.model_prob_under
        
        # Filter criteria
        if edge < 0.10:  # 10% min edge
            return (False, 0, 0, 0, 0)
        if odds is not None and (odds < 1.50 or odds > 3.50):
            return (False, 0, 0, 0, 0)
        if prob is not None and prob < 0.45:  # 45% min prob
            return (False, 0, 0, 0, 0)
        
        # Calculate EV: (prob * (odds - 1)) - ((1 - prob) * 1)
        ev = (prob * (odds - 1)) - ((1 - prob) * 1) if odds else 0
        
        # Line preference score
        try:
            line_idx = STANDARD_LINES.index(line.goal_line)
            line_score = len(STANDARD_LINES) - line_idx
        except ValueError:
            line_score = 0
        
        return (True, ev, edge, prob, line_score)
    
    if not lines:
        return None
    
    # Get only lines with value bets
    value_lines = [l for l in lines if l.value_bet_type]
    if not value_lines:
        return None
    
    # Sort by score tuple (descending) - higher is better
    value_lines.sort(key=_line_score, reverse=True)
    
    return value_lines[0] if _line_score(value_lines[0])[0] else None


@dataclass(frozen=True)
class PredictableMatch:
    match_id: UUID
    match_external_id: int
    league_id: UUID
    league_external_id: int
    league_name: str
    country: str
    season: int
    home_team: str
    away_team: str
    kickoff_time: datetime
    status: str
    home_team_id: Optional[UUID]
    away_team_id: Optional[UUID]


@dataclass(frozen=True)
class PredictionLineResult:
    goal_line: float
    bookmaker: str
    over_odds: float
    under_odds: float
    fair_prob_over: float
    fair_prob_under: float
    model_prob_over: float
    model_prob_under: float
    value_bet_type: Optional[str] = None
    value_edge: Optional[float] = None
    stake: Optional[float] = None


@dataclass
class PredictionMatchResult:
    match_id: UUID
    match_external_id: int
    league_id: UUID
    league_external_id: int
    league_name: str
    country: str
    season: int
    home_team: str
    away_team: str
    kickoff_time: datetime
    lines: List[PredictionLineResult] = field(default_factory=list)
    best_line: Optional[PredictionLineResult] = None
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)


@dataclass
class PredictionBatchResult:
    target_date: date
    total_matches: int = 0
    matches_processed: int = 0
    predictions_generated: int = 0
    value_bets_identified: int = 0
    warnings: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    matches: List[PredictionMatchResult] = field(default_factory=list)


@dataclass
class PredictionExecutionHooks:
    on_match_started: Optional[Callable[[PredictableMatch], Awaitable[None]]] = None
    on_match_finished: Optional[Callable[[PredictableMatch, PredictionMatchResult, PredictionBatchResult], Awaitable[None]]] = None


class PredictionRepositoryPort(Protocol):
    async def get_matches_for_date(self, target_date: date) -> List[PredictableMatch]:
        raise NotImplementedError

    async def get_match_by_id(self, match_id: UUID) -> Optional[PredictableMatch]:
        raise NotImplementedError


class OddsBatchPort(Protocol):
    async def fetch_odds_for_league(self, league_external_id: int, season: int) -> Dict[int, Dict]:
        raise NotImplementedError


class PredictionEnginePort(Protocol):
    async def generate_prediction(
        self,
        match_id: UUID,
        home_team: str,
        away_team: str,
        league_id: UUID,
        goal_line: float,
        home_team_id: UUID = None,
        away_team_id: UUID = None,
        season: int = None,
    ):
        raise NotImplementedError


class ValueDetectorPort(Protocol):
    async def detect_value(
        self,
        match_id: UUID,
        home_team: str,
        away_team: str,
        match_date: datetime,
        goal_line: float,
        model_prob_over: float,
        model_prob_under: float,
        implied_prob_over: float,
        implied_prob_under: float,
        market_odds_over: float,
        market_odds_under: float,
        expected_home_goals: float,
        expected_away_goals: float,
    ):
        raise NotImplementedError


class MarginRemoverPort(Protocol):
    def remove_margin(self, over_odds: float, under_odds: float):
        raise NotImplementedError


class PredictMatchesUseCase:
    def __init__(
        self,
        repository: PredictionRepositoryPort,
        odds_provider: OddsBatchPort,
        prediction_engine: PredictionEnginePort,
        value_detector: ValueDetectorPort,
        margin_remover: MarginRemoverPort,
    ):
        self.repository = repository
        self.odds_provider = odds_provider
        self.prediction_engine = prediction_engine
        self.value_detector = value_detector
        self.margin_remover = margin_remover

    async def execute_for_date(
        self,
        target_date: Optional[date] = None,
        hooks: Optional[PredictionExecutionHooks] = None,
    ) -> PredictionBatchResult:
        selected_date = target_date or get_chile_today()
        matches = await self.repository.get_matches_for_date(selected_date)
        return await self._execute(matches, selected_date, hooks=hooks)

    async def execute_for_match(
        self,
        match_id: UUID,
        hooks: Optional[PredictionExecutionHooks] = None,
    ) -> PredictionBatchResult:
        match = await self.repository.get_match_by_id(match_id)
        if not match:
            return PredictionBatchResult(target_date=get_chile_today(), errors=[f"Match {match_id} no encontrado"])
        return await self._execute([match], match.kickoff_time.date(), hooks=hooks)

    async def _execute(
        self,
        matches: List[PredictableMatch],
        target_date: date,
        hooks: Optional[PredictionExecutionHooks] = None,
    ) -> PredictionBatchResult:
        result = PredictionBatchResult(target_date=target_date, total_matches=len(matches))
        if not matches:
            return result

        odds_cache: Dict[int, Dict[int, Dict]] = {}
        for match in matches:
            if hooks and hooks.on_match_started:
                await hooks.on_match_started(match)

            league_odds = odds_cache.get(match.league_external_id)
            if league_odds is None:
                league_odds = await self.odds_provider.fetch_odds_for_league(match.league_external_id, match.season)
                odds_cache[match.league_external_id] = league_odds

            fixture_odds = league_odds.get(match.match_external_id)
            match_result = PredictionMatchResult(
                match_id=match.match_id,
                match_external_id=match.match_external_id,
                league_id=match.league_id,
                league_external_id=match.league_external_id,
                league_name=match.league_name,
                country=match.country,
                season=match.season,
                home_team=match.home_team,
                away_team=match.away_team,
                kickoff_time=match.kickoff_time,
            )

            if not fixture_odds:
                fixture_lookup = getattr(self.odds_provider, "fetch_odds_for_fixtures", None)
                if fixture_lookup:
                    fixture_odds_map = await fixture_lookup([match.match_external_id])
                    fixture_odds = fixture_odds_map.get(match.match_external_id)

            if not fixture_odds:
                warning = f"Sin odds para {match.home_team} vs {match.away_team} ({match.league_name})"
                match_result.warnings.append(warning)
                result.warnings.append(warning)
                result.matches.append(match_result)
                result.matches_processed += 1
                continue

            totals = OddsExtractor.extract_totals_odds(fixture_odds)
            if not totals:
                warning = f"No hay mercados de totales para {match.home_team} vs {match.away_team}"
                match_result.warnings.append(warning)
                result.warnings.append(warning)
                result.matches.append(match_result)
                result.matches_processed += 1
                continue

            for total in totals:
                fair_over, fair_under = self.margin_remover.remove_margin(total["over_odds"], total["under_odds"])
                try:
                    prediction = await self.prediction_engine.generate_prediction(
                        match.match_id,
                        match.home_team,
                        match.away_team,
                        match.league_id,
                        total["goal_line"],
                        match.home_team_id,
                        match.away_team_id,
                        match.season,
                    )
                except Exception as exc:
                    error = f"Goal line {total['goal_line']}: {exc}"
                    match_result.errors.append(error)
                    result.errors.append(error)
                    continue

                try:
                    value_bet = await self.value_detector.detect_value(
                        match.match_id,
                        match.home_team,
                        match.away_team,
                        match.kickoff_time,
                        total["goal_line"],
                        prediction.model_prob_over,
                        prediction.model_prob_under,
                        fair_over,
                        fair_under,
                        total["over_odds"],
                        total["under_odds"],
                        prediction.expected_home_goals,
                        prediction.expected_away_goals,
                    )
                except Exception as exc:
                    error = f"value detection failed for {match.home_team} vs {match.away_team} ({total['goal_line']}): {exc}"
                    match_result.errors.append(error)
                    result.errors.append(error)
                    continue

                match_result.lines.append(
                    PredictionLineResult(
                        goal_line=total["goal_line"],
                        bookmaker=total["bookmaker"],
                        over_odds=total["over_odds"],
                        under_odds=total["under_odds"],
                        fair_prob_over=fair_over,
                        fair_prob_under=fair_under,
                        model_prob_over=prediction.model_prob_over,
                        model_prob_under=prediction.model_prob_under,
                        value_bet_type=getattr(value_bet, 'bet_type', None),
                        value_edge=getattr(value_bet, 'edge', None),
                        stake=getattr(value_bet, 'stake', None),
                    )
                )

                result.predictions_generated += 1
                if value_bet:
                    result.value_bets_identified += 1

            # Select best pick per match using PickSelector
            match_result.best_line = _select_best_line(match_result.lines)

            result.matches.append(match_result)
            result.matches_processed += 1

            if hooks and hooks.on_match_finished:
                await hooks.on_match_finished(match, match_result, result)

        return result
