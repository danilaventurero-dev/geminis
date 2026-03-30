#!/usr/bin/env python3
"""Mostrar el curl exacto para consultar odds y probar diferentes parámetros."""

import os
from dotenv import load_dotenv

load_dotenv()

api_key = os.getenv('API_FOOTBALL_KEY') or os.getenv('API_KEY')
base_url = 'https://v3.football.api-sports.io'

# IDs de los partidos de hoy
fixtures = [
    (1391089, "Alaves vs Villarreal"),
    (544481, "Deportivo Alavés vs Villarreal CF"),
    (1387926, "Marseille vs Auxerre"),
    (540637, "Borussia Mönchengladbach vs FC St. Pauli 1910"),
    (537096, "Torino FC vs Parma Calcio 1913"),
    (1491959, "ESTUDIANTES L.P. vs LANUS"),
]

print("\n" + "="*80)
print("CURL COMMANDS PARA CONSULTAR ODDS EN API-FOOTBALL")
print("="*80 + "\n")

for fixture_id, name in fixtures:
    print(f"📊 {name} (ID: {fixture_id})")
    print(f"\nCURL básico (solo fixture):")
    print(f"""curl -X GET "{base_url}/odds?fixture={fixture_id}" \\
  -H "x-rapidapi-key: {api_key}" \\
  -H "x-rapidapi-host: v3.football.api-sports.io"
""")
    
    print(f"CURL con bookmaker (Bet365):")
    print(f"""curl -X GET "{base_url}/odds?fixture={fixture_id}&bookmaker=8" \\
  -H "x-rapidapi-key: {api_key}" \\
  -H "x-rapidapi-host: v3.football.api-sports.io"
""")
    
    print(f"CURL con bet type (Goals Over/Under):")
    print(f"""curl -X GET "{base_url}/odds?fixture={fixture_id}&bet=5" \\
  -H "x-rapidapi-key: {api_key}" \\
  -H "x-rapidapi-host: v3.football.api-sports.io"
""")
    
    print(f"CURL completo (bookmaker + bet):")
    print(f"""curl -X GET "{base_url}/odds?fixture={fixture_id}&bookmaker=8&bet=5" \\
  -H "x-rapidapi-key: {api_key}" \\
  -H "x-rapidapi-host: v3.football.api-sports.io"
""")
    
    print("\n" + "-"*80 + "\n")

print("\n" + "="*80)
print("NOTAS:")
print("="*80)
print("""
- bookmaker=8 es Bet365
- bet=5 es "Goals Over/Under"
- Puedes probar estos curls directamente en tu terminal
- Si no hay odds, la respuesta será: {"response": []}
- Si hay odds, verás un array con los bookmakers y sus odds

Para ver todos los bookmakers disponibles:
curl -X GET "https://v3.football.api-sports.io/odds/bookmakers" \\
  -H "x-rapidapi-key: {api_key}" \\
  -H "x-rapidapi-host: v3.football.api-sports.io"

Para ver todos los tipos de apuesta:
curl -X GET "https://v3.football.api-sports.io/odds/bets" \\
  -H "x-rapidapi-key: {api_key}" \\
  -H "x-rapidapi-host: v3.football.api-sports.io"
""")
