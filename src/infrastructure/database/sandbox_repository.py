"""
Repositorio para sandbox picks y consultas sobre ligas sandbox.

Implementa acceso a datos para la tabla sandbox_picks y consultas
sobre ligas con is_sandbox = true. Sigue el patrón existente del
proyecto usando DatabaseManager y raw SQL con text().

Requisitos: 2.4, 2.5, 3.1
"""

from datetime import date
from typing import List, Optional, Tuple
from uuid import UUID

from sqlalchemy import text

from src.database_manager import DatabaseManager
from src.domain.models.sandbox_models import SandboxPickData


class SandboxRepository:
    """Repositorio para gestionar sandbox picks y ligas sandbox."""

    def __init__(self, db_manager: DatabaseManager):
        """
        Inicializar repositorio.

        Args:
            db_manager: Gestor de base de datos
        """
        self.db = db_manager

    async def get_sandbox_leagues(self) -> List[dict]:
        """
        Obtener todas las ligas marcadas como sandbox.

        Returns:
            Lista de diccionarios con datos de cada liga sandbox
        """
        async with self.db._get_session() as session:
            query = text("""
                SELECT id, name, external_id, country, season, is_sandbox
                FROM leagues
                WHERE is_sandbox = true
                ORDER BY name
            """)

            result = await session.execute(query)
            rows = result.fetchall()

            return [
                {
                    'id': row[0],
                    'name': row[1],
                    'external_id': row[2],
                    'country': row[3],
                    'season': row[4],
                    'is_sandbox': row[5],
                }
                for row in rows
            ]

    async def count_sandbox_leagues(self) -> int:
        """
        Contar ligas activas en sandbox.

        Returns:
            Cantidad de ligas con is_sandbox = true
        """
        async with self.db._get_session() as session:
            query = text("""
                SELECT COUNT(*)
                FROM leagues
                WHERE is_sandbox = true
            """)

            result = await session.execute(query)
            row = result.fetchone()

            return row[0] if row else 0

    async def save_sandbox_pick(self, pick: SandboxPickData) -> None:
        """
        Persistir un pick sandbox en la tabla sandbox_picks.

        Args:
            pick: Datos del pick a guardar
        """
        async with self.db._get_session() as session:
            query = text("""
                INSERT INTO sandbox_picks (
                    match_id, league_id, home_team, away_team, match_date,
                    goal_line, bet_type, model_probability, market_odds, edge,
                    actual_goals, result, pipeline_version
                )
                VALUES (
                    :match_id, :league_id, :home_team, :away_team, :match_date,
                    :goal_line, :bet_type, :model_probability, :market_odds, :edge,
                    :actual_goals, :result, :pipeline_version
                )
                ON CONFLICT (match_id, goal_line, bet_type) DO NOTHING
            """)

            await session.execute(query, {
                'match_id': str(pick.match_id),
                'league_id': str(pick.league_id),
                'home_team': pick.home_team,
                'away_team': pick.away_team,
                'match_date': pick.match_date,
                'goal_line': pick.goal_line,
                'bet_type': pick.bet_type,
                'model_probability': pick.model_probability,
                'market_odds': pick.market_odds,
                'edge': pick.edge,
                'actual_goals': pick.actual_goals,
                'result': pick.result,
                'pipeline_version': pick.pipeline_version,
            })
            await session.commit()

    async def get_picks_for_league(
        self,
        league_id: UUID,
        resolved_only: bool = False,
    ) -> List[SandboxPickData]:
        """
        Obtener picks sandbox de una liga.

        Args:
            league_id: UUID interno de la liga
            resolved_only: Si True, solo retorna picks con resultado

        Returns:
            Lista de SandboxPickData
        """
        async with self.db._get_session() as session:
            if resolved_only:
                query = text("""
                    SELECT match_id, league_id, home_team, away_team, match_date,
                           goal_line, bet_type, model_probability, market_odds, edge,
                           actual_goals, result, pipeline_version
                    FROM sandbox_picks
                    WHERE league_id = :league_id AND result IS NOT NULL
                    ORDER BY match_date DESC
                """)
            else:
                query = text("""
                    SELECT match_id, league_id, home_team, away_team, match_date,
                           goal_line, bet_type, model_probability, market_odds, edge,
                           actual_goals, result, pipeline_version
                    FROM sandbox_picks
                    WHERE league_id = :league_id
                    ORDER BY match_date DESC
                """)

            result = await session.execute(query, {
                'league_id': str(league_id),
            })
            rows = result.fetchall()

            return [
                SandboxPickData(
                    match_id=row[0],
                    league_id=row[1],
                    home_team=row[2],
                    away_team=row[3],
                    match_date=row[4],
                    goal_line=float(row[5]),
                    bet_type=row[6],
                    model_probability=float(row[7]),
                    market_odds=float(row[8]) if row[8] is not None else None,
                    edge=float(row[9]) if row[9] is not None else None,
                    actual_goals=row[10],
                    result=row[11],
                    pipeline_version=row[12],
                )
                for row in rows
            ]

    async def get_last_pick_date(self, league_id: UUID) -> Optional[date]:
        """
        Obtener la fecha del último pick generado para una liga.

        Args:
            league_id: UUID interno de la liga

        Returns:
            Fecha del último pick o None si no hay picks
        """
        async with self.db._get_session() as session:
            query = text("""
                SELECT MAX(match_date)::date
                FROM sandbox_picks
                WHERE league_id = :league_id
            """)

            result = await session.execute(query, {
                'league_id': str(league_id),
            })
            row = result.fetchone()

            return row[0] if row and row[0] is not None else None

    async def get_matches_count(self, league_id: UUID) -> Tuple[int, int]:
        """
        Obtener conteo de partidos totales y con odds para una liga.

        Args:
            league_id: UUID interno de la liga

        Returns:
            Tupla (total_matches, matches_with_odds)
        """
        async with self.db._get_session() as session:
            query = text("""
                SELECT
                    COUNT(DISTINCT match_id) AS total,
                    COUNT(DISTINCT CASE WHEN market_odds IS NOT NULL THEN match_id END) AS with_odds
                FROM sandbox_picks
                WHERE league_id = :league_id
            """)

            result = await session.execute(query, {
                'league_id': str(league_id),
            })
            row = result.fetchone()

            if row:
                return (row[0], row[1])
            return (0, 0)

    async def set_sandbox_flag(self, external_id: int, is_sandbox: bool) -> None:
        """
        Establecer el flag is_sandbox de una liga.

        Args:
            external_id: ID externo de la liga (API-Football)
            is_sandbox: Valor del flag
        """
        async with self.db._get_session() as session:
            query = text("""
                UPDATE leagues
                SET is_sandbox = :is_sandbox
                WHERE external_id = :external_id
            """)

            await session.execute(query, {
                'external_id': external_id,
                'is_sandbox': is_sandbox,
            })
            await session.commit()

    async def get_league_by_external_id(self, external_id: int) -> Optional[dict]:
        """
        Obtener una liga por su external_id.

        Args:
            external_id: ID externo de la liga (API-Football)

        Returns:
            Diccionario con datos de la liga o None si no existe
        """
        async with self.db._get_session() as session:
            query = text("""
                SELECT id, name, external_id, country, season, is_sandbox
                FROM leagues
                WHERE external_id = :external_id
                LIMIT 1
            """)

            result = await session.execute(query, {
                'external_id': external_id,
            })
            row = result.fetchone()

            if not row:
                return None

            return {
                'id': row[0],
                'name': row[1],
                'external_id': row[2],
                'country': row[3],
                'season': row[4],
                'is_sandbox': row[5],
            }

    async def get_all_league_external_ids(self) -> set:
        """
        Obtener todos los external_id de ligas existentes en DB.

        Returns:
            Set de external_ids
        """
        async with self.db._get_session() as session:
            query = text("SELECT external_id FROM leagues")
            result = await session.execute(query)
            return {row[0] for row in result.fetchall()}
