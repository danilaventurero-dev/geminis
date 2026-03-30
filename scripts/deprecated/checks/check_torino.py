import asyncio, os
from dotenv import load_dotenv
from sqlalchemy import text
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig

load_dotenv()

async def main():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST'), port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME'), user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'), min_pool_size=2, max_pool_size=5
    ))
    await db.initialize()
    async with db._get_session() as session:
        r = await session.execute(text("""
            SELECT team_name, internal_team_id, external_id, season
            FROM team_external_mappings
            WHERE team_name ILIKE '%torino%'
            AND source = 'api_football'
            ORDER BY team_name, season
        """))
        print('=== MAPPINGS ===')
        for row in r.fetchall():
            print(f'  {row[0]} | tid={row[1]} | ext_id={row[2]} | season={row[3]}')

        r = await session.execute(text("""
            SELECT id, home_team, away_team, home_team_id, away_team_id, status, home_goals, fecha
            FROM matches
            WHERE (home_team ILIKE '%torino%' OR away_team ILIKE '%torino%')
            ORDER BY fecha DESC
            LIMIT 10
        """))
        print()
        print('=== PARTIDOS RECIENTES ===')
        for row in r.fetchall():
            print(f'  {row[7]} | {row[1]} vs {row[2]} | status={row[5]} | goals={row[6]} | home_tid={row[3]}')

        # Buscar partidos FT del Torino
        r = await session.execute(text("""
            SELECT home_team, away_team, status, home_goals, away_goals, fecha
            FROM matches
            WHERE (home_team ILIKE '%torino%' OR away_team ILIKE '%torino%')
            AND status = 'FT'
            ORDER BY fecha DESC
            LIMIT 10
        """))
        print()
        print('=== PARTIDOS FINALIZADOS ===')
        rows = r.fetchall()
        if not rows:
            print('  ❌ No hay partidos FT del Torino')
        for row in rows:
            print(f'  {row[5]} | {row[0]} vs {row[1]} | {row[2]} | {row[3]}-{row[4]}')

        # Buscar "Torino FC" en mappings
        r = await session.execute(text("""
            SELECT team_name, internal_team_id, external_id, season
            FROM team_external_mappings
            WHERE team_name ILIKE 'torino%'
            ORDER BY team_name, season
        """))
        print()
        print('=== TODOS LOS MAPPINGS TORINO ===')
        for row in r.fetchall():
            print(f'  {row[0]} | tid={row[1]} | ext_id={row[2]} | season={row[3]}')

        # Buscar en matches por nombre "Torino FC"
        r = await session.execute(text("""
            SELECT home_team, away_team, home_team_id, status, home_goals, fecha
            FROM matches
            WHERE (home_team = 'Torino FC' OR away_team = 'Torino FC')
            ORDER BY fecha DESC
            LIMIT 10
        """))
        print()
        print('=== PARTIDOS "Torino FC" ===')
        rows = r.fetchall()
        if not rows:
            print('  No hay partidos con nombre "Torino FC"')
        for row in rows:
            print(f'  {row[5]} | {row[0]} vs {row[1]} | status={row[3]} | goals={row[4]} | tid={row[2]}')

        # Buscar partidos del Torino de hoy/ayer
        from src.timezone_utils import get_chile_today, get_chile_day_range_utc
        from datetime import timedelta
        today = get_chile_today()
        yesterday = today - timedelta(days=1)
        
        for d, label in [(today, 'HOY'), (yesterday, 'AYER')]:
            s, e = get_chile_day_range_utc(d)
            r = await session.execute(text("""
                SELECT m.id, m.home_team, m.away_team, m.status, m.home_goals, m.away_goals, m.fecha,
                       mem.external_id as api_football_id
                FROM matches m
                LEFT JOIN match_external_mappings mem ON mem.internal_match_id = m.id AND mem.source = 'api_football'
                WHERE (m.home_team ILIKE '%torino%' OR m.away_team ILIKE '%torino%')
                AND m.fecha >= :s AND m.fecha <= :e
            """), {'s': s, 'e': e})
            rows = r.fetchall()
            print()
            print(f'=== PARTIDOS TORINO {label} ({d}) ===')
            if not rows:
                print(f'  No hay partidos del Torino {label.lower()}')
            for row in rows:
                print(f'  {row[6]} | {row[1]} vs {row[2]} | status={row[3]} | goals={row[4]}-{row[5]} | api_id={row[7]}')

        # Verificar si el match tiene mapping a API-Football
        r = await session.execute(text("""
            SELECT m.id, m.home_team, m.away_team, m.status, m.fecha,
                   mem.external_id as api_football_id
            FROM matches m
            LEFT JOIN match_external_mappings mem ON mem.internal_match_id = m.id AND mem.source = 'api_football'
            WHERE (m.home_team ILIKE '%torino%' OR m.away_team ILIKE '%torino%')
            AND m.status IN ('NS', 'FT')
            ORDER BY m.fecha DESC
            LIMIT 5
        """))
        print()
        print('=== MATCH MAPPINGS ===')
        for row in r.fetchall():
            print(f'  {row[4]} | {row[1]} vs {row[2]} | status={row[3]} | api_football_id={row[5]}')

    await db.close()

asyncio.run(main())
