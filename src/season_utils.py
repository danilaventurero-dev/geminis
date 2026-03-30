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


# Ligas conocidas como calendario (ene-dic) por external_id de API-Football
CALENDAR_LEAGUES = {
    71,    # Brasileirao
    128,   # Liga Profesional Argentina
    265,   # Primera Division Chile
    239,   # Liga Colombiana
    13,    # Copa Libertadores
    11,    # Copa Sudamericana
    34,    # WC Qualification South America
}


def get_season_start_date(season: int, league_external_id: int = 0) -> datetime:
    """
    Calcula la fecha de inicio de temporada.

    Para ligas europeas/internacionales (temporada cruzada jul-jun):
        season_start = julio del año season
    Para ligas sudamericanas (temporada calendario ene-dic):
        season_start = enero del año season
        (API-Football puede tener season=2026 pero la temporada real
         empezó hace poco, así que usamos season-1 para incluir
         la temporada anterior completa como referencia)

    Args:
        season: Año de temporada según API-Football
        league_external_id: ID externo de la liga (para distinguir tipo)

    Returns:
        datetime con la fecha de inicio de temporada (UTC)
    """
    if league_external_id in CALENDAR_LEAGUES:
        # Liga calendario: incluir temporada anterior completa como referencia
        return datetime(season - 1, 1, 1)
    else:
        # Liga cruzada (europea/internacional): empieza en julio del año season
        return datetime(season, 7, 1)
