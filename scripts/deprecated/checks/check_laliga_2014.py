#!/usr/bin/env python3
"""Verificar partidos de La Liga con external_id 2014."""

import asyncio, os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text
load_dotenv()

async def check():
    db_config = DatabaseConfig(host=os.getenv('DB_HOST','localhost'),port=int(os.getenv('DB_PORT',5432)),database=os.getenv('DB_NAME','sports_betting'),user=os.getenv('DB_USER','postgres'),password=os.getenv('DB_PASSWORD','root'),min_pool_size=1,max_pool_size=5)
    db = DatabaseManager(db_config)
    await db.initialize()
    
    async with db._get_session() as session:
        # Obtener ID de la liga incorrecta
        query = text("SELECT id FROM leagues WHERE external_id = 2014")
        result = await session.execute(query, {})
        wrong_league = result.fetchone()
        
        if not wrong_league:
            print("No existe liga con external_id=2014")
            await db.close()
            return
        
        # Ver partidos
        query = text("""
            SELECT home_team, away_team, fecha, status, external_id
            FROM matches
            WHERE league_id = :league_id AND status = 'NS'
            ORDER BY fecha
            LIMIT 10
        """)
        result = await session.execute(query, {'league_id': str(wrong_league[0])})
        matches = result.fetchall()
        
        print(f"\n{'='*80}")
        print(f"PARTIDOS DE LA LIGA CON EXTERNAL_ID=2014")
        print(f"{'='*80}\n")
        
        for m in matches:
            print(f"{m[0]} vs {m[1]}")
            print(f"  Fecha: {m[2]} | Status: {m[3]} | ext_id: {m[4]}\n")
        
        # Mover a la liga correcta
        query = text("SELECT id FROM leagues WHERE external_id = 140")
        result = await session.execute(query, {})
        correct_league = result.fetchone()
        
        if correct_league:
            query = text("""
                UPDATE matches
                SET league_id = :correct_league_id
                WHERE league_id = :wrong_league_id
            """)
            result = await session.execute(query, {
                'correct_league_id': str(correct_league[0]),
                'wrong_league_id': str(wrong_league[0])
            })
            moved = result.rowcount
            
            # Eliminar liga incorrecta
            query = text("DELETE FROM leagues WHERE id = :league_id")
            await session.execute(query, {'league_id': str(wrong_league[0])})
            
            await session.commit()
            
            print(f"[OK] Movidos {moved} partidos a La Liga correcta (external_id=140)")
            print(f"[OK] Liga incorrecta eliminada")
    
    await db.close()

asyncio.run(check())
