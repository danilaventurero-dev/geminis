#!/usr/bin/env python3
"""
Script para cargar cuotas desde CSV y ejecutar el análisis.
"""

import asyncio
import os
import csv
from datetime import date, datetime
from dotenv import load_dotenv
from uuid import UUID

load_dotenv()

async def load_and_analyze():
    """Cargar cuotas y ejecutar análisis."""
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.workflow.models import OddsData
    from sqlalchemy import text
    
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
        print("CARGANDO CUOTAS Y EJECUTANDO ANÁLISIS")
        print(f"{'='*80}\n")
        
        # Leer CSV
        if not os.path.exists('odds_input.csv'):
            print("❌ Error: No se encontró el archivo odds_input.csv")
            print("\nCrea un archivo odds_input.csv con este formato:")
            print("match_id,goal_line,over_odds,under_odds")
            print("dc8d9634-2ef1-4f32-8aec-7b29002ba565,2.5,1.85,2.05")
            print("dc8d9634-2ef1-4f32-8aec-7b29002ba565,3.5,2.75,1.45")
            return
        
        odds_list = []
        with open('odds_input.csv', 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                odds = OddsData(
                    match_id=row['match_id'],
                    goal_line=float(row['goal_line']),
                    over_odds=float(row['over_odds']),
                    under_odds=float(row['under_odds']),
                    bookmaker='Manual',
                    odds_type='opening',
                    fetched_at=datetime.utcnow()
                )
                odds_list.append(odds)
        
        print(f"✓ Cargadas {len(odds_list)} cuotas desde CSV\n")
        
        # Guardar en base de datos
        async with db._get_session() as session:
            for odds in odds_list:
                # Insertar odds
                query = text("""
                    INSERT INTO odds_data (match_id, goal_line, over_odds, under_odds, 
                                          bookmaker, odds_type, fetched_at)
                    VALUES (:match_id, :goal_line, :over_odds, :under_odds, 
                           :bookmaker, :odds_type, :fetched_at)
                    ON CONFLICT (match_id, goal_line, odds_type) 
                    DO UPDATE SET 
                        over_odds = EXCLUDED.over_odds,
                        under_odds = EXCLUDED.under_odds,
                        fetched_at = EXCLUDED.fetched_at
                """)
                
                await session.execute(query, {
                    'match_id': odds.match_id,
                    'goal_line': odds.goal_line,
                    'over_odds': odds.over_odds,
                    'under_odds': odds.under_odds,
                    'bookmaker': odds.bookmaker,
                    'odds_type': odds.odds_type,
                    'fetched_at': odds.fetched_at
                })
            
            await session.commit()
        
        print("✓ Cuotas guardadas en la base de datos\n")
        
        # Ahora ejecutar el análisis
        print("Ejecutando análisis de value bets...\n")
        
        # Aquí ejecutarías el workflow completo
        # Por ahora solo mostramos un resumen
        
        async with db._get_session() as session:
            # Contar cuotas por partido
            result = await session.execute(text("""
                SELECT 
                    m.home_team,
                    m.away_team,
                    COUNT(DISTINCT o.goal_line) as goal_lines
                FROM odds_data o
                JOIN matches m ON o.match_id = m.id
                WHERE DATE(m.fecha) = :today
                GROUP BY m.home_team, m.away_team
            """), {'today': date.today()})
            
            print("Cuotas cargadas por partido:")
            for row in result:
                print(f"  {row[0]} vs {row[1]}: {row[2]} goal line(s)")
        
        print(f"\n{'='*80}")
        print("SIGUIENTE PASO:")
        print(f"{'='*80}\n")
        print("Ejecuta: py analyze_today.py")
        print("Esto generará las predicciones y detectará value bets")
        
    finally:
        await db.close()

if __name__ == "__main__":
    asyncio.run(load_and_analyze())
