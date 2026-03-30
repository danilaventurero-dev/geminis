#!/usr/bin/env python3
"""Verificar cobertura de The Odds API para marzo 2026."""

import asyncio
import os
from datetime import date
from dotenv import load_dotenv
import requests

load_dotenv()

def check_odds_api():
    odds_api_key = os.getenv('THE_ODDS_API_KEY', '') or os.getenv('ODDS_API_KEY', '')
    
    print('\n' + '='*80)
    print('VERIFICANDO COBERTURA DE THE ODDS API')
    print('='*80 + '\n')
    
    if not odds_api_key:
        print('❌ ODDS_API_KEY no configurado en .env')
        print('\nPara configurar:')
        print('1. Obtener API key de https://the-odds-api.com/')
        print('2. Agregar a .env: ODDS_API_KEY=tu_api_key')
        return
    
    print(f'✓ API Key configurado\n')
    
    # Ligas a verificar
    sports = {
        'Champions League': 'soccer_uefa_champs_league',
        'Copa Libertadores': 'soccer_conmebol_copa_libertadores',
        'Liga Argentina': 'soccer_argentina_primera_division',
        'Brasileirão': 'soccer_brazil_campeonato',
        'La Liga': 'soccer_spain_la_liga',
        'Premier League': 'soccer_epl',
        'Bundesliga': 'soccer_germany_bundesliga',
        'Serie A': 'soccer_italy_serie_a'
    }
    
    print('Verificando partidos disponibles:\n')
    
    total_matches = 0
    leagues_with_data = []
    
    for league_name, sport_key in sports.items():
        try:
            # Obtener partidos (odds endpoint tiene partidos futuros)
            url = f"https://api.the-odds-api.com/v4/sports/{sport_key}/odds/"
            params = {
                'apiKey': odds_api_key,
                'regions': 'us,uk,eu',
                'markets': 'totals',
                'oddsFormat': 'decimal'
            }
            
            response = requests.get(url, params=params, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                
                if data:
                    print(f'✓ {league_name}: {len(data)} partidos disponibles')
                    leagues_with_data.append(league_name)
                    total_matches += len(data)
                    
                    # Mostrar primeros 3 partidos
                    for match in data[:3]:
                        home = match['home_team']
                        away = match['away_team']
                        commence_time = match['commence_time'][:10]
                        print(f'    {commence_time}: {home} vs {away}')
                else:
                    print(f'- {league_name}: Sin partidos')
            elif response.status_code == 401:
                print(f'❌ Error de autenticación: API key inválido')
                return
            elif response.status_code == 429:
                print(f'⚠️  {league_name}: Límite de requests excedido')
            else:
                print(f'✗ {league_name}: Error HTTP {response.status_code}')
        
        except Exception as e:
            print(f'✗ {league_name}: Error - {e}')
    
    print('\n' + '='*80)
    print('RESUMEN')
    print('='*80 + '\n')
    
    if total_matches > 0:
        print(f'✓ {len(leagues_with_data)} ligas con datos')
        print(f'✓ {total_matches} partidos totales disponibles')
        print(f'\nLigas con datos: {", ".join(leagues_with_data)}')
        
        print('\n' + '='*80)
        print('VERIFICANDO RESULTADOS RECIENTES')
        print('='*80 + '\n')
        
        # Verificar scores (partidos finalizados)
        for league_name, sport_key in sports.items():
            if league_name in leagues_with_data:
                try:
                    url = f"https://api.the-odds-api.com/v4/sports/{sport_key}/scores/"
                    params = {
                        'apiKey': odds_api_key,
                        'daysFrom': 3  # Últimos 3 días
                    }
                    
                    response = requests.get(url, params=params, timeout=10)
                    
                    if response.status_code == 200:
                        data = response.json()
                        
                        if data:
                            completed = [m for m in data if m.get('completed', False)]
                            if completed:
                                print(f'✓ {league_name}: {len(completed)} partidos finalizados (últimos 3 días)')
                                
                                for match in completed[:2]:
                                    home = match['home_team']
                                    away = match['away_team']
                                    scores = match.get('scores')
                                    if scores:
                                        home_score = scores[0]['score'] if scores[0]['name'] == home else scores[1]['score']
                                        away_score = scores[1]['score'] if scores[1]['name'] == away else scores[0]['score']
                                        print(f'    {home} {home_score}-{away_score} {away}')
                
                except Exception as e:
                    pass
        
        print('\n✅ The Odds API tiene datos disponibles!')
        print('El sistema puede obtener resultados automáticamente de esta fuente.')
        
    else:
        print('⚠️  No se encontraron partidos en ninguna liga')
        print('\nPosibles razones:')
        print('1. Las ligas están en pausa (off-season)')
        print('2. No hay partidos programados para fechas cercanas')
        print('3. The Odds API no tiene cobertura para estas ligas en 2026')
    
    print()

if __name__ == "__main__":
    check_odds_api()
