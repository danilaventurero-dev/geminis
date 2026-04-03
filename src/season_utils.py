"""
Utilidades para determinar fechas de inicio de temporada.

Convenciones de API-Football:
- Ligas europeas/internacionales: season=2025 → temporada 2025-2026, empieza ~julio 2025
- Ligas sudamericanas/calendario: season=2026 → temporada 2026, empieza ~enero 2026

Para filtrar partidos de la temporada actual, usamos:
- season_start = 1 julio del año season (para ligas cruzadas jul-jun)
- season_start = 1 enero del año season (para ligas calendario ene-dic)

La heurística para distinguir: si el season >= año actual, es calendario.
Si season < año actual, es cruzada (europea).
"""

from datetime import datetime
from typing import Optional


# DEPRECATED: Use season_type from CanonicalLeague instead.
# Kept for backward compatibility when league_external_id is passed
# without an explicit season_type.
CALENDAR_LEAGUES = {
    71,    # Brasileirao
    128,   # Liga Profesional Argentina
    265,   # Primera Division Chile
    239,   # Liga Colombiana
    13,    # Copa Libertadores
    11,    # Copa Sudamericana
    34,    # WC Qualification South America
}


def get_season_start_date(
    season: int,
    league_external_id: int = 0,
    season_type: Optional[str] = None,
) -> datetime:
    """
    Calcula la fecha de inicio de temporada.

    Para ligas de tipo 'calendar' (temporada ene-dic):
        season_start = enero 1 del año season-1
    Para ligas de tipo 'cross_year' (temporada jul-jun):
        season_start = julio 1 del año season

    Resolución de tipo de temporada:
    1. Si se provee ``season_type`` ('calendar' o 'cross_year'), se usa directamente.
    2. Si no, se usa ``league_external_id`` contra ``CALENDAR_LEAGUES`` (backward compat).

    Args:
        season: Año de temporada según API-Football
        league_external_id: ID externo de la liga (deprecated, usar season_type)
        season_type: 'calendar' o 'cross_year' desde CanonicalLeague

    Returns:
        datetime con la fecha de inicio de temporada (UTC)
    """
    is_calendar: bool
    if season_type is not None:
        is_calendar = season_type == "calendar"
    else:
        # Backward compat: fall back to CALENDAR_LEAGUES set
        is_calendar = league_external_id in CALENDAR_LEAGUES

    if is_calendar:
        # Liga calendario: incluir temporada anterior completa como referencia
        return datetime(season - 1, 1, 1)
    else:
        # Liga cruzada (europea/internacional): empieza en julio del año season
        return datetime(season, 7, 1)
