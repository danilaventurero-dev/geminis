#!/usr/bin/env python3
"""
Script para verificar si hay datos de Copa Libertadores en la DB.
"""

import asyncio
import os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()

async def check_libertadores():
    """Verificar datos de Copa Libertadores."""
    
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
        
        print(f"\n{'='*80}")
        print("VERIFICACIÓN DE DATOS - COPA LIBERTADORES")
        print(f"{'='*80}\n")
        
        async with db._get_session() as session:
            
            # 1. Verificar si existe la liga
            print("1. Buscando Copa Libertadores en la base de datos...\n")
            
            query = text("""
                SELECT DISTINCT league_name, COUNT(*) as total_matches
                FROM matches
                WHERE league_name ILIKE '%libertadores%'
                GROUP BY league_name
            """)
            
            result = await session.execute(query)
            leagues = result.fetchall()
            
            if not leagues:
                print("❌ No se encontró Copa Libertadores en la base de datos\n")
                print("Para agregar Copa Libertadores necesitarías:")
                print("  1. Sincronizar la liga desde la API (~3-5 requests)")
                print("  2. Obtener datos históricos de temporadas pasadas")
                print("  3. Esperar a tener suficientes partidos para predicciones confiables\n")
                return False
            
            print("✅ Copa Libertadores encontrada:\n")
            for league in leagues:
                print(f"   Liga: {league[0]}")
                print(f"   Total partidos: {league[1]}\n")
            
            # 2. Verificar partidos por estado
            print("2. Distribución de partidos por estado:\n")
            
            query = text("""
                SELECT status, COUNT(*) as count
                FROM matches
                WHERE league_name ILIKE '%libertadores%'
                GROUP BY status
                ORDER BY count DESC
            """)
            
            result = await session.execute(query)
            statuses = result.fetchall()
            
            for status in statuses:
                print(f"   {status[0]}: {status[1]} partidos")
            print()
            
            # 3. Verificar partidos de hoy
            print("3. Partidos de hoy (2026-03-10):\n")
            
            query = text("""
                SELECT 
                    home_team,
                    away_team,
                    fecha,
                    status
                FROM matches
                WHERE league_name ILIKE '%libertadores%'
                AND DATE(fecha) = '2026-03-10'
                ORDER BY fecha
            """)
            
            result = await session.execute(query)
            today_matches = result.fetchall()
            
            if not today_matches:
                print("   ❌ No hay partidos de Copa Libertadores hoy\n")
                return False
            
            print(f"   ✅ {len(today_matches)} partidos encontrados:\n")
            for match in today_matches:
                print(f"   • {match[0]} vs {match[1]}")
                print(f"     Hora: {match[2].strftime('%H:%M')} - Status: {match[3]}\n")
            
            # 4. Verificar datos históricos de los equipos que juegan hoy
            print("4. Verificando datos históricos de los equipos:\n")
            
            teams_today = set()
            for match in today_matches:
                teams_today.add(match[0])
                teams_today.add(match[1])
            
            sufficient_data = True
            for team in teams_today:
                # Contar partidos históricos del equipo
                query = text("""
                    SELECT COUNT(*) 
                    FROM matches
                    WHERE (home_team = :team OR away_team = :team)
                    AND status = 'FT'
                    AND league_name ILIKE '%libertadores%'
                """)
                
                result = await session.execute(query, {'team': team})
                count = result.scalar()
                
                status_icon = "✅" if count >= 5 else "⚠️" if count >= 3 else "❌"
                print(f"   {status_icon} {team}: {count} partidos históricos")
                
                if count < 5:
                    sufficient_data = False
            
            print()
            
            # 5. Resumen y recomendación
            print(f"{'='*80}")
            print("RESUMEN Y RECOMENDACIÓN")
            print(f"{'='*80}\n")
            
            if sufficient_data:
                print("✅ HAY DATOS SUFICIENTES para predicciones confiables\n")
                print("Puedes proceder a:")
                print("  1. Agregar 'Copa Libertadores' a las ligas sincronizadas")
                print("  2. Ejecutar el workflow normal")
                print("  3. El modelo calculará xG con los datos históricos\n")
                print("Comando:")
                print("  py workflow_completo_con_modelo.py\n")
                return True
            else:
                print("⚠️ DATOS INSUFICIENTES para predicciones confiables\n")
                print("Algunos equipos tienen menos de 5 partidos históricos.")
                print("Las predicciones pueden no ser precisas.\n")
                print("Opciones:")
                print("  1. Usar solo para observación (no apostar)")
                print("  2. Sincronizar más datos históricos")
                print("  3. Esperar a tener más partidos\n")
                return False
        
    except Exception as e:
        print(f"✗ Error: {e}")
        raise
    finally:
        await db.close()

if __name__ == "__main__":
    asyncio.run(check_libertadores())
