#!/usr/bin/env python3
"""
Workflow para una fecha específica.
Uso: py workflow_for_date.py 2026-03-11
"""

import sys
import asyncio
import os
from datetime import date, datetime
from dotenv import load_dotenv

load_dotenv()

async def run_workflow_for_date(target_date: date):
    """Ejecutar workflow para una fecha específica."""
    import math
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    from src.workflow.models import OddsData
    from src.workflow.margin_remover import MarginRemover
    from src.expected_goals_engine import ExpectedGoalsEngine
    from src.prediction_models import MatchPredictionRequest
    from src.timezone_utils import get_chile_day_range_utc, format_chile_time, get_current_chile_offset
    from sqlalchemy import text
    
    # Función Poisson simple
    def calculate_poisson_over_line(lambda_total: float, goal_line: float) -> tuple:
        """Calcular P(over) y P(under) para cualquier línea."""
        exp_neg_lambda = math.exp(-lambda_total)
        p_under = 0.0
        for k in range(int(goal_line) + 1):
            pk = (lambda_total ** k / math.factorial(k)) * exp_neg_lambda
            p_under += pk
        p_over = 1.0 - p_under
        return p_over, p_under
    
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
        
        chile_offset = get_current_chile_offset()
        
        print(f"\n{'='*80}")
        print(f"WORKFLOW PARA FECHA ESPECÍFICA - {target_date} ({chile_offset})")
        print(f"{'='*80}\n")
        
        # Convertir fecha de Chile a rango UTC
        utc_start, utc_end = get_chile_day_range_utc(target_date)
        
        print(f"Buscando partidos para {target_date} (Chile)")
        print(f"Rango UTC: {utc_start} hasta {utc_end}\n")
        
        # Obtener partidos para esa fecha
        async with db._get_session() as session:
            query = text("""
                SELECT 
                    m.id,
                    m.home_team,
                    m.away_team,
                    m.league_name,
                    m.fecha,
                    m.league_id,
                    m.status
                FROM matches m
                WHERE m.status = 'NS'
                AND m.fecha >= :utc_start
                AND m.fecha <= :utc_end
                ORDER BY m.fecha
            """)
            
            result = await session.execute(query, {
                'utc_start': utc_start,
                'utc_end': utc_end
            })
            
            matches_data = result.fetchall()
        
        if not matches_data:
            print(f"❌ No hay partidos para {target_date}\n")
            return
        
        print(f"✓ Encontrados {len(matches_data)} partidos:\n")
        
        for i, m in enumerate(matches_data, 1):
            hora_chile = format_chile_time(m[4])
            print(f"{i}. {m[3]}")
            print(f"   {m[1]} vs {m[2]}")
            print(f"   Hora Chile: {hora_chile}")
            print(f"   Status: {m[6]}")
            
            # Verificar si tiene cuotas
            async with db._get_session() as session:
                odds_query = text("""
                    SELECT COUNT(*) FROM odds_data WHERE match_id = :match_id
                """)
                odds_result = await session.execute(odds_query, {'match_id': str(m[0])})
                has_odds = odds_result.scalar() > 0
                
                if has_odds:
                    print(f"   ✓ Tiene cuotas")
                else:
                    print(f"   ✗ Sin cuotas")
            
            print()
        
        print(f"{'='*80}")
        print(f"RESUMEN")
        print(f"{'='*80}")
        print(f"Total partidos: {len(matches_data)}")
        
        # Contar cuántos tienen cuotas
        with_odds = 0
        async with db._get_session() as session:
            for m in matches_data:
                odds_query = text("""
                    SELECT COUNT(*) FROM odds_data WHERE match_id = :match_id
                """)
                odds_result = await session.execute(odds_query, {'match_id': str(m[0])})
                if odds_result.scalar() > 0:
                    with_odds += 1
        
        print(f"Con cuotas: {with_odds}")
        print(f"Sin cuotas: {len(matches_data) - with_odds}")
        print(f"{'='*80}\n")
        
    finally:
        await db.close()

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("\nUso: py workflow_for_date.py YYYY-MM-DD")
        print("Ejemplo: py workflow_for_date.py 2026-03-11\n")
        sys.exit(1)
    
    try:
        date_str = sys.argv[1]
        target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        asyncio.run(run_workflow_for_date(target_date))
    except ValueError:
        print(f"\n❌ Fecha inválida: {sys.argv[1]}")
        print("Formato esperado: YYYY-MM-DD\n")
        sys.exit(1)
