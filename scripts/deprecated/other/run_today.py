#!/usr/bin/env python3
"""
Script para ejecutar el workflow del día actual.
"""

import asyncio
import os
from datetime import date
from dotenv import load_dotenv

# Cargar variables de entorno
load_dotenv()

async def get_todays_matches():
    """Obtener partidos de hoy."""
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.workflow.match_retriever import MatchRetriever
    
    # Crear configuración de base de datos
    db_config = DatabaseConfig(
        host=os.getenv('DB_HOST', 'localhost'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'sports_betting'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'root'),
        min_pool_size=int(os.getenv('DB_POOL_MIN_SIZE', 5)),
        max_pool_size=int(os.getenv('DB_POOL_MAX_SIZE', 20))
    )
    
    # Crear database manager
    db = DatabaseManager(db_config)
    
    try:
        # Inicializar conexión
        await db.initialize()
        
        # Competiciones sincronizadas (según la base de datos)
        synced_competitions = [
            'La Liga',
            'Premier League',
            'Bundesliga',
            'Serie A',
            'UEFA Champions League'  # Nombre correcto en la DB
        ]
        
        # Obtener partidos de hoy
        retriever = MatchRetriever(db, synced_competitions)
        matches = await retriever.get_todays_matches()
        
        print(f"\n{'='*80}")
        print(f"PARTIDOS DE HOY - {date.today()}")
        print(f"{'='*80}\n")
        
        if not matches:
            print("❌ No hay partidos programados para hoy en la base de datos.")
            print("\nPosibles razones:")
            print("1. No se han sincronizado partidos para hoy")
            print("2. La base de datos está vacía")
            print("3. Los partidos son de otra fecha")
            print("\nSolución: Ejecuta el sync de partidos primero")
            return []
        
        print(f"Total de partidos: {len(matches)}\n")
        
        for i, match in enumerate(matches, 1):
            print(f"{i}. {match.home_team} vs {match.away_team}")
            print(f"   Competición: {match.competition}")
            print(f"   Match ID: {match.match_id}")
            print(f"   Hora: {match.kickoff_time}")
            print()
        
        return matches
        
    finally:
        await db.close()

if __name__ == "__main__":
    matches = asyncio.run(get_todays_matches())
    
    if matches:
        print(f"\n{'='*80}")
        print("SIGUIENTE PASO:")
        print(f"{'='*80}\n")
        print("1. Busca las cuotas manualmente en tu bookmaker para estos partidos")
        print("2. Anota TODAS las goal lines disponibles para cada partido")
        print("3. Crea un archivo odds_input.csv con los datos")
        print("4. Ejecuta: py load_odds.py")
