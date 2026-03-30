"""
Corregir team_id en partidos históricos.

El problema: Los partidos tienen home_team='Hellas Verona FC' pero home_team_id
apunta al team_id de 'Hellas Verona FC' (nombre largo). Mientras que los partidos
nuevos usan 'Hellas Verona' (nombre corto) con un team_id diferente.

Solución: Para cada equipo con 0 partidos por team_id, buscar partidos por nombre
largo y actualizar el team_id para que apunte al mismo UUID.
"""

import asyncio
import os
from datetime import timedelta
from dotenv import load_dotenv
from sqlalchemy import text
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from src.timezone_utils import get_chile_today, get_chile_day_range_utc

load_dotenv()

async def main():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        min_pool_size=2,
        max_pool_size=5
    ))
    await db.initialize()
    
    # Domingo
    today_chile = get_chile_today()
    sunday_chile = today_chile + timedelta(days=2)
    start_utc, end_utc = get_chile_day_range_utc(sunday_chile)
    
    print("=" * 80)
    print("DIAGNÓSTICO: EQUIPOS CON MÚLTIPLES team_id")
    print("=" * 80)
    
    async with db._get_session() as session:
        # Encontrar equipos del domingo con <20 partidos por team_id
        query = text("""
            WITH sunday_team_ids AS (
                SELECT DISTINCT unnest(ARRAY[home_team_id, away_team_id]) as team_id
                FROM matches
                WHERE fecha >= :start_utc AND fecha <= :end_utc
                AND home_team_id IS NOT NULL
            ),
            team_counts AS (
                SELECT 
                    st.team_id,
                    tem.team_name,
                    tem.external_id,
                    COUNT(m.id) as match_count
                FROM sunday_team_ids st
                JOIN team_external_mappings tem ON tem.internal_team_id = st.team_id
                LEFT JOIN matches m ON (m.home_team_id = st.team_id OR m.away_team_id = st.team_id)
                    AND m.status = 'FT' AND m.home_goals IS NOT NULL
                GROUP BY st.team_id, tem.team_name, tem.external_id
            )
            SELECT team_id, team_name, external_id, match_count
            FROM team_counts
            WHERE match_count < 20
            ORDER BY match_count ASC
        """)
        
        result = await session.execute(query, {"start_utc": start_utc, "end_utc": end_utc})
        problem_teams = result.fetchall()
        
        if not problem_teams:
            print("\n✅ Todos los equipos tienen suficientes datos")
            await db.close()
            return
        
        print(f"\n{len(problem_teams)} equipos con <20 partidos:\n")
        
        fixes = []
        
        for team_id, team_name, external_id, match_count in problem_teams:
            # Buscar otros team_ids que tengan el mismo equipo con nombre diferente
            query = text("""
                SELECT DISTINCT internal_team_id, team_name, external_id
                FROM team_external_mappings
                WHERE team_name != :name
                AND (
                    team_name ILIKE :pattern1
                    OR team_name ILIKE :pattern2
                    OR team_name_normalized = (
                        SELECT team_name_normalized 
                        FROM team_external_mappings 
                        WHERE internal_team_id = :tid 
                        LIMIT 1
                    )
                )
                AND source = 'api_football'
            """)
            
            first_word = team_name.split()[0]
            result = await session.execute(query, {
                "name": team_name,
                "pattern1": f"%{first_word}%",
                "pattern2": f"{team_name}%",
                "tid": team_id
            })
            other_mappings = result.fetchall()
            
            # También buscar directamente en matches por nombre similar
            query = text("""
                SELECT DISTINCT home_team, home_team_id, COUNT(*) as cnt
                FROM matches
                WHERE home_team ILIKE :pattern
                AND status = 'FT' AND home_goals IS NOT NULL
                AND home_team_id IS NOT NULL
                AND home_team_id != :tid
                GROUP BY home_team, home_team_id
                UNION
                SELECT DISTINCT away_team, away_team_id, COUNT(*) as cnt
                FROM matches
                WHERE away_team ILIKE :pattern
                AND status = 'FT' AND home_goals IS NOT NULL
                AND away_team_id IS NOT NULL
                AND away_team_id != :tid
                GROUP BY away_team, away_team_id
                ORDER BY cnt DESC
            """)
            
            result = await session.execute(query, {
                "pattern": f"%{first_word}%",
                "tid": team_id
            })
            matches_with_other_id = result.fetchall()
            
            print(f"{'='*60}")
            print(f"❌ {team_name} (team_id corto): {match_count} partidos")
            
            if matches_with_other_id:
                for other_name, other_tid, cnt in matches_with_other_id:
                    print(f"   ✅ '{other_name}' (team_id largo): {cnt} partidos")
                    fixes.append({
                        "short_name": team_name,
                        "short_tid": team_id,
                        "long_name": other_name,
                        "long_tid": other_tid,
                        "count": cnt
                    })
            else:
                print(f"   ⚠️  No se encontraron variaciones con datos")
        
        # Resumen de fixes posibles
        print(f"\n{'='*80}")
        print("FIXES POSIBLES")
        print(f"{'='*80}\n")
        
        if fixes:
            print(f"Se pueden unificar {len(fixes)} equipos:\n")
            for fix in fixes:
                print(f"  {fix['short_name']} ({fix['short_tid']})")
                print(f"    → Unificar con '{fix['long_name']}' ({fix['long_tid']}): {fix['count']} partidos")
                print()
            
            print("Solución: Actualizar matches para que usen el team_id corto")
            print("(así los partidos históricos se asocian al mismo equipo)")
        else:
            print("No se encontraron fixes automáticos")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(main())
