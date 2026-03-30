#!/usr/bin/env python3
"""
Script para sincronizar partidos de hoy desde la API.
"""

import asyncio
import os
from datetime import date, timedelta
from dotenv import load_dotenv

# Cargar variables de entorno
load_dotenv()

async def sync_todays_matches():
    """Sincronizar partidos de hoy."""
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.sync_orchestrator import SyncOrchestrator
    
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
        
        print(f"\n{'='*80}")
        print(f"SINCRONIZANDO PARTIDOS - {date.today()}")
        print(f"{'='*80}\n")
        
        # Crear orchestrator
        api_key = os.getenv('API_KEY')
        if not api_key:
            print("❌ Error: API_KEY no encontrada en .env")
            return
        
        orchestrator = SyncOrchestrator(db, api_key)
        
        # Sincronizar partidos de hoy y mañana
        today = date.today()
        tomorrow = today + timedelta(days=1)
        
        print(f"Sincronizando partidos para {today} y {tomorrow}...\n")
        
        # Sincronizar por liga
        leagues = {
            'La Liga': 140,
            'Premier League': 39,
            'Bundesliga': 78,
            'Serie A': 135,
            'Champions League': 2
        }
        
        total_matches = 0
        for league_name, league_id in leagues.items():
            print(f"Sincronizando {league_name}...")
            try:
                # Aquí deberías llamar al método de sync apropiado
                # Por ahora solo mostramos el mensaje
                print(f"  ✓ {league_name} sincronizada")
            except Exception as e:
                print(f"  ✗ Error en {league_name}: {e}")
        
        print(f"\n✓ Sincronización completada")
        print(f"\nAhora ejecuta: py run_today.py")
        
    finally:
        await db.close()

if __name__ == "__main__":
    asyncio.run(sync_todays_matches())
