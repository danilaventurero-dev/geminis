#!/usr/bin/env python3
"""Verificar qué horarios devuelve The Odds API."""

import os
from dotenv import load_dotenv
from datetime import datetime
import pytz

load_dotenv()

def check_odds_api():
    from src.the_odds_api_client import TheOddsAPIClient
    
    client = TheOddsAPIClient(os.getenv('THE_ODDS_API_KEY', ''))
    
    # Obtener partidos de Argentina
    matches = client.get_upcoming_matches('soccer_argentina_primera_division')
    
    chile_tz = pytz.timezone('America/Santiago')
    
    print("Partidos de Argentina desde The Odds API:")
    print("="*80)
    
    for m in matches[:5]:  # Primeros 5
        commence_time_str = m['commence_time']
        commence_time_utc = datetime.fromisoformat(commence_time_str.replace('Z', '+00:00'))
        commence_time_chile = commence_time_utc.astimezone(chile_tz)
        
        print(f"\n{m['home_team']} vs {m['away_team']}")
        print(f"  Commence time (string): {commence_time_str}")
        print(f"  UTC: {commence_time_utc}")
        print(f"  Chile: {commence_time_chile}")
        print(f"  Fecha Chile: {commence_time_chile.date()}")

if __name__ == "__main__":
    check_odds_api()
