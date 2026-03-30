"""
Diagnóstico: ¿Por qué equipos como Arsenal/Everton no tienen datos xG suficientes?
Verifica team_ids en partidos de hoy vs partidos históricos.
"""
import asyncio
import os
from dotenv import load_dotenv
load_dotenv()

from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text
from src.timezone_utils import get_chile_today, get_chile_day_range_utc

async def diagnose():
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
    today_chile = get_chile_today()
    start_utc, end_utc = get_chile_day_range_utc(today_chile)
    
    async with db._get_session() as session:
        # 1. Get today's matches
        print(f"{'='*80}")
        print(f"PARTIDOS DE HOY ({today_chile})")
        print(f"{'='*80}\n")
        
        today_query = text("""
            SELECT m.id, m.home_team, m.away_team, m.home_team_id, m.away_team_id, 
                   m.league_id, m.status, l.name as league_name, l.season
            FROM matches m
            LEFT JOIN leagues l ON m.league_id = l.id
            WHERE m.fecha >= :start_utc AND m.fecha <= :end_utc
            ORDER BY m.fecha
        """)
        result = await session.execute(today_query, {
            'start_utc': start_utc, 'end_utc': end_utc
        })
        today_matches = result.fetchall()
        
        print(f"Total partidos hoy: {len(today_matches)}\n")
        
        teams_to_check = []
        for m in today_matches:
            print(f"  {m.home_team} vs {m.away_team}")
            print(f"    home_team_id: {m.home_team_id}")
            print(f"    away_team_id: {m.away_team_id}")
            print(f"    league: {m.league_name} (season {m.season})")
            print()
            teams_to_check.append((m.home_team, m.home_team_id, m.league_id))
            teams_to_check.append((m.away_team, m.away_team_id, m.league_id))

        # 2. For each team, check historical matches
        print(f"\n{'='*80}")
        print("PARTIDOS HISTÓRICOS POR EQUIPO (status=FT)")
        print(f"{'='*80}\n")
        
        seen = set()
        problems = []
        for team_name, team_id, league_id in teams_to_check:
            key = str(team_id)
            if key in seen:
                continue
            seen.add(key)
            
            if team_id is None:
                print(f"  ❌ {team_name}: team_id es NULL!")
                problems.append(team_name)
                continue
            
            # Count FT matches with this team_id in this league
            count_query = text("""
                SELECT COUNT(*) as cnt
                FROM matches
                WHERE (home_team_id = :team_id OR away_team_id = :team_id)
                AND league_id = :league_id
                AND status = 'FT'
                AND home_goals IS NOT NULL
            """)
            count_result = await session.execute(count_query, {
                'team_id': str(team_id), 'league_id': league_id
            })
            count = count_result.scalar()
            
            # Check ALL team_ids used for this team name in this league
            alt_query = text("""
                SELECT team_id, role, COUNT(*) as cnt FROM (
                    SELECT home_team_id as team_id, 'home' as role
                    FROM matches
                    WHERE home_team = :team_name AND league_id = :league_id AND status = 'FT'
                    UNION ALL
                    SELECT away_team_id as team_id, 'away' as role
                    FROM matches
                    WHERE away_team = :team_name AND league_id = :league_id AND status = 'FT'
                ) sub
                GROUP BY team_id, role
                ORDER BY cnt DESC
            """)
            alt_result = await session.execute(alt_query, {
                'team_name': team_name, 'league_id': league_id
            })
            alt_rows = alt_result.fetchall()
            
            # Count total matches by name (regardless of team_id)
            total_by_name_query = text("""
                SELECT COUNT(*) FROM matches
                WHERE (home_team = :team_name OR away_team = :team_name)
                AND league_id = :league_id AND status = 'FT'
            """)
            total_by_name = (await session.execute(total_by_name_query, {
                'team_name': team_name, 'league_id': league_id
            })).scalar()
            
            status = "✅" if count >= 10 else "⚠️" if count > 0 else "❌"
            print(f"  {status} {team_name}")
            print(f"     team_id actual: {team_id}")
            print(f"     Partidos FT con este team_id: {count}")
            print(f"     Partidos FT por nombre (cualquier team_id): {total_by_name}")
            
            if count < total_by_name:
                print(f"     🔴 DISCREPANCIA: {total_by_name - count} partidos con team_id diferente!")
                problems.append(team_name)
            
            if alt_rows and len(alt_rows) > 2:  # More than 1 home + 1 away = multiple IDs
                unique_ids = set(str(r.team_id) for r in alt_rows)
                if len(unique_ids) > 1:
                    print(f"     Team IDs encontrados:")
                    for row in alt_rows:
                        marker = " ← ACTUAL" if str(row.team_id) == str(team_id) else " ← OTRO"
                        print(f"       {row.role}: {row.team_id} ({row.cnt} partidos){marker}")
            
            print()
        
        # Summary
        if problems:
            print(f"\n{'='*80}")
            print(f"⚠️  EQUIPOS CON PROBLEMAS: {len(problems)}")
            print(f"{'='*80}")
            for p in problems:
                print(f"  - {p}")
        else:
            print(f"\n✅ Todos los equipos tienen datos históricos correctos")

asyncio.run(diagnose())
