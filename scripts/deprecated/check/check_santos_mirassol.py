#!/usr/bin/env python3
"""
Verificar Santos y Mirassol - liga Brazil Campeonato.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def check():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    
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
    print('VERIFICAR SANTOS Y MIRASSOL')
    print('='*80 + '\n')
    
    async with db._get_session() as session:
        # Verificar Santos
        query = text("""
            SELECT league_name, COUNT(*) as count
            FROM matches
            WHERE (home_team = 'Santos' OR away_team = 'Santos')
            AND status = 'FT'
            GROUP BY league_name
            ORDER BY count DESC
        """)
        
        result = await session.execute(query)
        santos_leagues = result.fetchall()
        
        print("SANTOS - Partidos por liga:")
        total_santos = 0
        for league, count in santos_leagues:
            print(f"  - {league}: {count} partidos")
            total_santos += count
        print(f"  TOTAL: {total_santos} partidos\n")
        
        # Verificar Mirassol
        query2 = text("""
            SELECT league_name, COUNT(*) as count
            FROM matches
            WHERE (home_team = 'Mirassol' OR away_team = 'Mirassol')
            AND status = 'FT'
            GROUP BY league_name
            ORDER BY count DESC
        """)
        
        result = await session.execute(query2)
        mirassol_leagues = result.fetchall()
        
        print("MIRASSOL - Partidos por liga:")
        total_mirassol = 0
        for league, count in mirassol_leagues:
            print(f"  - {league}: {count} partidos")
            total_mirassol += count
        print(f"  TOTAL: {total_mirassol} partidos\n")
        
        # Verificar partido de hoy
        query3 = text("""
            SELECT id, league_id, league_name, home_team, away_team
            FROM matches
            WHERE home_team = 'Mirassol' AND away_team = 'Santos'
            AND status = 'NS'
        """)
        
        result = await session.execute(query3)
        match = result.fetchone()
        
        if match:
            print(f"PARTIDO DE HOY:")
            print(f"  Liga: {match[2]}")
            print(f"  League ID: {match[1]}")
            print(f"  {match[3]} vs {match[4]}\n")
            
            # Verificar si hay league_mapping para esta liga
            query4 = text("""
                SELECT canonical_league_name, season, source
                FROM league_mapping
                WHERE league_id = :league_id
            """)
            
            result = await session.execute(query4, {'league_id': match[1]})
            mapping = result.fetchone()
            
            if mapping:
                print(f"  League mapping encontrado:")
                print(f"    Nombre canónico: {mapping[0]}")
                print(f"    Temporada: {mapping[1]}")
                print(f"    Source: {mapping[2]}")
            else:
                print(f"  ❌ No hay league_mapping para esta liga")
                
                # Buscar todas las ligas brasileñas
                query5 = text("""
                    SELECT DISTINCT league_id, league_name
                    FROM matches
                    WHERE league_name LIKE '%Brazil%'
                    OR league_name LIKE '%Brasil%'
                    ORDER BY league_name
                """)
                
                result = await session.execute(query5)
                brazilian_leagues = result.fetchall()
                
                print(f"\n  Todas las ligas brasileñas en DB:")
                for league_id, league_name in brazilian_leagues:
                    print(f"    - {league_name} ({league_id})")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(check())
