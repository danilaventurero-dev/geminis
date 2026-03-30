"""
Complete System Validation Script - Task 18

This script performs a comprehensive validation of the automated daily workflow system:
1. Runs complete workflow with test data
2. Verifies all components integrated correctly
3. Verifies all database tables populated correctly
4. Verifies logging and error handling work as expected
5. Runs all existing tests

Usage:
    python scripts/validate_complete_workflow.py
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime, date, timedelta
import yaml
from typing import List, Dict, Any
import subprocess

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.expected_goals_engine import ExpectedGoalsEngine
from src.team_statistics_service import TeamStatisticsService
from src.league_statistics_service import LeagueStatisticsService
from src.domain.services.lambda_calculator import LambdaCalculator
from src.prediction_models import LambdaConfig
from src.workflow.workflow_orchestrator import WorkflowOrchestrator
from src.workflow.match_retriever import MatchRetriever
from src.workflow.margin_remover import MarginRemover
from src.workflow.prediction_engine import PredictionEngine
from src.workflow.value_detector import ValueDetector
from src.workflow.result_tracker import ResultTracker
from src.workflow.metrics_calculator import MetricsCalculator
from src.workflow.models import OddsData
from sqlalchemy import text


class ValidationResult:
    """Stores validation results."""
    
    def __init__(self):
        self.passed: List[str] = []
        self.failed: List[str] = []
        self.warnings: List[str] = []
    
    def add_pass(self, test_name: str):
        self.passed.append(test_name)
        print(f"  ✓ {test_name}")
    
    def add_fail(self, test_name: str, error: str = ""):
        self.failed.append(f"{test_name}: {error}" if error else test_name)
        print(f"  ✗ {test_name}")
        if error:
            print(f"    Error: {error}")
    
    def add_warning(self, message: str):
        self.warnings.append(message)
        print(f"  ⚠ {message}")
    
    def print_summary(self):
        print("\n" + "="*80)
        print("VALIDATION SUMMARY")
        print("="*80)
        print(f"Passed: {len(self.passed)}")
        print(f"Failed: {len(self.failed)}")
        print(f"Warnings: {len(self.warnings)}")
        
        if self.failed:
            print("\nFailed tests:")
            for failure in self.failed:
                print(f"  ✗ {failure}")
        
        if self.warnings:
            print("\nWarnings:")
            for warning in self.warnings:
                print(f"  ⚠ {warning}")
        
        print("\n" + "="*80)
        
        if self.failed:
            print("❌ VALIDATION FAILED")
        else:
            print("✅ VALIDATION PASSED")
        print("="*80 + "\n")
        
        return len(self.failed) == 0


async def validate_database_schema(db_manager: DatabaseManager, result: ValidationResult):
    """Validate that all required database tables exist."""
    print("\n" + "-"*80)
    print("1. DATABASE SCHEMA VALIDATION")
    print("-"*80)
    
    required_tables = [
        'leagues',
        'matches',
        'match_predictions',
        'value_bets',
        'odds_data',
        'performance_metrics',
        'workflow_logs',
        'match_simulations'
    ]
    
    async with db_manager._get_session() as session:
        for table in required_tables:
            try:
                query = text(f"""
                    SELECT EXISTS (
                        SELECT FROM information_schema.tables 
                        WHERE table_name = :table_name
                    )
                """)
                res = await session.execute(query, {'table_name': table})
                exists = res.scalar()
                
                if exists:
                    result.add_pass(f"Table '{table}' exists")
                else:
                    result.add_fail(f"Table '{table}' missing")
            except Exception as e:
                result.add_fail(f"Error checking table '{table}'", str(e))


async def validate_database_constraints(db_manager: DatabaseManager, result: ValidationResult):
    """Validate database constraints and indexes."""
    print("\n" + "-"*80)
    print("2. DATABASE CONSTRAINTS VALIDATION")
    print("-"*80)
    
    async with db_manager._get_session() as session:
        # Check unique constraints
        try:
            query = text("""
                SELECT COUNT(*) FROM information_schema.table_constraints
                WHERE constraint_type = 'UNIQUE'
                AND table_name IN ('odds_data', 'match_predictions')
            """)
            res = await session.execute(query)
            count = res.scalar()
            
            if count >= 2:
                result.add_pass(f"Unique constraints exist ({count} found)")
            else:
                result.add_warning(f"Expected at least 2 unique constraints, found {count}")
        except Exception as e:
            result.add_fail("Error checking unique constraints", str(e))
        
        # Check foreign key constraints
        try:
            query = text("""
                SELECT COUNT(*) FROM information_schema.table_constraints
                WHERE constraint_type = 'FOREIGN KEY'
                AND table_name IN ('match_predictions', 'value_bets', 'odds_data')
            """)
            res = await session.execute(query)
            count = res.scalar()
            
            if count >= 3:
                result.add_pass(f"Foreign key constraints exist ({count} found)")
            else:
                result.add_warning(f"Expected at least 3 foreign key constraints, found {count}")
        except Exception as e:
            result.add_fail("Error checking foreign key constraints", str(e))


async def create_test_data(db_manager: DatabaseManager, result: ValidationResult) -> List[Any]:
    """Create test data for validation."""
    print("\n" + "-"*80)
    print("3. TEST DATA CREATION")
    print("-"*80)
    
    test_matches = []
    
    async with db_manager._get_session() as session:
        try:
            # Get existing matches from today or tomorrow
            query = text("""
                SELECT match_id, home_team, away_team, competition, kickoff_time, league_id
                FROM matches
                WHERE kickoff_time >= CURRENT_DATE
                AND kickoff_time < CURRENT_DATE + INTERVAL '2 days'
                AND competition IN ('La Liga', 'Premier League', 'Bundesliga', 'Serie A', 'Champions League')
                LIMIT 5
            """)
            res = await session.execute(query)
            rows = res.fetchall()
            
            if rows:
                for row in rows:
                    test_matches.append({
                        'match_id': row[0],
                        'home_team': row[1],
                        'away_team': row[2],
                        'competition': row[3],
                        'kickoff_time': row[4],
                        'league_id': row[5]
                    })
                result.add_pass(f"Found {len(test_matches)} existing matches for testing")
            else:
                result.add_warning("No upcoming matches found in database")
                result.add_warning("Consider running: python scripts/sync_future_matches.py")
        
        except