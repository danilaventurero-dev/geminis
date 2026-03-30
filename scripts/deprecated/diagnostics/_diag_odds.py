"""Diagnóstico: por qué estos partidos no tienen odds."""
import asyncio, os
from dotenv import load_dotenv; load_dotenv()
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

async def diag():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'),
        port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'),
        user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'),
        min_pool_size=1, max_pool_size=5
    ))
    
    problems = [
        ("Manchester United FC", "Aston Villa FC"),
        ("Crystal Palace FC", "Leeds United FC"),
        ("Nottingham Forest FC", "Fulham FC"),
        ("Liverpool FC", "Tottenham Hotspur FC"),
        ("Hellas Verona FC", "Genoa CFC"),
        ("AC Pisa 1909", "Cagliari Calcio"),
        ("US Sassuolo Calcio", "Bologna FC 1909"),
        ("Como 1907", "AS Roma"),
        ("SS Lazio", "AC Milan"),
    ]
    
    async with db._get_session() as session:
        for home, away in problems:
            # Get match info
            r = await session.execute(text("""
                SELECT m.id::text, m.home_team, m.away_team, m.fecha, m.league_name
                FROM matches m
                WHERE m.home_team = :home AND m.away_team = :away
                AND m.status = 'NS'
                ORDER BY m.fecha DESC LIMIT 1
            """), {'home': home, 'away': away})
            row = r.fetchone()
            if not row:
                print(f"❌ {home} vs {away} → NO ENCONTRADO")
                print()
                continue
            
            mid = row[0]
            
            # Get mapping
            r2 = await session.execute(text("""
                SELECT external_id FROM match_external_mappings
                WHERE internal_match_id::text = :mid AND source = 'api_football'
            """), {'mid': mid})
            mapping = r2.fetchone()
            
            # Get odds count
            r3 = await session.execute(text("""
                SELECT COUNT(*) FROM odds_data WHERE match_id = :mid
            """), {'mid': mid})
            odds_count = r3.scalar()
            
            print(f"{row[1]} vs {row[2]} ({row[4]})")
            print(f"  match_id: {mid}")
            print(f"  fixture_id: {mapping[0] if mapping else 'SIN MAPPING'}")
            print(f"  fecha: {row[3]}")
            print(f"  odds en DB: {odds_count}")
            print()
    
    await db.close()

asyncio.run(diag())
