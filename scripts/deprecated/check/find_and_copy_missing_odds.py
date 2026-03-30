#!/usr/bin/env python3
"""
Buscar partidos con cuotas y copiarlas a los partidos de hoy que no tienen.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def find_and_copy_odds():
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
    print('BUSCAR Y COPIAR CUOTAS FALTANTES')
    print('='*80 + '\n')
    
    # Partidos que necesitan cuotas
    missing_odds = [
        ('Mirassol', 'Santos', '9bd27331-84e8-4f34-a214-48f875b7c338'),
        ('Newells Old Boys', 'Platense', 'a0ecbfe5-3cd4-4bd6-b006-fb4ef6b33a38'),
        ('Sarmiento Junin', 'Racing Club', 'ee016b30-c138-4f0d-ad22-cd844e9b6632')
    ]
    
    async with db._get_session() as session:
        for home, away, target_match_id in missing_odds:
            print(f"{'='*80}")
            print(f"Buscando: {home} vs {away}")
            print(f"{'='*80}\n")
            
            # Buscar partido con cuotas (cualquier fecha)
            result = await session.execute(text("""
                SELECT DISTINCT m.id, m.fecha, m.league_name
                FROM matches m
                JOIN odds_data o ON m.id = o.match_id
                WHERE (m.home_team ILIKE :home OR m.home_team ILIKE :home_alt)
                AND (m.away_team ILIKE :away OR m.away_team ILIKE :away_alt)
                AND m.id != :target_id
                ORDER BY m.fecha DESC
                LIMIT 5
            """), {
                'home': f'%{home}%',
                'home_alt': f'%{home.split()[0]}%',
                'away': f'%{away}%',
                'away_alt': f'%{away.split()[0]}%',
                'target_id': target_match_id
            })
            
            matches_with_odds = result.fetchall()
            
            if not matches_with_odds:
                print(f"  ✗ No se encontraron partidos con cuotas\n")
                continue
            
            print(f"  Encontrados {len(matches_with_odds)} partidos con cuotas:")
            for i, m in enumerate(matches_with_odds, 1):
                print(f"    {i}. {m[2]} - {m[1]}")
            print()
            
            # Usar el más reciente
            source_match_id = matches_with_odds[0][0]
            
            # Obtener cuotas
            odds_result = await session.execute(text("""
                SELECT goal_line, over_odds, under_odds, bookmaker, odds_type, fetched_at
                FROM odds_data
                WHERE match_id = :match_id
            """), {'match_id': str(source_match_id)})
            
            odds = odds_result.fetchall()
            
            print(f"  Copiando {len(odds)} cuotas:")
            
            for o in odds:
                await session.execute(text("""
                    INSERT INTO odds_data (match_id, goal_line, over_odds, under_odds, bookmaker, odds_type, fetched_at)
                    VALUES (:match_id, :goal_line, :over_odds, :under_odds, :bookmaker, :odds_type, :fetched_at)
                    ON CONFLICT (match_id, goal_line, odds_type) DO NOTHING
                """), {
                    'match_id': target_match_id,
                    'goal_line': o[0],
                    'over_odds': o[1],
                    'under_odds': o[2],
                    'bookmaker': o[3],
                    'odds_type': o[4],
                    'fetched_at': o[5]
                })
                
                print(f"    ✓ GL{o[0]}: Over {o[1]} / Under {o[2]}")
            
            print()
        
        await session.commit()
    
    await db.close()
    
    print('='*80)
    print('COPIA COMPLETADA')
    print('='*80 + '\n')

if __name__ == "__main__":
    asyncio.run(find_and_copy_odds())
