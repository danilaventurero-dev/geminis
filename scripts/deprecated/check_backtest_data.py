"""Check what data is available for the comparative backtest."""
import asyncio, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

async def main():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'), port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'), user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'), min_pool_size=1, max_pool_size=3))
    await db.initialize()
    async with db._get_session() as s:
        r = await s.execute(text("""
            SELECT 
                COUNT(*) as total,
                MIN(match_date)::date as first_date,
                MAX(match_date)::date as last_date,
                COUNT(CASE WHEN result='won' THEN 1 END) as won,
                COUNT(CASE WHEN result='lost' THEN 1 END) as lost,
                COUNT(CASE WHEN model_probability_raw IS NOT NULL THEN 1 END) as has_raw,
                COUNT(CASE WHEN model_probability_calibrated IS NOT NULL THEN 1 END) as has_cal,
                COUNT(CASE WHEN edge_raw IS NOT NULL THEN 1 END) as has_edge_raw,
                COUNT(CASE WHEN competition_type IS NOT NULL THEN 1 END) as has_ctx,
                COUNT(CASE WHEN calibration_method IS NOT NULL THEN 1 END) as has_cal_method
            FROM value_picks WHERE result IS NOT NULL
        """))
        row = r.fetchone()
        print(f"Picks resueltos: {row[0]}")
        print(f"Rango: {row[1]} a {row[2]}")
        print(f"Won: {row[3]} Lost: {row[4]}")
        print(f"Con model_probability_raw: {row[5]}")
        print(f"Con model_probability_calibrated: {row[6]}")
        print(f"Con edge_raw: {row[7]}")
        print(f"Con competition_type: {row[8]}")
        print(f"Con calibration_method: {row[9]}")

        # Sample of data
        print("\nSample (5 picks):")
        r2 = await s.execute(text("""
            SELECT home_team, away_team, goal_line, bet_type, 
                   model_probability, model_probability_raw, model_probability_calibrated,
                   edge, edge_raw, edge_calibrated,
                   opening_odds, market_probability, result, profit_loss,
                   calibration_method, competition_type, context_penalty
            FROM value_picks WHERE result IS NOT NULL
            ORDER BY match_date DESC LIMIT 5
        """))
        for row in r2.fetchall():
            print(f"  {row[0]} vs {row[1]} GL{row[2]} {row[3]}")
            print(f"    p_model={row[4]:.4f} p_raw={row[5]} p_cal={row[6]}")
            print(f"    edge={row[7]:.4f} edge_raw={row[8]} edge_cal={row[9]}")
            print(f"    odds={row[10]} mkt={row[11]:.4f} result={row[12]} pl={row[13]}")
            print(f"    cal_method={row[14]} ctx={row[15]} penalty={row[16]}")

        # Columns
        r3 = await s.execute(text("""
            SELECT column_name, data_type FROM information_schema.columns 
            WHERE table_name='value_picks' ORDER BY ordinal_position
        """))
        print("\nColumnas value_picks:")
        for row in r3.fetchall():
            print(f"  {row[0]} ({row[1]})")

    await db.close()

if __name__ == "__main__":
    asyncio.run(main())
