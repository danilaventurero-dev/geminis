#!/usr/bin/env python3
"""Corregir external_ids incorrectos de ligas."""

import asyncio, os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text
load_dotenv()

# Mapeo de external_ids incorrectos a correctos (API-Football)
CORRECTIONS = {
    2002: 78,   # Bundesliga
    2014: 140,  # La Liga
    2019: 135,  # Serie A
    2021: 39,   # Premier League
    2001: 2,    # Champions League
}

async def fix():
    db_config = DatabaseConfig(host=os.getenv('DB_HOST','localhost'),port=int(os.getenv('DB_PORT',5432)),database=os.getenv('DB_NAME','sports_betting'),user=os.getenv('DB_USER','postgres'),password=os.getenv('DB_PASSWORD','root'),min_pool_size=1,max_pool_size=5)
    db = DatabaseManager(db_config)
    await db.initialize()
    
    print(f"\n{'='*80}")
    print("CORRIGIENDO EXTERNAL_IDS DE LIGAS")
    print(f"{'='*80}\n")
    
    async with db._get_session() as session:
        for wrong_id, correct_id in CORRECTIONS.items():
            # Verificar si existe liga con ID incorrecto
            query = text("""
                SELECT id, name, external_id
                FROM leagues
                WHERE external_id = :wrong_id
            """)
            result = await session.execute(query, {'wrong_id': wrong_id})
            wrong_league = result.fetchone()
            
            if not wrong_league:
                print(f"[SKIP] No existe liga con external_id={wrong_id}")
                continue
            
            # Verificar si existe liga con ID correcto
            query = text("""
                SELECT id, name, external_id
                FROM leagues
                WHERE external_id = :correct_id
            """)
            result = await session.execute(query, {'correct_id': correct_id})
            correct_league = result.fetchone()
            
            if correct_league:
                # Mover partidos de liga incorrecta a liga correcta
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
                
                print(f"[OK] {wrong_league[1]}: Movidos {moved} partidos de external_id={wrong_id} a {correct_id}")
                print(f"     Liga incorrecta eliminada")
            else:
                # Solo actualizar external_id
                query = text("""
                    UPDATE leagues
                    SET external_id = :correct_id
                    WHERE id = :league_id
                """)
                await session.execute(query, {
                    'correct_id': correct_id,
                    'league_id': str(wrong_league[0])
                })
                
                print(f"[OK] {wrong_league[1]}: external_id actualizado de {wrong_id} a {correct_id}")
        
        await session.commit()
    
    print(f"\n{'='*80}")
    print("VERIFICANDO RESULTADO")
    print(f"{'='*80}\n")
    
    async with db._get_session() as session:
        query = text("""
            SELECT l.name, l.external_id, COUNT(m.id) as matches
            FROM leagues l
            LEFT JOIN matches m ON m.league_id = l.id
            WHERE m.status = 'NS'
            GROUP BY l.name, l.external_id
            ORDER BY l.name
        """)
        result = await session.execute(query, {})
        leagues = result.fetchall()
        
        for l in leagues:
            print(f"{l[0]}: external_id={l[1]} ({l[2]} partidos)")
    
    await db.close()

asyncio.run(fix())
