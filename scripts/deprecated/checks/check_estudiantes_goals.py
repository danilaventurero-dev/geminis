import asyncio
from uuid import UUID
from src.database_manager import DatabaseManager
from src.configuration_manager import ConfigurationManager
from sqlalchemy import text

async def check():
    config_manager = ConfigurationManager.load()
    db = DatabaseManager(config_manager.get_database_config())
    
    team_id = UUID('88283502-ed0e-4002-96f5-eb5d1a1b0bbb')  # ESTUDIANTES
    league_id = UUID('259f4632-6ab4-5fdc-8dbf-7fb0f6b85360')  # Liga Profesional Argentina
    
    async with db._get_session() as session:
        result = await session.execute(text("""
            SELECT id, home_team, away_team, home_goals, away_goals, fecha, status
            FROM matches
            WHERE (home_team_id = :team_id OR away_team_id = :team_id)
            AND league_id = :league_id
            AND status = 'FT'
            ORDER BY fecha DESC
            LIMIT 10
        """), {
            'team_id': str(team_id),
            'league_id': str(league_id)
        })
        
        matches = result.fetchall()
        
        print(f"Últimos 10 partidos de ESTUDIANTES L.P. (status=FT):")
        for m in matches:
            print(f"  {m[1]} {m[3]} - {m[4]} {m[2]} | Fecha: {m[5]} | Status: {m[6]}")

asyncio.run(check())
