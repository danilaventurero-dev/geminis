"""Check qualifier matches in DB and their data quality."""
import asyncio, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

async def main():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'), port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'), user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'), min_pool_size=1, max_pool_size=3))
    await db.initialize()
    async with db._get_session() as s:
        # Check qualifier/nations league matches
        r = await s.execute(text("""
            SELECT m.home_team, m.away_team, m.status, m.fecha,
                   m.home_team_id, m.away_team_id, m.league_id,
                   l.name as league_name, l.competition_type, l.team_type,
                   mem.external_id as fixture_id
            FROM matches m
            JOIN leagues l ON m.league_id = l.id
            LEFT JOIN match_external_mappings mem ON m.id = mem.internal_match_id AND mem.source = 'api_football'
            WHERE l.competition_type IN ('qualifier', 'tournament_official')
               OR l.name ILIKE '%qualification%' OR l.name ILIKE '%nations%'
            ORDER BY m.fecha
        """))
        rows = r.fetchall()
        print(f"Partidos de selecciones en DB: {len(rows)}\n")
        for row in rows:
            home, away, status, fecha, htid, atid, lid, lname, ctype, ttype, fid = row
            tid_ok = "OK" if htid and atid else "MISSING"
            print(f"  {home} vs {away} ({status}) - {fecha}")
            print(f"    Liga: {lname} | Ctx: {ctype}/{ttype} | TeamIDs: {tid_ok} | Fixture: {fid}")
            if not htid or not atid:
                print(f"    home_team_id={htid}, away_team_id={atid}")

        # Check if these leagues have historical FT matches
        print(f"\n--- Datos historicos por liga de selecciones ---")
        r2 = await s.execute(text("""
            SELECT l.name, l.competition_type,
                   COUNT(CASE WHEN m.status='FT' THEN 1 END) as ft_count,
                   COUNT(CASE WHEN m.status='NS' THEN 1 END) as ns_count
            FROM leagues l
            LEFT JOIN matches m ON m.league_id = l.id
            WHERE l.competition_type IN ('qualifier', 'tournament_official')
               OR l.name ILIKE '%qualification%' OR l.name ILIKE '%nations%'
            GROUP BY l.name, l.competition_type
        """))
        for row in r2.fetchall():
            print(f"  {row[0]} ({row[1]}): FT={row[2]}, NS={row[3]}")

    await db.close()

if __name__ == "__main__":
    asyncio.run(main())
