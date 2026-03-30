"""Diagnose which matches fail xG calculation and why."""
import asyncio, os, time
from uuid import UUID
from dotenv import load_dotenv; load_dotenv()
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from src.timezone_utils import get_chile_today, get_chile_day_range_utc
from sqlalchemy import text

async def diag():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'),
        port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'),
        user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'),
        min_pool_size=1, max_pool_size=5
    ))
    await db.initialize()

    today_chile = get_chile_today()
    start_utc, end_utc = get_chile_day_range_utc(today_chile)

    async with db._get_session() as session:
        # Get today's NS matches with all relevant fields
        r = await session.execute(text("""
            SELECT m.id, m.home_team, m.away_team, m.league_name, m.league_id,
                   m.home_team_id, m.away_team_id, m.fecha,
                   l.season as league_season
            FROM matches m
            JOIN match_external_mappings mem ON mem.internal_match_id = m.id
                AND mem.source = 'api_football'
            LEFT JOIN leagues l ON l.id = m.league_id
            WHERE m.status = 'NS'
            AND m.fecha >= :start_utc AND m.fecha <= :end_utc
            ORDER BY m.league_name
        """), {'start_utc': start_utc, 'end_utc': end_utc})
        matches = r.fetchall()

    print(f"Total NS matches today: {len(matches)}\n")
