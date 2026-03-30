#!/usr/bin/env python3
"""Verificar estadísticas de todas las ligas sincronizadas."""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig

load_dotenv()

async def main():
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
    await db.initialize()
    
    try:
        async with db._get_session() as session:
            query = text("""
                SELECT 
                    league_name,
                    COUNT(*) as total,
                    SUM(CASE WHEN status='FT' THEN 1 ELSE 0 END) as finalizados,
                    SUM(CASE WHEN status='NS' THEN 1 ELSE 0 END) as futuros
                FROM matches
                WHERE fecha >= '2025-07-01'
                GROUP BY league_name
                ORDER BY finalizados DESC
            """)
            
            result = await session.execute(query)
            rows = result.fetchall()
            
            print("\n" + "="*80)
            print("ESTADÍSTICAS DE TODAS LAS LIGAS - TEMPORADA 2025-2026")
            print("="*80 + "\n")
            
            high_confidence = []
            medium_confidence = []
            low_confidence = []
            
            for row in rows:
                league = row[0]
                total = row[1]
                finalizados = row[2]
                futuros = row[3]
                
                if finalizados >= 50:
                    high_confidence.append((league, total, finalizados, futuros))
                elif finalizados >= 20:
                    medium_confidence.append((league, total, finalizados, futuros))
                else:
                    low_confidence.append((league, total, finalizados, futuros))
            
            # Mostrar ligas de alta confianza
            if high_confidence:
                print("🔥 ALTA CONFIANZA (≥50 partidos finalizados):")
                print("-" * 80)
                for league, total, finalizados, futuros in high_confidence:
                    print(f"  {league}")
                    print(f"    Total: {total} | Finalizados: {finalizados} | Futuros: {futuros}")
                print()
            
            # Mostrar ligas de confianza media
            if medium_confidence:
                print("⚠️  CONFIANZA MEDIA (20-49 partidos finalizados):")
                print("-" * 80)
                for league, total, finalizados, futuros in medium_confidence:
                    print(f"  {league}")
                    print(f"    Total: {total} | Finalizados: {finalizados} | Futuros: {futuros}")
                print()
            
            # Mostrar ligas de baja confianza
            if low_confidence:
                print("❌ BAJA CONFIANZA (<20 partidos finalizados):")
                print("-" * 80)
                for league, total, finalizados, futuros in low_confidence:
                    print(f"  {league}")
                    print(f"    Total: {total} | Finalizados: {finalizados} | Futuros: {futuros}")
                print()
            
            # Resumen
            print("="*80)
            print("RESUMEN")
            print("="*80)
            print(f"  Alta confianza: {len(high_confidence)} ligas")
            print(f"  Confianza media: {len(medium_confidence)} ligas")
            print(f"  Baja confianza: {len(low_confidence)} ligas")
            print(f"  TOTAL: {len(rows)} ligas")
            print()
            
            # Total de partidos
            total_matches = sum(row[1] for row in rows)
            total_finished = sum(row[2] for row in rows)
            total_upcoming = sum(row[3] for row in rows)
            
            print(f"  Total partidos en DB: {total_matches:,}")
            print(f"  Finalizados: {total_finished:,}")
            print(f"  Futuros: {total_upcoming:,}")
            print()
    
    finally:
        await db.close()

if __name__ == "__main__":
    asyncio.run(main())
