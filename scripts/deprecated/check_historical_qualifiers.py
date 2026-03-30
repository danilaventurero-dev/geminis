"""Check how many historical FT fixtures exist in API-Football for qualifiers."""
import asyncio, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()
from src.api_client import APIClient
from src.config_models import APIConfig


async def main():
    api = APIClient(APIConfig(
        api_key=os.getenv("API_FOOTBALL_KEY", os.getenv("API_KEY", "")),
        api_url="https://v3.football.api-sports.io",
        rate_limit_per_minute=30, timeout=30.0,
    ))

    checks = [
        ("WC Qual Europe", 32, 2024),
        ("Nations League", 5, 2024),
        ("WC Qual SA", 34, 2026),
    ]

    for name, lid, season in checks:
        print(f"--- {name} (id={lid}, season={season}) ---")
        # Get all fixtures for this season
        resp = await api.get_fixtures(league_id=lid, season=season)
        if resp.success and resp.data:
            fixtures = resp.data.get("response", [])
            ft = [f for f in fixtures if f["fixture"]["status"]["short"] == "FT"]
            ns = [f for f in fixtures if f["fixture"]["status"]["short"] == "NS"]
            print(f"  Total: {len(fixtures)} | FT: {len(ft)} | NS: {len(ns)}")
            if ft:
                # Show a sample
                sample = ft[-3:]
                for f in sample:
                    h = f["teams"]["home"]["name"]
                    a = f["teams"]["away"]["name"]
                    hg = f["goals"]["home"]
                    ag = f["goals"]["away"]
                    d = f["fixture"]["date"][:10]
                    print(f"    {d}: {h} {hg}-{ag} {a}")
                # Check if xG is available
                sample_f = ft[0]
                has_xg = sample_f.get("statistics") is not None
                print(f"  xG en fixture data: {'si' if has_xg else 'no (necesita endpoint /statistics)'}")
        else:
            print(f"  Error: {resp.error}")
        print()

    await api.close()


if __name__ == "__main__":
    asyncio.run(main())
