"""Check if API-Football has odds for these specific fixtures."""
import asyncio, os
from dotenv import load_dotenv; load_dotenv()
from src.config_models import APIConfig
from src.api_client import APIClient

async def check():
    api = APIClient(APIConfig(
        api_key=os.getenv('API_FOOTBALL_KEY'),
        api_url='https://v3.football.api-sports.io',
        rate_limit_per_minute=30, timeout=30.0
    ))
    
    fixtures = [
        (538082, "Man Utd vs Aston Villa"),
        (538076, "Crystal Palace vs Leeds"),
        (538081, "Liverpool vs Tottenham"),
        (537097, "Hellas Verona vs Genoa"),
        (537099, "Lazio vs AC Milan"),
    ]
    
    for fid, name in fixtures:
        resp = await api._make_request("GET", "/odds", params={'fixture': fid})
        if resp.success and resp.data:
            odds_list = resp.data.get('response', [])
            if odds_list and odds_list[0].get('bookmakers'):
                bk_count = len(odds_list[0]['bookmakers'])
                print(f"✅ {fid} ({name}): {bk_count} bookmakers")
            else:
                print(f"❌ {fid} ({name}): response exists but no bookmakers")
        else:
            print(f"❌ {fid} ({name}): no response from API")
    
    await api.close()

asyncio.run(check())
