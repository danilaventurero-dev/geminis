#!/usr/bin/env python3
"""Ver partidos de hoy sin odds."""

import asyncio
import os
from sqlalchemy import text
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from src.timezone_utils import get_chile_today, get_chile_day_range_utc

load_dotenv()


async def check():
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
    
    today_chile = get_chile_today()
    start_utc, end_utc = get_chile_day_range_utc(today_chile)
    
    async with db._get_session() as session:
        # Partidos de hoy en ligas de alta confianza
        query = text("""
            SELECT 
                m.id,
                m.home_team,
                m.away_team,
                m.league_name,
                m.fecha,
                mem.external_id as api_football_id,
                COUNT(o.match_id) as odds_count
            FROM matches m
            LEFT JOIN match_external_mappings mem ON m.id = mem.internal_match_id
            LEFT JOIN odds_data o ON o.match_id::uuid = m.id
            WHERE m.fecha >= :start_utc 
            AND m.fecha <= :end_utc
            AND m.status = 'NS'
            AND m.league_name IN (
                'Brasileirão', 'Bundesliga', 'La Liga', 'Liga Argentina', 
                'Ligue 1', 'Premier League', 'Serie A', 
                'UEFA Champions League', 'UEFA Europa Conference League', 'UEFA Europa League'
            )
            GROUP BY m.id, m.home_team, m.away_team, m.league_name, m.fecha, mem.external_id
            ORDER BY m.league_name, m.fecha
        """)
        
        result = await session.execute(query, {
            'start_utc': start_utc,
            'end_utc': end_utc
        })
        rows = result.fetchall()
        
        print(f"\n{'='*100}")
        print(f"PARTIDOS DE HOY ({today_chile})")
        print(f"{'='*100}\n")
        
        with_odds = []
        without_odds = []
        
        for row in rows:
            if row.odds_count > 0:
                with_odds.append(row)
            else:
                without_odds.append(row)
        
        print(f"✅ CON ODDS ({len(with_odds)} partidos):")
        print(f"{'-'*100}")
        for row in with_odds:
            print(f"  {row.league_name:20} | {row.home_team:30} vs {row.away_team:30} | {row.odds_count} odds")
        
        print(f"\n❌ SIN ODDS ({len(without_odds)} partidos):")
        print(f"{'-'*100}")
        for row in without_odds:
            print(f"  {row.league_name:20} | {row.home_team:30} vs {row.away_team:30} | API-Football ID: {row.api_football_id}")
        
        print(f"\n{'='*100}")
        print(f"RESUMEN: {len(with_odds)} con odds, {len(without_odds)} sin odds")
        print(f"{'='*100}\n")
    
    await db.close()


if __name__ == "__main__":
    asyncio.run(check())
