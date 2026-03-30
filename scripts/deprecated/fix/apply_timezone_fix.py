#!/usr/bin/env python3
"""Aplicar fix de timezone a la base de datos."""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def apply_fix():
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
    print('APLICANDO FIX DE TIMEZONE')
    print('='*80 + '\n')
    
    async with db._get_session() as session:
        
        print("1. Creando columna temporal...")
        await session.execute(text("ALTER TABLE matches ADD COLUMN IF NOT EXISTS fecha_utc TIMESTAMP WITHOUT TIME ZONE"))
        
        print("2. Copiando datos a UTC...")
        await session.execute(text("UPDATE matches SET fecha_utc = fecha AT TIME ZONE 'UTC'"))
        
        print("3. Eliminando columna antigua...")
        await session.execute(text("ALTER TABLE matches DROP COLUMN fecha"))
        
        print("4. Renombrando columna...")
        await session.execute(text("ALTER TABLE matches RENAME COLUMN fecha_utc TO fecha"))
        
        print("5. Agregando comentario...")
        await session.execute(text("COMMENT ON COLUMN matches.fecha IS 'Fecha y hora del partido en UTC (sin zona horaria)'"))
        
        await session.commit()
        
        print("\n✓ Fix aplicado correctamente")
        
        # Verificar
        r = await session.execute(text("""
            SELECT COUNT(*), MIN(fecha), MAX(fecha)
            FROM matches
        """))
        row = r.fetchone()
        
        print(f"\nVerificación:")
        print(f"  Total partidos: {row[0]:,}")
        print(f"  Primera fecha (UTC): {row[1]}")
        print(f"  Última fecha (UTC): {row[2]}")
    
    await db.close()
    
    print(f"\n{'='*80}")
    print("✓ COMPLETADO")
    print(f"{'='*80}\n")

if __name__ == "__main__":
    asyncio.run(apply_fix())
