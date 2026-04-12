"""
Database migration: Add workflow tables.

Creates new tables for automated workflow:
- odds_data: Store fetched odds (opening and closing)
- performance_metrics: Store calculated performance metrics
- workflow_logs: Store workflow execution logs
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from sqlalchemy import text


async def main():
    """Run migration to add workflow tables."""
    
    print("\n" + "="*80)
    print("DATABASE MIGRATION: Add Workflow Tables")
    print("="*80 + "\n")
    
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    try:
        async with db_manager._get_session() as session:
            # Create odds_data table
            print("Creating odds_data table...")
            await session.execute(text("""
                CREATE TABLE IF NOT EXISTS odds_data (
                    odds_id SERIAL PRIMARY KEY,
                    match_id UUID REFERENCES matches(id) ON DELETE CASCADE,
                    goal_line DECIMAL(3,1) NOT NULL,
                    odds_type VARCHAR(10) NOT NULL CHECK (odds_type IN ('opening', 'closing')),
                    over_odds DECIMAL(6,2) NOT NULL,
                    under_odds DECIMAL(6,2) NOT NULL,
                    bookmaker VARCHAR(100),
                    fetched_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(match_id, goal_line, odds_type)
                )
            """))
            
            # Create indexes for odds_data
            await session.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_odds_data_match_id 
                ON odds_data(match_id)
            """))
            await session.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_odds_data_fetched_at 
                ON odds_data(fetched_at)
            """))
            
            print("✓ odds_data table created")
            
            # Create performance_metrics table
            print("Creating performance_metrics table...")
            await session.execute(text("""
                CREATE TABLE IF NOT EXISTS performance_metrics (
                    metric_id SERIAL PRIMARY KEY,
                    metric_date DATE NOT NULL,
                    total_bets INTEGER NOT NULL,
                    total_stake DECIMAL(10,2) NOT NULL,
                    total_profit DECIMAL(10,2) NOT NULL,
                    roi DECIMAL(6,2) NOT NULL,
                    yield DECIMAL(6,2) NOT NULL,
                    avg_clv DECIMAL(6,2),
                    calibration_score DECIMAL(5,4),
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                )
            """))
            
            # Create index for performance_metrics
            await session.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_performance_metrics_date 
                ON performance_metrics(metric_date)
            """))
            
            print("✓ performance_metrics table created")
            
            # Create workflow_logs table
            print("Creating workflow_logs table...")
            await session.execute(text("""
                CREATE TABLE IF NOT EXISTS workflow_logs (
                    log_id SERIAL PRIMARY KEY,
                    workflow_date DATE NOT NULL,
                    stage VARCHAR(50) NOT NULL,
                    status VARCHAR(20) NOT NULL CHECK (status IN ('success', 'failure', 'partial')),
                    matches_processed INTEGER,
                    bets_identified INTEGER,
                    error_count INTEGER,
                    message TEXT,
                    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
                )
            """))
            
            # Create index for workflow_logs
            await session.execute(text("""
                CREATE INDEX IF NOT EXISTS idx_workflow_logs_date 
                ON workflow_logs(workflow_date)
            """))
            
            print("✓ workflow_logs table created")
            
            await session.commit()
        
        print("\n" + "="*80)
        print("MIGRATION COMPLETED SUCCESSFULLY")
        print("="*80 + "\n")
        print("Tables created:")
        print("  - odds_data (with indexes)")
        print("  - performance_metrics (with indexes)")
        print("  - workflow_logs (with indexes)")
        print()
        
    except Exception as e:
        print(f"\n✗ Migration failed: {e}\n")
        raise
    finally:
        await db_manager.close()


if __name__ == '__main__':
    asyncio.run(main())
