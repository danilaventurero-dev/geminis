"""Check what fixtures are available tomorrow, especially qualifiers."""
import asyncio
import os
import sys
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()

from src.api_client import APIClient
from src.config_models import APIConfig


async def main():
    api = APIClient(APIConfig(
        api_key=os.getenv("API_FOOTBALL_KEY", os.getenv("API_KEY", "")),
        api_url="https://v3.football.api-sports.io",
        rate_limit_per_minute=30,
        timeout=30.0,
    ))

    tomorrow = date.today() + timedelta(days=1)
    print(f"Buscando fixtures para: {tomorrow}\n")

    # Check qualifiers with different seasons
    checks = [
        ("WC Qual SA", 34, [2024, 2025, 2026]),
        ("WC Qual Europe", 32, [2024, 2025, 2026]),
        ("Nations League", 5, [2024, 2025, 2026]),
        ("Friendlies", 10, [2024, 2025, 2026]),
        ("Copa America", 9, [2024, 2025, 2026]),
    ]

    for name, lid, seasons in checks:
        print(f"--- {name} (id={lid}) ---")
        for season in seasons:
            resp = await api.get_fixtures(
                league_id=lid, season=season,
                from_date=str(tomorrow), to_date=str(tomorrow)
            )
            if resp.success and resp.data:
                fixtures = resp.data.get("response", [])
                if fixtures:
                    print(f"  Season {season}: {len(fixtures)} fixtures")
                    for f in fixtures[:5]:
                        home = f["teams"]["home"]["name"]
                        away = f["teams"]["away"]["name"]
                        status = f["fixture"]["status"]["short"]
                        fdate = f["fixture"]["date"]
                        fid = f["fixture"]["id"]
                        print(f"    {home} vs {away} ({status}) - fixture_id={fid} - {fdate}")
        print()

    # Also check: what fixtures exist tomorrow across ALL leagues we track
    print("--- Todos los fixtures de manana en ligas trackeadas ---")
    all_leagues = [
        (2, 2025, "Champions League"),
        (39, 2025, "Premier League"),
        (140, 2025, "La Liga"),
        (78, 2025, "Bundesliga"),
        (135, 2025, "Serie A"),
        (61, 2025, "Ligue 1"),
        (128, 2026, "Liga Argentina"),
        (34, 2026, "WC Qual SA"),
        (32, 2026, "WC Qual Europe"),
        (5, 2025, "Nations League"),
    ]
    for lid, season, name in all_leagues:
        resp = await api.get_fixtures(
            league_id=lid, season=season,
            from_date=str(tomorrow), to_date=str(tomorrow)
        )
        if resp.success and resp.data:
            fixtures = resp.data.get("response", [])
            if fixtures:
                print(f"  {name} (season={season}): {len(fixtures)} fixtures")
                for f in fixtures[:3]:
                    home = f["teams"]["home"]["name"]
                    away = f["teams"]["away"]["name"]
                    print(f"    {home} vs {away}")

    await api.close()


if __name__ == "__main__":
    asyncio.run(main())
