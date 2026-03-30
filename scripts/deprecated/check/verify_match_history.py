#!/usr/bin/env python3
"""
Verificar que los resultados ingresados manualmente están guardados en la DB.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def verify_history():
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
    print('VERIFICAR HISTORIAL DE PARTIDOS GUARDADOS')
    print('='*80 + '\n')
    
    async with db._get_session() as session:
        # Ver partidos recientes con resultados
        query = text("""
            SELECT 
                league_name,
                home_team,
                away_team,
                fecha,
                status,
                home_goals,
                away_goals,
                updated_at
            FROM matches
            WHERE status = 'FT'
            AND home_goals IS NOT NULL
            AND away_goals IS NOT NULL
            AND fecha >= CURRENT_DATE - INTERVAL '7 days'
            ORDER BY fecha DESC
            LIMIT 20
        """)
        
        result = await session.execute(query)
        matches = result.fetchall()
        
        if not matches:
            print("No hay partidos recientes con resultados\n")
            await db.close()
            return
        
        print(f"Últimos {len(matches)} partidos con resultados (últimos 7 días):\n")
        
        for match in matches:
            league_name = match[0]
            home_team = match[1]
            away_team = match[2]
            fecha = match[3]
            status = match[4]
            home_goals = match[5]
            away_goals = match[6]
            updated_at = match[7]
            
            fecha_chile = utc_to_chile(fecha) if fecha else None
            updated_chile = utc_to_chile(updated_at) if updated_at else None
            
            print(f"{'='*80}")
            print(f"{league_name}")
            print(f"{home_team} {home_goals}-{away_goals} {away_team}")
            print(f"Fecha: {fecha_chile.strftime('%Y-%m-%d %H:%M') if fecha_chile else 'N/A'}")
            print(f"Status: {status}")
            print(f"Actualizado: {updated_chile.strftime('%Y-%m-%d %H:%M:%S') if updated_chile else 'N/A'}")
            print()
        
        # Resumen por liga
        print(f"{'='*80}")
        print("RESUMEN POR LIGA (últimos 7 días)")
        print(f"{'='*80}\n")
        
        summary_query = text("""
            SELECT 
                league_name,
                COUNT(*) as total_matches,
                AVG(home_goals + away_goals) as avg_goals
            FROM matches
            WHERE status = 'FT'
            AND home_goals IS NOT NULL
            AND away_goals IS NOT NULL
            AND fecha >= CURRENT_DATE - INTERVAL '7 days'
            GROUP BY league_name
            ORDER BY total_matches DESC
        """)
        
        result2 = await session.execute(summary_query)
        summary = result2.fetchall()
        
        for row in summary:
            print(f"{row[0]}:")
            print(f"  Partidos: {row[1]}")
            print(f"  Promedio goles: {row[2]:.2f}")
            print()
        
        # Total en DB
        total_query = text("""
            SELECT COUNT(*) 
            FROM matches 
            WHERE status = 'FT' 
            AND home_goals IS NOT NULL
        """)
        
        result3 = await session.execute(total_query)
        total = result3.scalar()
        
        print(f"{'='*80}")
        print(f"✓ Total de partidos con resultados en DB: {total:,}")
        print(f"{'='*80}\n")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(verify_history())
