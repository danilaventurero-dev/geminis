"""
Servicio de deduplicación de partidos.

REGLA DE ORO: Solo API-Football puede crear partidos.
Otras fuentes solo agregan datos complementarios.
"""

from typing import Optional
from uuid import UUID
from datetime import datetime


class MatchDeduplicationService:
    """
    Servicio que garantiza que no se creen partidos duplicados.
    
    ESTRATEGIA:
    1. API-Football es la única fuente autorizada para crear partidos
    2. Antes de crear, siempre verificar si existe en mappings
    3. Otras fuentes solo pueden agregar datos (odds) a partidos existentes
    """
    
    def __init__(self, mapper, match_repository):
        """
        Inicializar servicio.
        
        Args:
            mapper: ExternalIdMapper para buscar mapeos
            match_repository: Repositorio de partidos
        """
        self.mapper = mapper
        self.match_repo = match_repository
    
    async def get_or_create_match_from_api_football(
        self,
        api_football_id: int,
        match_data: dict
    ) -> UUID:
        """
        Obtener partido existente o crear nuevo desde API-Football.
        
        Esta es la ÚNICA función autorizada para crear partidos.
        
        Args:
            api_football_id: ID del partido en API-Football
            match_data: Datos del partido
        
        Returns:
            UUID del partido (existente o nuevo)
        """
        from src.domain.services.external_id_mapper import EntityType, DataSource
        
        # 1. Verificar si ya existe
        internal_id = await self.mapper.get_internal_id(
            entity_type=EntityType.MATCH,
            source=DataSource.API_FOOTBALL,
            external_id=api_football_id
        )
        
        if internal_id:
            # Partido existe, actualizar datos
            await self.match_repo.update_match(internal_id, match_data)
            return internal_id
        
        # 2. Partido nuevo, crear
        internal_id = await self.match_repo.create_match(match_data)
        
        # 3. Crear mapeo
        await self.mapper.create_mapping(
            entity_type=EntityType.MATCH,
            source=DataSource.API_FOOTBALL,
            internal_id=internal_id,
            external_id=api_football_id
        )
        
        return internal_id
    
    async def find_match_for_external_source(
        self,
        source: str,
        external_id: int,
        fallback_search: Optional[dict] = None
    ) -> Optional[UUID]:
        """
        Buscar partido para fuente externa (NO API-Football).
        
        IMPORTANTE: Esta función NO crea partidos, solo los busca.
        
        Args:
            source: Fuente externa (ej: 'the_odds_api')
            external_id: ID en la fuente externa
            fallback_search: Datos para búsqueda alternativa si no hay mapeo
                            {'date': datetime, 'home_team': str, 'away_team': str}
        
        Returns:
            UUID del partido si existe, None si no
        """
        from src.domain.services.external_id_mapper import EntityType
        
        # 1. Buscar en mappings
        internal_id = await self.mapper.get_internal_id(
            entity_type=EntityType.MATCH,
            source=source,
            external_id=external_id
        )
        
        if internal_id:
            return internal_id
        
        # 2. Si no hay mapeo y tenemos datos de fallback, buscar por fecha+equipos
        if fallback_search:
            internal_id = await self._find_match_by_date_and_teams(
                date=fallback_search['date'],
                home_team=fallback_search['home_team'],
                away_team=fallback_search['away_team']
            )
            
            if internal_id:
                # Crear mapeo para próximas veces
                await self.mapper.create_mapping(
                    entity_type=EntityType.MATCH,
                    source=source,
                    internal_id=internal_id,
                    external_id=external_id
                )
                return internal_id
        
        # 3. No encontrado
        return None
    
    async def _find_match_by_date_and_teams(
        self,
        date: datetime,
        home_team: str,
        away_team: str
    ) -> Optional[UUID]:
        """
        Buscar partido por fecha y equipos (normalizado).
        
        Args:
            date: Fecha del partido
            home_team: Equipo local
            away_team: Equipo visitante
        
        Returns:
            UUID del partido si existe
        """
        return await self.match_repo.find_by_date_and_teams(
            date=date,
            home_team=home_team,
            away_team=away_team
        )
    
    async def validate_no_duplicates(self) -> list:
        """
        Validar que no existan duplicados en la base de datos.
        
        Returns:
            Lista de grupos de duplicados encontrados
        """
        return await self.match_repo.find_duplicates()
