"""Check team mappings in database."""
import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig

load_dotenv()

async def main():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        min_pool_size=2,
        max_pool_size=5
    ))
    await db.initialize()
    
    async with db._get_session() as session:
        # Total mappings
        result = await session.execute(text('SELECT COUNT(*) FROM team_external_mappings'))
        print(f'Total team mappings: {result.scalar()}')
        
        # Unique teams
        result = await session.execute(text('SELECT COUNT(DISTINCT internal_team_id) FROM team_external_mappings'))
        print(f'Unique teams: {result.scalar()}')
        
        # By source
        result = await session.execute(text('SELECT source, COUNT(*) FROM team_external_mappings GROUP BY source'))
        print('\nBy source:')
        for row in result:
            print(f'  {row[0]}: {row[1]}')
        
        # Sample mappings
        result = await session.execute(text('SELECT team_name, source, external_id FROM team_external_mappings LIMIT 10'))
        print('\nSample mappings:')
        for row in result:
            print(f'  {row[0]} ({row[1]}): {row[2]}')
    
    await db.close()

asyncio.run(main())
