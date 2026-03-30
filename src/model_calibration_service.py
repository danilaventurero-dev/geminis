"""
Model Calibration Service for adjusting expected goals predictions.

This module provides bucket-based calibration to correct systematic bias
in expected goals predictions.
"""

import logging
from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class CalibrationBucket:
    """Represents a calibration bucket with its ratio."""
    min_value: float
    max_value: float
    ratio: float
    sample_count: int
    avg_predicted: float
    avg_real: float


class ModelCalibrationService:
    """Service for calibrating expected goals predictions using bucket-based approach."""
    
    # Default buckets based on backtest analysis
    DEFAULT_BUCKETS = [
        (0.0, 2.0),
        (2.0, 2.5),
        (2.5, 3.0),
        (3.0, 3.5),
        (3.5, 10.0)
    ]
    
    MIN_BUCKET_SAMPLE_SIZE = 10  # Minimum matches per bucket
    
    def __init__(self):
        """Initialize calibration service."""
        self.calibration_buckets: List[CalibrationBucket] = []
        self.is_calibrated = False
    
    def calculate_calibration_ratios(
        self,
        predictions: List[Dict]
    ) -> List[CalibrationBucket]:
        """
        Calculate calibration ratios for each bucket based on historical data.
        
        Args:
            predictions: List of dicts with keys:
                - predicted_total: float
                - real_total: float
        
        Returns:
            List of CalibrationBucket objects
        """
        if not predictions:
            logger.warning("No predictions provided for calibration")
            return []
        
        logger.info(f"Calculating calibration ratios from {len(predictions)} matches")
        
        buckets = []
        
        for min_val, max_val in self.DEFAULT_BUCKETS:
            # Filter predictions in this bucket
            bucket_preds = [
                p for p in predictions
                if min_val <= p['predicted_total'] < max_val
            ]
            
            if len(bucket_preds) < self.MIN_BUCKET_SAMPLE_SIZE:
                logger.warning(
                    f"Bucket [{min_val:.1f}, {max_val:.1f}) has only {len(bucket_preds)} samples "
                    f"(min: {self.MIN_BUCKET_SAMPLE_SIZE}). Consider merging buckets."
                )
                # Still create bucket but mark it
                if len(bucket_preds) == 0:
                    continue
            
            # Calculate averages
            avg_predicted = sum(p['predicted_total'] for p in bucket_preds) / len(bucket_preds)
            avg_real = sum(p['real_total'] for p in bucket_preds) / len(bucket_preds)
            
            # Calculate ratio
            ratio = avg_real / avg_predicted if avg_predicted > 0 else 1.0
            
            bucket = CalibrationBucket(
                min_value=min_val,
                max_value=max_val,
                ratio=ratio,
                sample_count=len(bucket_preds),
                avg_predicted=avg_predicted,
                avg_real=avg_real
            )
            
            buckets.append(bucket)
            
            logger.info(
                f"Bucket [{min_val:.1f}, {max_val:.1f}): "
                f"n={len(bucket_preds)}, "
                f"pred={avg_predicted:.2f}, "
                f"real={avg_real:.2f}, "
                f"ratio={ratio:.3f}"
            )
        
        return buckets
    
    def fit(self, predictions: List[Dict]) -> None:
        """
        Fit calibration model using historical predictions.
        
        Args:
            predictions: List of dicts with keys:
                - predicted_total: float
                - real_total: float
        """
        self.calibration_buckets = self.calculate_calibration_ratios(predictions)
        self.is_calibrated = len(self.calibration_buckets) > 0
        
        if self.is_calibrated:
            logger.info(f"Calibration fitted with {len(self.calibration_buckets)} buckets")
        else:
            logger.warning("Calibration fitting failed - no valid buckets created")
    
    def _find_bucket(self, predicted_total: float) -> Optional[CalibrationBucket]:
        """
        Find the appropriate calibration bucket for a predicted total.
        
        Args:
            predicted_total: Predicted total goals
            
        Returns:
            CalibrationBucket or None if not found
        """
        for bucket in self.calibration_buckets:
            if bucket.min_value <= predicted_total < bucket.max_value:
                return bucket
        
        # Handle edge case: value >= last bucket's max
        if self.calibration_buckets and predicted_total >= self.calibration_buckets[-1].max_value:
            return self.calibration_buckets[-1]
        
        return None
    
    def apply_calibration(
        self,
        expected_home_goals: float,
        expected_away_goals: float
    ) -> Tuple[float, float]:
        """
        Apply bucket-based calibration to expected goals.
        
        Strategy:
        1. Calculate predicted total
        2. Find appropriate bucket and get ratio
        3. Apply ratio to total
        4. Redistribute to home/away maintaining proportions
        
        Args:
            expected_home_goals: Raw expected home goals
            expected_away_goals: Raw expected away goals
            
        Returns:
            Tuple of (calibrated_home_goals, calibrated_away_goals)
        """
        if not self.is_calibrated:
            logger.debug("Calibration not fitted, returning raw values")
            return (expected_home_goals, expected_away_goals)
        
        # Calculate predicted total
        predicted_total = expected_home_goals + expected_away_goals
        
        # Find bucket
        bucket = self._find_bucket(predicted_total)
        
        if bucket is None:
            logger.warning(f"No bucket found for predicted_total={predicted_total:.2f}")
            return (expected_home_goals, expected_away_goals)
        
        # Apply calibration ratio
        calibrated_total = predicted_total * bucket.ratio
        
        # Maintain proportions
        if predicted_total > 0:
            home_proportion = expected_home_goals / predicted_total
            away_proportion = expected_away_goals / predicted_total
        else:
            home_proportion = 0.5
            away_proportion = 0.5
        
        calibrated_home = calibrated_total * home_proportion
        calibrated_away = calibrated_total * away_proportion
        
        # Round to 2 decimals
        calibrated_home = round(calibrated_home, 2)
        calibrated_away = round(calibrated_away, 2)
        
        logger.debug(
            f"Calibration applied: {expected_home_goals:.2f}-{expected_away_goals:.2f} "
            f"(total={predicted_total:.2f}) → "
            f"{calibrated_home:.2f}-{calibrated_away:.2f} "
            f"(total={calibrated_total:.2f}, ratio={bucket.ratio:.3f})"
        )
        
        return (calibrated_home, calibrated_away)
    
    def get_calibration_summary(self) -> Dict:
        """
        Get summary of calibration buckets.
        
        Returns:
            Dict with calibration information
        """
        if not self.is_calibrated:
            return {
                'is_calibrated': False,
                'buckets': []
            }
        
        return {
            'is_calibrated': True,
            'bucket_count': len(self.calibration_buckets),
            'buckets': [
                {
                    'range': f"[{b.min_value:.1f}, {b.max_value:.1f})",
                    'ratio': round(b.ratio, 3),
                    'sample_count': b.sample_count,
                    'avg_predicted': round(b.avg_predicted, 2),
                    'avg_real': round(b.avg_real, 2)
                }
                for b in self.calibration_buckets
            ]
        }
