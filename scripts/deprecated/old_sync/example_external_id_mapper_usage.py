#!/usr/bin/env python3
"""
Ejemplo de uso del sistema de mapeo de IDs externos.

Demuestra cómo usar ExternalIdMapper para:
- Buscar IDs internos desde IDs externos
- Buscar IDs externos desde IDs internos
- Crear nuevos mapeos
- Gestionar múltiples fuentes de datos
"""

import asyncio
import os
from uuid import UUID
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from src.domain.services.external_id_mapper import (
    ExternalIdMapper,
    DataSource,
    EntityType
)
from src.infrastructure.database.external_id_mapping_repository import (
    ExternalIdMappingRepository
)

load_dotenv()


async def main():
    # Inicializar DB y servicios
    db_config = DatabaseConfig(
        host=os.getenv('DB_HOST', 'localhost'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'sports_betting'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'root'),
        min_pool_size=1,
        max_pool_size=5
    )
    
    db = DatabaseManager(db_config)
    await db.initialize()
    
    # Crear repositorio y mapper
    repository = ExternalIdMappingRepository(db)
    mapper = ExternalIdMapper(repository)
    
    print(f"\n{'='*80}")
    print("EJEMPLO DE USO: EXTERNAL ID MAPPER")
    print(f"{'='*80}\n")
    
    # EJEMPLO 1: Buscar ID interno de una liga desde API-Football
    print("1. Buscar ID interno de La Liga (API-Football ID: 140)")
    
    internal_id = await mapper.get_internal_id(
        entity_type=EntityType.LEAGUE,
        source=DataSource.API_FOOTBALL,
        external_id=140
    )
    
    if internal_id:
        print(f"   [OK] ID interno: {internal_id}\n")
        
        # EJEMPLO 2: Obtener todos los mapeos de esta liga
        print("2. Obtener todos los mapeos de La Liga")
        
        all_mappings = await mapper.get_all_mappings(
            entity_type=EntityType.LEAGUE,
            internal_id=internal_id
        )
        
        print(f"   Mapeos encontrados:")
        for source, ext_id in all_mappings.items():
            print(f"   - {source}: {ext_id}")
        print()
    else:
        print("   [ERROR] No se encontró mapeo\n")
    
    # EJEMPLO 3: Buscar ID externo desde ID interno
    print("3. Buscar ID de API-Football para un partido")
    
    # Obtener un partido de ejemplo
    from sqlalchemy import text
    async with db._get_session() as session:
        query = text("""
            SELECT id, home_team, away_team
            FROM matches
            LIMIT 1
        """)
        result = await session.execute(query)
        match = result.fetchone()
    
    if match:
        match_id = match[0]
        print(f"   Partido: {match[1]} vs {match[2]}")
        
        external_id = await mapper.get_external_id(
            entity_type=EntityType.MATCH,
            source=DataSource.API_FOOTBALL,
            internal_id=match_id
        )
        
        if external_id:
            print(f"   [OK] ID en API-Football: {external_id}\n")
        else:
            print(f"   [WARN] No hay mapeo para este partido\n")
    
    # EJEMPLO 4: Crear un nuevo mapeo (ejemplo con The Odds API)
    print("4. Crear mapeo para The Odds API")
    print("   (Ejemplo: La Liga tiene ID 2014 en The Odds API)")
    
    if internal_id:
        success = await mapper.create_mapping(
            entity_type=EntityType.LEAGUE,
            source=DataSource.THE_ODDS_API,
            internal_id=internal_id,
            external_id=2014
        )
        
        if success:
            print(f"   [OK] Mapeo creado\n")
            
            # Verificar
            all_mappings = await mapper.get_all_mappings(
                entity_type=EntityType.LEAGUE,
                internal_id=internal_id
            )
            
            print(f"   Mapeos actualizados:")
            for source, ext_id in all_mappings.items():
                print(f"   - {source}: {ext_id}")
            print()
    
    # EJEMPLO 5: Uso en sincronización de datos
    print("5. Ejemplo de uso en sincronización")
    print("   Escenario: Recibimos datos de API-Football con ID 140")
    
    api_football_league_id = 140
    
    # Buscar si ya existe en nuestro sistema
    internal_id = await mapper.get_internal_id(
        entity_type=EntityType.LEAGUE,
        source=DataSource.API_FOOTBALL,
        external_id=api_football_league_id
    )
    
    if internal_id:
        print(f"   [OK] Liga ya existe en sistema: {internal_id}")
        print(f"   → Actualizar datos de la liga\n")
    else:
        print(f"   [INFO] Liga nueva, crear en sistema")
        print(f"   → Crear liga y mapeo\n")
    
    await db.close()
    
    print(f"{'='*80}")
    print("VENTAJAS DEL SISTEMA DE MAPEO:")
    print(f"{'='*80}")
    print("✓ Soporte para múltiples fuentes de datos")
    print("✓ No más problemas de nombres duplicados")
    print("✓ Fácil agregar nuevas fuentes (ej: SofaScore, FotMob)")
    print("✓ Historial de mapeos con timestamps")
    print("✓ Queries más eficientes con índices")
    print()


if __name__ == "__main__":
    asyncio.run(main())
