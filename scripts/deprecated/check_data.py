"""Script rápido para verificar datos en la BD."""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.database_manager import DatabaseManager
from src.configuration_manager import ConfigurationManager
from sqlalchemy import select, func
from src.db_models import MatchORM, LeagueORM


async def main():
    config = ConfigurationManager.load()._config
    db = DatabaseManager(config.database)
    await db.initialize()
    
    async with db._get_session() as session:
        # Total de partidos
        result = await session.execute(select(func.count(MatchORM.id)))
        total = result.scalar()
        print(f"Total de partidos en BD: {total}")
        
        # Partidos con xG
        result = await session.execute(
            select(func.count(MatchORM.id)).where(MatchORM.home_xg.isnot(None))
        )
        xg_count = result.scalar()
        print(f"Partidos con xG: {xg_count}")
        
        # Ligas
        result = await session.execute(select(func.count(LeagueORM.id)))
        leagues = result.scalar()
        print(f"Ligas en BD: {leagues}")
        
        # Partidos por liga
        result = await session.execute(
            select(LeagueORM.name, LeagueORM.season, func.count(MatchORM.id))
            .join(MatchORM, LeagueORM.id == MatchORM.league_id)
            .group_by(LeagueORM.name, LeagueORM.season)
        )
        print("\nPartidos por liga:")
        for name, season, count in result:
            print(f"  {name} ({season}): {count} partidos")
    
    await db.close()


if __name__ == '__main__':
    asyncio.run(main())
