#!/usr/bin/env python3
"""Eliminar fixture incorrecto de Torino (es de El Salvador 2014)."""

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
    
    # Fixture ID incorrecto (temporada 2014 El Salvador, no Serie A 2025)
    wrong_fixture_id = 537096
    
    async with db._get_session() as session:
        print(f"\n{'='*80}")
        print("ELIMINANDO FIXTURE INCORRECTO")
        print(f"{'='*80}\n")
        
        # 1. Buscar el partido
        find_query = text("""
            SELECT m.id, m.home_team, m.away_team, m.league_name, m.fecha
            FROM matches m
            LEFT JOIN match_external_mappings mem ON m.id = mem.internal_match_id
            WHERE mem.external_id = :fixture_id
        """)
        result = await session.execute(find_query, {'fixture_id': wrong_fixture_id})
        match = result.fetchone()
        
        if not match:
            print(f"⚠️  Fixture {wrong_fixture_id} no encontrado en la base de datos")
            await db.close()
            return
        
        match_id = match.id
        print(f"Encontrado:")
        print(f"  Match ID: {match_id}")
        print(f"  {match.home_team} vs {match.away_team}")
        print(f"  Liga: {match.league_name}")
        print(f"  Fecha: {match.fecha}")
        print()
        
        # 2. Eliminar mapeo
        delete_mapping = text("""
            DELETE FROM match_external_mappings
            WHERE internal_match_id = :match_id
        """)
        result = await session.execute(delete_mapping, {'match_id': match_id})
        print(f"✓ Mapeo eliminado: {result.rowcount} registros")
        
        # 3. Eliminar odds si existen
        delete_odds = text("""
            DELETE FROM odds_data
            WHERE match_id::uuid = :match_id
        """)
        result = await session.execute(delete_odds, {'match_id': match_id})
        print(f"✓ Odds eliminadas: {result.rowcount} registros")
        
        # 4. Eliminar picks si existen
        delete_picks = text("""
            DELETE FROM value_bets
            WHERE match_id::uuid = :match_id
        """)
        result = await session.execute(delete_picks, {'match_id': match_id})
        print(f"✓ Picks eliminados: {result.rowcount} registros")
        
        # 5. Eliminar partido
        delete_match = text("""
            DELETE FROM matches
            WHERE id = :match_id
        """)
        result = await session.execute(delete_match, {'match_id': match_id})
        print(f"✓ Partido eliminado: {result.rowcount} registros")
        
        await session.commit()
        
        print(f"\n✅ Fixture incorrecto eliminado exitosamente\n")
    
    await db.close()


if __name__ == "__main__":
    asyncio.run(delete())
