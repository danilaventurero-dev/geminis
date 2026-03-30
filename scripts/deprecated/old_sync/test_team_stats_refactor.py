"""
Script de prueba rápida para verificar la refactorización de TeamStatisticsService.
"""

import asyncio
from uuid import UUID
from datetime import datetime
from src.team_statistics_service import TeamStatisticsService
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
import os
from dotenv import load_dotenv

load_dotenv()


async def test_refactored_service():
    """Probar el servicio refactorizado con UUIDs."""
    
    # Configurar DB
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
    
    service = TeamStatisticsService(db)
    
    print("=" * 60)
    print("TEST: TeamStatisticsService Refactorizado")
    print("=" * 60)
    
    # Test 1: Buscar un team_id de la base de datos
    print("\n1. Buscando un team_id de ejemplo...")
    async with db._get_session() as session:
        from sqlalchemy import text
        
        query = text("""
            SELECT internal_team_id, team_name
            FROM team_external_mappings
            WHERE season = 2024
            LIMIT 1
        """)
        result = await session.execute(query)
        row = result.fetchone()
        
        if not row:
            print("❌ No se encontraron equipos en team_external_mappings")
            return
        
        test_team_id = row[0]  # Ya es UUID
        test_team_name = row[1]
        print(f"✓ Encontrado: {test_team_name} ({test_team_id})")
    
    # Test 2: Buscar una liga
    print("\n2. Buscando una liga de ejemplo...")
    async with db._get_session() as session:
        query = text("""
            SELECT id, name, season
            FROM leagues
            LIMIT 1
        """)
        result = await session.execute(query)
        row = result.fetchone()
        
        if not row:
            print("❌ No se encontraron ligas")
            return
        
        test_league_id = row[0]  # Ya es UUID
        test_league_name = row[1]
        test_season = row[2]
        print(f"✓ Encontrado: {test_league_name} (season {test_season})")
    
    # Test 3: Llamar al método refactorizado con UUID
    print("\n3. Llamando get_season_statistics() con UUID...")
    try:
        stats = await service.get_season_statistics(
            internal_team_id=test_team_id,
            league_id=test_league_id,
            reference_date=datetime.now(),
            season=test_season
        )
        
        print(f"✓ Estadísticas obtenidas para: {stats.team_name}")
        print(f"  - Partidos en casa: {stats.home_matches_count}")
        print(f"  - Partidos fuera: {stats.away_matches_count}")
        print(f"  - Goles casa (avg): {stats.avg_home_goals_scored}")
        print(f"  - Goles fuera (avg): {stats.avg_away_goals_scored}")
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
    
    # Test 4: Llamar al método refactorizado get_recent_form
    print("\n4. Llamando get_recent_form() con UUID...")
    try:
        form = await service.get_recent_form(
            internal_team_id=test_team_id,
            league_id=test_league_id,
            reference_date=datetime.now(),
            season=test_season
        )
        
        print(f"✓ Forma reciente obtenida para: {form.team_name}")
        print(f"  - Partidos analizados: {form.matches_count}")
        print(f"  - Goles anotados (avg): {form.last5_goals_scored}")
        print(f"  - Goles recibidos (avg): {form.last5_goals_conceded}")
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
    
    # Test 5: Probar método deprecado (debe funcionar pero con warning)
    print("\n5. Probando método deprecado get_season_statistics_by_name()...")
    try:
        stats = await service.get_season_statistics_by_name(
            team_name=test_team_name,
            league_id=test_league_id,
            reference_date=datetime.now(),
            season=test_season
        )
        
        print(f"✓ Método deprecado funciona (con warning esperado)")
        print(f"  - Equipo: {stats.team_name}")
        print(f"  - Partidos: {stats.home_matches_count + stats.away_matches_count}")
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
    
    print("\n" + "=" * 60)
    print("TESTS COMPLETADOS")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(test_refactored_service())
