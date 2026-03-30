#!/usr/bin/env python3
"""
Debuggear por qué Atlético Tucuman no calcula xG.
"""

import asyncio
import os
from datetime import datetime
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def debug_team():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.team_statistics_service import TeamStatisticsService
    from src.timezone_utils import get_chile_today, get_chile_day_range_utc
    
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        min_pool_size=1,
        max_pool_size=5
    ))
    
    await db.initialize()
    
    print('\n' + '='*80)
    print('DEBUG: ATLÉTICO TUCUMAN')
    print('='*80 + '\n')
    
    team_name = 'Atlético Tucuman'
    
    # 1. Verificar mapeo
    async with db._get_session() as session:
        print("1. VERIFICAR MAPEO\n")
        
        query = text("""
            SELECT team_name, canonical_team_name
            FROM team_mapping
            WHERE team_name = :team_name
        """)
        
        result = await session.execute(query, {'team_name': team_name})
        mapping = result.fetchone()
        
        if mapping:
            print(f"✓ Mapeo encontrado:")
            print(f"  {mapping[0]} → {mapping[1]}")
            canonical_name = mapping[1]
        else:
            print(f"❌ No hay mapeo para '{team_name}'")
            canonical_name = team_name
        
        print()
        
        # 2. Verificar partidos históricos con nombre canónico
        print("2. VERIFICAR PARTIDOS HISTÓRICOS\n")
        
        query2 = text("""
            SELECT 
                league_name,
                league_id,
                COUNT(*) as match_count,
                MIN(fecha) as first_match,
                MAX(fecha) as last_match
            FROM matches
            WHERE (home_team = :team OR away_team = :team)
            AND status = 'FT'
            AND home_goals IS NOT NULL
            GROUP BY league_name, league_id
            ORDER BY match_count DESC
        """)
        
        result2 = await session.execute(query2, {'team': canonical_name})
        leagues = result2.fetchall()
        
        if leagues:
            print(f"Partidos históricos de '{canonical_name}':")
            for league in leagues:
                print(f"  {league[0]} (ID: {league[1]})")
                print(f"    Partidos: {league[2]}")
                print(f"    Período: {league[3].strftime('%Y-%m-%d')} a {league[4].strftime('%Y-%m-%d')}")
                print()
        else:
            print(f"❌ No hay partidos históricos para '{canonical_name}'")
            print()
        
        # 3. Verificar partido de hoy
        print("3. VERIFICAR PARTIDO DE HOY\n")
        
        today_chile = get_chile_today()
        start_utc, end_utc = get_chile_day_range_utc(today_chile)
        
        query3 = text("""
            SELECT 
                id,
                league_id,
                league_name,
                home_team,
                away_team,
                fecha
            FROM matches
            WHERE (home_team = :team OR away_team = :team)
            AND fecha >= :start_utc
            AND fecha <= :end_utc
            AND status = 'NS'
        """)
        
        result3 = await session.execute(query3, {
            'team': team_name,
            'start_utc': start_utc,
            'end_utc': end_utc
        })
        
        today_match = result3.fetchone()
        
        if today_match:
            print(f"Partido de hoy:")
            print(f"  {today_match[3]} vs {today_match[4]}")
            print(f"  Liga: {today_match[2]} (ID: {today_match[1]})")
            print(f"  Fecha: {today_match[5]}")
            print()
            
            match_league_id = today_match[1]
            
            # 4. Verificar league_mapping
            print("4. VERIFICAR LEAGUE_MAPPING\n")
            
            query4 = text("""
                SELECT league_id, canonical_league_name, season
                FROM league_mapping
                WHERE league_id = :league_id
            """)
            
            result4 = await session.execute(query4, {'league_id': str(match_league_id)})
            league_mapping = result4.fetchone()
            
            if league_mapping:
                print(f"✓ League mapping encontrado:")
                print(f"  League ID: {league_mapping[0]}")
                print(f"  Nombre canónico: {league_mapping[1]}")
                print(f"  Temporada: {league_mapping[2]}")
                print()
                
                # 5. Buscar otras ligas con el mismo nombre canónico
                print("5. OTRAS LIGAS CON EL MISMO NOMBRE CANÓNICO\n")
                
                query5 = text("""
                    SELECT league_id, canonical_league_name, season
                    FROM league_mapping
                    WHERE canonical_league_name = :canonical_name
                """)
                
                result5 = await session.execute(query5, {'canonical_name': league_mapping[1]})
                related_leagues = result5.fetchall()
                
                print(f"Ligas relacionadas con '{league_mapping[1]}':")
                for rl in related_leagues:
                    print(f"  {rl[0]} - Temporada {rl[2]}")
                print()
            else:
                print(f"❌ No hay league_mapping para league_id: {match_league_id}")
                print()
        else:
            print(f"❌ No hay partido de hoy para '{team_name}'")
            print()
        
        # 6. Intentar calcular estadísticas manualmente
        print("6. INTENTAR CALCULAR ESTADÍSTICAS\n")
        
        if today_match and leagues:
            team_stats_service = TeamStatisticsService(db)
            
            try:
                stats = await team_stats_service.get_season_statistics(
                    team_name=team_name,
                    league_id=match_league_id,
                    reference_date=today_match[5]
                )
                
                if stats:
                    print(f"✓ Estadísticas calculadas:")
                    print(f"  Partidos jugados: {stats.matches_played}")
                    print(f"  Goles a favor: {stats.goals_for}")
                    print(f"  Goles en contra: {stats.goals_against}")
                    print(f"  Promedio goles/partido: {stats.avg_goals_per_match:.2f}")
                else:
                    print(f"❌ No se pudieron calcular estadísticas (retornó None)")
            except Exception as e:
                print(f"❌ Error calculando estadísticas: {e}")
            
            print()
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(debug_team())
