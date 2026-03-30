#!/usr/bin/env python3
"""
Verificar nombres de equipos en partidos futuros vs históricos.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def check_names():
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
    print('VERIFICAR NOMBRES DE EQUIPOS')
    print('='*80 + '\n')
    
    teams_to_check = [
        'Aldosivi Mar del Plata',
        'Argentinos Juniors',
        'Atlético Tucuman',
        'Gimnasia La Plata',
        'Independiente Rivadavia'
    ]
    
    async with db._get_session() as session:
        for team in teams_to_check:
            print(f"{'='*80}")
            print(f"EQUIPO: {team}")
            print(f"{'='*80}\n")
            
            # Buscar en partidos futuros (NS)
            query_future = text("""
                SELECT league_name, home_team, away_team, fecha
                FROM matches
                WHERE (home_team = :team OR away_team = :team)
                AND status = 'NS'
                LIMIT 3
            """)
            
            result = await session.execute(query_future, {'team': team})
            future_matches = result.fetchall()
            
            if future_matches:
                print("Partidos futuros (NS):")
                for match in future_matches:
                    print(f"  {match[0]}: {match[1]} vs {match[2]} ({match[3].strftime('%Y-%m-%d')})")
            else:
                print("❌ No hay partidos futuros")
            
            print()
            
            # Buscar nombres similares en la DB
            query_similar = text("""
                SELECT DISTINCT home_team
                FROM matches
                WHERE home_team ILIKE :pattern
                AND status = 'FT'
                LIMIT 5
            """)
            
            # Probar diferentes patrones
            patterns = [
                f"%{team.split()[0]}%",  # Primera palabra
                f"%{team.split()[-1]}%",  # Última palabra
            ]
            
            print("Nombres similares en DB histórica:")
            found_similar = False
            for pattern in patterns:
                result2 = await session.execute(query_similar, {'pattern': pattern})
                similar = result2.fetchall()
                
                if similar:
                    found_similar = True
                    print(f"  Patrón '{pattern}':")
                    for s in similar:
                        # Contar partidos
                        count_query = text("""
                            SELECT COUNT(*)
                            FROM matches
                            WHERE (home_team = :team OR away_team = :team)
                            AND status = 'FT'
                        """)
                        count_result = await session.execute(count_query, {'team': s[0]})
                        count = count_result.scalar()
                        print(f"    - {s[0]} ({count} partidos)")
            
            if not found_similar:
                print("  ❌ No se encontraron nombres similares")
            
            print()
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(check_names())
