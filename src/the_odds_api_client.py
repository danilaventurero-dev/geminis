"""
DEPRECATED: The Odds API ha sido eliminada del sistema.

API-Football es la ÚNICA fuente de datos autorizada.
The Odds API causaba duplicados de partidos con team_ids inconsistentes,
rompiendo el modelo xG por falta de datos históricos.

Si este módulo se importa, lanzará un error inmediatamente.
"""


class TheOddsAPIClient:
    """DEPRECATED: The Odds API ha sido eliminada del sistema."""
    
    def __init__(self, *args, **kwargs):
        raise RuntimeError(
            "TheOddsAPIClient ha sido ELIMINADO del sistema. "
            "API-Football es la ÚNICA fuente de datos autorizada. "
            "The Odds API causaba duplicados de partidos con team_ids inconsistentes."
        )
