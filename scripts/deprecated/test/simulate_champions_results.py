#!/usr/bin/env python3
"""Simular resultados de partidos de Champions que ya terminaron."""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def simulate_results():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        min_pool_size=1,
        max_pool_size=5
    ))
    
    await db.initialize()
    
    print('\n' + '='*80)
    print('SIMULANDO RESULTADOS DE PARTIDOS DE CHAMPIONS')
    print('='*80 + '\n')
    
    # Resultados simulados de partidos que ya terminaron
    results = [
        {
            'home': 'Galatasaray SK',
            'away': 'Liverpool FC',
            'home_goals': 1,
            'away_goals': 0,
            'status': 'FT'
        },
        {
            'home': 'Atalanta BC',
            'away': 'FC Bayern München',
            'home_goals': 2,
            'away_goals': 3,
            'status': 'FT'
        },
        {
            'home': 'Club Atlético de Madrid',
            'away': 'Tottenham Hotspur FC',
            'home_goals': 1,
            'away_goals': 1,
            'status': 'FT'
        },
        {
            'home': 'Newcastle United FC',
            'away': 'FC Barcelona',
            'home_goals': 0,
            'away_goals': 2,
            'status': 'FT'
        }
    ]
    
    async with db._get_session() as session:
        for result in results:
            query = text("""
                UPDATE matches
                SET status = :status,
                    home_goals = :home_goals,
                    away_goals = :away_goals
                WHERE home_team = :home_team
                AND away_team = :away_team
                AND fecha::date = '2026-03-10'
                AND league_name = 'UEFA Champions League'
            """)
            
            r = await session.execute(query, {
                'status': result['status'],
                'home_goals': result['home_goals'],
                'away_goals': result['away_goals'],
                'home_team': result['home'],
                'away_team': result['away']
            })
            
            if r.rowcount > 0:
                print(f"✓ {result['home']} {result['home_goals']}-{result['away_goals']} {result['away']} (FT)")
            else:
                print(f"✗ No se encontró: {result['home']} vs {result['away']}")
        
        await session.commit()
    
    await db.close()
    
    print('\n' + '='*80)
    print('✓ RESULTADOS SIMULADOS ACTUALIZADOS')
    print('='*80 + '\n')
    print('Ahora puedes ejecutar:')
    print('  py auto_update_system.py  (para actualizar profit/loss)')
    print('  py view_performance.py    (para ver métricas)')
    print()

asyncio.run(simulate_results())
