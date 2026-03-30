#!/usr/bin/env python3
"""Eliminar partido duplicado antiguo de Alaves."""

import asyncio
import os
from sqlalchemy import text
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig

load_dotenv()


async def delete():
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
    await db.initialize()
    
    old_match_id = '59a02dcd-46fe-4183-a019-2412585b44d3'
    
    async with db._get_session() as session:
        print(f"\n{'='*80}")
        print("ELIMINANDO PARTIDO DUPLICADO ANTIGUO")
        print(f"{'='*80}\n")
        
        # 1. Eliminar mapeo
        delete_mapping = text("""
            DELETE FROM match_external_mappings
            WHERE internal_match_id = :match_id
        """)
        result = await session.execute(delete_mapping, {'match_id': old_match_id})
        print(f"✓ Mapeo eliminado: {result.rowcount} registros")
        
        # 2. Eliminar odds si existen
        delete_odds = text("""
            DELETE FROM odds_data
            WHERE match_id = :match_id
        """)
        result = await session.execute(delete_odds, {'match_id': old_match_id})
        print(f"✓ Odds eliminadas: {result.rowcount} registros")
        
        # 3. Eliminar picks si existen
        delete_picks = text("""
            DELETE FROM value_bets
            WHERE match_id = :match_id
        """)
        result = await session.execute(delete_picks, {'match_id': old_match_id})
        print(f"✓ Picks eliminados: {result.rowcount} registros")
        
        # 4. Eliminar partido
        delete_match = text("""
            DELETE FROM matches
            WHERE id = :match_id
        """)
        result = await session.execute(delete_match, {'match_id': old_match_id})
        print(f"✓ Partido eliminado: {result.rowcount} registros")
        
        await session.commit()
        
        print(f"\n✅ Partido antiguo eliminado exitosamente\n")
    
    await db.close()


if __name__ == "__main__":
    asyncio.run(delete())
