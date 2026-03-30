#!/usr/bin/env python3
"""
Verificar qué datos históricos tenemos disponibles para backtest.
"""

import asyncio
import os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()

async def check_historical_data():
    """Verificar datos históricos disponibles."""
    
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
        
        async with db._get_session() as session:
            
            print(f"\n{'='*80}")
            print("DATOS HISTÓRICOS DISPONIBLES PARA BACKTEST")
            print(f"{'='*80}\n")
            
            # 1. Picks con resultado
            query = text("""
                SELECT 
                    COUNT(*) as total,
                    COUNT(CASE WHEN result = 'won' THEN 1 END) as won,
                    COUNT(CASE WHEN result = 'lost' THEN 1 END) as lost,
                    COUNT(CASE WHEN result = 'void' THEN 1 END) as void,
                    MIN(match_date) as first_date,
                    MAX(match_date) as last_date
                FROM value_picks
                WHERE result IS NOT NULL
            """)
            
            result = await session.execute(query)
            row = result.fetchone()
            
            print("📊 PICKS CON RESULTADO:")
            print(f"   Total: {row[0]}")
            print(f"   Ganados: {row[1]} | Perdidos: {row[2]} | Void: {row[3]}")
            print(f"   Período: {row[4]} a {row[5]}")
            print()
            
            # 2. Picks por liga
            query = text("""
                SELECT 
                    competition,
                    COUNT(*) as picks,
                    COUNT(CASE WHEN result = 'won' THEN 1 END) as won,
                    COUNT(CASE WHEN result = 'lost' THEN 1 END) as lost
                FROM value_picks
                WHERE result IS NOT NULL
                GROUP BY competition
                ORDER BY picks DESC
            """)
            
            result = await session.execute(query)
            rows = result.fetchall()
            
            print("📊 PICKS POR LIGA:")
            for row in rows:
                hit_rate = row[2] / (row[2] + row[3]) * 100 if (row[2] + row[3]) > 0 else 0
                print(f"   {row[0]}: {row[1]} picks (Hit rate: {hit_rate:.1f}%)")
            print()
            
            # 3. Distribución de goal lines
            query = text("""
                SELECT 
                    goal_line,
                    COUNT(*) as picks
                FROM value_picks
                WHERE result IS NOT NULL
                GROUP BY goal_line
                ORDER BY goal_line
            """)
            
            result = await session.execute(query)
            rows = result.fetchall()
            
            print("📊 DISTRIBUCIÓN DE GOAL LINES:")
            for row in rows:
                print(f"   GL{row[0]}: {row[1]} picks")
            print()
            
            # 4. Distribución de edges
            query = text("""
                SELECT 
                    CASE 
                        WHEN edge < 0.08 THEN '5-8%'
                        WHEN edge < 0.12 THEN '8-12%'
                        WHEN edge < 0.20 THEN '12-20%'
                        ELSE '20%+'
                    END as edge_range,
                    COUNT(*) as picks
                FROM value_picks
                WHERE result IS NOT NULL
                GROUP BY edge_range
                ORDER BY edge_range
            """)
            
            result = await session.execute(query)
            rows = result.fetchall()
            
            print("📊 DISTRIBUCIÓN DE EDGES:")
            for row in rows:
                print(f"   {row[0]}: {row[1]} picks")
            print()
            
            # 5. Verificar campos disponibles
            query = text("""
                SELECT 
                    COUNT(*) as total,
                    COUNT(opening_odds) as has_opening_odds,
                    COUNT(closing_odds) as has_closing_odds,
                    COUNT(xg_home) as has_xg,
                    COUNT(model_probability) as has_model_prob,
                    COUNT(clv) as has_clv
                FROM value_picks
                WHERE result IS NOT NULL
            """)
            
            result = await session.execute(query)
            row = result.fetchone()
            
            print("📊 CAMPOS DISPONIBLES:")
            print(f"   Total picks: {row[0]}")
            print(f"   Con opening odds: {row[1]} ({row[1]/row[0]*100:.1f}%)")
            print(f"   Con closing odds: {row[2]} ({row[2]/row[0]*100:.1f}%)")
            print(f"   Con xG: {row[3]} ({row[3]/row[0]*100:.1f}%)")
            print(f"   Con model probability: {row[4]} ({row[4]/row[0]*100:.1f}%)")
            print(f"   Con CLV: {row[5]} ({row[5]/row[0]*100:.1f}%)")
            print()
            
            # 6. Verificar si hay partidos históricos sin picks
            query = text("""
                SELECT 
                    COUNT(*) as total_matches,
                    COUNT(DISTINCT m.id) as matches_with_picks
                FROM matches m
                LEFT JOIN value_picks vp ON m.id = vp.match_id
                WHERE m.status = 'FT'
                AND m.fecha >= '2025-07-01'
            """)
            
            result = await session.execute(query)
            row = result.fetchone()
            
            print("📊 COBERTURA DE PARTIDOS:")
            print(f"   Partidos finalizados (desde 2025-07-01): {row[0]}")
            print(f"   Partidos con picks: {row[1]}")
            print(f"   Cobertura: {row[1]/row[0]*100:.1f}%")
            print()
            
            # 7. Resumen para backtest
            print(f"{'='*80}")
            print("RESUMEN PARA BACKTEST")
            print(f"{'='*80}\n")
            
            query = text("""
                SELECT COUNT(*) 
                FROM value_picks
                WHERE result IS NOT NULL
                AND opening_odds IS NOT NULL
                AND model_probability IS NOT NULL
                AND edge >= 0.05
            """)
            
            result = await session.execute(query)
            valid_picks = result.scalar()
            
            print(f"✓ Picks válidos para backtest: {valid_picks}")
            
            if valid_picks >= 500:
                print(f"✓ Suficientes picks para backtest (>= 500)")
            else:
                print(f"⚠️  Insuficientes picks para backtest (< 500)")
                print(f"   Necesitas {500 - valid_picks} picks más")
            
            print()
            
            # 8. Verificar API-Football para odds históricas
            print(f"{'='*80}")
            print("ODDS HISTÓRICAS EN API-FOOTBALL")
            print(f"{'='*80}\n")
            print("ℹ️  API-Football proporciona:")
            print("   ✓ Odds de apertura (opening odds)")
            print("   ✓ Odds actuales (live odds)")
            print("   ✗ Odds de cierre (closing odds) - No disponibles directamente")
            print()
            print("💡 Para backtest completo necesitamos:")
            print("   1. Generar picks históricos con el modelo actual")
            print("   2. Usar opening odds de API-Football")
            print("   3. Calcular resultados con datos de partidos finalizados")
            print()
        
    finally:
        await db.close()

if __name__ == "__main__":
    asyncio.run(check_historical_data())
