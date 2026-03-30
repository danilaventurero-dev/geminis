"""
Backfill home_xg y away_xg para TODOS los partidos históricos (FT)
que tengan datos suficientes para calcular xG.
"""
import asyncio, os, logging, warnings
from dotenv import load_dotenv
load_dotenv()

warnings.filterwarnings('ignore', message='.*Event loop is closed.*')
logging.basicConfig(level=logging.WARNING)
logging.getLogger('sqlalchemy').setLevel(logging.WARNING)

import structlog
structlog.configure(wrapper_class=structlog.make_filtering_bound_logger(logging.WARNING))

from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from src.expected_goals_engine import ExpectedGoalsEngine
from src.team_statistics_service import TeamStatisticsService
from src.league_statistics_service import LeagueStatisticsService
from src.rating_calculator import RatingCalculator
from src.expected_goals_calculator import ExpectedGoalsCalculator
from src.prediction_models import MatchPredictionRequest
from sqlalchemy import text

async def backfill():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'),
        port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'),
        user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'),
        min_pool_size=1, max_pool_size=5
    ))

    xg_engine = ExpectedGoalsEngine(
        TeamStatisticsService(db),
        LeagueStatisticsService(db),
        RatingCalculator(),
        ExpectedGoalsCalculator()
    )

    # Obtener TODOS los partidos con resultado que no tienen xG
    async with db._get_session() as session:
        rows = (await session.execute(text("""
            SELECT m.id, m.home_team, m.away_team, m.home_team_id, m.away_team_id,
                   m.league_id, m.fecha, l.season
            FROM matches m
            JOIN leagues l ON l.id = m.league_id
            WHERE m.status = 'FT'
            AND m.home_team_id IS NOT NULL AND m.away_team_id IS NOT NULL
            AND m.home_goals IS NOT NULL
            ORDER BY m.fecha
        """))).fetchall()

    total = len(rows)
    updated = 0
    skipped = 0
    errors = 0

    print(f"Partidos FT a procesar: {total}\n")

    for i, row in enumerate(rows):
        try:
            request = MatchPredictionRequest(
                match_id=row.id,
                home_team=row.home_team,
                away_team=row.away_team,
                home_team_id=row.home_team_id,
                away_team_id=row.away_team_id,
                league_id=row.league_id,
                reference_date=row.fecha,
                season=row.season
            )
            result = await xg_engine.calculate_expected_goals(request)

            if result.expected_home_goals is None or result.expected_away_goals is None:
                skipped += 1
                continue

            async with db._get_session() as session:
                await session.execute(text("""
                    UPDATE matches SET home_xg = :hxg, away_xg = :axg WHERE id = :mid
                """), {
                    'hxg': result.expected_home_goals,
                    'axg': result.expected_away_goals,
                    'mid': row.id
                })
                await session.commit()
            updated += 1

        except Exception as e:
            errors += 1
            if errors <= 5:
                print(f"  Error {row.home_team} vs {row.away_team}: {e}")

        if (i+1) % 50 == 0:
            print(f"  Progreso: {i+1}/{total} (updated={updated}, skipped={skipped}, errors={errors})")

    # También procesar partidos NS (programados)
    async with db._get_session() as session:
        ns_rows = (await session.execute(text("""
            SELECT m.id, m.home_team, m.away_team, m.home_team_id, m.away_team_id,
                   m.league_id, m.fecha, l.season
            FROM matches m
            JOIN leagues l ON l.id = m.league_id
            WHERE m.status = 'NS'
            AND m.home_team_id IS NOT NULL AND m.away_team_id IS NOT NULL
            ORDER BY m.fecha
        """))).fetchall()

    ns_total = len(ns_rows)
    ns_updated = 0

    if ns_total > 0:
        print(f"\nPartidos NS (programados): {ns_total}")
        for row in ns_rows:
            try:
                request = MatchPredictionRequest(
                    match_id=row.id,
                    home_team=row.home_team,
                    away_team=row.away_team,
                    home_team_id=row.home_team_id,
                    away_team_id=row.away_team_id,
                    league_id=row.league_id,
                    reference_date=row.fecha,
                    season=row.season
                )
                result = await xg_engine.calculate_expected_goals(request)
                if result.expected_home_goals and result.expected_away_goals:
                    async with db._get_session() as session:
                        await session.execute(text("""
                            UPDATE matches SET home_xg = :hxg, away_xg = :axg WHERE id = :mid
                        """), {'hxg': result.expected_home_goals, 'axg': result.expected_away_goals, 'mid': row.id})
                        await session.commit()
                    ns_updated += 1
            except:
                pass

    print(f"\n{'='*60}")
    print(f"BACKFILL COMPLETADO")
    print(f"{'='*60}")
    print(f"FT: {updated} actualizados, {skipped} sin datos, {errors} errores (de {total})")
    if ns_total > 0:
        print(f"NS: {ns_updated} actualizados (de {ns_total})")

    # Verificar resultado
    async with db._get_session() as session:
        r = (await session.execute(text("""
            SELECT 
                COUNT(*) as total,
                COUNT(home_xg) as con_xg,
                COUNT(*) - COUNT(home_xg) as sin_xg
            FROM matches
            WHERE home_goals IS NOT NULL OR status = 'NS'
        """))).fetchone()
        print(f"\nEstado final: {r.con_xg}/{r.total} partidos con xG ({r.sin_xg} sin xG)")

    await db.close()

asyncio.run(backfill())
