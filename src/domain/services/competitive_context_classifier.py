"""
Clasificador de contexto competitivo.

Clasifica competiciones en contextos usando datos de API-Football
(league.type y league.country) sin logica especifica por nombre de torneo.
"""

from src.domain.models.competitive_context import CompetitiveContext


class CompetitiveContextClassifier:
    """Clasifica competiciones en contextos usando datos de API-Football."""

    # Mapeo explicito por league_id para competiciones internacionales (Cup + World)
    KNOWN_CONTEXTS = {
        # Copas internacionales de clubes
        2:   ("club", "cup_international", "high"),      # Champions League
        3:   ("club", "cup_international", "high"),      # Europa League
        848: ("club", "cup_international", "high"),      # Conference League
        15:  ("club", "cup_international", "medium"),    # Club World Cup
        13:  ("club", "cup_international", "high"),      # Copa Libertadores
        11:  ("club", "cup_international", "medium"),    # Copa Sudamericana
        # Torneos oficiales de selecciones
        1:   ("national_team", "tournament_official", "high"),   # World Cup
        9:   ("national_team", "tournament_official", "high"),   # Copa America
        4:   ("national_team", "tournament_official", "high"),   # Euro Championship
        6:   ("national_team", "tournament_official", "high"),   # Africa Cup of Nations
        7:   ("national_team", "tournament_official", "high"),   # Asian Cup
        # Eliminatorias / clasificatorias
        32:  ("national_team", "qualifier", "medium"),   # WC Qualifiers Europe
        34:  ("national_team", "qualifier", "medium"),   # WC Qualifiers South America
        33:  ("national_team", "qualifier", "medium"),   # WC Qualifiers Africa
        35:  ("national_team", "qualifier", "medium"),   # WC Qualifiers Asia
        31:  ("national_team", "qualifier", "medium"),   # WC Qualifiers CONCACAF
        5:   ("national_team", "qualifier", "medium"),   # Nations League
        # Amistosos
        10:  ("national_team", "friendly", "low"),       # Friendlies
    }

    @classmethod
    def classify(
        cls,
        league_external_id: int,
        league_type: str,
        country: str,
    ) -> CompetitiveContext:
        """
        Clasifica una competicion en un contexto competitivo.

        Orden de clasificacion:
        1. Buscar en mapeo explicito (KNOWN_CONTEXTS)
        2. Si type="League" -> liga domestica de clubes
        3. Si type="Cup" y country != "World" -> copa domestica de clubes
        4. Default (Cup + World no reconocida) -> qualifier de selecciones

        Args:
            league_external_id: ID externo de la liga en API-Football
            league_type: "League" o "Cup" (de API-Football)
            country: Nombre del pais o "World" (de API-Football)

        Returns:
            CompetitiveContext con team_type, competition_type, importance
        """
        # 1. Mapeo explicito
        if league_external_id in cls.KNOWN_CONTEXTS:
            tt, ct, imp = cls.KNOWN_CONTEXTS[league_external_id]
            return CompetitiveContext(tt, ct, imp)

        # 2. Liga domestica
        if league_type == "League":
            return CompetitiveContext("club", "league", "high")

        # 3. Copa domestica
        if country and country != "World":
            return CompetitiveContext("club", "cup_domestic", "high")

        # 4. Default conservador para Cup + World no reconocida
        return CompetitiveContext("national_team", "qualifier", "medium")
