#!/usr/bin/env python3
"""
Verificar partidos de Sarmiento vs Racing Club.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def check_matches():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.timezone_utils import utc_to_chile
    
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
    print('PARTIDOS Y PICKS DE SARMIENTO VS RACING CLUB')
    print('='*80 + '\n')
    
    # Ver picks
    async with db._get_session() as session:
        query = text("""
            SELECT 
                vp.pick_id,
                vp.match_id,
                vp.competition,
                vp.home_team,
                vp.away_team,
                vp.match_date,
                vp.goal_line,
                vp.bet_type,
                vp.result,
                vp.created_at
            FROM value_picks vp
            WHERE vp.home_team ILIKE '%Sarmiento%'
            AND vp.away_team ILIKE '%Racing%'
            ORDER BY vp.pick_id
        """)
        
        result = await session.execute(query)
        picks = result.fetchall()
        
        print(f"PICKS ({len(picks)}):\n")
        
        match_ids = []
        for pick in picks:
            match_ids.append(pick[1])
            match_date_chile = utc_to_chile(pick[5])
            created_chile = utc_to_chile(pick[9])
            
            print(f"Pick #{pick[0]}: {pick[2]}")
            print(f"  {pick[3]} vs {pick[4]}")
            print(f"  Match ID: {pick[1]}")
            print(f"  Fecha partido (Chile): {match_date_chile.strftime('%Y-%m-%d %H:%M')}")
            print(f"  Creado (Chile): {created_chile.strftime('%Y-%m-%d %H:%M:%S')}")
            print(f"  Apuesta: GL{pick[6]} {pick[7].upper()}")
            print(f"  Resultado: {pick[8]}")
            print()
        
        # Ver partidos
        print(f"{'='*80}")
        print(f"PARTIDOS EN TABLA MATCHES:")
        print(f"{'='*80}\n")
        
        for match_id in match_ids:
            query2 = text("""
                SELECT 
                    id,
                    external_id,
                    league_name,
                    home_team,
                    away_team,
                    fecha,
                    status,
                    home_goals,
                    away_goals
                FROM matches
                WHERE id = :match_id
            """)
            
            result2 = await session.execute(query2, {'match_id': match_id})
            match = result2.fetchone()
            
            if match:
                fecha_chile = utc_to_chile(match[5]) if match[5] else None
                
                print(f"Match ID: {match[0]}")
                print(f"  Liga: {match[2]}")
                print(f"  {match[3]} vs {match[4]}")
                print(f"  External ID: {match[1]}")
                print(f"  Fecha (Chile): {fecha_chile.strftime('%Y-%m-%d %H:%M') if fecha_chile else 'N/A'}")
                print(f"  Status: {match[6]}")
                print(f"  Resultado: {match[7]}-{match[8]}" if match[7] is not None else "  Resultado: N/A")
                print()
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(check_matches())
