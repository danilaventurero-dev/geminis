"""
Repositorio de mapeos de IDs externos.

Implementa la persistencia de mapeos entre IDs internos y externos.
"""

from typing import Optional, Dict, List
from uuid import UUID
from sqlalchemy import text
from src.database_manager import DatabaseManager


class ExternalIdMappingRepository:
    """Repositorio para gestionar mapeos de IDs externos."""
    
    def __init__(self, db_manager: DatabaseManager):
        """
        Inicializar repositorio.
        
        Args:
            db_manager: Gestor de base de datos
        """
        self.db = db_manager
    
    def _get_table_name(self, entity_type: str) -> str:
        """Obtener nombre de tabla según tipo de entidad."""
        return f"{entity_type}_external_mappings"
    
    async def get_internal_id(
        self,
        entity_type: str,
        source: str,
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
        table = self._get_table_name(entity_type)
        internal_id_col = f"internal_{entity_type}_id"
        
        async with self.db._get_session() as session:
            query = text(f"""
                SELECT {internal_id_col}
                FROM {table}
                WHERE source = :source AND external_id = :external_id
            """)
            
            result = await session.execute(query, {
                'source': source,
                'external_id': external_id
            })
            row = result.fetchone()
            
            return row[0] if row else None
    
    async def get_external_id(
        self,
        entity_type: str,
        source: str,
        internal_id: UUID
    ) -> Optional[int]:
        """
        Obtener ID externo a partir de ID interno.
        
        Args:
            entity_type: Tipo de entidad
            source: Fuente de datos
            internal_id: UUID interno
        
        Returns:
            ID externo o None si no existe mapeo
        """
        table = self._get_table_name(entity_type)
        internal_id_col = f"internal_{entity_type}_id"
        
        async with self.db._get_session() as session:
            query = text(f"""
                SELECT external_id
                FROM {table}
                WHERE source = :source AND {internal_id_col} = :internal_id
            """)
            
            result = await session.execute(query, {
                'source': source,
                'internal_id': str(internal_id)
            })
            row = result.fetchone()
            
            return row[0] if row else None
    
    async def create_mapping(
        self,
        entity_type: str,
        source: str,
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
        table = self._get_table_name(entity_type)
        internal_id_col = f"internal_{entity_type}_id"
        
        async with self.db._get_session() as session:
            query = text(f"""
                INSERT INTO {table} ({internal_id_col}, source, external_id)
                VALUES (:internal_id, :source, :external_id)
                ON CONFLICT (source, external_id) DO NOTHING
            """)
            
            await session.execute(query, {
                'internal_id': str(internal_id),
                'source': source,
                'external_id': external_id
            })
            await session.commit()
            
            return True
    
    async def get_all_mappings(
        self,
        entity_type: str,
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
        table = self._get_table_name(entity_type)
        internal_id_col = f"internal_{entity_type}_id"
        
        async with self.db._get_session() as session:
            query = text(f"""
                SELECT source, external_id
                FROM {table}
                WHERE {internal_id_col} = :internal_id
            """)
            
            result = await session.execute(query, {
                'internal_id': str(internal_id)
            })
            rows = result.fetchall()
            
            return {row[0]: row[1] for row in rows}
    
    async def bulk_create_mappings(
        self,
        entity_type: str,
        source: str,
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
        if not mappings:
            return 0
        
        table = self._get_table_name(entity_type)
        internal_id_col = f"internal_{entity_type}_id"
        
        async with self.db._get_session() as session:
            # Construir valores para INSERT
            values = []
            params = {'source': source}
            
            for i, (internal_id, external_id) in enumerate(mappings):
                values.append(f"(:internal_id_{i}, :source, :external_id_{i})")
                params[f'internal_id_{i}'] = str(internal_id)
                params[f'external_id_{i}'] = external_id
            
            values_str = ', '.join(values)
            
            query = text(f"""
                INSERT INTO {table} ({internal_id_col}, source, external_id)
                VALUES {values_str}
                ON CONFLICT (source, external_id) DO NOTHING
            """)
            
            result = await session.execute(query, params)
            await session.commit()
            
            return result.rowcount
    
    async def update_mapping(
        self,
        entity_type: str,
        source: str,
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
        table = self._get_table_name(entity_type)
        internal_id_col = f"internal_{entity_type}_id"
        
        async with self.db._get_session() as session:
            query = text(f"""
                UPDATE {table}
                SET external_id = :external_id, updated_at = CURRENT_TIMESTAMP
                WHERE {internal_id_col} = :internal_id AND source = :source
            """)
            
            result = await session.execute(query, {
                'internal_id': str(internal_id),
                'source': source,
                'external_id': external_id
            })
            await session.commit()
            
            return result.rowcount > 0
    
    async def delete_mapping(
        self,
        entity_type: str,
        source: str,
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
        table = self._get_table_name(entity_type)
        internal_id_col = f"internal_{entity_type}_id"
        
        async with self.db._get_session() as session:
            query = text(f"""
                DELETE FROM {table}
                WHERE {internal_id_col} = :internal_id AND source = :source
            """)
            
            result = await session.execute(query, {
                'internal_id': str(internal_id),
                'source': source
            })
            await session.commit()
            
            return result.rowcount > 0

    async def get_or_create_team_mapping(
        self,
        source: str,
        external_id: str,
        team_name: str,
        season: int
    ) -> UUID:
        """
        Implementación de get_or_create para equipos.
        
        1. Buscar mapping existente por (source, external_id, season)
        2. Si existe, retornar internal_team_id
        3. Si no existe:
           a. Generar nuevo UUID
           b. Normalizar team_name
           c. Insertar mapping
           d. Retornar UUID
        
        Args:
            source: Fuente de datos
            external_id: ID externo del equipo
            team_name: Nombre del equipo
            season: Temporada
        
        Returns:
            internal_team_id (UUID)
        """
        from uuid import uuid4
        from src.name_normalizer import normalize_name
        from sqlalchemy.exc import IntegrityError
        
        async with self.db._get_session() as session:
            # 1. Buscar mapping existente
            query = text("""
                SELECT internal_team_id
                FROM team_external_mappings
                WHERE source = :source 
                AND external_id = :external_id 
                AND season = :season
            """)
            
            result = await session.execute(query, {
                'source': source,
                'external_id': external_id,
                'season': season
            })
            row = result.fetchone()
            
            if row:
                # Mapping existe, retornar UUID existente
                return row[0]
            
            # 2. No existe, crear nuevo mapping
            internal_team_id = uuid4()
            team_name_normalized = normalize_name(team_name)
            
            try:
                insert_query = text("""
                    INSERT INTO team_external_mappings 
                    (internal_team_id, source, external_id, team_name, team_name_normalized, season)
                    VALUES (:internal_team_id, :source, :external_id, :team_name, :team_name_normalized, :season)
                """)
                
                await session.execute(insert_query, {
                    'internal_team_id': str(internal_team_id),
                    'source': source,
                    'external_id': external_id,
                    'team_name': team_name,
                    'team_name_normalized': team_name_normalized,
                    'season': season
                })
                await session.commit()
                
                return internal_team_id
                
            except IntegrityError:
                # Race condition: otro proceso creó el mapping
                # Buscar el mapping que se creó
                await session.rollback()
                result = await session.execute(query, {
                    'source': source,
                    'external_id': external_id,
                    'season': season
                })
                row = result.fetchone()
                if row:
                    return row[0]
                else:
                    raise
    
    async def find_team_by_normalized_name(
        self,
        normalized_name: str,
        season: int
    ) -> Optional[UUID]:
        """
        Buscar equipo por nombre normalizado.
        
        Query:
        SELECT internal_team_id
        FROM team_external_mappings
        WHERE team_name_normalized = :normalized_name
        AND season = :season
        LIMIT 1
        
        Args:
            normalized_name: Nombre normalizado del equipo
            season: Temporada
        
        Returns:
            internal_team_id o None
        """
        async with self.db._get_session() as session:
            query = text("""
                SELECT internal_team_id
                FROM team_external_mappings
                WHERE team_name_normalized = :normalized_name
                AND season = :season
                LIMIT 1
            """)
            
            result = await session.execute(query, {
                'normalized_name': normalized_name,
                'season': season
            })
            row = result.fetchone()
            
            return row[0] if row else None
    
    async def get_team_mappings_by_season(
        self,
        season: int
    ) -> List[Dict]:
        """
        Obtener todos los mappings de una temporada.
        
        Útil para validación y reportes.
        
        Args:
            season: Temporada
        
        Returns:
            Lista de diccionarios con mappings
        """
        async with self.db._get_session() as session:
            query = text("""
                SELECT 
                    internal_team_id,
                    source,
                    external_id,
                    team_name,
                    team_name_normalized,
                    season,
                    created_at,
                    updated_at
                FROM team_external_mappings
                WHERE season = :season
                ORDER BY team_name
            """)
            
            result = await session.execute(query, {'season': season})
            rows = result.fetchall()
            
            return [
                {
                    'internal_team_id': row[0],
                    'source': row[1],
                    'external_id': row[2],
                    'team_name': row[3],
                    'team_name_normalized': row[4],
                    'season': row[5],
                    'created_at': row[6],
                    'updated_at': row[7]
                }
                for row in rows
            ]
