"""
Servicio de mapeo de IDs externos.

Gestiona la conversión entre IDs internos del sistema y IDs de fuentes externas.
API-Football es la ÚNICA fuente de datos autorizada.
"""

from typing import Optional, Dict, List
from uuid import UUID
from enum import Enum


class DataSource(str, Enum):
    """Fuentes de datos externas."""
    API_FOOTBALL = "api_football"
    # THE_ODDS_API eliminada - causaba duplicados de partidos
    
    
class EntityType(str, Enum):
    """Tipos de entidades que pueden mapearse."""
    TEAM = "team"
    LEAGUE = "league"
    MATCH = "match"


class ExternalIdMapper:
    """
    Servicio para mapear IDs entre sistema interno y fuentes externas.
    
    Este servicio es stateless y delega la persistencia al repositorio.
    """
    
    def __init__(self, repository):
        """
        Inicializar mapper.
        
        Args:
            repository: Repositorio de mapeos (implementación en infrastructure)
        """
        self.repository = repository
    
    async def get_internal_id(
        self,
        entity_type: EntityType,
        source: DataSource,
        external_id: int
    ) -> Optional[UUID]:
        """
        Obtener ID interno a partir de ID externo.
        
        Args:
            entity_type: Tipo de entidad (team, league, match)
            source: Fuente de datos
            external_id: ID en la fuente externa
        
        Returns:
            UUID interno o None si no existe mapeo
        """
        return await self.repository.get_internal_id(
            entity_type=entity_type.value,
            source=source.value,
            external_id=external_id
        )
    
    async def get_external_id(
        self,
        entity_type: EntityType,
        source: DataSource,
        internal_id: UUID
    ) -> Optional[int]:
        """
        Obtener ID externo a partir de ID interno.
        
        Args:
            entity_type: Tipo de entidad (team, league, match)
            source: Fuente de datos
            internal_id: UUID interno
        
        Returns:
            ID externo o None si no existe mapeo
        """
        return await self.repository.get_external_id(
            entity_type=entity_type.value,
            source=source.value,
            internal_id=internal_id
        )
    
    async def create_mapping(
        self,
        entity_type: EntityType,
        source: DataSource,
        internal_id: UUID,
        external_id: int
    ) -> bool:
        """
        Crear mapeo entre ID interno y externo.
        
        Args:
            entity_type: Tipo de entidad
            source: Fuente de datos
            internal_id: UUID interno
            external_id: ID en la fuente externa
        
        Returns:
            True si se creó exitosamente
        """
        return await self.repository.create_mapping(
            entity_type=entity_type.value,
            source=source.value,
            internal_id=internal_id,
            external_id=external_id
        )
    
    async def get_all_mappings(
        self,
        entity_type: EntityType,
        internal_id: UUID
    ) -> Dict[str, int]:
        """
        Obtener todos los mapeos de un ID interno.
        
        Args:
            entity_type: Tipo de entidad
            internal_id: UUID interno
        
        Returns:
            Diccionario {source: external_id}
        """
        return await self.repository.get_all_mappings(
            entity_type=entity_type.value,
            internal_id=internal_id
        )
    
    async def bulk_create_mappings(
        self,
        entity_type: EntityType,
        source: DataSource,
        mappings: List[tuple[UUID, int]]
    ) -> int:
        """
        Crear múltiples mapeos en batch.
        
        Args:
            entity_type: Tipo de entidad
            source: Fuente de datos
            mappings: Lista de tuplas (internal_id, external_id)
        
        Returns:
            Número de mapeos creados
        """
        return await self.repository.bulk_create_mappings(
            entity_type=entity_type.value,
            source=source.value,
            mappings=mappings
        )
    
    async def update_mapping(
        self,
        entity_type: EntityType,
        source: DataSource,
        internal_id: UUID,
        external_id: int
    ) -> bool:
        """
        Actualizar mapeo existente.
        
        Args:
            entity_type: Tipo de entidad
            source: Fuente de datos
            internal_id: UUID interno
            external_id: Nuevo ID externo
        
        Returns:
            True si se actualizó exitosamente
        """
        return await self.repository.update_mapping(
            entity_type=entity_type.value,
            source=source.value,
            internal_id=internal_id,
            external_id=external_id
        )
    
    async def delete_mapping(
        self,
        entity_type: EntityType,
        source: DataSource,
        internal_id: UUID
    ) -> bool:
        """
        Eliminar mapeo.
        
        Args:
            entity_type: Tipo de entidad
            source: Fuente de datos
            internal_id: UUID interno
        
        Returns:
            True si se eliminó exitosamente
        """
        return await self.repository.delete_mapping(
            entity_type=entity_type.value,
            source=source.value,
            internal_id=internal_id
        )

    async def get_or_create_team_mapping(
        self,
        source: DataSource,
        external_id: str,
        team_name: str,
        season: int,
        country: str = "Unknown",
    ) -> UUID:
        """
        Obtener o crear mapping de equipo.
        
        Tries TeamResolutionService first (canonical model).
        Falls back to legacy repository if canonical tables don't exist.
        
        Args:
            source: Fuente de datos
            external_id: ID externo del equipo
            team_name: Nombre del equipo (se normalizará automáticamente)
            season: Temporada
            country: País del equipo (used by canonical resolution)
        
        Returns:
            internal_team_id (UUID) — canonical_team.id when available
        """
        # Try canonical resolution first
        try:
            from src.infrastructure.database.canonical_team_repository import (
                CanonicalTeamRepositoryImpl,
            )
            from src.domain.services.team_resolution_service import (
                TeamResolutionService,
            )

            team_repo = CanonicalTeamRepositoryImpl(self.repository.db)
            team_svc = TeamResolutionService(team_repo)
            canonical_team = await team_svc.resolve(
                source=source.value,
                external_id=external_id,
                season=season,
                provider_name=team_name,
                country=country,
            )
            return canonical_team.id
        except Exception:
            # Canonical tables may not exist yet — fall back to legacy
            pass

        return await self.repository.get_or_create_team_mapping(
            source=source.value,
            external_id=external_id,
            team_name=team_name,
            season=season
        )
    
    async def find_team_by_normalized_name(
        self,
        normalized_name: str,
        season: int
    ) -> Optional[UUID]:
        """
        Buscar equipo por nombre normalizado.
        
        Útil para migración y fallback cuando no hay external_id.
        
        Args:
            normalized_name: Nombre normalizado del equipo
            season: Temporada
        
        Returns:
            internal_team_id o None
        """
        return await self.repository.find_team_by_normalized_name(
            normalized_name=normalized_name,
            season=season
        )
