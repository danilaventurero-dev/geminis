"""
Fix team mapping source from 'legacy' to 'api_football'.

Los mappings de equipos fueron creados con source='legacy' durante la migración,
pero deberían ser 'api_football' ya que los external_id vienen de API-Football.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig

load_dotenv()

async def main():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        min_pool_size=2,
        max_pool_size=5
    ))
    await db.initialize()
    
    print("=" * 80)
    print("CORRECCIÓN DE SOURCE EN TEAM MAPPINGS")
    print("=" * 80)
    
    async with db._get_session() as session:
        # Verificar estado actual
        result = await session.execute(text("""
            SELECT source, COUNT(*) 
            FROM team_external_mappings 
            GROUP BY source
        """))
        
        print("\nEstado ANTES:")
        for row in result:
            print(f"  {row[0]}: {row[1]} mappings")
        
        # Actualizar de 'legacy' a 'api_football'
        result = await session.execute(text("""
            UPDATE team_external_mappings
            SET source = 'api_football'
            WHERE source = 'legacy'
        """))
        
        updated_count = result.rowcount
        await session.commit()
        
        print(f"\n✅ Actualizados {updated_count} mappings de 'legacy' a 'api_football'")
        
        # Verificar estado final
        result = await session.execute(text("""
            SELECT source, COUNT(*) 
            FROM team_external_mappings 
            GROUP BY source
        """))
        
        print("\nEstado DESPUÉS:")
        for row in result:
            print(f"  {row[0]}: {row[1]} mappings")
    
    await db.close()
    
    print("\n" + "=" * 80)
    print("✅ CORRECCIÓN COMPLETADA")
    print("=" * 80)

if __name__ == "__main__":
    asyncio.run(main())
