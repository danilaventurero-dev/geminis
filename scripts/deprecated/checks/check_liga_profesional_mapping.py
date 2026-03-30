#!/usr/bin/env python3
import asyncio
import os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()

async def check():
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
    
    async with db._get_session() as session:
        # Obtener ID de Liga Profesional Argentina
        r = await session.execute(text("""
            SELECT id, name, season 
            FROM leagues 
            WHERE name = 'Liga Profesional Argentina'
        """))
        liga = r.fetchone()
        
        if not liga:
            print("[!] Liga Profesional Argentina no encontrada")
            await db.close()
            return
        
        liga_id = liga[0]
        print(f"Liga Profesional Argentina:")
        print(f"  ID: {liga_id}")
        print(f"  Season: {liga[2]}")
        print()
        
        # Buscar en league_mapping
        r2 = await session.execute(text("""
            SELECT * FROM league_mapping 
            WHERE league_id = :league_id
        """), {'league_id': liga_id})
        
        mapping = r2.fetchone()
        
        if mapping:
            print("Mapping encontrado:")
            print(f"  {mapping}")
            print()
            
            # Buscar otros leagues con el mismo canonical_league_name
            r3 = await session.execute(text("""
                SELECT league_id, league_name, season, canonical_league_name
                FROM league_mapping
                WHERE canonical_league_name = :canonical
            """), {'canonical': mapping[6]})
            
            print(f"Ligas relacionadas (canonical: '{mapping[6]}'):")
            for row in r3.fetchall():
                print(f"  {row[1]} (Season {row[2]}) - ID: {row[0]}")
        else:
            print("[!] NO HAY MAPPING para Liga Profesional Argentina")
            print()
            print("Esto causa que TeamStatisticsService no encuentre partidos!")
            print()
            print("Mappings de Liga Argentina:")
            r4 = await session.execute(text("""
                SELECT league_id, league_name, season, canonical_league_name
                FROM league_mapping
                WHERE league_name LIKE '%Argentina%'
            """))
            for row in r4.fetchall():
                print(f"  {row[1]} (Season {row[2]}) - ID: {row[0]}")
    
    await db.close()

asyncio.run(check())
