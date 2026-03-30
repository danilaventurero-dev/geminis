"""
Verificar las fechas exactas de los partidos de Champions League.
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.db_models import LeagueORM, MatchORM
from src.logging_config import setup_logging
from sqlalchemy import select


async def main():
    """Verificar fechas de partidos."""
    
    print("\n" + "="*80)
    print("FECHAS DE PARTIDOS - CHAMPIONS LEAGUE")
    print("="*80 + "\n")
    
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    
    setup_logging(
        log_level=config.logging.level,
        log_dir="logs",
        max_bytes=config.logging.max_file_size_mb * 1024 * 1024
    )
    
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    try:
        # Obtener todos los partidos de Champions próximos
        async with db_manager._get_session() as session:
            stmt = select(MatchORM, LeagueORM).join(
                LeagueORM, MatchORM.league_id == LeagueORM.id
            ).where(
                MatchORM.status == 'NS',
                LeagueORM.external_id == 2001  # Champions League
            ).order_by(MatchORM.fecha).limit(10)
            
            result = await session.execute(stmt)
            matches_with_leagues = result.all()
        
        now = datetime.now()
        today = now.date()
        
        print(f"Fecha/Hora actual del sistema: {now.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"Fecha de hoy: {today}\n")
        print("="*80)
        print("PRÓXIMOS 10 PARTIDOS DE CHAMPIONS LEAGUE:")
        print("="*80 + "\n")
        
        for i, (match, league) in enumerate(matches_with_leagues, 1):
            match_date = match.fecha.date()
            match_time = match.fecha.strftime('%H:%M')
            
            # Determinar si es hoy, mañana, etc.
            days_diff = (match_date - today).days
            
            if days_diff == 0:
                day_label = "HOY"
            elif days_diff == 1:
                day_label = "MAÑANA"
            elif days_diff == -1:
                day_label = "AYER"
            else:
                day_label = f"En {days_diff} días" if days_diff > 0 else f"Hace {abs(days_diff)} días"
            
            print(f"{i:2d}. {match_date} {match_time} ({day_label})")
            print(f"    {match.home_team} vs {match.away_team}")
            print()
        
    finally:
        await db_manager.close()


if __name__ == '__main__':
    asyncio.run(main())
