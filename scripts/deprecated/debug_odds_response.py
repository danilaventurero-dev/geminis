"""Debug: inspect raw odds response for a fixture that failed matching."""
import asyncio, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()
from src.config_models import APIConfig
from src.api_client import APIClient

async def main():
    api_config = APIConfig(
        api_key=os.getenv("API_FOOTBALL_KEY"),
        api_url="https://v3.football.api-sports.io",
        rate_limit_per_minute=30, timeout=30.0,
    )
    api = APIClient(api_config)
    try:
        # Fixture that failed: 552072 Newcastle vs Barcelona (Champions)
        resp = await api._make_request("GET", "/odds", params={"fixture": 552072})
        if resp.success and resp.data:
            data = resp.data.get("response", [])
            if data:
                bms = data[0].get("bookmakers", [])
                # Show first bookmaker's bet names
                for bm in bms[:2]:
                    print(f"\nBookmaker: {bm['name']}")
                    for bet in bm.get("bets", []):
                        vals_preview = bet.get("values", [])[:4]
                        print(f"  Bet: '{bet['name']}' ({len(bet.get('values',[]))} values)")
                        for v in vals_preview:
                            print(f"    {v}")
            else:
                print("No response data")
        else:
            print(f"Error: {resp.error}")
    finally:
        await api.close()

asyncio.run(main())
