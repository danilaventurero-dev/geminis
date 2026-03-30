import asyncio
from src.database_manager import DatabaseManager
from src.configuration_manager import ConfigurationManager
from src.domain.services.external_id_mapper import ExternalIdMapper, EntityType, DataSource
from src.infrastructure.database.external_id_mapping_repository import ExternalIdMappingRepository
from sqlalchemy import text

async def check():
    cm = ConfigurationManager.load()
    db = DatabaseManager(cm.get_database_config())
    
    async with db._get_session() as session:
        # Find all leagues with "Argentina" in name
        result = await session.execute(text("""
            SELECT id, name, season
            FROM leagues
            WHERE name LIKE '%Argentina%'
            ORDER BY season DESC
        """))
        
        leagues = result.fetchall()
        print("Ligas con 'Argentina' en el nombre:")
        for league in leagues:
            print(f"  {league[1]} (season {league[2]}) - ID: {league[0]}")
        
        print("\nVerificando mappings a API-Football:")
        repo = ExternalIdMappingRepository(db)
        mapper = ExternalIdMapper(repo)
        
        for league in leagues:
            ext_id = await mapper.get_external_id(
                EntityType.LEAGUE,
                DataSource.API_FOOTBALL,
                league[0]
            )
            status = "✅" if ext_id else "❌"
            print(f"{status} {league[1]} (season {league[2]}): external_id = {ext_id}")

asyncio.run(check())
