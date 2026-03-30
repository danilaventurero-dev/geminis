import asyncio
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.database_manager import DatabaseManager
from src.configuration_manager import ConfigurationManager
from src.db_models import MatchORM
from sqlalchemy import select

async def main():
    config = ConfigurationManager.load()
    db = DatabaseManager(config._config.database)
    await db.initialize()
    
    async with db._get_session() as s:
        stmt = select(MatchORM).where(
            MatchORM.round.in_([29, 30])
        ).order_by(MatchORM.round, MatchORM.fecha)
        
        result = await s.execute(stmt)
        matches = result.scalars().all()
        
        print(f'\nTotal partidos jornadas 29-30: {len(matches)}\n')
        
        for m in matches:
            print(f'J{m.round}: {m.home_team} vs {m.away_team}')
            print(f'  Fecha: {m.fecha.strftime("%Y-%m-%d %H:%M")} | Status: {m.status}')
            if m.status == 'FT':
                print(f'  Resultado: {m.home_goals}-{m.away_goals}')
            print()
    
    await db.close()

asyncio.run(main())
