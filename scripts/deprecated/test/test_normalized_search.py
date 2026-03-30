#!/usr/bin/env python3
"""
Probar búsqueda con normalización.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def test():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.name_normalizer import normalize_name
    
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
    
    print('\n' + '='*80)
    print('PROBAR BÚSQUEDA CON NORMALIZACIÓN')
    print('='*80 + '\n')
    
    # Equipos a probar
    teams = [
        'Atlético Tucuman',  # Con acento (The Odds API)
        'Atletico Tucuman',  # Sin acento (DB)
    ]
    
    async with db._get_session() as session:
        for team in teams:
            team_normalized = normalize_name(team)
            
            print(f"Equipo: '{team}'")
            print(f"Normalizado: '{team_normalized}'")
            
            # Buscar con normalización
            query = text("""
                SELECT COUNT(*)
                FROM matches
                WHERE (home_team_normalized = :team_norm OR away_team_normalized = :team_norm)
                AND status = 'FT'
            """)
            
            result = await session.execute(query, {'team_norm': team_normalized})
            count = result.scalar()
            
            print(f"Partidos encontrados: {count}\n")
        
        # Probar mapeo
        print(f"{'='*80}")
        print("PROBAR MAPEO CON NORMALIZACIÓN")
        print(f"{'='*80}\n")
        
        odds_name = 'Atlético Tucuman'
        odds_normalized = normalize_name(odds_name)
        
        print(f"Nombre de The Odds API: '{odds_name}'")
        print(f"Normalizado: '{odds_normalized}'")
        
        mapping_query = text("""
            SELECT canonical_team_name, canonical_team_name_normalized
            FROM team_mapping
            WHERE team_name_normalized = :team_norm
        """)
        
        result = await session.execute(mapping_query, {'team_norm': odds_normalized})
        mapping = result.fetchone()
        
        if mapping:
            print(f"✓ Mapeo encontrado:")
            print(f"  Nombre canónico: '{mapping[0]}'")
            print(f"  Canónico normalizado: '{mapping[1]}'")
            
            # Buscar partidos con nombre canónico
            query2 = text("""
                SELECT COUNT(*)
                FROM matches
                WHERE (home_team_normalized = :team_norm OR away_team_normalized = :team_norm)
                AND status = 'FT'
            """)
            
            result2 = await session.execute(query2, {'team_norm': mapping[1]})
            count2 = result2.scalar()
            
            print(f"  Partidos con nombre canónico: {count2}")
        else:
            print(f"❌ No se encontró mapeo")
        
        print()
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(test())
