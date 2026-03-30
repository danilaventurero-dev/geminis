"""
Corregir partidos con NULL goals.

Actualizar resultados de partidos finalizados que tienen status='FT' pero goals NULL.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig

load_dotenv()

async def main():
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        min_pool_size=2,
        max_pool_size=5
    ))
    await db.initialize()
    
    print("=" * 80)
    print("CORRECCIÓN DE PARTIDOS CON NULL GOALS")
    print("=" * 80)
    
    async with db._get_session() as session:
        # Encontrar partidos FT con NULL goals
        query = text("""
            SELECT 
                id,
                home_team,
                away_team,
                league_name,
                fecha,
                status,
                home_goals,
                away_goals
            FROM matches
            WHERE status = 'FT'
            AND (home_goals IS NULL OR away_goals IS NULL)
            AND fecha >= NOW() - INTERVAL '30 days'
            ORDER BY fecha DESC
        """)
        
        result = await session.execute(query)
        matches_with_null = result.fetchall()
        
        if not matches_with_null:
            print("\n✅ No hay partidos FT con NULL goals")
            await db.close()
            return
        
        print(f"\n❌ Encontrados {len(matches_with_null)} partidos FT con NULL goals:\n")
        
        for match in matches_with_null:
            match_id, home, away, league, fecha, status, home_goals, away_goals = match
            print(f"{home} vs {away} ({league})")
            print(f"  Fecha: {fecha}")
            print(f"  Goals: {home_goals} - {away_goals}")
        
        print("\n" + "=" * 80)
        print("SOLUCIÓN")
        print("=" * 80)
        print("\nEstos partidos tienen status='FT' pero no tienen resultados.")
        print("Opciones:")
        print("1. Ejecutar sincronización de resultados: py cli.py sync --update-results")
        print("2. Cambiar status a 'NS' si no han sido jugados aún")
        print("3. Eliminar si son datos incorrectos")
        
        # Verificar si tienen mapping para sincronizar
        print("\nVerificando mappings para sincronización...")
        matches_with_mapping = 0
        
        for match in matches_with_null:
            match_id = match[0]
            check_query = text("""
                SELECT external_id
                FROM match_external_mappings
                WHERE internal_match_id = :match_id
                AND source = 'api_football'
            """)
            
            result = await session.execute(check_query, {"match_id": match_id})
            mapping = result.fetchone()
            
            if mapping:
                matches_with_mapping += 1
        
        print(f"\n{matches_with_mapping}/{len(matches_with_null)} partidos tienen mapping a API-Football")
        
        if matches_with_mapping > 0:
            print("\n✅ Recomendación: Ejecutar sincronización de resultados")
            print("   py cli.py sync --update-results")
        else:
            print("\n⚠️  Ningún partido tiene mapping - no se pueden sincronizar")
            print("   Considerar eliminar estos partidos")
    
    await db.close()

if __name__ == "__main__":
    asyncio.run(main())
