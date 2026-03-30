#!/usr/bin/env python3
"""Validar por que solo se genero 1 pick hoy."""

import asyncio, os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from src.timezone_utils import get_chile_today, get_chile_day_range_utc, format_chile_datetime
from sqlalchemy import text
load_dotenv()

async def validate():
    db_config = DatabaseConfig(host=os.getenv('DB_HOST','localhost'),port=int(os.getenv('DB_PORT',5432)),database=os.getenv('DB_NAME','sports_betting'),user=os.getenv('DB_USER','postgres'),password=os.getenv('DB_PASSWORD','root'),min_pool_size=1,max_pool_size=5)
    db = DatabaseManager(db_config)
    await db.initialize()
    
    # Usar fecha de Chile
    today_chile = get_chile_today()
    start_utc, end_utc = get_chile_day_range_utc(today_chile)
    
    async with db._get_session() as session:
        # 1. Picks generados hoy
        print(f"\n{'='*80}")
        print(f"PICKS GENERADOS PARA HOY EN CHILE ({today_chile})")
        print(f"{'='*80}")
        print(f"Rango UTC: {start_utc} a {end_utc}\n")
        
        query = text("""
            SELECT pick_id, home_team, away_team, competition, goal_line, bet_type, opening_odds, edge, match_date
            FROM value_picks
            WHERE match_date >= :start_utc AND match_date <= :end_utc
            ORDER BY match_date
        """)
        result = await session.execute(query, {'start_utc': start_utc, 'end_utc': end_utc})
        picks = result.fetchall()
        
        if picks:
            for p in picks:
                fecha_chile = format_chile_datetime(p[8])
                print(f"Pick #{p[0]}: {p[1]} vs {p[2]}")
                print(f"  Liga: {p[3]} | GL{p[4]} {p[5].upper()} @ {p[6]} | Edge: {p[7]:.1%}")
                print(f"  Fecha Chile: {fecha_chile}")
                print()
        else:
            print("No hay picks para hoy\n")
        
        # 2. Partidos de hoy en DB
        print(f"{'='*80}")
        print(f"PARTIDOS DE HOY EN CHILE EN DB")
        print(f"{'='*80}\n")
        
        query = text("""
            SELECT m.home_team, m.away_team, m.league_name, m.fecha, m.external_id, m.status,
                   l.name as liga_nombre
            FROM matches m
            LEFT JOIN leagues l ON m.league_id = l.id
            WHERE m.fecha >= :start_utc AND m.fecha <= :end_utc
            ORDER BY m.league_name, m.fecha
        """)
        result = await session.execute(query, {'start_utc': start_utc, 'end_utc': end_utc})
        matches = result.fetchall()
        
        print(f"Total partidos hoy: {len(matches)}\n")
        
        current_league = None
        for m in matches:
            if m[2] != current_league:
                current_league = m[2]
                print(f"\n--- {current_league} ---")
            fecha_chile = format_chile_datetime(m[3])
            print(f"  {m[0]} vs {m[1]} | ext_id={m[4]} | status={m[5]} | Chile: {fecha_chile}")
        
        # 3. Ligas de alta confianza
        print(f"\n\n{'='*80}")
        print(f"LIGAS DE ALTA CONFIANZA (>=50 partidos finalizados)")
        print(f"{'='*80}\n")
        
        query = text("""
            SELECT l.name, l.external_id,
                   COUNT(CASE WHEN m.status = 'FT' THEN 1 END) as finished,
                   COUNT(*) as total
            FROM leagues l
            JOIN matches m ON m.league_id = l.id
            GROUP BY l.name, l.external_id
            HAVING COUNT(CASE WHEN m.status = 'FT' THEN 1 END) >= 50
            ORDER BY COUNT(CASE WHEN m.status = 'FT' THEN 1 END) DESC
        """)
        result = await session.execute(query, {})
        leagues = result.fetchall()
        
        for l in leagues:
            print(f"  {l[0]} (ext_id={l[1]}): {l[2]} finalizados / {l[3]} total")
        
        # 4. Odds obtenidas hoy
        print(f"\n\n{'='*80}")
        print(f"ODDS OBTENIDAS PARA PARTIDOS DE HOY")
        print(f"{'='*80}\n")
        
        query = text("""
            SELECT m.home_team, m.away_team, m.league_name,
                   COUNT(o.match_id) as odds_count
            FROM matches m
            LEFT JOIN odds_data o ON o.match_id::uuid = m.id
            WHERE m.fecha >= :start_utc AND m.fecha <= :end_utc
            GROUP BY m.home_team, m.away_team, m.league_name
            ORDER BY m.league_name
        """)
        result = await session.execute(query, {'start_utc': start_utc, 'end_utc': end_utc})
        odds_matches = result.fetchall()
        
        for om in odds_matches:
            status = "[OK]" if om[3] > 0 else "[NO ODDS]"
            print(f"  {status} {om[0]} vs {om[1]} ({om[2]}): {om[3]} odds")
    
    await db.close()

asyncio.run(validate())
