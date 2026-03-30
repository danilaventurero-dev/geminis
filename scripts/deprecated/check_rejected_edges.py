"""Check rejected picks with best edges."""
import asyncio, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv; load_dotenv()
from src.database_manager import DatabaseManager; from src.config_models import DatabaseConfig; from sqlalchemy import text

async def main():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'), port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'), user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'), min_pool_size=1, max_pool_size=3))
    await db.initialize()
    async with db._get_session() as s:
        r = await s.execute(text("""
            SELECT home_team, away_team, goal_line, bet_type,
                   model_probability, edge_raw, edge_adjusted, opening_odds,
                   rejection_reason, competition_type
            FROM rejected_picks
            WHERE edge_raw IS NOT NULL
            ORDER BY edge_raw DESC
            LIMIT 20
        """))
        rows = r.fetchall()
        print(f"Top rejected picks con edge:\n")
        for row in rows:
            home, away, gl, bt, prob, e_raw, e_adj, odds, reason, ctx = row
            print(f"  {home} vs {away} [{ctx}]")
            print(f"    GL{gl} {bt} @ {odds} | Prob: {float(prob):.1%} | Edge: {float(e_raw):.1%} | Reason: {reason}")
            print()

        # Count by reason
        r2 = await s.execute(text("""
            SELECT rejection_reason, COUNT(*),
                   ROUND(AVG(CASE WHEN edge_raw IS NOT NULL THEN edge_raw END)*100, 1) as avg_edge
            FROM rejected_picks
            GROUP BY rejection_reason ORDER BY COUNT(*) DESC
        """))
        print("Resumen por motivo:")
        for row in r2.fetchall():
            print(f"  {row[0]}: {row[1]} picks | Edge avg: {row[2] or 'N/A'}%")

    await db.close()

if __name__ == "__main__":
    asyncio.run(main())
