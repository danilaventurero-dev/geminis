#!/usr/bin/env python3
"""
Script para crear el mapeo faltante de Liga Argentina a API-Football.

Problema: Liga Argentina (season 2026) tiene 1,780 partidos pero no tiene mapeo a API-Football.
Solución: Crear el mapeo usando el mismo external_id (128) que Liga Profesional Argentina.
"""

import asyncio
import os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()

async def fix_liga_argentina_mapping():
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
    print("CREANDO MAPEO DE LIGA ARGENTINA A API-FOOTBALL")
    print("="*80)
    print()
    
    async with db._get_session() as session:
        # 1. Obtener ID de Liga Argentina (season 2026)
        result = await session.execute(text("""
            SELECT id, name, season 
            FROM leagues 
            WHERE name = 'Liga Argentina' AND season = 2026
        """))
        liga_row = result.fetchone()
        
        if not liga_row:
            print("[!] No se encontro Liga Argentina season 2026")
            await db.close()
            return
        
        liga_id = liga_row[0]
        print(f"Liga encontrada: {liga_row[1]} (Season {liga_row[2]})")
        print(f"ID: {liga_id}")
        print()
        
        # 2. Verificar si ya tiene mapeo
        check_result = await session.execute(text("""
            SELECT COUNT(*) 
            FROM league_external_mappings 
            WHERE internal_league_id = :liga_id
        """), {'liga_id': liga_id})
        
        count = check_result.scalar()
        
        if count > 0:
            print("[OK] La liga ya tiene mapeo")
            await db.close()
            return
        
        # 3. Crear mapeo a API-Football
        # Liga Argentina en API-Football tiene ID 128 (igual que Liga Profesional Argentina)
        print("Creando mapeo a API-Football (external_id: 128)...")
        
        await session.execute(text("""
            INSERT INTO league_external_mappings 
            (internal_league_id, source, external_id, created_at, updated_at)
            VALUES 
            (:liga_id, 'api_football', '128', NOW(), NOW())
        """), {'liga_id': liga_id})
        
        await session.commit()
        
        print("[OK] Mapeo creado exitosamente")
        print()
        
        # 4. Verificar
        verify_result = await session.execute(text("""
            SELECT internal_league_id, source, external_id 
            FROM league_external_mappings 
            WHERE internal_league_id = :liga_id
        """), {'liga_id': liga_id})
        
        print("Mapeos de Liga Argentina:")
        for row in verify_result.fetchall():
            print(f"  Source: {row[1]}, External ID: {row[2]}")
        
        # 5. Contar partidos que ahora pueden procesarse
        matches_result = await session.execute(text("""
            SELECT COUNT(*) 
            FROM matches m
            JOIN leagues l ON m.league_name = l.name
            WHERE l.id = :liga_id
            AND m.status = 'NS'
        """), {'liga_id': liga_id})
        
        pending_matches = matches_result.scalar()
        print()
        print(f"[OK] {pending_matches} partidos pendientes ahora pueden procesarse")
    
    await db.close()
    
    print()
    print("="*80)
    print("PROCESO COMPLETADO")
    print("="*80)

if __name__ == '__main__':
    asyncio.run(fix_liga_argentina_mapping())
