"""
Backfill: traer fixtures historicos FT de competiciones de selecciones.

Para cada competicion:
1. Consulta todos los fixtures de la season en API-Football
2. Para cada fixture FT, crea/actualiza el match en DB con team_ids y mappings
3. Usa MatchDeduplicationService para evitar duplicados
"""
import asyncio
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()

from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig, APIConfig
from src.api_client import APIClient
from src.name_normalizer import normalize_name
from sqlalchemy import text


COMPETITIONS = [
    ("WC Qualification Europe", 32, 2024),
    ("UEFA Nations League", 5, 2024),
    ("WC Qualification South America", 34, 2026),
]


async def main():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", 5432)),
        database=os.getenv("DB_NAME", "sports_betting"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", "root"),
        min_pool_size=1, max_pool_size=5,
    ))
    api = APIClient(APIConfig(
        api_key=os.getenv("API_FOOTBALL_KEY", os.getenv("API_KEY", "")),
        api_url="https://v3.football.api-sports.io",
        rate_limit_per_minute=30, timeout=30.0,
    ))
    await db.initialize()

    total_new = 0
    total_updated = 0

    for comp_name, league_api_id, season in COMPETITIONS:
        print(f"\n{'='*60}")
        print(f"{comp_name} (id={league_api_id}, season={season})")
        print(f"{'='*60}")

        # Get league_id from DB
        async with db._get_session() as session:
            r = await session.execute(text(
                "SELECT id FROM leagues WHERE name = :name LIMIT 1"
            ), {"name": comp_name})
            row = r.fetchone()
            if not row:
                # Create league
                from src.domain.services.competitive_context_classifier import CompetitiveContextClassifier
                ctx = CompetitiveContextClassifier.classify(league_api_id, "Cup", "World")
                r2 = await session.execute(text("""
                    INSERT INTO leagues (id, external_id, name, country, season,
                        league_type, team_type, competition_type, importance)
                    VALUES (gen_random_uuid(), :ext_id, :name, 'World', :season,
                        'Cup', :tt, :ct, :imp)
                    RETURNING id
                """), {
                    "ext_id": league_api_id, "name": comp_name, "season": season,
                    "tt": ctx.team_type, "ct": ctx.competition_type, "imp": ctx.importance,
                })
                league_id = r2.scalar()
                await session.commit()
                print(f"  Liga creada: {comp_name} ({ctx.competition_type}/{ctx.team_type})")
            else:
                league_id = row[0]
                print(f"  Liga encontrada en DB")

        # Fetch all fixtures from API
        resp = await api.get_fixtures(league_id=league_api_id, season=season)
        if not resp.success or not resp.data:
            print(f"  Error: {resp.error}")
            continue

        fixtures = resp.data.get("response", [])
        ft_fixtures = [f for f in fixtures if f["fixture"]["status"]["short"] == "FT"]
        ns_fixtures = [f for f in fixtures if f["fixture"]["status"]["short"] == "NS"]
        print(f"  API: {len(fixtures)} total, {len(ft_fixtures)} FT, {len(ns_fixtures)} NS")

        new_count = 0
        updated_count = 0

        async with db._get_session() as session:
            for fixture in fixtures:
                fid = fixture["fixture"]["id"]
                home_name = fixture["teams"]["home"]["name"]
                away_name = fixture["teams"]["away"]["name"]
                home_api_id = fixture["teams"]["home"]["id"]
                away_api_id = fixture["teams"]["away"]["id"]
                status = fixture["fixture"]["status"]["short"]
                home_goals = fixture["goals"]["home"]
                away_goals = fixture["goals"]["away"]
                fecha_str = fixture["fixture"]["date"]
                fecha_utc = datetime.fromisoformat(
                    fecha_str.replace("Z", "+00:00")
                ).replace(tzinfo=None)

                # Check if fixture already exists via mapping
                r = await session.execute(text("""
                    SELECT m.id FROM match_external_mappings mem
                    JOIN matches m ON m.id = mem.internal_match_id
                    WHERE mem.source = 'api_football' AND mem.external_id = :fid
                """), {"fid": fid})
                existing = r.fetchone()

                if existing:
                    # Update goals/status if FT
                    if status == "FT" and home_goals is not None:
                        await session.execute(text("""
                            UPDATE matches SET status = :status,
                                home_goals = :hg, away_goals = :ag
                            WHERE id = :mid
                        """), {
                            "status": status, "hg": home_goals, "ag": away_goals,
                            "mid": existing[0],
                        })
                        updated_count += 1
                    continue

                # Resolve team UUIDs via team_external_mappings
                home_uuid = None
                away_uuid = None
                for role, api_tid, tname in [("home", home_api_id, home_name),
                                              ("away", away_api_id, away_name)]:
                    # Check if mapping exists
                    r_tm = await session.execute(text(
                        "SELECT internal_team_id FROM team_external_mappings "
                        "WHERE source = 'api_football' AND external_id = :eid LIMIT 1"
                    ), {"eid": str(api_tid)})
                    tm_row = r_tm.fetchone()
                    if tm_row:
                        tid = tm_row[0]
                    else:
                        # Create new team mapping
                        from uuid import uuid4
                        tid = uuid4()
                        tnorm = normalize_name(tname)
                        await session.execute(text("""
                            INSERT INTO team_external_mappings
                                (internal_team_id, source, external_id, team_name, team_name_normalized, season)
                            VALUES (:tid, 'api_football', :eid, :tname, :tnorm, :season)
                            ON CONFLICT DO NOTHING
                        """), {"tid": tid, "eid": str(api_tid), "tname": tname, "tnorm": tnorm, "season": season})
                    if role == "home":
                        home_uuid = tid
                    else:
                        away_uuid = tid

                # Create new match
                home_norm = normalize_name(home_name)
                away_norm = normalize_name(away_name)

                r = await session.execute(text("""
                    INSERT INTO matches (
                        id, external_id, league_id, league_name,
                        home_team, away_team, home_team_normalized, away_team_normalized,
                        home_team_id, away_team_id,
                        fecha, status, home_goals, away_goals
                    ) VALUES (
                        gen_random_uuid(), :ext_id, :league_id, :league_name,
                        :home, :away, :home_norm, :away_norm,
                        :htid, :atid,
                        :fecha, :status, :hg, :ag
                    ) RETURNING id
                """), {
                    "ext_id": fid, "league_id": league_id, "league_name": comp_name,
                    "home": home_name, "away": away_name,
                    "home_norm": home_norm, "away_norm": away_norm,
                    "htid": home_uuid, "atid": away_uuid,
                    "fecha": fecha_utc, "status": status,
                    "hg": home_goals, "ag": away_goals,
                })
                new_match_id = r.scalar()

                # Create mapping
                await session.execute(text("""
                    INSERT INTO match_external_mappings (internal_match_id, source, external_id)
                    VALUES (:mid, 'api_football', :fid)
                    ON CONFLICT (source, external_id) DO NOTHING
                """), {"mid": new_match_id, "fid": fid})

                new_count += 1

            await session.commit()

        print(f"  Nuevos: {new_count} | Actualizados: {updated_count}")
        total_new += new_count
        total_updated += updated_count

    print(f"\n{'='*60}")
    print(f"TOTAL: {total_new} nuevos, {total_updated} actualizados")
    print(f"{'='*60}")

    await api.close()
    await db.close()


if __name__ == "__main__":
    asyncio.run(main())
