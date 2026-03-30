"""
Sincronizar datos históricos de equipos con partidos insuficientes.

Para cada equipo con <20 partidos, consulta API-Football para obtener
sus partidos históricos de la temporada actual.
"""

import asyncio
import os
from datetime import timedelta
from dotenv import load_dotenv
from sqlalchemy import text
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig, APIConfig
from src.api_client import APIClient
from src.timezone_utils import get_chile_today, get_chile_day_range_utc
from src.domain.services.external_id_mapper import ExternalIdMapper, EntityType, DataSource
from src.infrastructure.database.external_id_mapping_repository import ExternalIdMappingRepository

load_dotenv()

async def main():
    # Configuración
    db_config = DatabaseConfig(
        host=os.getenv('DB_HOST'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        min_pool_size=2,
        max_pool_size=5
    )
    
    api_config = APIConfig(
        api_key=os.getenv('API_FOOTBALL_KEY'),
        api_url='https://v3.football.api-sports.io',
        rate_limit_per_minute=30,
        timeout=30.0
    )
    
    db = DatabaseManager(db_config)
    api_client = APIClient(api_config)
    await db.initialize()
    
    repository = ExternalIdMappingRepository(db)
    mapper = ExternalIdMapper(repository)
    
    # Calcular domingo
    today_chile = get_chile_today()
    sunday_chile = today_chile + timedelta(days=2)
    start_utc, end_utc = get_chile_day_range_utc(sunday_chile)
    
    print("=" * 80)
    print(f"SINCRONIZACIÓN DE DATOS HISTÓRICOS - DOMINGO {sunday_chile}")
    print("=" * 80)
    
    async with db._get_session() as session:
        # Obtener equipos del domingo con <20 partidos
        query = text("""
            WITH sunday_teams AS (
                SELECT DISTINCT 
                    COALESCE(m.home_team_id, m.away_team_id) as team_id,
                    COALESCE(m.home_team, m.away_team) as team_name,
                    m.league_id
                FROM matches m
                WHERE m.fecha >= :start_utc AND m.fecha <= :end_utc
                AND (m.home_team_id IS NOT NULL OR m.away_team_id IS NOT NULL)
            ),
            team_counts AS (
                SELECT 
                    st.team_id,
                    st.team_name,
                    st.league_id,
                    COUNT(m.id) as match_count
                FROM sunday_teams st
                LEFT JOIN matches m ON (m.home_team_id = st.team_id OR m.away_team_id = st.team_id)
                    AND m.status = 'FT'
                    AND m.home_goals IS NOT NULL
                GROUP BY st.team_id, st.team_name, st.league_id
            )
            SELECT team_id, team_name, league_id, match_count
            FROM team_counts
            WHERE match_count < 20
            ORDER BY match_count ASC
        """)
        
        result = await session.execute(query, {"start_utc": start_utc, "end_utc": end_utc})
        teams_to_sync = result.fetchall()
        
        if not teams_to_sync:
            print("\n✅ Todos los equipos tienen suficientes datos históricos")
            await db.close()
            return
        
        print(f"\n❌ Encontrados {len(teams_to_sync)} equipos con <20 partidos:")
        for team_id, team_name, league_id, count in teams_to_sync:
            print(f"  - {team_name}: {count} partidos")
        
        print(f"\n{'='*80}")
        print("SINCRONIZANDO DATOS HISTÓRICOS DESDE API-FOOTBALL")
        print(f"{'='*80}\n")
        
        synced_count = 0
        failed_count = 0
        
        for team_id, team_name, league_id, current_count in teams_to_sync:
            # Obtener external_id del equipo
            team_external_id = await mapper.get_external_id(
                entity_type=EntityType.TEAM,
                source=DataSource.API_FOOTBALL,
                internal_id=team_id
            )
            
            if not team_external_id:
                print(f"⚠️  {team_name}: No tiene external_id, saltando...")
                failed_count += 1
                continue
            
            # Obtener external_id de la liga
            league_external_id = await mapper.get_external_id(
                entity_type=EntityType.LEAGUE,
                source=DataSource.API_FOOTBALL,
                internal_id=league_id
            )
            
            if not league_external_id:
                print(f"⚠️  {team_name}: Liga sin external_id, saltando...")
                failed_count += 1
                continue
            
            print(f"Sincronizando {team_name} (team_id={team_external_id}, league_id={league_external_id})...")
            
            try:
                # Consultar fixtures del equipo en la temporada 2025-2026
                # API-Football endpoint: /fixtures?team={team_id}&season=2025&league={league_id}
                response = await api_client.get(
                    '/fixtures',
                    params={
                        'team': team_external_id,
                        'season': 2025,  # Temporada actual
                        'league': league_external_id
                    }
                )
                
                if response and 'response' in response:
                    fixtures = response['response']
                    print(f"  ✓ {len(fixtures)} fixtures encontrados")
                    
                    # Aquí deberías procesar los fixtures y guardarlos en la DB
                    # Por ahora solo contamos
                    synced_count += 1
                else:
                    print(f"  ⚠️  No se encontraron fixtures")
                    failed_count += 1
                    
            except Exception as e:
                print(f"  ❌ Error: {str(e)}")
                failed_count += 1
        
        print(f"\n{'='*80}")
        print("RESUMEN")
        print(f"{'='*80}")
        print(f"Equipos sincronizados: {synced_count}")
        print(f"Equipos fallidos: {failed_count}")
        print(f"\n⚠️  NOTA: Este script solo consulta los datos.")
        print("Para guardarlos en la DB, necesitas ejecutar la sincronización completa:")
        print("  py cli.py sync")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(main())
