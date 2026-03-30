"""List rejected friendly picks with edge >= 10%, deduplicated (best per match)."""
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
            SELECT DISTINCT ON (match_id)
                home_team, away_team, goal_line, bet_type,
                model_probability, edge_raw, edge_adjusted, opening_odds,
                competition_type, match_date
            FROM rejected_picks
            WHERE edge_raw >= 0.10
            AND rejection_reason = 'context_excluded'
            ORDER BY match_id, edge_raw DESC
        """))
        rows = r.fetchall()
        print(f"Picks amistosos con edge >= 10% (mejor por partido): {len(rows)}\n")
        for row in rows:
            home, away, gl, bt, prob, e_raw, e_adj, odds, ctx, mdate = row
            prob_f = float(prob) if prob else 0
            edge_f = float(e_raw) if e_raw else 0
            odds_f = float(odds) if odds else 0
            fecha = mdate.strftime('%Y-%m-%d %H:%M') if mdate else '?'
            print(f"  {home} vs {away}")
            print(f"    {fecha} | GL{gl} {bt.upper()} @ {odds_f:.2f}")
            print(f"    Prob: {prob_f:.1%} | Edge: {edge_f:.1%}")
            print()
    await db.close()

if __name__ == "__main__":
    asyncio.run(main())
