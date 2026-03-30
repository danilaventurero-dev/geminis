#!/usr/bin/env python3
"""Verificar cobertura de datos en API-Football vs nuestra DB."""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig, APIConfig
from src.api_client import APIClient

load_dotenv()

# Ligas principales a verificar
LEAGUES_TO_CHECK = {
    'Premier League': 39,
    'La Liga': 140,
    'Serie A': 135,
    'Bundesliga': 78,
    'Ligue 1': 61,
    'Champions League': 2,
    'Liga Argentina': 128,
    'Brasileirão': 71,
    'Liga Colombiana': 239,
    'Primera División Chile': 265,
    'Copa Libertadores': 13,
    'Copa Sudamericana': 11
}

async def main():
    db_config = DatabaseConfig(
        host=os.getenv('DB_HOST', 'localhost'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'sports_betting'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'root'),
        min_pool_size=1,
        max_pool_size=5
    )
    
    api_config = APIConfig(
        api_key=os.getenv('API_FOOTBALL_KEY'),
        api_url='https://v3.football.api-sports.io',
        rate_limit_per_minute=30,
        timeout=30.0
    )
    
    db = DatabaseManager(db_config)
    api_client = APIClient(api_config)
    
    await db.initialize()
    
    try:
        print("\n" + "="*80)
        print("VERIFICANDO COBERTURA DE DATOS - API-FOOTBALL vs DB")
        print("="*80 + "\n")
        
        results = []
        
        for league_name, league_id in LEAGUES_TO_CHECK.items():
            print(f"Verificando {league_name}...")
            
            # Consultar API-Football para temporada 2025
            try:
                response = await api_client.get_fixtures(
                    league_id=league_id,
                    season=2025
                )
                
                if response.success and response.data:
                    fixtures = response.data.get('response', [])
                    api_total = len(fixtures)
                    api_finished = sum(1 for f in fixtures if f['fixture']['status']['short'] == 'FT')
                    api_upcoming = sum(1 for f in fixtures if f['fixture']['status']['short'] == 'NS')
                else:
                    api_total = 0
                    api_finished = 0
                    api_upcoming = 0
            except Exception as e:
                print(f"  ⚠️  Error consultando API: {e}")
                api_total = 0
                api_finished = 0
                api_upcoming = 0
            
            # Consultar nuestra DB
            async with db._get_session() as session:
                # Buscar por nombre de liga (puede variar)
                query = text("""
                    SELECT 
                        COUNT(*) as total,
                        SUM(CASE WHEN status='FT' THEN 1 ELSE 0 END) as finalizados,
                        SUM(CASE WHEN status='NS' THEN 1 ELSE 0 END) as futuros
                    FROM matches
                    WHERE (league_name LIKE :league_name OR league_name LIKE :league_name2)
                    AND fecha >= '2025-07-01'
                """)
                
                result = await session.execute(query, {
                    'league_name': f'%{league_name}%',
                    'league_name2': f'%{league_name.split()[0]}%'  # Buscar por primera palabra
                })
                
                row = result.fetchone()
                db_total = row[0] if row[0] else 0
                db_finished = row[1] if row[1] else 0
                db_upcoming = row[2] if row[2] else 0
            
            # Calcular diferencias
            diff_total = api_total - db_total
            diff_finished = api_finished - db_finished
            diff_upcoming = api_upcoming - db_upcoming
            
            results.append({
                'league': league_name,
                'league_id': league_id,
                'api_total': api_total,
                'api_finished': api_finished,
                'api_upcoming': api_upcoming,
                'db_total': db_total,
                'db_finished': db_finished,
                'db_upcoming': db_upcoming,
                'diff_total': diff_total,
                'diff_finished': diff_finished,
                'diff_upcoming': diff_upcoming
            })
            
            print(f"  ✓ API: {api_total} total ({api_finished} finalizados)")
            print(f"    DB: {db_total} total ({db_finished} finalizados)")
            
            if diff_total > 0:
                print(f"    📊 Diferencia: +{diff_total} partidos disponibles en API")
            elif diff_total < 0:
                print(f"    ⚠️  DB tiene {abs(diff_total)} partidos más que API")
            else:
                print(f"    ✅ Sincronizado")
            print()
        
        # Resumen
        print("\n" + "="*80)
        print("RESUMEN DE COBERTURA")
        print("="*80 + "\n")
        
        needs_sync = [r for r in results if r['diff_total'] > 0]
        
        if needs_sync:
            print(f"🔄 {len(needs_sync)} ligas con datos adicionales en API:\n")
            
            for r in sorted(needs_sync, key=lambda x: x['diff_total'], reverse=True):
                print(f"  {r['league']}:")
                print(f"    +{r['diff_total']} partidos totales")
                print(f"    +{r['diff_finished']} finalizados")
                print(f"    +{r['diff_upcoming']} futuros")
                print()
            
            print("\n💡 Para sincronizar, ejecuta:")
            for r in needs_sync:
                print(f"  py sync_leagues.py --league \"{r['league']}\" --season 2025")
        else:
            print("✅ Todas las ligas están sincronizadas")
        
        # Ligas sin datos
        no_data = [r for r in results if r['api_total'] == 0]
        if no_data:
            print(f"\n⚠️  {len(no_data)} ligas sin datos en API para temporada 2025:")
            for r in no_data:
                print(f"  - {r['league']}")
        
    finally:
        await api_client.close()
        await db.close()

if __name__ == "__main__":
    asyncio.run(main())
