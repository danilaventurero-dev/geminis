import asyncio, os
from dotenv import load_dotenv
from sqlalchemy import text
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from src.timezone_utils import get_chile_today, get_chile_day_range_utc
from datetime import timedelta

load_dotenv()

async def main():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST'), port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME'), user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'), min_pool_size=2, max_pool_size=5
    ))
    await db.initialize()
    async with db._get_session() as session:
        today = get_chile_today()
        yesterday = today - timedelta(days=1)
        s, e = get_chile_day_range_utc(yesterday)

        # Partido del Torino de ayer - ver external_id en matches vs match_external_mappings
        r = await session.execute(text("""
            SELECT m.id, m.home_team, m.away_team, m.external_id as match_external_id,
                   mem.external_id as mapping_external_id, m.status, m.fecha
            FROM matches m
            LEFT JOIN match_external_mappings mem 
                ON mem.internal_match_id = m.id AND mem.source = 'api_football'
            WHERE (m.home_team ILIKE '%torino%' OR m.away_team ILIKE '%torino%')
            AND m.fecha >= :s AND m.fecha <= :e
        """), {'s': s, 'e': e})
        
        print('=== TORINO AYER - external_id comparison ===')
        for row in r.fetchall():
            print(f'  match_id: {row[0]}')
            print(f'  partido: {row[1]} vs {row[2]}')
            print(f'  matches.external_id: {row[3]}')
            print(f'  mapping.external_id: {row[4]}')
            print(f'  status: {row[5]}')
            print(f'  fecha: {row[6]}')
            print(f'  ¿Coinciden? {"SI" if str(row[3]) == str(row[4]) else "NO ❌"}')
            print()

        # Cuántos partidos tienen este problema (external_id != mapping)
        r = await session.execute(text("""
            SELECT COUNT(*)
            FROM matches m
            JOIN match_external_mappings mem 
                ON mem.internal_match_id = m.id AND mem.source = 'api_football'
            WHERE m.external_id::text != mem.external_id::text
            AND m.status = 'NS'
        """))
        mismatch_count = r.scalar()
        print(f'Total partidos NS con external_id != mapping: {mismatch_count}')

        # Cuántos partidos NS no tienen external_id en matches
        r = await session.execute(text("""
            SELECT COUNT(*)
            FROM matches m
            WHERE m.status = 'NS'
            AND m.external_id IS NULL
        """))
        null_count = r.scalar()
        print(f'Total partidos NS con external_id NULL: {null_count}')

    await db.close()

asyncio.run(main())
