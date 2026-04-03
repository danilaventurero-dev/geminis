"""Quick check of current seasons for Chile and Colombia in API-Football."""
import asyncio, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv; load_dotenv()
from src.api_client import APIClient
from src.config_models import APIConfig

async def check():
    api = APIClient(APIConfig(
        api_key=os.getenv('API_FOOTBALL_KEY'),
        api_url='https://v3.football.api-sports.io',
        rate_limit_per_minute=30,
    ))
    
    # Chile (265)
    r = await api._make_request('GET', '/leagues', params={'id': '265'})
    for s in r.data['response'][0]['seasons']:
        if s.get('current'):
            print(f"Chile (265): season={s['year']}")
    
    # Colombia (239)
    r2 = await api._make_request('GET', '/leagues', params={'id': '239'})
    for s in r2.data['response'][0]['seasons']:
        if s.get('current'):
            print(f"Colombia (239): season={s['year']}")
    
    # All Colombia leagues
    r3 = await api._make_request('GET', '/leagues', params={'country': 'Colombia'})
    for entry in r3.data['response']:
        lg = entry['league']
        for s in entry['seasons']:
            if s.get('current'):
                print(f"  Colombia: id={lg['id']} name={lg['name']} type={lg['type']} season={s['year']}")
    
    # Copa Libertadores (13)
    r4 = await api._make_request('GET', '/leagues', params={'id': '13'})
    for s in r4.data['response'][0]['seasons']:
        if s.get('current'):
            print(f"Copa Libertadores (13): season={s['year']}")
    
    # Copa Sudamericana (11)
    r5 = await api._make_request('GET', '/leagues', params={'id': '11'})
    for s in r5.data['response'][0]['seasons']:
        if s.get('current'):
            print(f"Copa Sudamericana (11): season={s['year']}")
    
    await api.close()

asyncio.run(check())
