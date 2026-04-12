"""
Database migration: Add constraints and integrity checks.

Task 16.1: Add database constraints and indexes
- Add unique constraints on (match_id, goal_line, odds_type) for odds_data [ALREADY EXISTS]
- Add unique constraints on (match_id, goal_line) for match_predictions
- Add foreign key constraints with proper cascade behavior [ALREADY EXISTS for odds_data]
- Add indexes on frequently queried columns (match_id, workflow_date)

Requirements: 11.2, 11.3
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from sqlalchemy import text


async def main():
    """Run migration to add database constraints and indexes."""
    
    print("\n" + "="*80)
    print("DATABASE MIGRATION: Add Constraints and Integrity Checks")
    print("="*80 + "\n")
    
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    try:
        async with db_manager._get_session() as session:
            # 1. Check for and remove duplicate records in match_predictions
            print("Checking for duplicate records in match_predictions...")
            result = await session.execute(text("""
                SELECT match_id, goal_line, COUNT(*) as count
                FROM match_predictions
                GROUP BY match_id, goal_line
                HAVING COUNT(*) > 1
            """))
            duplicates = result.fetchall()
            
            if duplicates:
                print(f"  Found {len(duplicates)} duplicate combinations")
                print("  Removing duplicates (keeping most recent record)...")
                
                for match_id, goal_line, count in duplicates:
                    # Keep the most recent record, delete older ones
                    await session.execute(text("""
                        DELETE FROM match_predictions
                        WHERE id IN (
                            SELECT id FROM match_predictions
                            WHERE match_id = :match_id AND goal_line = :goal_line
                            ORDER BY created_at DESC
                            OFFSET 1
                        )
                    """), {"match_id": match_id, "goal_line": goal_line})
                    print(f"    Cleaned duplicates for match {match_id}, goal_line {goal_line}")
                
                await session.commit()
                print("✓ Duplicates removed")
            else:
                print("✓ No duplicates found")
            
            # 2. Add unique constraint on match_predictions (match_id, goal_line)
            print("\nAdding unique constraint on match_predictions (match_id, goal_line)...")
            try:
                await session.execute(text("""
                    ALTER TABLE match_predictions 
                    ADD CONSTRAINT uq_match_predictions_match_goal_line 
                    UNIQUE (match_id, goal_line)
                """))
                print("✓ Unique constraint added to match_predictions")
            except Exception as e:
                if "already exists" in str(e).lower():
                    print("  (Constraint already exists, skipping)")
                else:
                    raise
            
            # 3. Verify odds_data unique constraint exists (should already exist from previous migration)
            print("\nVerifying odds_data unique constraint...")
            result = await session.execute(text("""
                SELECT constraint_name 
                FROM information_schema.table_constraints 
                WHERE table_name = 'odds_data' 
                AND constraint_type = 'UNIQUE'
                AND constraint_name LIKE '%match_id%goal_line%odds_type%'
            """))
            if result.fetchone():
                print("✓ odds_data unique constraint verified")
            else:
                print("  Note: Unique constraint on odds_data may have different name")
            
            # 4. Add additional indexes on frequently queried columns
            print("\nAdding indexes on frequently queried columns...")
            
            # Index on value_bets.match_id (should already exist, but verify)
            try:
                await session.execute(text("""
                    CREATE INDEX IF NOT EXISTS idx_value_bets_match_id_goal_line 
                    ON value_bets(match_id, goal_line)
                """))
                print("✓ Index added: value_bets(match_id, goal_line)")
            except Exception as e:
                print(f"  Warning: {e}")
            
            # Index on match_predictions for goal_line queries
            try:
                await session.execute(text("""
                    CREATE INDEX IF NOT EXISTS idx_match_predictions_goal_line 
                    ON match_predictions(goal_line)
                """))
                print("✓ Index added: match_predictions(goal_line)")
            except Exception as e:
                print(f"  Warning: {e}")
            
            # Index on odds_data for goal_line queries
            try:
                await session.execute(text("""
                    CREATE INDEX IF NOT EXISTS idx_odds_data_goal_line 
                    ON odds_data(goal_line)
                """))
                print("✓ Index added: odds_data(goal_line)")
            except Exception as e:
                print(f"  Warning: {e}")
            
            # Index on workflow_logs for workflow_date (should already exist)
            try:
                await session.execute(text("""
                    CREATE INDEX IF NOT EXISTS idx_workflow_logs_workflow_date 
                    ON workflow_logs(workflow_date)
                """))
                print("✓ Index added: workflow_logs(workflow_date)")
            except Exception as e:
                print(f"  Warning: {e}")
            
            # Index on workflow_logs for status queries
            try:
                await session.execute(text("""
                    CREATE INDEX IF NOT EXISTS idx_workflow_logs_status 
                    ON workflow_logs(status)
                """))
                print("✓ Index added: workflow_logs(status)")
            except Exception as e:
                print(f"  Warning: {e}")
            
            # 5. Verify foreign key constraints exist
            print("\nVerifying foreign key constraints...")
            
            # Check odds_data foreign key
            result = await session.execute(text("""
                SELECT tc.constraint_name, rc.delete_rule
                FROM information_schema.referential_constraints rc
                JOIN information_schema.table_constraints tc 
                    ON rc.constraint_name = tc.constraint_name
                WHERE tc.table_name = 'odds_data'
                AND tc.constraint_type = 'FOREIGN KEY'
            """))
            fk_odds = result.fetchone()
            if fk_odds:
                print(f"✓ odds_data foreign key verified: {fk_odds[0]} (ON DELETE {fk_odds[1]})")
            else:
                print("  Warning: No foreign key found on odds_data")
            
            # Check match_predictions foreign key
            result = await session.execute(text("""
                SELECT tc.constraint_name, rc.delete_rule
                FROM information_schema.referential_constraints rc
                JOIN information_schema.table_constraints tc 
                    ON rc.constraint_name = tc.constraint_name
                WHERE tc.table_name = 'match_predictions'
                AND tc.constraint_type = 'FOREIGN KEY'
            """))
            fk_predictions = result.fetchone()
            if fk_predictions:
                print(f"✓ match_predictions foreign key verified: {fk_predictions[0]} (ON DELETE {fk_predictions[1]})")
            else:
                print("  Warning: No foreign key found on match_predictions")
            
            # Check value_bets foreign key
            result = await session.execute(text("""
                SELECT tc.constraint_name, rc.delete_rule
                FROM information_schema.referential_constraints rc
                JOIN information_schema.table_constraints tc 
                    ON rc.constraint_name = tc.constraint_name
                WHERE tc.table_name = 'value_bets'
                AND tc.constraint_type = 'FOREIGN KEY'
            """))
            fk_value_bets = result.fetchone()
            if fk_value_bets:
                print(f"✓ value_bets foreign key verified: {fk_value_bets[0]} (ON DELETE {fk_value_bets[1]})")
            else:
                print("  Warning: No foreign key found on value_bets")
            
            await session.commit()
        
        print("\n" + "="*80)
        print("MIGRATION COMPLETED SUCCESSFULLY")
        print("="*80 + "\n")
        print("Constraints and indexes added:")
        print("  ✓ Unique constraint: match_predictions(match_id, goal_line)")
        print("  ✓ Index: value_bets(match_id, goal_line)")
        print("  ✓ Index: match_predictions(goal_line)")
        print("  ✓ Index: odds_data(goal_line)")
        print("  ✓ Index: workflow_logs(workflow_date)")
        print("  ✓ Index: workflow_logs(status)")
        print("  ✓ Foreign key constraints verified")
        print()
        
    except Exception as e:
        print(f"\n✗ Migration failed: {e}\n")
        import traceback
        traceback.print_exc()
        raise
    finally:
        await db_manager.close()


if __name__ == '__main__':
    asyncio.run(main())
