#!/usr/bin/env python3
"""Fix team_ids para Wolves, Cremonese y Fiorentina."""
import asyncio, os
from dotenv import load_dotenv
load_dotenv()
from sqlalchemy import text

async def main():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.timezone_utils import get_chile_today, get_chile_day_range_utc
    from src.name_normalizer import normalize_name

    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'), port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'), user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'), min_pool_size=1, max_pool_size=3
    ))
    await db.initialize()
    today = get_chile_today()
    start_utc, end_utc = get_chile_day_range_utc(today)

    # Mapeo manual: nombre corto -> tid correcto (del histórico)
    fixes = {
        'Wolves': '1c00d72d-a3fa-4626-b0ab-9d2ae52029f5',       # placeholder, buscaremos
        'Cremonese': '069e0bdc-a3fa-4626-b0ab-9d2ae52029f5',     # placeholder
        'Fiorentina': 'b2f5c5fc-a3fa-4626-b0ab-9d2ae52029f5',    # placeholder
    }

    async with db._get_session() as s:
        # Primero obtener los tids reales
        for name, hist_name in [('Wolves', 'Wolverhampton Wanderers FC'),
                                 ('Cremonese', 'US Cremonese'),
                                 ('Fiorentina', 'ACF Fiorentina')]:
            r = await s.execute(text("""
                SELECT DISTINCT home_team_id FROM matches
                WHERE home_team = :n AND status = 'FT' AND home_team_id IS NOT NULL
                LIMIT 1
            """), {'n': hist_name})
            row = r.fetchone()
            if row:
                fixes[name] = row[0]
                print(f"  {name} -> {hist_name} tid={row[0]}")
            else:
                print(f"  {name}: NO ENCONTRADO tid para '{hist_name}'")

        print()

        # Aplicar fixes a partidos de hoy
        fixed = 0
        r = await s.execute(text("""
            SELECT m.id, m.home_team, m.away_team, m.home_team_id, m.away_team_id
            FROM matches m
            WHERE m.fecha >= :start AND m.fecha <= :end AND m.status = 'NS'
        """), {'start': start_utc, 'end': end_utc})
        ns_matches = r.fetchall()

        for m in ns_matches:
            new_htid = m.home_team_id
            new_atid = m.away_team_id
            changed = False

            if m.home_team in fixes:
                new_htid = fixes[m.home_team]
                changed = True
            if m.away_team in fixes:
                new_atid = fixes[m.away_team]
                changed = True

            if changed:
                await s.execute(text("""
                    UPDATE matches SET home_team_id = :htid, away_team_id = :atid
                    WHERE id = :mid
                """), {'htid': new_htid, 'atid': new_atid, 'mid': m.id})
                fixed += 1
                print(f"  Fixed: {m.home_team} vs {m.away_team}")
                if m.home_team in fixes:
                    print(f"    home: {m.home_team_id} -> {new_htid}")
                if m.away_team in fixes:
                    print(f"    away: {m.away_team_id} -> {new_atid}")

        if fixed:
            await s.commit()
            print(f"\n✅ {fixed} partidos corregidos")
        else:
            print("No hay partidos que corregir")

    await db.close()

asyncio.run(main())
