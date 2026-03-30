"""
Backfill: clasificar ligas existentes con contexto competitivo.

Para cada liga en DB:
1. Consulta API-Football /leagues?id=X para obtener type y country
2. Clasifica con CompetitiveContextClassifier
3. Actualiza team_type, competition_type, importance, league_type
"""
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()

from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig, APIConfig
from src.api_client import APIClient
from src.domain.services.competitive_context_classifier import CompetitiveContextClassifier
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
    api = APIClient(APIConfig(
        api_key=os.getenv("API_FOOTBALL_KEY", os.getenv("API_KEY", "")),
        api_url="https://v3.football.api-sports.io",
        rate_limit_per_minute=30,
        timeout=30.0,
    ))
    await db.initialize()

    async with db._get_session() as session:
        r = await session.execute(text(
            "SELECT id, external_id, name, country FROM leagues "
            "ORDER BY name"
        ))
        leagues = r.fetchall()

    print(f"Ligas en DB: {len(leagues)}\n")
    updated = 0

    for league in leagues:
        lid, ext_id, name, db_country = league
        # Consultar API-Football
        resp = await api._make_request("GET", "/leagues", params={"id": str(ext_id)})
        if resp.success and resp.data:
            api_leagues = resp.data.get("response", [])
            if api_leagues:
                api_league = api_leagues[0]["league"]
                api_country = api_leagues[0]["country"]
                league_type = api_league.get("type", "League")
                country = api_country.get("name", db_country or "Unknown")

                ctx = CompetitiveContextClassifier.classify(ext_id, league_type, country)

                async with db._get_session() as session:
                    await session.execute(text("""
                        UPDATE leagues
                        SET league_type = :lt, team_type = :tt,
                            competition_type = :ct, importance = :imp
                        WHERE id = :lid
                    """), {
                        "lt": league_type, "tt": ctx.team_type,
                        "ct": ctx.competition_type, "imp": ctx.importance,
                        "lid": lid,
                    })
                    await session.commit()

                print(f"  {name} (ext={ext_id}): type={league_type}, {ctx.team_type}/{ctx.competition_type}/{ctx.importance}")
                updated += 1
                continue

        print(f"  {name} (ext={ext_id}): API sin datos, clasificando por DB...")
        # Fallback: clasificar con lo que tenemos
        ctx = CompetitiveContextClassifier.classify(ext_id, "League", db_country or "Unknown")
        async with db._get_session() as session:
            await session.execute(text("""
                UPDATE leagues
                SET team_type = :tt, competition_type = :ct, importance = :imp
                WHERE id = :lid
            """), {"tt": ctx.team_type, "ct": ctx.competition_type, "imp": ctx.importance, "lid": lid})
            await session.commit()
        updated += 1

    print(f"\n[OK] {updated}/{len(leagues)} ligas clasificadas")
    await api.close()
    await db.close()


if __name__ == "__main__":
    asyncio.run(main())
