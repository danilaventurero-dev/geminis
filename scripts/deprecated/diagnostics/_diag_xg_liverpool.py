"""Diagnose why Liverpool vs Tottenham fails xG calculation."""
import asyncio, os
from uuid import UUID
from dotenv import load_dotenv; load_dotenv()
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from src.timezone_utils import get_chile_today, get_chile_day_range_utc
from sqlalchemy import text

async def diag():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'),
        port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'),
        user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'),
        min_pool_size=1, max_pool_size=5
    ))
    await db.initialize()

    today_chile = get_chile_today()
    start_utc, end_utc = get_chile_day_range_utc(today_chile)

    async with db._get_session() as session:
        # Find Liverpool vs Tottenham
        r = await session.execute(text("""
            SELECT m.id, m.home_team, m.away_team, m.league_name, m.league_id,
                   m.home_team_id, m.away_team_id, m.fecha
            FROM matches m
            WHERE m.status = 'NS'
            AND m.fecha >= :start_utc AND m.fecha <= :end_utc
            AND (m.home_team ILIKE '%liverpool%' OR m.away_team ILIKE '%tottenham%')
        """), {'start_utc': start_utc, 'end_utc': end_utc})
        match = r.fetchone()

        if not match:
            print("Match not found!")
            await db.close()
            return

        print(f"Match: {match.home_team} vs {match.away_team}")
        print(f"  match_id: {match.id}")
        print(f"  league_id: {match.league_id}")
        print(f"  league_name: {match.league_name}")
        print(f"  home_team_id: {match.home_team_id}")
        print(f"  away_team_id: {match.away_team_id}")
        print(f"  fecha: {match.fecha}")
        print()

        # Check 1: League exists?
        r2 = await session.execute(text("""
            SELECT id, name, season, external_id FROM leagues WHERE id = :lid
        """), {'lid': match.league_id})
        league = r2.fetchone()
        if league:
            print(f"League: {league.name}, season={league.season}, ext_id={league.external_id}")
        else:
            print("LEAGUE NOT FOUND!")
            await db.close()
            return

        season = league.season
        print()

        # Check 2: Team IDs set?
        if not match.home_team_id:
            print(f"HOME TEAM ID IS NULL!")
        else:
            print(f"Home team_id: {match.home_team_id}")
        
        if not match.away_team_id:
            print(f"AWAY TEAM ID IS NULL!")
        else:
            print(f"Away team_id: {match.away_team_id}")
        print()

        # Check 3: If team_ids are null, check team_external_mappings fallback
        if not match.home_team_id:
            from src.name_normalizer import normalize_name
            hn = normalize_name(match.home_team)
            print(f"Fallback lookup for home: '{match.home_team}' -> normalized: '{hn}'")
            r3 = await session.execute(text("""
                SELECT internal_team_id, team_name, team_name_normalized, season
                FROM team_external_mappings
                WHERE team_name_normalized = :tn AND season = :s
            """), {'tn': hn, 's': season})
            rows = r3.fetchall()
            if rows:
                for row in rows:
                    print(f"  Found: {row.team_name} (id={row.internal_team_id}, season={row.season})")
            else:
                print(f"  NOT FOUND in team_external_mappings!")
                # Try broader search
                r3b = await session.execute(text("""
                    SELECT internal_team_id, team_name, team_name_normalized, season
                    FROM team_external_mappings
                    WHERE team_name_normalized LIKE :pattern
                    LIMIT 5
                """), {'pattern': f'%{hn[:10]}%'})
                rows_b = r3b.fetchall()
                if rows_b:
                    print(f"  Similar entries:")
                    for row in rows_b:
                        print(f"    {row.team_name} (norm={row.team_name_normalized}, season={row.season})")

        if not match.away_team_id:
            from src.name_normalizer import normalize_name
            an = normalize_name(match.away_team)
            print(f"Fallback lookup for away: '{match.away_team}' -> normalized: '{an}'")
            r4 = await session.execute(text("""
                SELECT internal_team_id, team_name, team_name_normalized, season
                FROM team_external_mappings
                WHERE team_name_normalized = :tn AND season = :s
            """), {'tn': an, 's': season})
            rows = r4.fetchall()
            if rows:
                for row in rows:
                    print(f"  Found: {row.team_name} (id={row.internal_team_id}, season={row.season})")
            else:
                print(f"  NOT FOUND in team_external_mappings!")
                r4b = await session.execute(text("""
                    SELECT internal_team_id, team_name, team_name_normalized, season
                    FROM team_external_mappings
                    WHERE team_name_normalized LIKE :pattern
                    LIMIT 5
                """), {'pattern': f'%{an[:10]}%'})
                rows_b = r4b.fetchall()
                if rows_b:
                    print(f"  Similar entries:")
                    for row in rows_b:
                        print(f"    {row.team_name} (norm={row.team_name_normalized}, season={row.season})")
        print()

        # Check 4: If team_ids exist, check historical matches
        home_tid = match.home_team_id
        away_tid = match.away_team_id
        
        if home_tid:
            r5 = await session.execute(text("""
                SELECT COUNT(*) FROM matches
                WHERE (home_team_id = :tid OR away_team_id = :tid)
                AND status = 'FT' AND home_goals IS NOT NULL
            """), {'tid': home_tid})
            cnt = r5.scalar()
            print(f"Home team FT matches (all): {cnt}")

            r5b = await session.execute(text("""
                SELECT COUNT(*) FROM matches
                WHERE (home_team_id = :tid OR away_team_id = :tid)
                AND league_id = :lid
                AND status = 'FT' AND home_goals IS NOT NULL
            """), {'tid': home_tid, 'lid': match.league_id})
            cnt_league = r5b.scalar()
            print(f"Home team FT matches (this league): {cnt_league}")

        if away_tid:
            r6 = await session.execute(text("""
                SELECT COUNT(*) FROM matches
                WHERE (home_team_id = :tid OR away_team_id = :tid)
                AND status = 'FT' AND home_goals IS NOT NULL
            """), {'tid': away_tid})
            cnt = r6.scalar()
            print(f"Away team FT matches (all): {cnt}")

            r6b = await session.execute(text("""
                SELECT COUNT(*) FROM matches
                WHERE (home_team_id = :tid OR away_team_id = :tid)
                AND league_id = :lid
                AND status = 'FT' AND home_goals IS NOT NULL
            """), {'tid': away_tid, 'lid': match.league_id})
            cnt_league = r6b.scalar()
            print(f"Away team FT matches (this league): {cnt_league}")
        print()

        # Check 5: League averages
        r7 = await session.execute(text("""
            SELECT COUNT(*) FROM matches
            WHERE league_id = :lid AND status = 'FT' AND home_goals IS NOT NULL
        """), {'lid': match.league_id})
        league_ft = r7.scalar()
        print(f"League FT matches total: {league_ft}")

        # Check 6: Now actually run the xG engine and capture the error
        print("\n--- Running xG engine ---")
        from src.team_statistics_service import TeamStatisticsService
        from src.league_statistics_service import LeagueStatisticsService
        from src.rating_calculator import RatingCalculator
        from src.expected_goals_calculator import ExpectedGoalsCalculator
        from src.expected_goals_engine import ExpectedGoalsEngine
        from src.prediction_models import MatchPredictionRequest

        xg_engine = ExpectedGoalsEngine(
            TeamStatisticsService(db),
            LeagueStatisticsService(db),
            RatingCalculator(),
            ExpectedGoalsCalculator()
        )

        req = MatchPredictionRequest(
            match_id=match.id,
            home_team=match.home_team,
            away_team=match.away_team,
            home_team_id=match.home_team_id,
            away_team_id=match.away_team_id,
            league_id=match.league_id,
            reference_date=match.fecha,
            season=season
        )

        result = await xg_engine.calculate_expected_goals(req)
        print(f"Result: home_xg={result.expected_home_goals}, away_xg={result.expected_away_goals}")
        if result.error_message:
            print(f"Error: {result.error_message}")

    await db.close()

asyncio.run(diag())
