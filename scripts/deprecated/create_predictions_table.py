"""
Crear tabla match_predictions para tracking de todas las predicciones.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.db_models import Base, MatchPredictionORM
from src.logging_config import setup_logging, get_logger


async def main():
    """Crear tabla match_predictions."""
    
    print("\n" + "="*80)
    print("CREAR TABLA MATCH_PREDICTIONS")
    print("="*80 + "\n")
    
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    setup_logging(
        log_level=config.logging.level,
        log_dir="logs",
        max_bytes=config.logging.max_file_size_mb * 1024 * 1024
    )
    
    logger = get_logger(__name__)
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    try:
        # Crear tabla
        async with db_manager._engine.begin() as conn:
            await conn.run_sync(MatchPredictionORM.__table__.create, checkfirst=True)
        
        print("✓ Tabla match_predictions creada exitosamente\n")
        print("Columnas:")
        print("  - match_id, home_team, away_team, league_name, match_date")
        print("  - expected_home_goals, expected_away_goals")
        print("  - model_prob_over_25, model_prob_under_25")
        print("  - market_odds_over_25, market_odds_under_25")
        print("  - implied_prob_over_25, implied_prob_under_25")
        print("  - edge_over, edge_under")
        print("  - closing_odds_over_25, closing_odds_under_25")
        print("  - clv_over, clv_under")
        print("  - actual_home_goals, actual_away_goals, actual_total_goals")
        print("  - actual_over_25 (OVER/UNDER)")
        print("\n" + "="*80 + "\n")
        
    finally:
        await db_manager.close()


if __name__ == '__main__':
    asyncio.run(main())
