import asyncio
from src.database_manager import DatabaseManager
from src.configuration_manager import ConfigurationManager
from sqlalchemy import text

async def check():
    cm = ConfigurationManager.load()
    db = DatabaseManager(cm.get_database_config())
    
    async with db._get_session() as session:
        # Check matches in "Liga Argentina" (the old one without mapping)
        result = await session.execute(text("""
            SELECT COUNT(*) 
            FROM matches 
            WHERE league_id = 'ed207d63-0762-4f5f-9a35-fbb3e7242edc'
        """))
        count = result.scalar()
        print(f"Partidos en 'Liga Argentina' (sin mapeo): {count}")
        
        # Check matches in "Liga Profesional Argentina" (the correct one with mapping)
        result2 = await session.execute(text("""
            SELECT COUNT(*) 
            FROM matches 
            WHERE league_id = '259f4632-6ab4-5fdc-8dbf-7fb0f6b85360'
        """))
        count2 = result2.scalar()
        print(f"Partidos en 'Liga Profesional Argentina' (con mapeo): {count2}")
        
        if count > 0:
            print(f"\n⚠️  PROBLEMA: Hay {count} partidos en la liga sin mapeo")
            print("Solución: Eliminar la liga 'Liga Argentina' vacía")

asyncio.run(check())
