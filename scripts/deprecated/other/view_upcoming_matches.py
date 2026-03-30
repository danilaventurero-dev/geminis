#!/usr/bin/env python3
"""
Ver próximos partidos sincronizados en la base de datos.
"""

import asyncio
import os
from datetime import datetime
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def view_upcoming():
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
    print('PRÓXIMOS PARTIDOS SINCRONIZADOS')
    print('='*80 + '\n')
    
    async with db._get_session() as session:
        # Obtener próximos partidos por liga
        query = text("""
            SELECT 
                league_name,
                home_team,
                away_team,
                fecha,
                status
            FROM matches
            WHERE fecha >= CURRENT_TIMESTAMP
            AND status = 'NS'
            ORDER BY league_name, fecha
            LIMIT 100
        """)
        
        result = await session.execute(query)
        matches = result.fetchall()
        
        if not matches:
            print("No hay partidos próximos sincronizados\n")
        else:
            current_league = None
            count_by_league = {}
            
            for match in matches:
                league = match[0]
                home = match[1]
                away = match[2]
                fecha = match[3]
                status = match[4]
                
                # Contar por liga
                count_by_league[league] = count_by_league.get(league, 0) + 1
                
                # Mostrar encabezado de liga
                if league != current_league:
                    if current_league is not None:
                        print()
                    print(f"{league}:")
                    print('-'*80)
                    current_league = league
                
                # Formatear fecha
                fecha_str = fecha.strftime('%Y-%m-%d %H:%M')
                
                print(f"  {fecha_str} | {home} vs {away}")
            
            # Resumen
            print('\n' + '='*80)
            print('RESUMEN POR LIGA')
            print('='*80)
            for league, count in sorted(count_by_league.items(), key=lambda x: x[1], reverse=True):
                print(f"{league}: {count} partidos")
            print(f"\nTotal: {len(matches)} partidos próximos")
            print('='*80 + '\n')
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(view_upcoming())
