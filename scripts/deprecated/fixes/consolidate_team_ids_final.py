"""
Consolidación final: Equipos con pocos partidos que son variantes de nombre
de equipos con muchos partidos. Actualiza team_ids para unificar.

Los team_ids se buscan desde la tabla matches (no hay tabla teams).
"""
import asyncio
import os
from dotenv import load_dotenv
load_dotenv()

from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

# Pares: (nombre_corto_sin_historial, nombre_largo_con_historial)
CONSOLIDATION_PAIRS = [
    ("Bournemouth", "AFC Bournemouth"),
    ("Napoli", "SSC Napoli"),
    ("Lecce", "US Lecce"),
    ("Bayern München", "FC Bayern München"),
    ("1899 Hoffenheim", "TSG 1899 Hoffenheim"),
    ("1. FC Heidenheim", "1. FC Heidenheim 1846"),
    ("Inter", "FC Internazionale Milano"),
    ("Chelsea", "Chelsea FC"),
    ("Everton", "Everton FC"),
]

async def find_team_id(session, team_name: str):
    """Busca el team_id de un equipo por nombre en matches (home o away)."""
    q = text("""
        SELECT home_team_id AS tid FROM matches WHERE home_team = :name AND home_team_id IS NOT NULL
        UNION
        SELECT away_team_id AS tid FROM matches WHERE away_team = :name AND away_team_id IS NOT NULL
        LIMIT 1
    """)
    r = await session.execute(q, {'name': team_name})
    row = r.fetchone()
    return str(row.tid) if row else None

async def count_ft(session, team_id: str) -> int:
    q = text("""
        SELECT COUNT(*) FROM matches
        WHERE (home_team_id = :tid OR away_team_id = :tid)
        AND status = 'FT' AND home_goals IS NOT NULL
    """)
    return (await session.execute(q, {'tid': team_id})).scalar()

async def consolidate():
    db_config = DatabaseConfig(
        host=os.getenv('DB_HOST', 'localhost'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'sports_betting'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'root'),
        min_pool_size=1, max_pool_size=5
    )
    db = DatabaseManager(db_config)

    async with db._get_session() as session:
        print(f"{'='*70}")
        print("CONSOLIDACIÓN DE TEAM_IDS")
        print(f"{'='*70}\n")

        total_updated = 0

        for short_name, long_name in CONSOLIDATION_PAIRS:
            short_id = await find_team_id(session, short_name)
            long_id = await find_team_id(session, long_name)

            if not short_id:
                print(f"⏭️  '{short_name}' no encontrado en matches, saltando")
                continue
            if not long_id:
                print(f"⏭️  '{long_name}' no encontrado en matches, saltando")
                continue
            if short_id == long_id:
                print(f"✅ '{short_name}' y '{long_name}' ya tienen el mismo team_id")
                continue

            short_ft = await count_ft(session, short_id)
            long_ft = await count_ft(session, long_id)

            print(f"\n📋 {short_name} ({short_ft} FT, {short_id[:8]}...) → {long_name} ({long_ft} FT, {long_id[:8]}...)")

            # Actualizar home_team_id
            res_h = await session.execute(text(
                "UPDATE matches SET home_team_id = :new_id WHERE home_team_id = :old_id"
            ), {'new_id': long_id, 'old_id': short_id})

            # Actualizar away_team_id
            res_a = await session.execute(text(
                "UPDATE matches SET away_team_id = :new_id WHERE away_team_id = :old_id"
            ), {'new_id': long_id, 'old_id': short_id})

            updated = res_h.rowcount + res_a.rowcount
            total_updated += updated
            print(f"   ✅ {res_h.rowcount} home + {res_a.rowcount} away = {updated} partidos actualizados")

        await session.commit()

        print(f"\n{'='*70}")
        print(f"TOTAL: {total_updated} partidos actualizados")
        print(f"{'='*70}")

asyncio.run(consolidate())
