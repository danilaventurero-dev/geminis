#!/usr/bin/env python3
"""Verificar qué datos históricos ya tenemos en la DB."""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def check_historical_data():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    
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
    await db.initialize()
    
    print("="*80)
    print("DATOS HISTÓRICOS EN BASE DE DATOS")
    print("="*80)
    
    async with db._get_session() as session:
        # Contar partidos por liga
        query = text("""
            SELECT 
                league_name,
                COUNT(*) as total_matches,
                COUNT(CASE WHEN status = 'FT' THEN 1 END) as finished_matches,
                MIN(fecha) as first_match,
                MAX(fecha) as last_match
            FROM matches
            GROUP BY league_name
            ORDER BY total_matches DESC
        """)
        result = await session.execute(query)
        
        print("\nPartidos por liga:")
        print("-" * 80)
        for row in result.fetchall():
            print(f"\n{row[0]}:")
            print(f"  Total partidos: {row[1]}")
            print(f"  Partidos finalizados: {row[2]}")
            print(f"  Primer partido: {row[3]}")
            print(f"  Último partido: {row[4]}")
        
        # Verificar si tenemos estadísticas de partidos
        query2 = text("""
            SELECT COUNT(*) 
            FROM match_statistics
        """)
        result2 = await session.execute(query2)
        stats_count = result2.scalar()
        
        print(f"\n{'='*80}")
        print(f"Estadísticas de partidos guardadas: {stats_count}")
        
        if stats_count > 0:
            query3 = text("""
                SELECT 
                    m.league_name,
                    COUNT(DISTINCT ms.match_id) as matches_with_stats
                FROM match_statistics ms
                JOIN matches m ON ms.match_id = m.id
                GROUP BY m.league_name
                ORDER BY matches_with_stats DESC
            """)
            result3 = await session.execute(query3)
            
            print("\nPartidos con estadísticas por liga:")
            print("-" * 80)
            for row in result3.fetchall():
                print(f"  {row[0]}: {row[1]} partidos")
        
        # Verificar ligas sudamericanas específicamente
        print(f"\n{'='*80}")
        print("LIGAS SUDAMERICANAS")
        print("="*80)
        
        sa_leagues = ['Copa Libertadores', 'Liga Profesional Argentina', 
                     'Argentina Primera Division', 'Brazil Campeonato',
                     'Brasileirão', 'Primera División Chile']
        
        for league in sa_leagues:
            query4 = text("""
                SELECT 
                    COUNT(*) as total,
                    COUNT(CASE WHEN status = 'FT' THEN 1 END) as finished
                FROM matches
                WHERE league_name LIKE :league_pattern
            """)
            result4 = await session.execute(query4, {'league_pattern': f'%{league}%'})
            row = result4.fetchone()
            
            if row[0] > 0:
                print(f"\n✓ {league}:")
                print(f"  Total: {row[0]} partidos")
                print(f"  Finalizados: {row[1]} partidos")
            else:
                print(f"\n✗ {league}: No hay datos")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(check_historical_data())
