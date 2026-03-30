#!/usr/bin/env python3
"""Verificar próximos partidos de ligas sudamericanas."""

import asyncio
import os
from datetime import datetime, timedelta
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()

async def check_upcoming():
    db_config = DatabaseConfig(
        host=os.getenv('DB_HOST', 'localhost'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'sports_betting'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'root'),
        min_pool_size=1,
        max_pool_size=5
    )
    
    db = DatabaseManager(db_config)
    
    try:
        await db.initialize()
        
        print(f"\n{'='*80}")
        print("VERIFICACIÓN DE LIGAS SUDAMERICANAS")
        print(f"{'='*80}\n")
        
        async with db._get_session() as session:
            # Contar partidos por liga
            query = text("""
                SELECT 
                    league_name,
                    COUNT(*) as total,
                    COUNT(CASE WHEN fecha > CURRENT_DATE THEN 1 END) as futuros,
                    MIN(CASE WHEN fecha > CURRENT_DATE THEN fecha END) as proximo_partido
                FROM matches
                WHERE league_name IN (
                    'CONMEBOL Libertadores',
                    'Copa Libertadores',
                    'Brasileirão Serie A',
                    'Liga Profesional Argentina',
                    'Primera División - Chile'
                )
                GROUP BY league_name
                ORDER BY league_name
            """)
            
            result = await session.execute(query)
            stats = result.fetchall()
            
            if stats:
                print("ESTADÍSTICAS POR LIGA:")
                print("-" * 80)
                for stat in stats:
                    liga = stat[0]
                    total = stat[1]
                    futuros = stat[2]
                    proximo = stat[3]
                    
                    print(f"\n{liga}:")
                    print(f"  Total partidos en DB: {total}")
                    print(f"  Partidos futuros: {futuros}")
                    if proximo:
                        print(f"  Próximo partido: {proximo.strftime('%Y-%m-%d %H:%M')}")
                    else:
                        print(f"  Próximo partido: No hay partidos futuros")
            
            # Mostrar próximos 5 partidos de cada liga
            print(f"\n{'='*80}")
            print("PRÓXIMOS PARTIDOS POR LIGA")
            print(f"{'='*80}\n")
            
            for league_pattern in ['Libertadores', 'Brasileirão', 'Argentina']:
                query2 = text("""
                    SELECT 
                        league_name,
                        home_team,
                        away_team,
                        fecha,
                        status
                    FROM matches
                    WHERE league_name LIKE :league_pattern
                    AND fecha > CURRENT_TIMESTAMP
                    ORDER BY fecha
                    LIMIT 5
                """)
                
                result2 = await session.execute(query2, {
                    'league_pattern': f'%{league_pattern}%'
                })
                upcoming = result2.fetchall()
                
                if upcoming:
                    print(f"\n{upcoming[0][0]}:")
                    print("-" * 80)
                    for match in upcoming:
                        fecha = match[3].strftime('%Y-%m-%d %H:%M')
                        print(f"  {fecha} - {match[1]} vs {match[2]} [{match[4]}]")
                else:
                    print(f"\n{league_pattern}:")
                    print("-" * 80)
                    print("  No hay partidos futuros")
            
            # Verificar si el workflow detectará estos partidos
            print(f"\n{'='*80}")
            print("CONFIRMACIÓN PARA EL WORKFLOW")
            print(f"{'='*80}\n")
            
            query3 = text("""
                SELECT COUNT(*) 
                FROM matches
                WHERE league_name IN (
                    'CONMEBOL Libertadores',
                    'Copa Libertadores',
                    'Brasileirão Serie A',
                    'Liga Profesional Argentina'
                )
                AND fecha > CURRENT_TIMESTAMP
            """)
            
            result3 = await session.execute(query3)
            total_future = result3.fetchone()[0]
            
            print(f"✓ Total de partidos futuros sincronizados: {total_future}")
            print(f"\n✓ El workflow detectará automáticamente estos partidos cuando:")
            print(f"  1. La fecha del partido sea HOY")
            print(f"  2. El partido tenga cuotas en la base de datos")
            print(f"  3. El modelo xG encuentre value (edge > 5%)")
            print(f"\n⚠️  IMPORTANTE: Necesitas ingresar las cuotas manualmente para cada partido")
            print(f"   antes de ejecutar el workflow en el día del partido.")
    
    finally:
        await db.close()

if __name__ == "__main__":
    asyncio.run(check_upcoming())
