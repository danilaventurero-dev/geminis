"""
Metrics Calculator for performance analysis.

Calculates ROI, Yield, CLV, and Calibration metrics.
"""

import logging
from typing import Optional
from datetime import date, datetime
from collections import defaultdict

from src.workflow.models import MetricsReport
from src.database_manager import DatabaseManager
from sqlalchemy import text


logger = logging.getLogger(__name__)


class MetricsCalculator:
    """
    Metrics calculator for performance analysis.
    
    Calculates:
    - ROI (Return on Investment)
    - Yield (average profit per bet)
    - CLV (Closing Line Value)
    - Calibration (predicted vs actual frequencies)
    """
    
    def __init__(self, db_manager: DatabaseManager):
        """
        Initialize metrics calculator.
        
        Args:
            db_manager: Database manager instance
        """
        self.db = db_manager
    
    async def calculate_roi(self, start_date: Optional[date] = None,
                           end_date: Optional[date] = None) -> float:
        """
        Calculate ROI across all completed bets in date range.
        
        ROI = (total_profit / total_stake) * 100
        
        Args:
            start_date: Start date for filtering (optional)
            end_date: End date for filtering (optional)
        
        Returns:
            ROI as percentage
        """
        try:
            async with self.db._get_session() as session:
                query = text("""
                    SELECT 
                        SUM(recommended_stake) as total_stake,
                        SUM(profit_loss) as total_profit
                    FROM value_bets
                    WHERE actual_result IS NOT NULL
                    AND actual_result != 'VOID'
                    """ + (
                        " AND match_date >= :start_date" if start_date else ""
                    ) + (
                        " AND match_date <= :end_date" if end_date else ""
                    ))
                
                params = {}
                if start_date:
                    params['start_date'] = start_date
                if end_date:
                    params['end_date'] = end_date
                
                result = await session.execute(query, params)
                row = result.fetchone()
                
                if not row or row[0] is None:
                    return 0.0
                
                total_stake, total_profit = row
                
                if total_stake == 0:
                    return 0.0
                
                roi = (float(total_profit) / float(total_stake)) * 100
                
                logger.info(f"ROI calculated: {roi:.2f}% (stake={total_stake}, profit={total_profit})")
                
                return roi
                
        except Exception as e:
            logger.error(f"Error calculating ROI: {e}", exc_info=True)
            return 0.0
    
    async def calculate_yield(self, start_date: Optional[date] = None,
                             end_date: Optional[date] = None) -> float:
        """
        Calculate yield as average profit per bet.
        
        Yield = total_profit / number_of_bets
        
        Args:
            start_date: Start date for filtering (optional)
            end_date: End date for filtering (optional)
        
        Returns:
            Yield as decimal
        """
        try:
            async with self.db._get_session() as session:
                query = text("""
                    SELECT 
                        COUNT(*) as total_bets,
                        SUM(profit_loss) as total_profit
                    FROM value_bets
                    WHERE actual_result IS NOT NULL
                    AND actual_result != 'VOID'
                    """ + (
                        " AND match_date >= :start_date" if start_date else ""
                    ) + (
                        " AND match_date <= :end_date" if end_date else ""
                    ))
                
                params = {}
                if start_date:
                    params['start_date'] = start_date
                if end_date:
                    params['end_date'] = end_date
                
                result = await session.execute(query, params)
                row = result.fetchone()
                
                if not row or row[0] == 0:
                    return 0.0
                
                total_bets, total_profit = row
                
                yield_value = float(total_profit) / total_bets
                
                logger.info(f"Yield calculated: {yield_value:.2f} (bets={total_bets}, profit={total_profit})")
                
                return yield_value
                
        except Exception as e:
            logger.error(f"Error calculating yield: {e}", exc_info=True)
            return 0.0
    
    async def calculate_clv(self, bet_id: int) -> Optional[float]:
        """
        Calculate CLV for a specific bet.
        
        CLV = (closing_odds - opening_odds) / opening_odds
        
        Args:
            bet_id: Bet identifier
        
        Returns:
            CLV as decimal, None if closing odds not available
        """
        try:
            async with self.db._get_session() as session:
                query = text("""
                    SELECT market_odds, closing_odds
                    FROM value_bets
                    WHERE id = :bet_id
                """)
                result = await session.execute(query, {'bet_id': bet_id})
                row = result.fetchone()
                
                if not row or row[1] is None:
                    return None
                
                opening_odds, closing_odds = row
                
                clv = (float(closing_odds) - float(opening_odds)) / float(opening_odds)
                
                return clv
                
        except Exception as e:
            logger.error(f"Error calculating CLV for bet {bet_id}: {e}", exc_info=True)
            return None
    
    async def calculate_average_clv(self, start_date: Optional[date] = None,
                                   end_date: Optional[date] = None) -> Optional[float]:
        """
        Calculate average CLV across all bets with closing odds.
        
        Args:
            start_date: Start date for filtering (optional)
            end_date: End date for filtering (optional)
        
        Returns:
            Average CLV as decimal, None if no closing odds available
        """
        try:
            async with self.db._get_session() as session:
                query = text("""
                    SELECT market_odds, closing_odds
                    FROM value_bets
                    WHERE closing_odds IS NOT NULL
                    """ + (
                        " AND match_date >= :start_date" if start_date else ""
                    ) + (
                        " AND match_date <= :end_date" if end_date else ""
                    ))
                
                params = {}
                if start_date:
                    params['start_date'] = start_date
                if end_date:
                    params['end_date'] = end_date
                
                result = await session.execute(query, params)
                rows = result.fetchall()
                
                if not rows:
                    return None
                
                clv_values = []
                for opening_odds, closing_odds in rows:
                    clv = (float(closing_odds) - float(opening_odds)) / float(opening_odds)
                    clv_values.append(clv)
                
                avg_clv = sum(clv_values) / len(clv_values)
                
                logger.info(f"Average CLV calculated: {avg_clv:.4f} ({len(clv_values)} bets)")
                
                return avg_clv
                
        except Exception as e:
            logger.error(f"Error calculating average CLV: {e}", exc_info=True)
            return None
    
    async def calculate_calibration(self, start_date: Optional[date] = None,
                                   end_date: Optional[date] = None) -> Optional[float]:
        """
        Calculate calibration by comparing predicted probabilities to actual outcomes.
        
        Groups predictions by probability ranges and compares to actual win rates.
        
        Args:
            start_date: Start date for filtering (optional)
            end_date: End date for filtering (optional)
        
        Returns:
            Calibration score (lower is better), None if insufficient data
        """
        try:
            async with self.db._get_session() as session:
                query = text("""
                    SELECT model_probability, actual_result
                    FROM value_bets
                    WHERE actual_result IS NOT NULL
                    AND actual_result != 'VOID'
                    """ + (
                        " AND match_date >= :start_date" if start_date else ""
                    ) + (
                        " AND match_date <= :end_date" if end_date else ""
                    ))
                
                params = {}
                if start_date:
                    params['start_date'] = start_date
                if end_date:
                    params['end_date'] = end_date
                
                result = await session.execute(query, params)
                rows = result.fetchall()
                
                if len(rows) < 10:  # Need minimum data for calibration
                    return None
                
                # Group by probability ranges
                ranges = [(0.5, 0.6), (0.6, 0.7), (0.7, 0.8), (0.8, 0.9), (0.9, 1.0)]
                calibration_errors = []
                
                for min_prob, max_prob in ranges:
                    range_bets = [
                        (float(prob), result)
                        for prob, result in rows
                        if min_prob <= float(prob) < max_prob
                    ]
                    
                    if not range_bets:
                        continue
                    
                    avg_predicted = sum(prob for prob, _ in range_bets) / len(range_bets)
                    actual_win_rate = sum(1 for _, result in range_bets if result == 'WON') / len(range_bets)
                    
                    error = abs(avg_predicted - actual_win_rate)
                    calibration_errors.append(error)
                
                if not calibration_errors:
                    return None
                
                # Average calibration error
                calibration_score = sum(calibration_errors) / len(calibration_errors)
                
                logger.info(f"Calibration calculated: {calibration_score:.4f}")
                
                return calibration_score
                
        except Exception as e:
            logger.error(f"Error calculating calibration: {e}", exc_info=True)
            return None
    
    async def generate_metrics_report(self, report_date: Optional[date] = None) -> MetricsReport:
        """
        Generate comprehensive performance metrics report.
        
        Args:
            report_date: Date for report (default: today)
        
        Returns:
            MetricsReport with all calculated metrics
        """
        if report_date is None:
            report_date = date.today()
        
        try:
            # Get total bets count
            async with self.db._get_session() as session:
                query = text("""
                    SELECT 
                        COUNT(*) as total_bets,
                        COUNT(CASE WHEN actual_result IS NOT NULL THEN 1 END) as completed_bets,
                        SUM(recommended_stake) as total_stake,
                        SUM(CASE WHEN actual_result IS NOT NULL THEN profit_loss ELSE 0 END) as total_profit
                    FROM value_bets
                """)
                result = await session.execute(query)
                row = result.fetchone()
                
                total_bets, completed_bets, total_stake, total_profit = row
            
            # Calculate metrics
            roi = await self.calculate_roi()
            yield_value = await self.calculate_yield()
            avg_clv = await self.calculate_average_clv()
            calibration = await self.calculate_calibration()
            
            report = MetricsReport(
                report_date=report_date,
                total_bets=total_bets or 0,
                completed_bets=completed_bets or 0,
                total_stake=float(total_stake) if total_stake else 0.0,
                total_profit=float(total_profit) if total_profit else 0.0,
                roi=roi,
                yield_=yield_value,
                avg_clv=avg_clv,
                calibration_score=calibration
            )
            
            # Store in database
            await self._store_metrics(report)
            
            logger.info(f"Generated metrics report for {report_date}")
            
            return report
            
        except Exception as e:
            logger.error(f"Error generating metrics report: {e}", exc_info=True)
            raise
    
    async def _store_metrics(self, report: MetricsReport):
        """Store metrics report in database."""
        try:
            async with self.db._get_session() as session:
                query = text("""
                    INSERT INTO performance_metrics
                    (metric_date, total_bets, total_stake, total_profit, roi, yield, avg_clv, calibration_score)
                    VALUES
                    (:metric_date, :total_bets, :total_stake, :total_profit, :roi, :yield, :avg_clv, :calibration)
                """)
                
                await session.execute(query, {
                    'metric_date': report.report_date,
                    'total_bets': report.total_bets,
                    'total_stake': report.total_stake,
                    'total_profit': report.total_profit,
                    'roi': report.roi,
                    'yield': report.yield_,
                    'avg_clv': report.avg_clv,
                    'calibration': report.calibration_score
                })
                
                await session.commit()
                
        except Exception as e:
            logger.error(f"Error storing metrics: {e}", exc_info=True)
            raise
