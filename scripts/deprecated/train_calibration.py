"""
Script para entrenar la calibración del modelo usando datos históricos.

Este script:
1. Carga todos los partidos finalizados
2. Calcula expected goals sin calibración
3. Entrena el modelo de calibración por buckets
4. Guarda los ratios de calibración
"""

import asyncio
import sys
import json
from pathlib import Path
from uuid import UUID

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.team_statistics_service import TeamStatisticsService
from src.league_statistics_service import LeagueStatisticsService
from src.expected_goals_engine import ExpectedGoalsEngine
from src.domain.services.lambda_calculator import LambdaCalculator
from src.prediction_models import LambdaConfig
from src.model_calibration_service import ModelCalibrationService
from src.prediction_models import MatchPredictionRequest
from src.logging_config import setup_logging
from sqlalchemy import select
from src.db_models import MatchORM


async def main():
    config = ConfigurationManager.load()
    setup_logging(
        log_level=config._config.logging.level,
        log_dir="logs",
        max_bytes=config._config.logging.max_file_size_mb * 1024 * 1024
    )
    
    db_manager = DatabaseManager(config._config.database)
    await db_manager.initialize()
    
    # Initialize prediction services
    team_stats_service = TeamStatisticsService(db_manager)
    league_stats_service = LeagueStatisticsService(db_manager)
    lambda_calculator = LambdaCalculator(LambdaConfig())
    
    engine = ExpectedGoalsEngine(
        team_stats_service,
        league_stats_service,
        lambda_calculator=lambda_calculator,
    )
    
    league_id = UUID("a704f427-9cb6-4b2a-8581-8722aa927e4f")
    
    print("\n" + "="*100)
    print("ENTRENAMIENTO DE CALIBRACIÓN - LA LIGA 2024-2025")
    print("="*100 + "\n")
    
    # Obtener todos los partidos finalizados
    async with db_manager._get_session() as session:
        stmt = select(MatchORM).where(
            MatchORM.league_id == league_id,
            MatchORM.status == 'FT'
        ).order_by(MatchORM.round, MatchORM.fecha)
        
        result = await session.execute(stmt)
        all_matches = result.scalars().all()
    
    print(f"Total de partidos para entrenamiento: {len(all_matches)}\n")
    print("Calculando expected goals sin calibración...")
    
    # Calcular expected goals para cada partido
    predictions = []
    
    for i, match in enumerate(all_matches, 1):
        ref_date = match.fecha
        
        request = MatchPredictionRequest(
            match_id=match.id,
            home_team=match.home_team,
            away_team=match.away_team,
            league_id=match.league_id,
            reference_date=ref_date
        )
        
        result = await engine.calculate_expected_goals(request)
        
        if result.expected_home_goals is not None:
            predicted_total = result.expected_home_goals + result.expected_away_goals
            real_total = match.home_goals + match.away_goals
            
            predictions.append({
                'predicted_total': predicted_total,
                'real_total': real_total,
                'predicted_home': result.expected_home_goals,
                'predicted_away': result.expected_away_goals,
                'real_home': match.home_goals,
                'real_away': match.away_goals
            })
        
        if i % 50 == 0:
            print(f"  Procesados {i}/{len(all_matches)} partidos...")
    
    await db_manager.close()
    
    print(f"\n✓ Cálculo completado: {len(predictions)} partidos válidos\n")
    
    if len(predictions) < 50:
        print("⚠️  Muestra muy pequeña para calibración confiable")
        print("   Se recomienda al menos 100 partidos\n")
        return
    
    # Entrenar calibración
    print("="*100)
    print("ENTRENAMIENTO DE CALIBRACIÓN POR BUCKETS")
    print("="*100 + "\n")
    
    calibration_service = ModelCalibrationService()
    calibration_service.fit(predictions)
    
    # Mostrar resumen
    summary = calibration_service.get_calibration_summary()
    
    print("\nRESUMEN DE CALIBRACIÓN:")
    print("-"*100)
    
    if summary['is_calibrated']:
        print(f"\n✓ Calibración entrenada con {summary['bucket_count']} buckets\n")
        
        print(f"{'Bucket':<20} {'Samples':<10} {'Avg Pred':<12} {'Avg Real':<12} {'Ratio':<10}")
        print("-"*100)
        
        for bucket in summary['buckets']:
            print(
                f"{bucket['range']:<20} "
                f"{bucket['sample_count']:<10} "
                f"{bucket['avg_predicted']:<12.2f} "
                f"{bucket['avg_real']:<12.2f} "
                f"{bucket['ratio']:<10.3f}"
            )
    else:
        print("✗ Calibración no pudo ser entrenada")
    
    # Guardar calibración
    output_file = Path(__file__).parent.parent / "calibration_ratios.json"
    
    calibration_data = {
        'version': '1.0',
        'trained_on_matches': len(predictions),
        'league_id': str(league_id),
        'buckets': summary['buckets']
    }
    
    with open(output_file, 'w') as f:
        json.dump(calibration_data, f, indent=2)
    
    print(f"\n✓ Calibración guardada en: {output_file}")
    
    # Calcular mejora esperada
    print("\n" + "="*100)
    print("ANÁLISIS DE MEJORA ESPERADA")
    print("="*100 + "\n")
    
    # Aplicar calibración a las predicciones
    calibrated_predictions = []
    
    for pred in predictions:
        cal_home, cal_away = calibration_service.apply_calibration(
            pred['predicted_home'],
            pred['predicted_away']
        )
        
        calibrated_predictions.append({
            'predicted_total': pred['predicted_total'],
            'calibrated_total': cal_home + cal_away,
            'real_total': pred['real_total']
        })
    
    # Calcular MAE antes y después
    mae_before = sum(abs(p['predicted_total'] - p['real_total']) for p in calibrated_predictions) / len(calibrated_predictions)
    mae_after = sum(abs(p['calibrated_total'] - p['real_total']) for p in calibrated_predictions) / len(calibrated_predictions)
    
    print(f"MAE sin calibración: {mae_before:.3f} goles/partido")
    print(f"MAE con calibración: {mae_after:.3f} goles/partido")
    
    if mae_after < mae_before:
        improvement = ((mae_before - mae_after) / mae_before) * 100
        print(f"✓ Mejora: {improvement:.1f}%")
    else:
        degradation = ((mae_after - mae_before) / mae_before) * 100
        print(f"✗ Degradación: {degradation:.1f}%")
    
    # Accuracy O/U 2.5
    accuracy_before = sum(
        1 for p in calibrated_predictions
        if (p['predicted_total'] > 2.5) == (p['real_total'] > 2.5)
    ) / len(calibrated_predictions) * 100
    
    accuracy_after = sum(
        1 for p in calibrated_predictions
        if (p['calibrated_total'] > 2.5) == (p['real_total'] > 2.5)
    ) / len(calibrated_predictions) * 100
    
    print(f"\nAccuracy O/U 2.5 sin calibración: {accuracy_before:.1f}%")
    print(f"Accuracy O/U 2.5 con calibración: {accuracy_after:.1f}%")
    
    if accuracy_after > accuracy_before:
        print(f"✓ Mejora: +{accuracy_after - accuracy_before:.1f} puntos porcentuales")
    elif accuracy_after < accuracy_before:
        print(f"✗ Degradación: {accuracy_after - accuracy_before:.1f} puntos porcentuales")
    else:
        print(f"= Sin cambio")
    
    print("\n" + "="*100)
    print("ENTRENAMIENTO COMPLETADO")
    print("="*100 + "\n")


if __name__ == '__main__':
    asyncio.run(main())
