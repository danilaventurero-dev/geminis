#!/usr/bin/env python3
"""
Limpiar picks duplicados de hoy, dejando solo el de mayor EV por partido.
"""

import asyncio
import os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()

async def clean_todays_picks():
    """Limpiar picks duplicados de hoy."""
    
    db_config = DatabaseConfig(
        host=os.getenv('DB_HOST', 'localhost'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'sports_betting'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'root'),
        min_pool_size=1,
        max_pool_size=5
    )
    
    db = DatabaseManager(db_config)
    
    try:
        await db.initialize()
        
        async with db._get_session() as session:
            
            # Ver picks de hoy
            query = text("""
                SELECT 
                    match_id,
                    home_team,
                    away_team,
                    COUNT(*) as num_picks
                FROM value_picks
                WHERE match_date >= CURRENT_DATE
                GROUP BY match_id, home_team, away_team
                HAVING COUNT(*) > 1
                ORDER BY num_picks DESC
            """)
            
            result = await session.execute(query)
            duplicates = result.fetchall()
            
            if not duplicates:
                print("\n✓ No hay picks duplicados para hoy\n")
                return
            
            print(f"\n{'='*80}")
            print(f"PICKS DUPLICADOS ENCONTRADOS")
            print(f"{'='*80}\n")
            
            total_picks_before = 0
            for dup in duplicates:
                print(f"{dup[1]} vs {dup[2]}: {dup[3]} picks")
                total_picks_before += dup[3]
            
            print(f"\nTotal picks duplicados: {total_picks_before}")
            print(f"Total partidos afectados: {len(duplicates)}")
            
            print(f"\n¿Deseas limpiar los duplicados dejando solo el de mayor EV por partido? (s/n): ", end='')
            response = input().strip().lower()
            
            if response not in ['s', 'si', 'yes', 'y']:
                print("\n❌ Operación cancelada\n")
                return
            
            print(f"\n{'='*80}")
            print(f"LIMPIANDO PICKS DUPLICADOS")
            print(f"{'='*80}\n")
            
            picks_deleted = 0
            
            for dup in duplicates:
                match_id = dup[0]
                
                # Obtener todos los picks de este partido
                query = text("""
                    SELECT 
                        match_id,
                        goal_line,
                        bet_type,
                        edge,
                        opening_odds,
                        model_probability
                    FROM value_picks
                    WHERE match_id = :match_id
                    AND match_date >= CURRENT_DATE
                    ORDER BY edge DESC
                """)
                
                result = await session.execute(query, {'match_id': match_id})
                picks = result.fetchall()
                
                if not picks:
                    continue
                
                # Calcular EV para cada pick
                picks_with_ev = []
                for pick in picks:
                    model_prob = float(pick[5])
                    odds = float(pick[4])
                    stake = 5000.0
                    
                    prob_win = model_prob
                    prob_lose = 1 - model_prob
                    potential_profit = stake * (odds - 1)
                    potential_loss = stake
                    ev = (prob_win * potential_profit) - (prob_lose * potential_loss)
                    
                    picks_with_ev.append({
                        'match_id': pick[0],
                        'goal_line': pick[1],
                        'bet_type': pick[2],
                        'edge': pick[3],
                        'ev': ev
                    })
                
                # Ordenar por EV (mayor a menor)
                picks_with_ev.sort(key=lambda x: x['ev'], reverse=True)
                
                # Mantener solo el mejor (el primero)
                best_pick = picks_with_ev[0]
                picks_to_delete = picks_with_ev[1:]
                
                print(f"{dup[1]} vs {dup[2]}:")
                print(f"  ✓ Manteniendo: GL{best_pick['goal_line']} {best_pick['bet_type'].upper()} (EV: {best_pick['ev']:+,.0f} CLP)")
                
                # Eliminar los demás
                for pick in picks_to_delete:
                    delete_query = text("""
                        DELETE FROM value_picks
                        WHERE match_id = :match_id
                        AND goal_line = :goal_line
                        AND bet_type = :bet_type
                    """)
                    
                    await session.execute(delete_query, {
                        'match_id': pick['match_id'],
                        'goal_line': pick['goal_line'],
                        'bet_type': pick['bet_type']
                    })
                    
                    picks_deleted += 1
                    print(f"  ✗ Eliminando: GL{pick['goal_line']} {pick['bet_type'].upper()} (EV: {pick['ev']:+,.0f} CLP)")
                
                print()
            
            await session.commit()
            
            print(f"{'='*80}")
            print(f"RESUMEN")
            print(f"{'='*80}\n")
            print(f"Picks antes: {total_picks_before}")
            print(f"Picks eliminados: {picks_deleted}")
            print(f"Picks restantes: {total_picks_before - picks_deleted}")
            print(f"\n✓ Limpieza completada\n")
        
    finally:
        await db.close()

if __name__ == "__main__":
    asyncio.run(clean_todays_picks())
