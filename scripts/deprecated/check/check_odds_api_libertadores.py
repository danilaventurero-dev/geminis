#!/usr/bin/env python3
"""Verificar si The Odds API tiene partidos de Copa Libertadores."""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from src.the_odds_api_client import TheOddsAPIClient

THE_ODDS_API_KEY = "2c4c3aa7d4c514d6d4c64b6ed1f9c83c"

async def check_libertadores():
    print(f"\n{'='*80}")
    print("VERIFICANDO THE ODDS API - COPA LIBERTADORES")
    print(f"{'='*80}\n")
    
    client = TheOddsAPIClient(THE_ODDS_API_KEY)
    
    try:
        # Listar todos los deportes disponibles
        print("Obteniendo deportes disponibles...\n")
        sports = await client.get_sports()
        
        if sports:
            print(f"✓ {len(sports)} deportes encontrados\n")
            
            # Buscar fútbol sudamericano
            soccer_sports = [s for s in sports if 'soccer' in s.get('key', '').lower()]
            
            print("Deportes de fútbol disponibles:")
            print("-" * 80)
            for sport in soccer_sports:
                print(f"  • {sport.get('title')} (key: {sport.get('key')})")
            
            # Buscar específicamente Copa Libertadores
            libertadores = [s for s in sports if 'libertadores' in s.get('title', '').lower() or 'libertadores' in s.get('key', '').lower()]
            
            if libertadores:
                print(f"\n✓ Copa Libertadores encontrada:")
                for league in libertadores:
                    print(f"  • {league.get('title')} (key: {league.get('key')})")
                    
                    # Obtener partidos
                    print(f"\n  Obteniendo partidos...")
                    matches = await client.get_odds(league.get('key'))
                    
                    if matches:
                        print(f"  ✓ {len(matches)} partidos encontrados:\n")
                        for match in matches:
                            home = match.get('home_team')
                            away = match.get('away_team')
                            commence_time = match.get('commence_time')
                            print(f"    • {home} vs {away}")
                            print(f"      Fecha: {commence_time}")
                            
                            # Verificar si es Botafogo
                            if 'botafogo' in home.lower() or 'botafogo' in away.lower():
                                print(f"      🎯 ¡ENCONTRADO! Este es el partido que buscamos")
                            print()
                    else:
                        print(f"  ⚠️  No hay partidos disponibles")
            else:
                print(f"\n⚠️  Copa Libertadores NO encontrada en The Odds API")
                print(f"\nPosibles razones:")
                print(f"  1. The Odds API no cubre Copa Libertadores")
                print(f"  2. No hay partidos con cuotas disponibles hoy")
                print(f"  3. La liga tiene otro nombre en la API")
        else:
            print("✗ No se pudieron obtener los deportes")
    
    except Exception as e:
        print(f"✗ Error: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(check_libertadores())
