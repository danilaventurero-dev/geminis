#!/usr/bin/env python3
import asyncio
import sys
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent))

from src.the_odds_api_client import TheOddsAPIClient

THE_ODDS_API_KEY = "2c4c3aa7d4c514d6d4c64b6ed1f9c83c"

async def check_argentina():
    print(f"\n{'='*80}")
    print("VERIFICANDO THE ODDS API - LIGA ARGENTINA")
    print(f"{'='*80}\n")
    
    client = TheOddsAPIClient(THE_ODDS_API_KEY)
    
    try:
        # Obtener partidos de Argentina
        print("Obteniendo partidos de Liga Argentina...\n")
        matches = await client.get_odds('soccer_argentina_primera_division')
        
        if matches:
            print(f"✓ {len(matches)} partidos encontrados:\n")
            
            now = datetime.now()
            today_matches = []
            
            for match in matches:
                home = match.get('home_team')
                away = match.get('away_team')
                commence_time_str = match.get('commence_time')
                commence_time = datetime.fromisoformat(commence_time_str.replace('Z', '+00:00'))
                
                # Verificar si es hoy (considerando zona horaria)
                is_today = commence_time.date() == now.date()
                
                print(f"  • {home} vs {away}")
                print(f"    Fecha UTC: {commence_time.strftime('%Y-%m-%d %H:%M:%S')}")
                print(f"    ¿Es hoy? {is_today}")
                
                if is_today:
                    today_matches.append(match)
                print()
            
            print(f"\n{'='*80}")
            print(f"RESUMEN: {len(today_matches)} partidos HOY")
            print(f"{'='*80}\n")
            
            for match in today_matches:
                print(f"  • {match['home_team']} vs {match['away_team']}")
        else:
            print("⚠️  No hay partidos disponibles")
    
    except Exception as e:
        print(f"✗ Error: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(check_argentina())
