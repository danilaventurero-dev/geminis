"""Check what league type info API-Football provides for different competitions."""
import asyncio
import os
import sys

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

    # Check various league types
    test_ids = [
        (39, "Premier League"),
        (2, "Champions League"),
        (1, "World Cup"),
        (5, "Nations League"),
        (32, "World Cup Qualifiers South America"),
        (34, "World Cup Qualifiers Europe"),
        (10, "Friendlies"),
        (140, "La Liga"),
        (135, "Serie A"),
        (15, "Copa America"),
        (9, "Copa Africa"),
    ]

    for lid, name in test_ids:
        resp = await api._make_request("GET", "/leagues", params={"id": str(lid)})
        if resp.success and resp.data:
            leagues = resp.data.get("response", [])
            if leagues:
                league = leagues[0]["league"]
                country = leagues[0]["country"]
                print(f"ID={lid} | {league.get('name', '?')}")
                print(f"  type: {league.get('type', '?')}")
                print(f"  country: {country.get('name', '?')}")
                print(f"  logo: {league.get('logo', '?')[:50]}")
                print()
        else:
            print(f"ID={lid} | {name} - ERROR: {resp.error}")

    await api.close()


if __name__ == "__main__":
    asyncio.run(main())
