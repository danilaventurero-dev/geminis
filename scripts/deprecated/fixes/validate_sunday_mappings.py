"""
Validación de Mappings para Partidos del Domingo (Chile Timezone)

Script para validar que los partidos del domingo están listos para el workflow.
"""

import asyncio
import os
from datetime import date, timedelta
from dotenv import load_dotenv
from sqlalchemy import text
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from src.timezone_utils import get_chile_today, get_chile_day_range_utc
from src.domain.services.external_id_mapper import ExternalIdMapper, EntityType, DataSource
from src.infrastructure.database.external_id_mapping_repository import ExternalIdMappingRepository

load_dotenv()

async def main():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        min_pool_size=2,
        max_pool_size=5
    ))
    await db.initialize()
    
    # Inicializar mapper
    repository = ExternalIdMappingRepository(db)
    mapper = ExternalIdMapper(repository)
    
    # Calcular domingo (hoy + 2 días = 15 de marzo)
    today_chile = get_chile_today()
    sunday_chile = today_chile + timedelta(days=2)
    start_utc, end_utc = get_chile_day_range_utc(sunday_chile)
    
    print("=" * 80)
    print(f"VALIDACIÓN DE MAPPINGS - DOMINGO {sunday_chile} (Chile)")
    print("=" * 80)
    
    async with db._get_session() as session:
        # Obtener partidos del domingo
        query = text("""
            SELECT 
                m.id,
                m.home_team,
                m.away_team,
                m.home_team_id,
                m.away_team_id,
                m.league_id,
                m.league_name,
                m.fecha
            FROM matches m
            WHERE m.fecha >= :start_utc AND m.fecha <= :end_utc
            ORDER BY m.fecha
        """)
        
        result = await session.execute(query, {"start_utc": start_utc, "end_utc": end_utc})
        matches = result.fetchall()
        
        if not matches:
            print(f"\n⚠️  No hay partidos programados para el domingo {sunday_chile}")
            await db.close()
            return
        
        print(f"\nEncontrados {len(matches)} partidos para el domingo\n")
        
        # Contadores
        matches_ok = 0
        matches_no_mapping = 0
        teams_ok = 0
        teams_no_mapping = 0
        teams_insufficient_data = 0
        
        team_ids_checked = set()
        
        print("Validando partidos...\n")
        
        for match in matches:
            match_id, home, away, home_tid, away_tid, league_id, league_name, fecha = match
            
            # Verificar mapping del partido
            api_football_id = await mapper.get_external_id(
                entity_type=EntityType.MATCH,
                source=DataSource.API_FOOTBALL,
                internal_id=match_id
            )
            
            match_status = "✅" if api_football_id else "❌"
            
            if api_football_id:
                matches_ok += 1
            else:
                matches_no_mapping += 1
            
            # Verificar mappings de equipos
            home_mapping = await mapper.get_external_id(
                entity_type=EntityType.TEAM,
                source=DataSource.API_FOOTBALL,
                internal_id=home_tid
            ) if home_tid else None
            
            away_mapping = await mapper.get_external_id(
                entity_type=EntityType.TEAM,
                source=DataSource.API_FOOTBALL,
                internal_id=away_tid
            ) if away_tid else None
            
            home_status = "✅" if home_mapping else "❌"
            away_status = "✅" if away_mapping else "❌"
            
            # Verificar datos históricos de equipos
            home_data = "?"
            away_data = "?"
            
            if home_tid and home_tid not in team_ids_checked:
                team_ids_checked.add(home_tid)
                query = text("""
                    SELECT COUNT(*) FROM matches
                    WHERE (home_team_id = :tid OR away_team_id = :tid)
                    AND status = 'FT' AND home_goals IS NOT NULL
                """)
                result = await session.execute(query, {"tid": home_tid})
                home_count = result.scalar()
                home_data = f"{home_count}p"
                
                if home_mapping:
                    teams_ok += 1
                else:
                    teams_no_mapping += 1
                
                if home_count < 20:
                    teams_insufficient_data += 1
            
            if away_tid and away_tid not in team_ids_checked:
                team_ids_checked.add(away_tid)
                query = text("""
                    SELECT COUNT(*) FROM matches
                    WHERE (home_team_id = :tid OR away_team_id = :tid)
                    AND status = 'FT' AND home_goals IS NOT NULL
                """)
                result = await session.execute(query, {"tid": away_tid})
                away_count = result.scalar()
                away_data = f"{away_count}p"
                
                if away_mapping:
                    teams_ok += 1
                else:
                    teams_no_mapping += 1
                
                if away_count < 20:
                    teams_insufficient_data += 1
            
            print(f"{match_status} {home} vs {away}")
            print(f"   Liga: {league_name}")
            print(f"   Equipos: {home_status} {home} ({home_data}) | {away_status} {away} ({away_data})")
            print()
    
    await db.close()
    
    # Resumen
    print("=" * 80)
    print("RESUMEN")
    print("=" * 80)
    
    match_pct = (matches_ok / len(matches) * 100) if matches else 0
    team_pct = (teams_ok / len(team_ids_checked) * 100) if team_ids_checked else 0
    
    print(f"\nMatches: {matches_ok}/{len(matches)} con mappings válidos ({match_pct:.1f}%)")
    print(f"Teams: {teams_ok}/{len(team_ids_checked)} con mappings válidos ({team_pct:.1f}%)")
    print(f"Teams con datos insuficientes: {teams_insufficient_data}")
    
    if matches_no_mapping > 0:
        print(f"\n⚠️  {matches_no_mapping} partidos sin mapping - ejecutar fix_all_mapping_issues.py")
    
    if teams_no_mapping > 0:
        print(f"\n⚠️  {teams_no_mapping} equipos sin mapping - verificar team_external_mappings")
    
    if teams_insufficient_data > 0:
        print(f"\n⚠️  {teams_insufficient_data} equipos con <20 partidos - el modelo xG puede fallar")
    
    if matches_ok == len(matches) and teams_no_mapping == 0:
        print("\n✅ SISTEMA LISTO PARA EL DOMINGO")
    else:
        print("\n❌ PROBLEMAS DETECTADOS - Corregir antes del domingo")
    
    print("=" * 80)

if __name__ == "__main__":
    asyncio.run(main())
