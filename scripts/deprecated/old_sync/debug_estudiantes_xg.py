#!/usr/bin/env python3
"""Debug por qué ESTUDIANTES vs LANUS no puede calcular xG."""

import asyncio
import os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text
from uuid import UUID

load_dotenv()

async def debug_estudiantes():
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
    
    print("="*80)
    print("DEBUG: ESTUDIANTES L.P. vs LANUS - Por qué no calcula xG?")
    print("="*80)
    print()
    
    async with db._get_session() as session:
        # 1. Obtener el partido
        result = await session.execute(text("""
            SELECT m.id, m.home_team, m.away_team, m.home_team_id, m.away_team_id,
                   m.league_name, l.id as league_id, l.season
            FROM matches m
            JOIN leagues l ON m.league_name = l.name
            WHERE m.home_team LIKE '%ESTUDIANTES L.P.%'
            AND m.away_team LIKE '%LANUS%'
            AND m.status = 'NS'
            ORDER BY m.fecha DESC
            LIMIT 1
        """))
        
        match = result.fetchone()
        if not match:
            print("[!] No se encontro el partido")
            await db.close()
            return
        
        match_id, home_team, away_team, home_team_id, away_team_id, league_name, league_id, season = match
        
        print(f"Partido encontrado:")
        print(f"  {home_team} vs {away_team}")
        print(f"  Liga: {league_name} (Season {season})")
        print(f"  home_team_id: {home_team_id}")
        print(f"  away_team_id: {away_team_id}")
        print()
        
        # 2. Verificar team mappings
        print("Team Mappings:")
        for team_id, team_name in [(home_team_id, home_team), (away_team_id, away_team)]:
            result2 = await session.execute(text("""
                SELECT team_name, team_name_normalized, season, source
                FROM team_external_mappings
                WHERE internal_team_id = :team_id
                ORDER BY season DESC
            """), {'team_id': team_id})
            
            mappings = result2.fetchall()
            print(f"\n  {team_name} (UUID: {team_id}):")
            if mappings:
                for m in mappings:
                    print(f"    Season {m[2]}: '{m[0]}' (normalized: '{m[1]}') - {m[3]}")
            else:
                print(f"    [!] NO HAY MAPPINGS")
        
        print()
        print("="*80)
        print("VERIFICANDO DATOS HISTORICOS")
        print("="*80)
        print()
        
        # 3. Contar partidos históricos usando UUIDs (como lo hace el modelo)
        print("Partidos historicos usando UUIDs (como el modelo xG):")
        
        for team_id, team_name in [(home_team_id, "ESTUDIANTES L.P."), (away_team_id, "LANUS")]:
            # Query exacta que usa TeamStatisticsService
            result3 = await session.execute(text("""
                SELECT COUNT(*) as total,
                       COUNT(CASE WHEN m.status = 'FT' THEN 1 END) as finalizados
                FROM matches m
                JOIN leagues l ON m.league_name = l.name
                WHERE (m.home_team_id = :team_id OR m.away_team_id = :team_id)
                AND l.id = :league_id
                AND m.fecha < CURRENT_TIMESTAMP
            """), {'team_id': team_id, 'league_id': league_id})
            
            row = result3.fetchone()
            total, finalizados = row[0], row[1]
            
            print(f"\n  {team_name}:")
            print(f"    Total partidos: {total}")
            print(f"    Finalizados (FT): {finalizados}")
            
            if finalizados < 10:
                print(f"    [!] INSUFICIENTES (necesita >= 10)")
            else:
                print(f"    [OK] Suficientes datos")
        
        print()
        print("="*80)
        print("VERIFICANDO POR NOMBRES (fallback)")
        print("="*80)
        print()
        
        # 4. Verificar si hay datos por nombres (para comparar)
        for team_name in ["ESTUDIANTES L.P.", "LANUS"]:
            from src.name_normalizer import normalize_name
            normalized = normalize_name(team_name)
            
            result4 = await session.execute(text("""
                SELECT COUNT(*) as total,
                       COUNT(CASE WHEN m.status = 'FT' THEN 1 END) as finalizados
                FROM matches m
                JOIN leagues l ON m.league_name = l.name
                WHERE (m.home_team_normalized = :normalized OR m.away_team_normalized = :normalized)
                AND l.id = :league_id
                AND m.fecha < CURRENT_TIMESTAMP
            """), {'normalized': normalized, 'league_id': league_id})
            
            row = result4.fetchone()
            total, finalizados = row[0], row[1]
            
            print(f"  {team_name} (normalized: '{normalized}'):")
            print(f"    Total partidos: {total}")
            print(f"    Finalizados (FT): {finalizados}")
        
        print()
        print("="*80)
        print("VERIFICANDO NOMBRES EN MATCHES")
        print("="*80)
        print()
        
        # 5. Ver qué nombres exactos hay en la DB
        result5 = await session.execute(text("""
            SELECT DISTINCT home_team, home_team_normalized
            FROM matches
            WHERE home_team LIKE '%ESTUDIANTES%'
            AND league_name = :league_name
            LIMIT 10
        """), {'league_name': league_name})
        
        print("Nombres de ESTUDIANTES en la DB:")
        for row in result5.fetchall():
            print(f"  '{row[0]}' -> normalized: '{row[1]}'")
        
        result6 = await session.execute(text("""
            SELECT DISTINCT home_team, home_team_normalized
            FROM matches
            WHERE home_team LIKE '%LANUS%'
            AND league_name = :league_name
            LIMIT 10
        """), {'league_name': league_name})
        
        print("\nNombres de LANUS en la DB:")
        for row in result6.fetchall():
            print(f"  '{row[0]}' -> normalized: '{row[1]}'")
    
    await db.close()

if __name__ == '__main__':
    asyncio.run(debug_estudiantes())
