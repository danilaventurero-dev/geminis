#!/usr/bin/env python3
"""Sincronizar todas las ligas con datos faltantes."""

import asyncio
from sync_leagues import sync_league

LEAGUES_TO_SYNC = [
    'Brasileirão',
    'Ligue 1',
    'Primera División Chile',
    'Liga Argentina',
    'Copa Libertadores',
    'Copa Sudamericana',
    'Liga Colombiana',
    'Champions League',
    'La Liga'
]

async def main():
    print("\n" + "="*80)
    print(f"SINCRONIZANDO {len(LEAGUES_TO_SYNC)} LIGAS CON DATOS FALTANTES")
    print("="*80 + "\n")
    
    success_count = 0
    failed = []
    
    for i, league in enumerate(LEAGUES_TO_SYNC, 1):
        print(f"\n[{i}/{len(LEAGUES_TO_SYNC)}] Sincronizando {league}...")
        
        try:
            success = await sync_league(league, season=2025)
            if success:
                success_count += 1
                print(f"✓ {league} sincronizado exitosamente")
            else:
                failed.append(league)
                print(f"✗ {league} falló")
        except Exception as e:
            failed.append(league)
            print(f"✗ {league} error: {e}")
        
        # Pequeña pausa entre sincronizaciones
        if i < len(LEAGUES_TO_SYNC):
            await asyncio.sleep(1)
    
    # Resumen final
    print("\n" + "="*80)
    print("RESUMEN DE SINCRONIZACIÓN")
    print("="*80 + "\n")
    
    print(f"✓ Exitosas: {success_count}/{len(LEAGUES_TO_SYNC)}")
    
    if failed:
        print(f"✗ Fallidas: {len(failed)}")
        for league in failed:
            print(f"  - {league}")
    else:
        print("✓ Todas las ligas sincronizadas correctamente")
    
    print()

if __name__ == "__main__":
    asyncio.run(main())
