#!/usr/bin/env python3
"""
Limpieza de partidos duplicados en competiciones UEFA.

Problema: Cada partido real tiene dos registros con fixture IDs diferentes:
- Fixture ID alto (>=1M): hora UTC real, nombres cortos, a veces sin xG
- Fixture ID bajo (<1M): hora +3h, nombres largos ("FC"), generalmente con xG

Estrategia: Para cada par duplicado (mismo team_ids, mismo resultado, <24h diferencia),
eliminar el registro con fixture ID más alto (>=1M) y mantener el de fixture ID bajo
que generalmente tiene mejor calidad de datos (xG).
"""

import asyncio
import os
import sys

# Agregar raíz del proyecto al path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv

load_dotenv()


async def cleanup_duplicates(dry_run: bool = True):
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from sqlalchemy import text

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

    try:
        async with db._get_session() as session:
            # Encontrar todos los duplicados en TODAS las ligas UEFA
            # Un duplicado es: mismo home_team_id, away_team_id, mismo resultado,
            # misma liga, diferencia de fecha < 24h
            dup_query = text("""
                SELECT m_bad.id as bad_id, m_bad.home_team as bad_ht, m_bad.away_team as bad_at,
                       m_bad.fecha as bad_fecha, mem_bad.external_id as bad_fix,
                       m_good.id as good_id, m_good.home_team as good_ht,
                       m_good.fecha as good_fecha, mem_good.external_id as good_fix,
                       m_good.home_xg as good_xg,
                       l.name as league_name
                FROM matches m_bad
                JOIN leagues l ON l.id = m_bad.league_id
                JOIN match_external_mappings mem_bad 
                    ON mem_bad.internal_match_id = m_bad.id AND mem_bad.source = 'api_football'
                JOIN matches m_good 
                    ON m_good.league_id = m_bad.league_id
                    AND m_good.home_team_id = m_bad.home_team_id
                    AND m_good.away_team_id = m_bad.away_team_id
                    AND m_good.home_goals = m_bad.home_goals
                    AND m_good.away_goals = m_bad.away_goals
                    AND m_good.id != m_bad.id
                    AND ABS(EXTRACT(EPOCH FROM m_good.fecha - m_bad.fecha)) < 86400
                JOIN match_external_mappings mem_good 
                    ON mem_good.internal_match_id = m_good.id AND mem_good.source = 'api_football'
                WHERE m_bad.status = 'FT'
                AND mem_bad.external_id > mem_good.external_id
                ORDER BY l.name, m_bad.fecha
            """)
            result = await session.execute(dup_query)
            duplicates = result.fetchall()

            if not duplicates:
                print("No se encontraron duplicados.")
                return

            # Agrupar por liga
            by_league = {}
            for row in duplicates:
                league = row.league_name
                if league not in by_league:
                    by_league[league] = []
                by_league[league].append(row)

            print(f"{'='*80}")
            print(f"DUPLICADOS ENCONTRADOS: {len(duplicates)} partidos")
            print(f"{'='*80}\n")

            for league, rows in by_league.items():
                print(f"{league}: {len(rows)} duplicados")
                for row in rows[:3]:  # Mostrar primeros 3
                    xg_str = f"xG={row.good_xg}" if row.good_xg else "sin xG"
                    print(f"  ELIMINAR: {row.bad_ht} vs {row.bad_at} | {row.bad_fecha} | fix={row.bad_fix}")
                    print(f"  MANTENER: {row.good_ht} | {row.good_fecha} | fix={row.good_fix} | {xg_str}")
                    print()
                if len(rows) > 3:
                    print(f"  ... y {len(rows) - 3} mas\n")

            if dry_run:
                print(f"\n[DRY RUN] No se eliminaron partidos. Usa --execute para aplicar.")
                return

            # Eliminar los duplicados (fixture ID alto)
            bad_ids = [row.bad_id for row in duplicates]
            deleted = 0

            for bad_id in bad_ids:
                # Eliminar dependencias primero
                await session.execute(text("DELETE FROM value_picks WHERE match_id = :mid"), {'mid': str(bad_id)})
                await session.execute(text("DELETE FROM odds_data WHERE match_id = :mid"), {'mid': str(bad_id)})
                await session.execute(text("DELETE FROM match_external_mappings WHERE internal_match_id = :mid"), {'mid': bad_id})
                await session.execute(text("DELETE FROM matches WHERE id = :mid"), {'mid': bad_id})
                deleted += 1

            await session.commit()
            print(f"\n{deleted} partidos duplicados eliminados.")

            # Verificar resultado
            for league, rows in by_league.items():
                league_id = None
                # Obtener league_id del primer match bueno
                r = await session.execute(text(
                    "SELECT league_id FROM matches WHERE id = :mid"
                ), {'mid': rows[0].good_id})
                lid_row = r.fetchone()
                if lid_row:
                    r2 = await session.execute(text(
                        "SELECT COUNT(*) FROM matches WHERE league_id = :lid AND status = 'FT'"
                    ), {'lid': lid_row[0]})
                    print(f"  {league}: {r2.scalar()} partidos FT restantes")

    finally:
        await db.close()


if __name__ == "__main__":
    dry_run = '--execute' not in sys.argv
    asyncio.run(cleanup_duplicates(dry_run=dry_run))
