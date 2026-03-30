#!/usr/bin/env python3
"""Agregar partido manualmente a la base de datos."""

import asyncio
import os
import uuid
from datetime import datetime
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()

async def add_match():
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
    
    try:
        await db.initialize()
        
        print(f"\n{'='*80}")
        print("AGREGAR PARTIDO MANUAL - COPA LIBERTADORES")
        print(f"{'='*80}\n")
        
        # Datos del partido
        home_team = "Botafogo"
        away_team = "Barcelona SC"  # Barcelona de Guayaquil
        fecha = datetime(2026, 3, 10, 19, 30)  # 7:30 PM
        
        print(f"Partido: {home_team} vs {away_team}")
        print(f"Fecha: {fecha.strftime('%Y-%m-%d %H:%M')}")
        print(f"Liga: Copa Libertadores 2026\n")
        
        async with db._get_session() as session:
            # Asegurar que la liga existe
            league_uuid = uuid.uuid5(uuid.NAMESPACE_DNS, 'league.13.2026')
            
            check_league = text("""
                SELECT id FROM leagues 
                WHERE external_id = 13 AND season = 2026
            """)
            result = await session.execute(check_league)
            existing_league = result.fetchone()
            
            if not existing_league:
                insert_league = text("""
                    INSERT INTO leagues (id, external_id, name, country, season)
                    VALUES (:id, :external_id, :name, :country, :season)
                """)
                await session.execute(insert_league, {
                    'id': str(league_uuid),
                    'external_id': 13,
                    'name': 'Copa Libertadores',
                    'country': 'South America',
                    'season': 2026
                })
                await session.commit()
                print("✓ Liga creada")
            else:
                league_uuid = existing_league[0]
                print("✓ Liga ya existe")
            
            # Insertar el partido
            # Usar un external_id único basado en los equipos y fecha
            external_id = 9999001  # ID temporal para partidos manuales
            
            insert_query = text("""
                INSERT INTO matches (
                    id, external_id, league_id, league_name,
                    fecha, home_team, away_team, status,
                    home_goals, away_goals
                ) VALUES (
                    gen_random_uuid(), :external_id, :league_id, :league_name,
                    :fecha, :home_team, :away_team, :status,
                    :home_goals, :away_goals
                )
            """)
            
            await session.execute(insert_query, {
                'external_id': external_id,
                'league_id': str(league_uuid),
                'league_name': 'Copa Libertadores',
                'fecha': fecha,
                'home_team': home_team,
                'away_team': away_team,
                'status': 'NS',
                'home_goals': None,
                'away_goals': None
            })
            
            await session.commit()
            print(f"\n✓ Partido agregado exitosamente")
            print(f"\n⚠️  IMPORTANTE:")
            print(f"   1. Necesitas agregar las cuotas manualmente antes de ejecutar el workflow")
            print(f"   2. Usa el script para agregar cuotas o actualiza directamente en la DB")
            print(f"   3. El workflow detectará este partido automáticamente cuando ejecutes:")
            print(f"      py workflow_completo_con_modelo.py")
    
    finally:
        await db.close()

if __name__ == "__main__":
    asyncio.run(add_match())
