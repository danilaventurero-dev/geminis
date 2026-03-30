#!/usr/bin/env python3
"""Script para verificar partidos de hoy y sus odds en API-Football."""

import asyncio
import os
from datetime import date
from sqlalchemy import text
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig

load_dotenv()


async def check_todays_matches():
    """Verificar partidos de hoy y sus odds."""
    # Configuración de base de datos
    db_config = DatabaseConfig(
        host=os.getenv('DB_HOST', 'localhost'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'sports_betting'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'root'),
        min_pool_size=1,
        max_pool_size=5
    )
    
    db = DatabaseManager(db_config)
    
    try:
        await db.initialize()
        
        # Obtener partidos de hoy
        async with db._get_session() as session:
            today = date.today()
            
            print(f"\n🔍 Buscando partidos para hoy: {today}\n")
            
            # Consultar partidos de hoy
            query = text("""
                SELECT 
                    m.id,
                    m.home_team,
                    m.away_team,
                    m.league_name,
                    m.fecha,
                    m.external_id,
                    m.odds_over_25,
                    m.odds_under_25
                FROM matches m
                WHERE DATE(m.fecha) = :today
                ORDER BY m.league_name, m.fecha
            """)
            
            result = await session.execute(query, {'today': today})
            matches = result.fetchall()
            
            print(f"✅ Encontrados {len(matches)} partidos\n")
            
            # Agrupar por liga
            by_league = {}
            for match in matches:
                league = match[3]
                if league not in by_league:
                    by_league[league] = []
                by_league[league].append(match)
            
            # Mostrar por liga
            for league, league_matches in by_league.items():
                print(f"\n📊 {league} ({len(league_matches)} partidos)")
                print("=" * 80)
                
                for match in league_matches:
                    match_id = match[0]
                    home = match[1]
                    away = match[2]
                    fecha = match[4]
                    external_id = match[5]
                    odds_over = match[6]
                    odds_under = match[7]
                    
                    has_odds = odds_over is not None and odds_under is not None
                    
                    print(f"\n   {home} vs {away}")
                    print(f"   Fecha: {fecha}")
                    print(f"   ID Interno: {match_id}")
                    print(f"   ID API-Football (external_id): {external_id}")
                    print(f"   Tiene Odds: {'✅ Sí' if has_odds else '❌ No'}")
                    
                    if has_odds:
                        print(f"   Odds Over 2.5: {odds_over}")
                        print(f"   Odds Under 2.5: {odds_under}")
                    
                    if not external_id:
                        print(f"   ⚠️  NO tiene ID de API-Football")
                    elif not has_odds:
                        print(f"   ⚠️  NO tiene odds en la DB")
            
            print("\n" + "=" * 80)
            print(f"\nResumen:")
            print(f"  Total partidos: {len(matches)}")
            print(f"  Ligas: {len(by_league)}")
            
            # Contar partidos sin odds
            without_odds = sum(1 for m in matches if m[6] is None or m[7] is None)
            print(f"  Partidos sin odds: {without_odds}")
            
    finally:
        await db.close()


if __name__ == '__main__':
    asyncio.run(check_todays_matches())
