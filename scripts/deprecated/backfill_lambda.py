"""Quick backfill of lambda values for FT matches."""
import asyncio, os, sys, time
from dotenv import load_dotenv
load_dotenv()
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config_models import DatabaseConfig
from src.database_manager import DatabaseManager
from src.team_statistics_service import TeamStatisticsService
from src.league_statistics_service import LeagueStatisticsService
from src.expected_goals_engine import ExpectedGoalsEngine
from src.domain.services.lambda_calculator import LambdaCalculator
from src.prediction_models import LambdaConfig, MatchPredictionRequest
from sqlalchemy import text


async def main():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST', 'localhost'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'sports_betting'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'root'),
    ))
    ts = TeamStatisticsService(db)
    ls = LeagueStatisticsService(db)
    lc = LambdaCalculator(LambdaConfig())
    engine = ExpectedGoalsEngine(ts, ls, lambda_calculator=lc)

    async with db._get_session() as session:
        rows = await session.execute(text(
            "SELECT m.id, m.home_team, m.away_team, m.league_id, "
            "m.home_team_id, m.away_team_id, m.fecha, l.season "
            "FROM matches m JOIN leagues l ON l.id = m.league_id "
            "WHERE m.status = 'FT' AND m.home_lambda IS NULL "
            "AND m.home_team_id IS NOT NULL AND m.away_team_id IS NOT NULL "
            "ORDER BY m.fecha DESC"
        ))
        matches = rows.fetchall()

    print(f"Backfilling {len(matches)} matches...")
    start = time.time()
    updated = errors = 0

    for i, m in enumerate(matches):
        try:
            req = MatchPredictionRequest(
                match_id=m[0], home_team=m[1], away_team=m[2],
                league_id=m[3], home_team_id=m[4], away_team_id=m[5],
                reference_date=m[6], season=m[7],
            )
            result = await engine.calculate_expected_goals(req)
            if result.error_message or result.expected_home_goals is None:
                errors += 1
                continue
            async with db._get_session() as session:
                await session.execute(text(
                    "UPDATE matches SET home_lambda=:hl, away_lambda=:al, "
                    "lambda_model_version=:mv WHERE id=:id"
                ), {
                    'id': m[0], 'hl': result.expected_home_goals,
                    'al': result.expected_away_goals, 'mv': 'v1.0',
                })
                await session.commit()
            updated += 1
            if (i + 1) % 100 == 0:
                print(f"  ... {i+1}/{len(matches)}")
        except Exception as e:
            errors += 1

    elapsed = time.time() - start
    print(f"Done: {updated} updated, {errors} errors in {elapsed:.1f}s")


if __name__ == "__main__":
    asyncio.run(main())
