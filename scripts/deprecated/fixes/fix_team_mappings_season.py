#!/usr/bin/env python3
"""
Script para crear team mappings para la season correcta de cada liga.

Problema: Los team mappings se crearon con season 2024 (legacy), pero las ligas
tienen different seasons (2025, 2026). Esto causa que el modelo xG no encuentre
los mappings cuando busca por la season de la liga.

Solución: Para cada partido, crear mappings de los equipos para la season de su liga.
"""

import asyncio
import os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()

async def fix_team_mappings_season():
    """Crear team mappings para las seasons correctas de cada liga."""
    
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST', 'localhost'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'sports_betting'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'root'),
        min_pool_size=1,
        max_pool_size=5
    ))
    
    await db.initialize()
    
    print("="*80)
    print("ARREGLANDO TEAM MAPPINGS POR SEASON")
    print("="*80)
    print()
    
    async with db._get_session() as session:
        # 1. Obtener todas las combinaciones únicas de (team_id, league_season) de matches
        print("1. Analizando partidos y seasons de ligas...")
        result = await session.execute(text("""
            SELECT DISTINCT 
                m.home_team_id as team_id,
                m.home_team as team_name,
                l.season
            FROM matches m
            JOIN leagues l ON m.league_name = l.name
            WHERE m.home_team_id IS NOT NULL
            
            UNION
            
            SELECT DISTINCT 
                m.away_team_id as team_id,
                m.away_team as team_name,
                l.season
            FROM matches m
            JOIN leagues l ON m.league_name = l.name
            WHERE m.away_team_id IS NOT NULL
            
            ORDER BY season, team_name
        """))
        
        team_season_combinations = result.fetchall()
        print(f"   Encontradas {len(team_season_combinations)} combinaciones (team, season)")
        print()
        
        # 2. Para cada combinación, verificar si existe mapping y crearlo si no existe
        print("2. Verificando y creando mappings faltantes...")
        created = 0
        already_exists = 0
        
        for team_id, team_name, season in team_season_combinations:
            # Verificar si ya existe mapping para esta season
            check_result = await session.execute(text("""
                SELECT COUNT(*) 
                FROM team_external_mappings
                WHERE internal_team_id = :team_id
                AND season = :season
            """), {'team_id': team_id, 'season': season})
            
            count = check_result.scalar()
            
            if count == 0:
                # No existe, buscar mapping de otra season para copiar
                source_result = await session.execute(text("""
                    SELECT team_name, team_name_normalized, source, external_id
                    FROM team_external_mappings
                    WHERE internal_team_id = :team_id
                    LIMIT 1
                """), {'team_id': team_id})
                
                source_row = source_result.fetchone()
                
                if source_row:
                    # Crear nuevo mapping para esta season
                    await session.execute(text("""
                        INSERT INTO team_external_mappings 
                        (internal_team_id, source, external_id, team_name, team_name_normalized, season, created_at, updated_at)
                        VALUES 
                        (:team_id, :source, :external_id, :team_name, :team_name_normalized, :season, NOW(), NOW())
                        ON CONFLICT (internal_team_id, source, season) DO NOTHING
                    """), {
                        'team_id': team_id,
                        'source': source_row[2],  # source
                        'external_id': source_row[3],  # external_id
                        'team_name': source_row[0],  # team_name
                        'team_name_normalized': source_row[1],  # team_name_normalized
                        'season': season
                    })
                    
                    created += 1
                    if created % 50 == 0:
                        print(f"   Creados {created} mappings...")
                else:
                    print(f"   [!] No se encontro mapping fuente para {team_name} (UUID: {team_id})")
            else:
                already_exists += 1
        
        await session.commit()
        
        print()
        print(f"[OK] Mappings creados: {created}")
        print(f"[OK] Mappings que ya existian: {already_exists}")
        print()
        
        # 3. Verificar que ahora todos los partidos tienen mappings
        print("3. Verificando cobertura de mappings...")
        verify_result = await session.execute(text("""
            SELECT COUNT(DISTINCT m.id) as total_matches,
                   COUNT(DISTINCT CASE 
                       WHEN tem_home.internal_team_id IS NULL THEN m.id 
                   END) as missing_home_mappings,
                   COUNT(DISTINCT CASE 
                       WHEN tem_away.internal_team_id IS NULL THEN m.id 
                   END) as missing_away_mappings
            FROM matches m
            JOIN leagues l ON m.league_name = l.name
            LEFT JOIN team_external_mappings tem_home 
                ON m.home_team_id = tem_home.internal_team_id 
                AND l.season = tem_home.season
            LEFT JOIN team_external_mappings tem_away 
                ON m.away_team_id = tem_away.internal_team_id 
                AND l.season = tem_away.season
            WHERE m.home_team_id IS NOT NULL 
            AND m.away_team_id IS NOT NULL
        """))
        
        verify_row = verify_result.fetchone()
        total = verify_row[0]
        missing_home = verify_row[1]
        missing_away = verify_row[2]
        
        print(f"   Total partidos: {total}")
        print(f"   Partidos sin mapping home: {missing_home}")
        print(f"   Partidos sin mapping away: {missing_away}")
        
        if missing_home == 0 and missing_away == 0:
            print()
            print("[OK] TODOS los partidos tienen mappings para sus seasons!")
        else:
            print()
            print("[!] Aun hay partidos sin mappings")
    
    await db.close()
    
    print()
    print("="*80)
    print("PROCESO COMPLETADO")
    print("="*80)

if __name__ == '__main__':
    asyncio.run(fix_team_mappings_season())
