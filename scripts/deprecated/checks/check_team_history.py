#!/usr/bin/env python3
"""
Verificar cuántos partidos históricos tienen los equipos.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def check_team_history():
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
    
    teams = [
        'Borussia Mönchengladbach',
        'FC St. Pauli',
        'Torino',
        'Parma'
    ]
    
    print(f"\n{'='*80}")
    print("VERIFICANDO HISTORIAL DE EQUIPOS")
    print(f"{'='*80}\n")
    
    async with db._get_session() as session:
        for team in teams:
            # Buscar variaciones del nombre
            query = text("""
                SELECT 
                    COUNT(*) as total_matches,
                    COUNT(CASE WHEN status = 'FT' THEN 1 END) as finished_matches,
                    MIN(fecha) as first_match,
                    MAX(fecha) as last_match
                FROM matches
                WHERE (home_team ILIKE :team OR away_team ILIKE :team)
                AND fecha >= '2025-07-01'
            """)
            
            result = await session.execute(query, {'team': f'%{team}%'})
            row = result.fetchone()
            
            print(f"{team}:")
            print(f"  Total partidos: {row[0]}")
            print(f"  Partidos finalizados: {row[1]}")
            if row[2]:
                print(f"  Primer partido: {row[2]}")
                print(f"  Último partido: {row[3]}")
            else:
                print(f"  ❌ No hay partidos en la base de datos")
            
            # Mostrar algunos partidos recientes
            if row[1] > 0:
                recent_query = text("""
                    SELECT home_team, away_team, fecha, home_goals, away_goals
                    FROM matches
                    WHERE (home_team ILIKE :team OR away_team ILIKE :team)
                    AND status = 'FT'
                    AND fecha >= '2025-07-01'
                    ORDER BY fecha DESC
                    LIMIT 5
                """)
                
                recent_result = await session.execute(recent_query, {'team': f'%{team}%'})
                recent_rows = recent_result.fetchall()
                
                print(f"  Últimos 5 partidos:")
                for r in recent_rows:
                    print(f"    {r[0]} {r[3]}-{r[4]} {r[1]} ({r[2].strftime('%Y-%m-%d')})")
            
            print()
    
    await db.close()
    
    print(f"{'='*80}")
    print("REQUISITOS PARA CALCULAR xG")
    print(f"{'='*80}")
    print("El modelo xG requiere:")
    print("  - Mínimo 5-10 partidos finalizados por equipo")
    print("  - Datos de goles (home_goals, away_goals)")
    print("  - Partidos de la temporada actual (desde 2025-07-01)")
    print()
    print("Si un equipo no tiene suficientes datos, el workflow:")
    print("  ✓ Obtiene las odds correctamente")
    print("  ✓ Guarda las odds en la DB")
    print("  ⚠️  No puede calcular xG (datos insuficientes)")
    print("  ⚠️  No genera picks para ese partido")
    print()
    print("Esto es NORMAL para:")
    print("  - Equipos recién ascendidos (FC St. Pauli)")
    print("  - Equipos de ligas con poca cobertura")
    print("  - Inicio de temporada (pocos partidos jugados)")
    print(f"{'='*80}\n")

if __name__ == "__main__":
    asyncio.run(check_team_history())
