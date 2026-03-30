"""
Modelo de dominio para contexto competitivo.

El contexto actua como CAPA DE FILTRO, no como corrector de probabilidad.
Permite clasificar partidos y aplicar reglas de decision diferenciadas
(thresholds, exclusion) sin modificar las probabilidades del modelo.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass(frozen=True)
class CompetitiveContext:
    """Contexto competitivo de una liga/competicion."""
    team_type: str          # "club" | "national_team"
    competition_type: str   # "league" | "cup_domestic" | "cup_international" |
                            # "qualifier" | "tournament_official" | "friendly"
    importance: str         # "high" | "medium" | "low"


@dataclass
class ContextRules:
    """
    Reglas de filtro/decision segun contexto competitivo.

    El contexto NO modifica probabilidades. Solo gobierna:
    - Si un contexto es elegible para picks (include_in_predictions)
    - Que threshold de edge minimo se requiere (min_edge_threshold)
    - Cuantos partidos historicos se necesitan (min_historical_matches)
    - Ventana de forma reciente (recent_matches_window)
    - Que tipos de partidos excluir de la muestra (exclude_match_types)
    """
    min_historical_matches: int = 20
    recent_matches_window: int = 5
    min_edge_threshold: float = 0.08
    include_in_predictions: bool = True
    exclude_match_types: List[str] = field(default_factory=list)


# Reglas por defecto para cada competition_type
DEFAULT_CONTEXT_RULES: Dict[str, ContextRules] = {
    "league": ContextRules(
        min_historical_matches=20,
        recent_matches_window=5,
        min_edge_threshold=0.08,
        include_in_predictions=True,
    ),
    "cup_domestic": ContextRules(
        min_historical_matches=15,
        recent_matches_window=5,
        min_edge_threshold=0.10,
        include_in_predictions=True,
    ),
    "cup_international": ContextRules(
        min_historical_matches=15,
        recent_matches_window=5,
        min_edge_threshold=0.10,
        include_in_predictions=True,
    ),
    "qualifier": ContextRules(
        min_historical_matches=8,
        recent_matches_window=3,
        min_edge_threshold=0.12,
        include_in_predictions=True,
        exclude_match_types=["friendly"],
    ),
    "tournament_official": ContextRules(
        min_historical_matches=8,
        recent_matches_window=3,
        min_edge_threshold=0.12,
        include_in_predictions=True,
        exclude_match_types=["friendly"],
    ),
    "friendly": ContextRules(
        min_historical_matches=5,
        recent_matches_window=3,
        min_edge_threshold=0.15,
        include_in_predictions=False,
    ),
}


def get_rules_for_context(context: Optional[CompetitiveContext] = None) -> ContextRules:
    """
    Obtiene las reglas de filtro para un contexto competitivo.

    Si no se proporciona contexto, retorna reglas de liga domestica (default actual).
    """
    if context is None:
        return DEFAULT_CONTEXT_RULES["league"]
    return DEFAULT_CONTEXT_RULES.get(context.competition_type, DEFAULT_CONTEXT_RULES["league"])
