#!/usr/bin/env python3
"""
Test rápido para ver qué partidos encuentra el workflow.
"""

import asyncio
import os
from dotenv import load_dotenv

load_dotenv()

async def test_workflow_matches():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.workflow.match_retriever import MatchRetriever
    from src.timezone_utils import get_chile_today, format_chile_time, get_chile_now
    from sqlalchemy import text
    
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        min_pool_size=1,
        max_pool_size=5
    ))
    
    await db.initialize()
    
    now_chile = get_chile_now()
    today_chile = get_chile_today()
    
    print('\n' + '='*80)
    print('TEST: PARTIDOS QUE ENCUENTRA EL WORKFLOW')
    print('='*80 + '\n')
    
    print(f"Hora actual Chile: {now_chile.strftime('%Y-%m-%d %H:%M:%S %Z')}")
    print(f"Hoy en Chile: {today_chile}\n")
    
    # Obtener ligas con partidos
    async with db._get_session() as session:
        query = text("""
            SELECT DISTINCT league_name 
            FROM matches 
            WHERE status = 'NS'
        """)
        result = await session.execute(query)
        synced_competitions = [row[0] for row in result.fetchall()]
    
    print(f"Ligas sincronizadas: {len(synced_competitions)}")
    print(f"  {', '.join(synced_competitions[:5])}...\n")
    
    # Usar MatchRetriever
    retriever = MatchRetriever(db, synced_competitions)
    matches = await retriever.get_todays_matches()
    
    print(f"{'='*80}")
    print(f"PARTIDOS ENCONTRADOS: {len(matches)}")
    print(f"{'='*80}\n")
    
    if not matches:
        print("❌ No se encontraron partidos\n")
    else:
        for i, match in enumerate(matches, 1):
            hora_chile = format_chile_time(match.kickoff_time)
            print(f"{i}. {match.competition}")
            print(f"   {match.home_team} vs {match.away_team}")
            print(f"   Hora Chile: {hora_chile}")
            print()
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(test_workflow_matches())
