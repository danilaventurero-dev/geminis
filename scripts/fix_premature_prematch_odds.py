"""
Limpia last_prematch_odds de picks cuyo partido aun no termino.
Esos valores se capturaron prematuramente y deben re-capturarse post-FT.
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()

from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text


async def main():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", 5432)),
        database=os.getenv("DB_NAME", "sports_betting"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", "root"),
        min_pool_size=1, max_pool_size=3,
    ))
    await db.initialize()

    async with db._get_session() as session:
        # Buscar picks con last_prematch_odds cuyo partido NO ha terminado
        r = await session.execute(text("""
            SELECT vp.pick_id, vp.home_team, vp.away_team, vp.goal_line,
                   vp.bet_type, vp.last_prematch_odds, m.status
            FROM value_picks vp
            JOIN matches m ON vp.match_id = m.id
            WHERE vp.last_prematch_odds IS NOT NULL
            AND m.status != 'FT'
        """))
        premature = r.fetchall()

        if not premature:
            print("No hay picks con last_prematch_odds prematuro.")
        else:
            print(f"Encontrados {len(premature)} picks con last_prematch_odds prematuro:\n")
            for p in premature:
                print(f"  {p[1]} vs {p[2]} GL{p[3]} {p[4]} - odds={p[5]} - status={p[6]}")

            # Limpiar
            for p in premature:
                await session.execute(text(
                    "UPDATE value_picks SET last_prematch_odds = NULL "
                    "WHERE pick_id = :pid"
                ), {"pid": p[0]})

            await session.commit()
            print(f"\n[OK] {len(premature)} picks limpiados. Se re-capturaran en el proximo sync post-FT.")

    await db.close()


if __name__ == "__main__":
    asyncio.run(main())
