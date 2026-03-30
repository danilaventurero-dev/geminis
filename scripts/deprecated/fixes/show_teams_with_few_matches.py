"""
Mostrar equipos con <20 partidos históricos del domingo.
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
    print("EQUIPOS CON <20 PARTIDOS HISTÓRICOS - DOMINGO 2026-03-15")
    print("=" * 80 + "\n")
    
    async with db._get_session() as session:
        query = text("""
            WITH sunday_teams AS (
                SELECT DISTINCT unnest(ARRAY[home_team_id, away_team_id]) as team_id,
                       unnest(ARRAY[home_team, away_team]) as team_name
                FROM matches
                WHERE fecha >= :start_utc AND fecha <= :end_utc
                AND home_team_id IS NOT NULL
            ),
            team_stats AS (
                SELECT 
                    st.team_id,
                    st.team_name,
                    COUNT(DISTINCT m.id) as match_count
                FROM sunday_teams st
                LEFT JOIN matches m ON (
                    m.home_team_id = st.team_id 
                    OR m.away_team_id = st.team_id
                )
                AND m.status = 'FT'
                AND m.home_goals IS NOT NULL
                GROUP BY st.team_id, st.team_name
            )
            SELECT team_name, match_count
            FROM team_stats
            WHERE match_count < 20
            ORDER BY match_count ASC, team_name
        """)
        
        result = await session.execute(query, {
            'start_utc': start_utc,
            'end_utc': end_utc
        })
        teams = result.fetchall()
        
        if not teams:
            print("✅ Todos los equipos tienen ≥20 partidos históricos\n")
        else:
            print(f"Encontrados {len(teams)} equipos con <20 partidos:\n")
            
            for team_name, match_count in teams:
                status = "⚠️" if match_count < 10 else "⚠️"
                print(f"  {status} {team_name}: {match_count} partidos")
            
            print(f"\nTotal: {len(teams)} equipos")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(main())
