#!/usr/bin/env python3
"""
Test del sistema de zona horaria en el workflow.
Verifica que se obtengan los partidos correctos para "hoy en Chile".
"""

import asyncio
import os
from dotenv import load_dotenv

load_dotenv()

async def test_timezone():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.timezone_utils import (
        get_chile_today, 
        get_chile_now, 
        get_chile_day_range_utc,
        format_chile_datetime,
        get_current_chile_offset
    )
    from sqlalchemy import text
    
    db_config = DatabaseConfig(
        host=os.getenv('DB_HOST'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        min_pool_size=1,
        max_pool_size=5
    )
    
    db = DatabaseManager(db_config)
    await db.initialize()
    
    print('\n' + '='*80)
    print('TEST DE ZONA HORARIA - WORKFLOW')
    print('='*80 + '\n')
    
    # Información de zona horaria
    now_chile = get_chile_now()
    today_chile = get_chile_today()
    chile_offset = get_current_chile_offset()
    
    print(f"Fecha y hora actual en Chile: {now_chile.strftime('%Y-%m-%d %H:%M:%S %Z')}")
    print(f"Hoy en Chile: {today_chile}")
    print(f"Offset actual: {chile_offset}\n")
    
    # Rango UTC para "hoy en Chile"
    utc_start, utc_end = get_chile_day_range_utc(today_chile)
    
    print(f"Rango UTC para el día {today_chile} en Chile:")
    print(f"  Inicio: {utc_start}")
    print(f"  Fin: {utc_end}\n")
    
    # Buscar partidos en ese rango
    print('='*80)
    print('PARTIDOS DE HOY EN CHILE')
    print('='*80 + '\n')
    
    async with db._get_session() as session:
        query = text("""
            SELECT 
                league_name,
                home_team,
                away_team,
                fecha,
                status
            FROM matches
            WHERE fecha >= :utc_start
            AND fecha <= :utc_end
            AND status = 'NS'
            ORDER BY fecha
        """)
        
        result = await session.execute(query, {
            'utc_start': utc_start,
            'utc_end': utc_end
        })
        
        matches = result.fetchall()
        
        if not matches:
            print(f"No hay partidos programados para hoy ({today_chile}) en Chile\n")
        else:
            print(f"Encontrados {len(matches)} partidos para hoy ({today_chile}) en Chile:\n")
            
            current_league = None
            for match in matches:
                league = match[0]
                home = match[1]
                away = match[2]
                fecha_utc = match[3]
                status = match[4]
                
                # Convertir a hora de Chile
                fecha_chile = format_chile_datetime(fecha_utc)
                
                if league != current_league:
                    if current_league is not None:
                        print()
                    print(f"{league}:")
                    print('-'*80)
                    current_league = league
                
                print(f"  {fecha_chile} | {home} vs {away}")
            
            print(f"\n{'='*80}")
            print(f"Total: {len(matches)} partidos")
            print('='*80 + '\n')
    
    # Comparar con el método antiguo (UTC)
    print('='*80)
    print('COMPARACIÓN: MÉTODO ANTIGUO (UTC)')
    print('='*80 + '\n')
    
    from datetime import date, timedelta
    today_utc = date.today()
    tomorrow_utc = today_utc + timedelta(days=1)
    
    print(f"Hoy UTC: {today_utc}")
    print(f"Mañana UTC: {tomorrow_utc}\n")
    
    async with db._get_session() as session:
        query = text("""
            SELECT 
                COUNT(*) as total
            FROM matches
            WHERE (
                fecha::date = :today_utc
                OR (fecha::date = :tomorrow_utc AND EXTRACT(HOUR FROM fecha) < 6)
            )
            AND status = 'NS'
        """)
        
        result = await session.execute(query, {
            'today_utc': today_utc,
            'tomorrow_utc': tomorrow_utc
        })
        
        old_count = result.scalar()
        
        print(f"Método antiguo encontraría: {old_count} partidos")
        print(f"Método nuevo (Chile TZ) encuentra: {len(matches)} partidos")
        
        if old_count != len(matches):
            print(f"\n⚠️  DIFERENCIA: {abs(old_count - len(matches))} partidos")
        else:
            print(f"\n✓ Ambos métodos encuentran la misma cantidad")
    
    print()
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(test_timezone())
