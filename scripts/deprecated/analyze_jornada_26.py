"""
Script para analizar los resultados de la jornada 26.

Compara las predicciones del modelo con los resultados reales.
"""

import asyncio
import sys
from pathlib import Path
from uuid import UUID

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.logging_config import setup_logging
from sqlalchemy import select
from src.db_models import MatchORM, MatchSimulationORM


async def main():
    config = ConfigurationManager.load()
    setup_logging(
        log_level=config._config.logging.level,
        log_dir="logs",
        max_bytes=config._config.logging.max_file_size_mb * 1024 * 1024
    )
    
    db_manager = DatabaseManager(config._config.database)
    await db_manager.initialize()
    
    league_id = UUID("a704f427-9cb6-4b2a-8581-8722aa927e4f")
    
    print("\n" + "="*100)
    print("ANÁLISIS JORNADA 26 - LA LIGA 2024-2025")
    print("="*100 + "\n")
    
    async with db_manager._get_session() as session:
        # Obtener partidos de la jornada 26
        stmt = select(MatchORM).where(
            MatchORM.league_id == league_id,
            MatchORM.round == 26,
            MatchORM.status == 'FT'
        ).order_by(MatchORM.fecha)
        
        result = await session.execute(stmt)
        matches = result.scalars().all()
        
        print(f"Total de partidos: {len(matches)}\n")
        print("-"*100)
        
        for match in matches:
            # Obtener simulación
            sim_stmt = select(MatchSimulationORM).where(
                MatchSimulationORM.match_id == match.id
            ).order_by(MatchSimulationORM.created_at.desc()).limit(1)
            
            sim_result = await session.execute(sim_stmt)
            simulation = sim_result.scalar_one_or_none()
            
            # Resultado real
            total_goals = match.home_goals + match.away_goals
            real_over_25 = "✓ OVER" if total_goals > 2.5 else "✗ UNDER"
            
            print(f"\n{match.home_team} vs {match.away_team}")
            print(f"Fecha: {match.fecha.strftime('%Y-%m-%d')}")
            print(f"\nRESULTADO REAL:")
            print(f"  Marcador: {match.home_goals} - {match.away_goals}")
            print(f"  Total goles: {total_goals} {real_over_25}")
            
            if simulation:
                print(f"\nPREDICCIÓN DEL MODELO:")
                print(f"  Expected Goals: {simulation.expected_home_goals:.2f} - {simulation.expected_away_goals:.2f}")
                print(f"  Total esperado: {simulation.expected_home_goals + simulation.expected_away_goals:.2f}")
                print(f"  Prob Over 2.5: {simulation.prob_over_25*100:.1f}%")
                print(f"  Prob Under 2.5: {simulation.prob_under_25*100:.1f}%")
                
                # Análisis
                predicted_over = simulation.prob_over_25 > 0.5
                actual_over = total_goals > 2.5
                
                if predicted_over == actual_over:
                    print(f"  ✓ ACIERTO: Modelo predijo {'OVER' if predicted_over else 'UNDER'}")
                else:
                    print(f"  ✗ ERROR: Modelo predijo {'OVER' if predicted_over else 'UNDER'}, fue {'OVER' if actual_over else 'UNDER'}")
            else:
                print(f"\n  ⚠️  Sin simulación guardada")
            
            print("-"*100)
        
        # Resumen de accuracy
        print("\n" + "="*100)
        print("RESUMEN DE ACCURACY")
        print("="*100 + "\n")
        
        correct = 0
        total = 0
        
        for match in matches:
            sim_stmt = select(MatchSimulationORM).where(
                MatchSimulationORM.match_id == match.id
            ).order_by(MatchSimulationORM.created_at.desc()).limit(1)
            
            sim_result = await session.execute(sim_stmt)
            simulation = sim_result.scalar_one_or_none()
            
            if simulation:
                total_goals = match.home_goals + match.away_goals
                predicted_over = simulation.prob_over_25 > 0.5
                actual_over = total_goals > 2.5
                
                if predicted_over == actual_over:
                    correct += 1
                total += 1
        
        if total > 0:
            accuracy = (correct / total) * 100
            print(f"Accuracy Over/Under 2.5: {correct}/{total} ({accuracy:.1f}%)")
            
            real_overs = sum(1 for m in matches if (m.home_goals + m.away_goals) > 2.5)
            print(f"\nPartidos OVER 2.5 reales: {real_overs}/{len(matches)}")
        
        print("\n")
    
    await db_manager.close()


if __name__ == '__main__':
    asyncio.run(main())
