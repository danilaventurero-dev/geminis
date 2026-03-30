#!/usr/bin/env python3
import asyncio, os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text
load_dotenv()

async def update():
    db_config = DatabaseConfig(host=os.getenv('DB_HOST','localhost'),port=int(os.getenv('DB_PORT',5432)),database=os.getenv('DB_NAME','sports_betting'),user=os.getenv('DB_USER','postgres'),password=os.getenv('DB_PASSWORD','root'),min_pool_size=1,max_pool_size=5)
    db = DatabaseManager(db_config)
    await db.initialize()
    
    async with db._get_session() as session:
        # Actualizar el partido
        query = text("""
            UPDATE matches
            SET status = 'FT', home_goals = 2, away_goals = 1
            WHERE external_id = 1492159
        """)
        result = await session.execute(query)
        print(f"Partido actualizado: {result.rowcount} filas")
        
        # Actualizar el pick
        query2 = text("""
            UPDATE value_picks vp
            SET actual_goals = 3,
                result = CASE 
                    WHEN vp.bet_type = 'over' AND 3 > vp.goal_line THEN 'won'
                    WHEN vp.bet_type = 'under' AND 3 < vp.goal_line THEN 'won'
                    WHEN 3 = vp.goal_line THEN 'void'
                    ELSE 'lost'
                END,
                profit_loss = CASE
                    WHEN 3 = vp.goal_line THEN 0
                    WHEN (vp.bet_type = 'over' AND 3 > vp.goal_line) OR (vp.bet_type = 'under' AND 3 < vp.goal_line) 
                        THEN vp.stake * (COALESCE(vp.closing_odds, vp.opening_odds) - 1)
                    ELSE -vp.stake
                END
            FROM matches m
            WHERE vp.match_id = m.id
            AND m.external_id = 1492159
            AND vp.result IS NULL
        """)
        result2 = await session.execute(query2)
        print(f"Pick actualizado: {result2.rowcount} filas")
        
        await session.commit()
    
    await db.close()
    print("\nActualización completada")

asyncio.run(update())
