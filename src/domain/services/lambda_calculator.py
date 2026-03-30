"""
LambdaCalculator: Cálculo de lambdas para modelo Poisson en 3 capas.

Capa 1 (Estructural): xG/xGA de temporada con smoothing bayesiano
Capa 2 (Reciente): forma reciente con smoothing suave
Capa 3 (Mezcla): ponderación configurable + guardrails

Clase pura de dominio sin dependencias de I/O.
"""

import logging
from typing import Optional, Tuple

from src.prediction_models import (
    LambdaConfig,
    LambdaResult,
    LeagueAverages,
    TeamRecentForm,
    TeamSeasonStatistics,
)

logger = logging.getLogger(__name__)


class LambdaCalculator:
    """Calcula lambda_home y lambda_away para el modelo Poisson."""

    def __init__(self, config: Optional[LambdaConfig] = None):
        self.config = config or LambdaConfig()

    def calculate(
        self,
        home_season: TeamSeasonStatistics,
        away_season: TeamSeasonStatistics,
        home_recent: TeamRecentForm,
        away_recent: TeamRecentForm,
        league_avg: LeagueAverages,
    ) -> LambdaResult:
        """Calcula lambdas en 3 capas. Retorna LambdaResult con componentes intermedios."""
        # Validar promedios de liga
        error = self._validate_league_averages(league_avg)
        if error:
            return self._error_result(error)

        # Determinar si usamos xG real o fallback goles
        used_xg_real = self._has_xg_data(home_season, away_season, league_avg)

        # Validar datos de temporada
        error = self._validate_season_data(home_season, away_season, used_xg_real)
        if error:
            return self._error_result(error)

        # Capa 1: Lambda estructural
        lambda_home_struct, lambda_away_struct = self._calculate_structural_lambdas(
            home_season, away_season, league_avg, used_xg_real
        )

        # Capa 2: Lambda reciente + fallback explícito
        recent_available = self._has_recent_data(
            home_recent, away_recent, used_xg_real
        )

        if recent_available:
            lambda_home_recent, lambda_away_recent = self._calculate_recent_lambdas(
                home_recent, away_recent, league_avg, used_xg_real
            )
            eff_season_w = self.config.season_weight
            eff_recent_w = self.config.recent_weight
        else:
            lambda_home_recent = None
            lambda_away_recent = None
            eff_season_w = 1.0
            eff_recent_w = 0.0
            logger.warning(
                "Forma reciente insuficiente para %s vs %s, usando solo lambda estructural",
                home_season.team_name,
                away_season.team_name,
            )

        # Capa 3: Mezcla final
        lambda_home = eff_season_w * lambda_home_struct
        lambda_away = eff_season_w * lambda_away_struct
        if lambda_home_recent is not None and lambda_away_recent is not None:
            lambda_home += eff_recent_w * lambda_home_recent
            lambda_away += eff_recent_w * lambda_away_recent

        # Guardrails
        lambda_home, lambda_away = self._apply_guardrails(lambda_home, lambda_away)

        return LambdaResult(
            lambda_home=lambda_home,
            lambda_away=lambda_away,
            lambda_home_struct=lambda_home_struct,
            lambda_away_struct=lambda_away_struct,
            lambda_home_recent=lambda_home_recent,
            lambda_away_recent=lambda_away_recent,
            effective_season_weight=eff_season_w,
            effective_recent_weight=eff_recent_w,
            used_xg_real=used_xg_real,
            model_version=self.config.model_version,
        )

    # ── Capa 1: Estructural ──────────────────────────────────────────

    def _calculate_structural_lambdas(
        self,
        home_season: TeamSeasonStatistics,
        away_season: TeamSeasonStatistics,
        league_avg: LeagueAverages,
        use_xg: bool,
    ) -> Tuple[float, float]:
        if use_xg:
            league_home = league_avg.league_avg_home_xg
            league_away = league_avg.league_avg_away_xg
            home_xg_for = home_season.avg_home_xg
            away_xga_away = away_season.avg_away_xga
            away_xg_for = away_season.avg_away_xg
            home_xga_home = home_season.avg_home_xga
            home_matches = home_season.home_matches_count
            away_matches = away_season.away_matches_count
        else:
            # Fallback: usar goles reales
            league_home = league_avg.league_avg_home_goals
            league_away = league_avg.league_avg_away_goals
            home_xg_for = home_season.avg_home_goals_scored
            away_xga_away = away_season.avg_away_goals_conceded
            away_xg_for = away_season.avg_away_goals_scored
            home_xga_home = home_season.avg_home_goals_conceded
            home_matches = home_season.home_matches_count
            away_matches = away_season.away_matches_count

        fw = self.config.fallback_weight

        # Smoothing bayesiano por estadística individual
        s_home_xg_for = self._apply_smoothing(home_xg_for, league_home, home_matches, fw)
        s_away_xga = self._apply_smoothing(away_xga_away, league_home, away_matches, fw)
        s_away_xg_for = self._apply_smoothing(away_xg_for, league_away, away_matches, fw)
        s_home_xga = self._apply_smoothing(home_xga_home, league_away, home_matches, fw)

        # Ratios con clamp
        home_attack = self._clamp_ratio(s_home_xg_for / league_home)
        away_def_weak = self._clamp_ratio(s_away_xga / league_home)
        away_attack = self._clamp_ratio(s_away_xg_for / league_away)
        home_def_weak = self._clamp_ratio(s_home_xga / league_away)

        lambda_home_struct = league_home * home_attack * away_def_weak
        lambda_away_struct = league_away * away_attack * home_def_weak

        return lambda_home_struct, lambda_away_struct

    # ── Capa 2: Reciente ─────────────────────────────────────────────

    def _calculate_recent_lambdas(
        self,
        home_recent: TeamRecentForm,
        away_recent: TeamRecentForm,
        league_avg: LeagueAverages,
        use_xg: bool,
    ) -> Tuple[float, float]:
        if use_xg:
            league_home = league_avg.league_avg_home_xg
            league_away = league_avg.league_avg_away_xg
            home_xg_for = home_recent.last5_home_xg_for
            away_xga = away_recent.last5_away_xga
            away_xg_for = away_recent.last5_away_xg_for
            home_xga = home_recent.last5_home_xga
        else:
            # Fallback: usar goles recientes generales
            league_home = league_avg.league_avg_home_goals
            league_away = league_avg.league_avg_away_goals
            home_xg_for = home_recent.last5_goals_scored
            away_xga = away_recent.last5_goals_conceded
            away_xg_for = away_recent.last5_goals_scored
            home_xga = home_recent.last5_goals_conceded

        fw_recent = self.config.fallback_weight_recent
        home_n = home_recent.home_matches_count if use_xg else home_recent.matches_count
        away_n = away_recent.away_matches_count if use_xg else away_recent.matches_count

        # Smoothing suave (menor peso que temporada)
        s_home_xg = self._apply_smoothing(home_xg_for, league_home, home_n, fw_recent)
        s_away_xga = self._apply_smoothing(away_xga, league_home, away_n, fw_recent)
        s_away_xg = self._apply_smoothing(away_xg_for, league_away, away_n, fw_recent)
        s_home_xga = self._apply_smoothing(home_xga, league_away, home_n, fw_recent)

        home_attack_recent = self._clamp_ratio_recent(s_home_xg / league_home)
        away_def_recent = self._clamp_ratio_recent(s_away_xga / league_home)
        away_attack_recent = self._clamp_ratio_recent(s_away_xg / league_away)
        home_def_recent = self._clamp_ratio_recent(s_home_xga / league_away)

        lambda_home_recent = league_home * home_attack_recent * away_def_recent
        lambda_away_recent = league_away * away_attack_recent * home_def_recent

        return lambda_home_recent, lambda_away_recent

    # ── Utilidades ───────────────────────────────────────────────────

    def _apply_smoothing(
        self, team_value: float, league_avg: float, matches: int, fallback_weight: float
    ) -> float:
        """Smoothing bayesiano: (team_value * matches + league_avg * fw) / (matches + fw)"""
        return (team_value * matches + league_avg * fallback_weight) / (
            matches + fallback_weight
        )

    def _clamp_ratio(self, ratio: float) -> float:
        return max(self.config.ratio_min, min(ratio, self.config.ratio_max))

    def _clamp_ratio_recent(self, ratio: float) -> float:
        return max(self.config.ratio_min_recent, min(ratio, self.config.ratio_max_recent))

    def _apply_guardrails(
        self, lambda_home: float, lambda_away: float
    ) -> Tuple[float, float]:
        lh = max(self.config.lambda_home_min, min(lambda_home, self.config.lambda_home_max))
        la = max(self.config.lambda_away_min, min(lambda_away, self.config.lambda_away_max))
        return lh, la

    # ── Validación ───────────────────────────────────────────────────

    def _validate_league_averages(self, league_avg: LeagueAverages) -> Optional[str]:
        """Valida que al menos goles O xG de liga estén disponibles."""
        has_xg = (
            league_avg.league_avg_home_xg is not None
            and league_avg.league_avg_away_xg is not None
            and league_avg.league_avg_home_xg > 0
            and league_avg.league_avg_away_xg > 0
        )
        has_goals = (
            league_avg.league_avg_home_goals is not None
            and league_avg.league_avg_away_goals is not None
            and league_avg.league_avg_home_goals > 0
            and league_avg.league_avg_away_goals > 0
        )
        if not has_xg and not has_goals:
            return "Missing league averages: neither xG nor goals available"
        return None

    def _has_xg_data(
        self,
        home_season: TeamSeasonStatistics,
        away_season: TeamSeasonStatistics,
        league_avg: LeagueAverages,
    ) -> bool:
        """Determina si hay datos xG reales disponibles para usar."""
        return (
            league_avg.league_avg_home_xg is not None
            and league_avg.league_avg_away_xg is not None
            and league_avg.league_avg_home_xg > 0
            and league_avg.league_avg_away_xg > 0
            and home_season.avg_home_xg is not None
            and home_season.avg_home_xga is not None
            and away_season.avg_away_xg is not None
            and away_season.avg_away_xga is not None
        )

    def _validate_season_data(
        self,
        home_season: TeamSeasonStatistics,
        away_season: TeamSeasonStatistics,
        use_xg: bool,
    ) -> Optional[str]:
        """Valida que los datos de temporada necesarios estén presentes."""
        if use_xg:
            fields = {
                "home_season.avg_home_xg": home_season.avg_home_xg,
                "home_season.avg_home_xga": home_season.avg_home_xga,
                "away_season.avg_away_xg": away_season.avg_away_xg,
                "away_season.avg_away_xga": away_season.avg_away_xga,
            }
        else:
            fields = {
                "home_season.avg_home_goals_scored": home_season.avg_home_goals_scored,
                "home_season.avg_home_goals_conceded": home_season.avg_home_goals_conceded,
                "away_season.avg_away_goals_scored": away_season.avg_away_goals_scored,
                "away_season.avg_away_goals_conceded": away_season.avg_away_goals_conceded,
            }
        missing = [k for k, v in fields.items() if v is None]
        if missing:
            return f"Missing season data: {', '.join(missing)}"
        return None

    def _has_recent_data(
        self,
        home_recent: TeamRecentForm,
        away_recent: TeamRecentForm,
        use_xg: bool,
    ) -> bool:
        """Verifica si hay datos recientes suficientes para Capa 2."""
        if use_xg:
            return (
                home_recent.last5_home_xg_for is not None
                and home_recent.last5_home_xga is not None
                and away_recent.last5_away_xg_for is not None
                and away_recent.last5_away_xga is not None
                and home_recent.home_matches_count > 0
                and away_recent.away_matches_count > 0
            )
        else:
            return (
                home_recent.last5_goals_scored is not None
                and home_recent.last5_goals_conceded is not None
                and away_recent.last5_goals_scored is not None
                and away_recent.last5_goals_conceded is not None
                and home_recent.matches_count > 0
                and away_recent.matches_count > 0
            )

    def _error_result(self, message: str) -> LambdaResult:
        return LambdaResult(
            lambda_home=None,
            lambda_away=None,
            lambda_home_struct=None,
            lambda_away_struct=None,
            lambda_home_recent=None,
            lambda_away_recent=None,
            model_version=self.config.model_version,
            error_message=message,
        )
