#!/usr/bin/env python3
"""
Debug de fechas - entender el problema.
"""

import asyncio
import os
from datetime import datetime
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def debug_dates():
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
    print('DEBUG DE FECHAS')
    print('='*80 + '\n')
    
    # 1. Hora actual del sistema
    now_system = datetime.now()
    now_utc = datetime.utcnow()
    
    print("1. HORA DEL SISTEMA:")
    print(f"   datetime.now(): {now_system}")
    print(f"   datetime.utcnow(): {now_utc}\n")
    
    # 2. Hora actual de la base de datos
    async with db._get_session() as session:
        result = await session.execute(text("SELECT CURRENT_TIMESTAMP"))
        db_time = result.scalar()
        
        print("2. HORA DE LA BASE DE DATOS:")
        print(f"   CURRENT_TIMESTAMP: {db_time}\n")
        
        # 3. Ejemplo de partido
        result = await session.execute(text("""
            SELECT 
                home_team,
                away_team,
                fecha,
                status,
                CURRENT_TIMESTAMP as now,
                fecha - CURRENT_TIMESTAMP as diff
            FROM matches
            WHERE home_team = 'Tigre'
            AND away_team = 'Velez Sarsfield'
            LIMIT 1
        """))
        
        match = result.fetchone()
        
        if match:
            print("3. EJEMPLO: Tigre vs Velez Sarsfield")
            print(f"   Fecha en DB: {match[2]}")
            print(f"   Status: {match[3]}")
            print(f"   DB CURRENT_TIMESTAMP: {match[4]}")
            print(f"   Diferencia (fecha - now): {match[5]}")
            
            if match[5].total_seconds() < 0:
                print(f"   → El partido es en el PASADO (hace {abs(match[5].total_seconds()/3600):.1f} horas)")
            else:
                print(f"   → El partido es en el FUTURO (en {match[5].total_seconds()/3600:.1f} horas)")
            print()
        
        # 4. Todos los partidos de hoy con status NS
        result = await session.execute(text("""
            SELECT 
                home_team,
                away_team,
                fecha,
                EXTRACT(EPOCH FROM (fecha - CURRENT_TIMESTAMP))/3600 as hours_diff
            FROM matches
            WHERE fecha::date = CURRENT_DATE
            AND status = 'NS'
            ORDER BY fecha
        """))
        
        matches = result.fetchall()
        
        print("4. PARTIDOS DE HOY (UTC) CON STATUS 'NS':")
        for m in matches:
            status_str = "FUTURO" if m[3] > 0 else "PASADO"
            print(f"   {m[0]} vs {m[1]}")
            print(f"   Fecha: {m[2]}")
            print(f"   Diferencia: {m[3]:+.1f} horas ({status_str})")
            print()
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(debug_dates())
