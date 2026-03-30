import asyncio
from src.database_manager import DatabaseManager
from sqlalchemy import text

async def check():
    db = DatabaseManager()
    
    async with db._get_session() as session:
        # Get table structure
        result = await session.execute(text("""
            SELECT column_name, data_type 
            FROM information_schema.columns 
            WHERE table_name = 'league_mapping'
            ORDER BY ordinal_position
        """))
        
        print("Estructura de league_mapping:")
        for row in result.fetchall():
            print(f"  {row[0]}: {row[1]}")
        
        print("\nPrimeros 5 registros:")
        result2 = await session.execute(text("SELECT * FROM league_mapping LIMIT 5"))
        for row in result2.fetchall():
            print(f"  {row}")

asyncio.run(check())
