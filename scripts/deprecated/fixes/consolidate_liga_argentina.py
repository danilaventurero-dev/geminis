#!/usr/bin/env python3
"""
Script para consolidar Liga Argentina.

Problema: Tenemos dos ligas separadas que son la misma en API-Football:
- Liga Argentina (season 2026) - 1,780 partidos - SIN mapeo
- Liga Profesional Argentina (season 2025) - con mapeo a API-Football ID 128

Solución: Actualizar todos los partidos de "Liga Argentina" para usar "Liga Profesional Argentina"
y actualizar la season de la liga a 2026.
"""

import asyncio
import os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()

async def consolidate_liga_argentina():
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
    
    print("="*80)
    print("CONSOLIDANDO LIGA ARGENTINA")
    print("="*80)
    print()
    
    async with db._get_session() as session:
        # 1. Verificar estado actual
        result = await session.execute(text("""
            SELECT l.name, l.season, COUNT(m.id) as num_matches
            FROM leagues l
            LEFT JOIN matches m ON m.league_name = l.name
            WHERE l.name LIKE '%Argentina%'
            GROUP BY l.name, l.season
            ORDER BY l.season DESC
        """))
        
        print("Estado actual:")
        for row in result.fetchall():
            print(f"  {row[0]} (Season {row[1]}): {row[2]} partidos")
        print()
        
        # 2. Actualizar todos los partidos de "Liga Argentina" a "Liga Profesional Argentina"
        print("Actualizando partidos de 'Liga Argentina' a 'Liga Profesional Argentina'...")
        
        update_result = await session.execute(text("""
            UPDATE matches 
            SET league_name = 'Liga Profesional Argentina'
            WHERE league_name = 'Liga Argentina'
        """))
        
        updated_count = update_result.rowcount
        print(f"[OK] {updated_count} partidos actualizados")
        print()
        
        # 3. Actualizar la season de Liga Profesional Argentina a 2026
        print("Actualizando season de Liga Profesional Argentina a 2026...")
        
        await session.execute(text("""
            UPDATE leagues 
            SET season = 2026
            WHERE name = 'Liga Profesional Argentina'
        """))
        
        print("[OK] Season actualizada")
        print()
        
        # 4. Eliminar la liga "Liga Argentina" vacía
        print("Eliminando liga 'Liga Argentina' vacia...")
        
        await session.execute(text("""
            DELETE FROM leagues 
            WHERE name = 'Liga Argentina'
        """))
        
        print("[OK] Liga eliminada")
        print()
        
        await session.commit()
        
        # 5. Verificar resultado final
        verify_result = await session.execute(text("""
            SELECT l.name, l.season, COUNT(m.id) as num_matches,
                   lem.source, lem.external_id
            FROM leagues l
            LEFT JOIN matches m ON m.league_name = l.name
            LEFT JOIN league_external_mappings lem ON l.id = lem.internal_league_id
            WHERE l.name LIKE '%Argentina%'
            GROUP BY l.name, l.season, lem.source, lem.external_id
        """))
        
        print("Estado final:")
        for row in verify_result.fetchall():
            print(f"  {row[0]} (Season {row[1]}): {row[2]} partidos")
            if row[3]:
                print(f"    Mapeo: {row[3]} -> {row[4]}")
        print()
        
        # 6. Verificar partidos pendientes
        pending_result = await session.execute(text("""
            SELECT COUNT(*) 
            FROM matches 
            WHERE league_name = 'Liga Profesional Argentina'
            AND status = 'NS'
        """))
        
        pending = pending_result.scalar()
        print(f"[OK] {pending} partidos pendientes listos para procesarse")
    
    await db.close()
    
    print()
    print("="*80)
    print("CONSOLIDACION COMPLETADA")
    print("="*80)

if __name__ == '__main__':
    asyncio.run(consolidate_liga_argentina())
