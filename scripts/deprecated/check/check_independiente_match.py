#!/usr/bin/env python3
"""
Verificar partido de Independiente vs Union Santa Fe en la tabla matches.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def check_match():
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
    print('PARTIDOS DE INDEPENDIENTE VS UNION SANTA FE')
    print('='*80 + '\n')
    
    async with db._get_session() as session:
        query = text("""
            SELECT 
                id,
                external_id,
                league_name,
                home_team,
                away_team,
                fecha,
                status,
                home_goals,
                away_goals,
                created_at,
                updated_at
            FROM matches
            WHERE home_team ILIKE '%Independiente%'
            AND away_team ILIKE '%Union%'
            ORDER BY fecha
        """)
        
        result = await session.execute(query)
        matches = result.fetchall()
        
        if not matches:
            print("No se encontraron partidos\n")
            await db.close()
            return
        
        print(f"Encontrados {len(matches)} partidos:\n")
        
        for match in matches:
            match_id = match[0]
            external_id = match[1]
            league_name = match[2]
            home_team = match[3]
            away_team = match[4]
            fecha = match[5]
            status = match[6]
            home_goals = match[7]
            away_goals = match[8]
            created_at = match[9]
            updated_at = match[10]
            
            fecha_chile = utc_to_chile(fecha) if fecha else None
            
            print(f"{'='*80}")
            print(f"Match ID: {match_id}")
            print(f"{'='*80}")
            print(f"{league_name}")
            print(f"{home_team} vs {away_team}")
            print(f"External ID: {external_id}")
            print(f"Fecha (Chile): {fecha_chile.strftime('%Y-%m-%d %H:%M') if fecha_chile else 'N/A'}")
            print(f"Status: {status}")
            print(f"Resultado: {home_goals}-{away_goals}" if home_goals is not None else "Resultado: N/A")
            print(f"Creado: {created_at}")
            print(f"Actualizado: {updated_at}")
            print()
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(check_match())
