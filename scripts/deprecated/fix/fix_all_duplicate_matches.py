#!/usr/bin/env python3
"""
Identificar y corregir todos los partidos duplicados de hoy.
Copiar cuotas y picks del partido con datos al partido sin datos, y eliminar duplicados.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def fix_all_duplicates():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.timezone_utils import get_chile_today, get_chile_day_range_utc, format_chile_time
    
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
    print('CORREGIR TODOS LOS PARTIDOS DUPLICADOS')
    print('='*80 + '\n')
    
    today_chile = get_chile_today()
    utc_start, utc_end = get_chile_day_range_utc(today_chile)
    
    async with db._get_session() as session:
        # Buscar partidos duplicados (mismo home_team y away_team, diferentes IDs)
        result = await session.execute(text("""
            SELECT 
                home_team,
                away_team,
                COUNT(*) as count,
                array_agg(id ORDER BY fecha) as match_ids,
                array_agg(fecha ORDER BY fecha) as fechas
            FROM matches
            WHERE status = 'NS'
            AND fecha >= :utc_start
            AND fecha <= :utc_end
            GROUP BY home_team, away_team
            HAVING COUNT(*) > 1
        """), {
            'utc_start': utc_start,
            'utc_end': utc_end
        })
        
        duplicates = result.fetchall()
        
        if not duplicates:
            print("✓ No hay partidos duplicados\n")
            await db.close()
            return
        
        print(f"Encontrados {len(duplicates)} grupos de partidos duplicados:\n")
        
        for dup in duplicates:
            home = dup[0]
            away = dup[1]
            count = dup[2]
            match_ids = dup[3]
            fechas = dup[4]
            
            print(f"{'='*80}")
            print(f"{home} vs {away} ({count} partidos)")
            print(f"{'='*80}\n")
            
            # Mostrar todos los partidos
            for i, (match_id, fecha) in enumerate(zip(match_ids, fechas), 1):
                hora_chile = format_chile_time(fecha)
                
                # Verificar si tiene cuotas
                odds_result = await session.execute(text("""
                    SELECT COUNT(*) FROM odds_data WHERE match_id = :match_id
                """), {'match_id': str(match_id)})
                has_odds = odds_result.scalar() > 0
                
                # Verificar si tiene picks
                picks_result = await session.execute(text("""
                    SELECT COUNT(*) FROM value_picks WHERE match_id = :match_id
                """), {'match_id': str(match_id)})
                has_picks = picks_result.scalar() > 0
                
                status = []
                if has_odds:
                    status.append("✓ Cuotas")
                if has_picks:
                    status.append("✓ Picks")
                if not has_odds and not has_picks:
                    status.append("✗ Sin datos")
                
                print(f"  {i}. Hora Chile: {hora_chile}")
                print(f"     Match ID: {match_id}")
                print(f"     Status: {', '.join(status)}")
            
            print()
            
            # Identificar partido con datos y partido sin datos
            match_with_data = None
            match_without_data = None
            
            for match_id in match_ids:
                odds_result = await session.execute(text("""
                    SELECT COUNT(*) FROM odds_data WHERE match_id = :match_id
                """), {'match_id': str(match_id)})
                has_odds = odds_result.scalar() > 0
                
                picks_result = await session.execute(text("""
                    SELECT COUNT(*) FROM value_picks WHERE match_id = :match_id
                """), {'match_id': str(match_id)})
                has_picks = picks_result.scalar() > 0
                
                if has_odds or has_picks:
                    match_with_data = match_id
                else:
                    match_without_data = match_id
            
            if not match_with_data or not match_without_data:
                print("  ⚠️  No se puede determinar cuál es el correcto, saltando...\n")
                continue
            
            print(f"  Partido con datos: {match_with_data}")
            print(f"  Partido sin datos: {match_without_data}\n")
            
            # Copiar cuotas
            print("  Copiando cuotas...")
            odds_result = await session.execute(text("""
                SELECT goal_line, over_odds, under_odds, bookmaker, odds_type, fetched_at
                FROM odds_data
                WHERE match_id = :match_id
            """), {'match_id': str(match_with_data)})
            
            odds = odds_result.fetchall()
            
            for o in odds:
                await session.execute(text("""
                    INSERT INTO odds_data (match_id, goal_line, over_odds, under_odds, bookmaker, odds_type, fetched_at)
                    VALUES (:match_id, :goal_line, :over_odds, :under_odds, :bookmaker, :odds_type, :fetched_at)
                    ON CONFLICT (match_id, goal_line, odds_type) DO NOTHING
                """), {
                    'match_id': str(match_without_data),
                    'goal_line': o[0],
                    'over_odds': o[1],
                    'under_odds': o[2],
                    'bookmaker': o[3],
                    'odds_type': o[4],
                    'fetched_at': o[5]
                })
            
            print(f"    ✓ {len(odds)} cuotas copiadas")
            
            # Actualizar picks
            print("  Actualizando picks...")
            result = await session.execute(text("""
                UPDATE value_picks
                SET match_id = :new_match_id,
                    match_date = (SELECT fecha FROM matches WHERE id = :new_match_id)
                WHERE match_id = :old_match_id
            """), {
                'new_match_id': str(match_without_data),
                'old_match_id': str(match_with_data)
            })
            
            picks_updated = result.rowcount
            print(f"    ✓ {picks_updated} picks actualizados")
            
            # Eliminar partido duplicado
            print("  Eliminando partido duplicado...")
            
            # Eliminar cuotas del partido con datos
            await session.execute(text("""
                DELETE FROM odds_data WHERE match_id = :match_id
            """), {'match_id': str(match_with_data)})
            
            # Eliminar partido con datos
            await session.execute(text("""
                DELETE FROM matches WHERE id = :match_id
            """), {'match_id': str(match_with_data)})
            
            print(f"    ✓ Partido eliminado\n")
        
        await session.commit()
    
    await db.close()
    
    print('='*80)
    print('CORRECCIÓN COMPLETADA')
    print('='*80 + '\n')

if __name__ == "__main__":
    asyncio.run(fix_all_duplicates())
