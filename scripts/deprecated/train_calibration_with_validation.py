"""
Script para entrenar y validar la calibración del modelo con train/test split.

Este script:
1. Carga todos los partidos finalizados
2. Divide en train (80%) y test (20%)
3. Entrena calibración solo en train set
4. Evalúa en test set (datos no vistos)
5. Compara métricas antes/después
"""

import asyncio
import sys
import json
import random
from pathlib import Path
from uuid import UUID
from typing import List, Dict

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


def calculate_brier_score(predictions: List[Dict]) -> float:
    """
    Calculate Brier Score for Over/Under 2.5 predictions.
    
    Brier Score = mean((predicted_prob - actual_outcome)^2)
    Lower is better, range [0, 1]
    """
    if not predictions:
        return 0.0
    
    total = 0.0
    for pred in predictions:
        # Probability of over 2.5
        prob_over = 1.0 if pred['predicted_total'] > 2.5 else 0.0
        actual_over = 1.0 if pred['real_total'] > 2.5 else 0.0
        total += (prob_over - actual_over) ** 2
    
    return total / len(predictions)


def train_test_split(data: List, test_size: float = 0.2, random_seed: int = 42):
    """
    Split data into train and test sets.
    
    Args:
        data: List of items to split
        test_size: Proportion for test set (0.0 to 1.0)
        random_seed: Random seed for reproducibility
        
    Returns:
        Tuple of (train_data, test_data)
    """
    random.seed(random_seed)
    shuffled = data.copy()
    random.shuffle(shuffled)
    
    split_idx = int(len(shuffled) * (1 - test_size))
    train = shuffled[:split_idx]
    test = shuffled[split_idx:]
    
    return train, test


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
    print("ENTRENAMIENTO Y VALIDACIÓN DE CALIBRACIÓN - LA LIGA 2024-2025")
    print("="*100 + "\n")
    
    # Obtener todos los partidos finalizados
    async with db_manager._get_session() as session:
        stmt = select(MatchORM).where(
            MatchORM.league_id == league_id,
            MatchORM.status == 'FT'
        ).order_by(MatchORM.round, MatchORM.fecha)
        
        result = await session.execute(stmt)
        all_matches = result.scalars().all()
    
    print(f"Total de partidos disponibles: {len(all_matches)}\n")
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
                'match_id': str(match.id),
                'round': match.round,
                'home_team': match.home_team,
                'away_team': match.away_team,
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
    
    # Split train/test
    print("="*100)
    print("DIVISIÓN TRAIN/TEST")
    print("="*100 + "\n")
    
    train_predictions, test_predictions = train_test_split(predictions, test_size=0.2, random_seed=42)
    
    print(f"Train set: {len(train_predictions)} partidos ({len(train_predictions)/len(predictions)*100:.1f}%)")
    print(f"Test set:  {len(test_predictions)} partidos ({len(test_predictions)/len(predictions)*100:.1f}%)")
    
    # Entrenar calibración SOLO en train set
    print("\n" + "="*100)
    print("ENTRENAMIENTO DE CALIBRACIÓN (TRAIN SET)")
    print("="*100 + "\n")
    
    calibration_service = ModelCalibrationService()
    calibration_service.fit(train_predictions)
    
    # Mostrar resumen
    summary = calibration_service.get_calibration_summary()
    
    if summary['is_calibrated']:
        print(f"✓ Calibración entrenada con {summary['bucket_count']} buckets\n")
        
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
        return
    
    # Evaluar en TEST SET (datos no vistos)
    print("\n" + "="*100)
    print("EVALUACIÓN EN TEST SET (DATOS NO VISTOS)")
    print("="*100 + "\n")
    
    # Aplicar calibración a test set
    test_calibrated = []
    
    for pred in test_predictions:
        cal_home, cal_away = calibration_service.apply_calibration(
            pred['predicted_home'],
            pred['predicted_away']
        )
        
        test_calibrated.append({
            'predicted_total': pred['predicted_total'],
            'calibrated_total': cal_home + cal_away,
            'real_total': pred['real_total']
        })
    
    # Calcular métricas ANTES de calibración
    mae_before = sum(abs(p['predicted_total'] - p['real_total']) for p in test_calibrated) / len(test_calibrated)
    
    accuracy_before = sum(
        1 for p in test_calibrated
        if (p['predicted_total'] > 2.5) == (p['real_total'] > 2.5)
    ) / len(test_calibrated) * 100
    
    brier_before = calculate_brier_score([
        {'predicted_total': p['predicted_total'], 'real_total': p['real_total']}
        for p in test_calibrated
    ])
    
    # Calcular métricas DESPUÉS de calibración
    mae_after = sum(abs(p['calibrated_total'] - p['real_total']) for p in test_calibrated) / len(test_calibrated)
    
    accuracy_after = sum(
        1 for p in test_calibrated
        if (p['calibrated_total'] > 2.5) == (p['real_total'] > 2.5)
    ) / len(test_calibrated) * 100
    
    brier_after = calculate_brier_score([
        {'predicted_total': p['calibrated_total'], 'real_total': p['real_total']}
        for p in test_calibrated
    ])
    
    # Mostrar resultados
    print(f"{'Métrica':<30} {'Sin Calibración':<20} {'Con Calibración':<20} {'Cambio':<15}")
    print("-"*100)
    
    # MAE
    mae_change = ((mae_after - mae_before) / mae_before) * 100
    mae_symbol = "✓" if mae_after < mae_before else "✗"
    print(
        f"{'MAE (goles/partido)':<30} "
        f"{mae_before:<20.3f} "
        f"{mae_after:<20.3f} "
        f"{mae_symbol} {mae_change:+.1f}%"
    )
    
    # Accuracy
    acc_change = accuracy_after - accuracy_before
    acc_symbol = "✓" if accuracy_after > accuracy_before else "✗"
    print(
        f"{'Accuracy O/U 2.5 (%)':<30} "
        f"{accuracy_before:<20.1f} "
        f"{accuracy_after:<20.1f} "
        f"{acc_symbol} {acc_change:+.1f} pp"
    )
    
    # Brier Score
    brier_change = ((brier_after - brier_before) / brier_before) * 100
    brier_symbol = "✓" if brier_after < brier_before else "✗"
    print(
        f"{'Brier Score':<30} "
        f"{brier_before:<20.3f} "
        f"{brier_after:<20.3f} "
        f"{brier_symbol} {brier_change:+.1f}%"
    )
    
    # Análisis de buckets en test set
    print("\n" + "="*100)
    print("ANÁLISIS DE BUCKETS EN TEST SET")
    print("="*100 + "\n")
    
    for bucket_info in summary['buckets']:
        bucket_range = bucket_info['range']
        min_val = float(bucket_range.split('[')[1].split(',')[0])
        max_val = float(bucket_range.split(',')[1].split(')')[0])
        
        # Filtrar predicciones en este bucket
        bucket_test = [
            p for p in test_calibrated
            if min_val <= p['predicted_total'] < max_val
        ]
        
        if bucket_test:
            avg_pred = sum(p['predicted_total'] for p in bucket_test) / len(bucket_test)
            avg_cal = sum(p['calibrated_total'] for p in bucket_test) / len(bucket_test)
            avg_real = sum(p['real_total'] for p in bucket_test) / len(bucket_test)
            
            print(f"Bucket {bucket_range}: {len(bucket_test)} partidos")
            print(f"  Predicho: {avg_pred:.2f} | Calibrado: {avg_cal:.2f} | Real: {avg_real:.2f}")
    
    # Decisión final
    print("\n" + "="*100)
    print("DECISIÓN FINAL")
    print("="*100 + "\n")
    
    # Criterios de éxito
    mae_improved = mae_after < mae_before
    accuracy_improved = accuracy_after > accuracy_before
    brier_improved = brier_after < brier_before
    
    improvements = sum([mae_improved, accuracy_improved, brier_improved])
    
    if improvements >= 2:
        print("✓ CALIBRACIÓN RECOMENDADA")
        print(f"  La calibración mejora {improvements}/3 métricas en el test set")
        print(f"  Se recomienda usar el modelo calibrado")
        
        # Guardar calibración
        output_file = Path(__file__).parent.parent / "calibration_ratios.json"
        
        calibration_data = {
            'version': '1.0',
            'trained_on_matches': len(train_predictions),
            'tested_on_matches': len(test_predictions),
            'league_id': str(league_id),
            'test_mae_improvement': round(mae_change, 2),
            'test_accuracy_improvement': round(acc_change, 2),
            'buckets': summary['buckets']
        }
        
        with open(output_file, 'w') as f:
            json.dump(calibration_data, f, indent=2)
        
        print(f"\n✓ Calibración guardada en: {output_file}")
        
    else:
        print("✗ CALIBRACIÓN NO RECOMENDADA")
        print(f"  La calibración solo mejora {improvements}/3 métricas en el test set")
        print(f"  Se recomienda mantener el modelo sin calibración")
        print(f"\n  Posibles causas:")
        print(f"  - Muestra de entrenamiento muy pequeña")
        print(f"  - Overfitting a patrones específicos del train set")
        print(f"  - Buckets demasiado granulares para la cantidad de datos")
    
    print("\n" + "="*100)
    print("VALIDACIÓN COMPLETADA")
    print("="*100 + "\n")


if __name__ == '__main__':
    asyncio.run(main())
