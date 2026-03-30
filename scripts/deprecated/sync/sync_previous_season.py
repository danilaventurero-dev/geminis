#!/usr/bin/env python3
"""
Sincronizar temporada anterior de una liga desde API-Football.
"""

import asyncio
import sys

# Usar el script de sincronización existente
from sync_leagues import sync_league

if __name__ == "__main__":
    league_name = "Champions League"
    season = 2024
    
    if '--league' in sys.argv:
        idx = sys.argv.index('--league')
        league_name = sys.argv[idx + 1]
    
    if '--season' in sys.argv:
        idx = sys.argv.index('--season')
        season = int(sys.argv[idx + 1])
    
    print(f"\n🔄 Sincronizando {league_name} temporada {season}")
    print(f"⚠️  Esto consumirá ~2-3 requests de API\n")
    
    response = input("¿Continuar? (s/n): ")
    
    if response.lower() not in ['s', 'si', 'yes', 'y']:
        print("\n❌ Operación cancelada")
        sys.exit(0)
    
    asyncio.run(sync_league(league_name, season))
