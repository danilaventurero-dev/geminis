#!/usr/bin/env python3
"""
Verificar si tenemos datos de ligas de Colombia y Chile.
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
    print('VERIFICAR LIGAS DE COLOMBIA Y CHILE')
    print('='*80 + '\n')
    
    async with db._get_session() as session:
        # Buscar ligas con Colombia o Chile
        query = text("""
            SELECT DISTINCT league_name, COUNT(*) as total_matches
            FROM matches
            WHERE league_name ILIKE '%colombia%'
            OR league_name ILIKE '%chile%'
            OR league_name ILIKE '%chilean%'
            GROUP BY league_name
            ORDER BY league_name
        """)
        
        result = await session.execute(query)
        leagues = result.fetchall()
        
        if leagues:
            print("Ligas encontradas:")
            for league in leagues:
                print(f"  - {league[0]}: {league[1]} partidos")
        else:
            print("❌ No se encontraron ligas de Colombia o Chile")
        
        print()
        
        # Buscar equipos específicos
        print('='*80)
        print('BUSCAR EQUIPOS ESPECÍFICOS')
        print('='*80 + '\n')
        
        teams = [
            ('Deportes Tolima', '%tolima%'),
            ("O'Higgins", "%higgins%")
        ]
        
        for team_name, pattern in teams:
            query2 = text("""
                SELECT DISTINCT home_team, COUNT(*) as count
                FROM matches
                WHERE home_team ILIKE :pattern
                AND status = 'FT'
                GROUP BY home_team
                
                UNION
                
                SELECT DISTINCT away_team, COUNT(*) as count
                FROM matches
                WHERE away_team ILIKE :pattern
                AND status = 'FT'
                GROUP BY away_team
                
                ORDER BY count DESC
            """)
            
            result = await session.execute(query2, {'pattern': pattern})
            variations = result.fetchall()
            
            print(f"{team_name}:")
            if variations:
                for var in variations:
                    print(f"  ✓ '{var[0]}': {var[1]} partidos")
            else:
                print(f"  ❌ No encontrado")
            print()
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(check())
