"""
Verification script: Check database constraints and indexes.

This script verifies that all required constraints and indexes from Task 16.1 are in place.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from sqlalchemy import text


async def main():
    """Verify database constraints and indexes."""
    
    print("\n" + "="*80)
    print("DATABASE CONSTRAINTS AND INDEXES VERIFICATION")
    print("="*80 + "\n")
    
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    all_checks_passed = True
    
    try:
        async with db_manager._get_session() as session:
            # 1. Check unique constraint on odds_data
            print("1. Checking unique constraint on odds_data (match_id, goal_line, odds_type)...")
            result = await session.execute(text("""
                SELECT constraint_name 
                FROM information_schema.table_constraints 
                WHERE table_name = 'odds_data' 
                AND constraint_type = 'UNIQUE'
            """))
            constraints = result.fetchall()
            if constraints:
                print(f"   ✓ Found unique constraint: {constraints[0][0]}")
            else:
                print("   ✗ No unique constraint found")
                all_checks_passed = False
            
            # 2. Check unique constraint on match_predictions
            print("\n2. Checking unique constraint on match_predictions (match_id, goal_line)...")
            result = await session.execute(text("""
                SELECT constraint_name 
                FROM information_schema.table_constraints 
                WHERE table_name = 'match_predictions' 
                AND constraint_type = 'UNIQUE'
                AND constraint_name = 'uq_match_predictions_match_goal_line'
            """))
            constraint = result.fetchone()
            if constraint:
                print(f"   ✓ Found unique constraint: {constraint[0]}")
            else:
                print("   ✗ Unique constraint not found")
                all_checks_passed = False
            
            # 3. Check foreign key constraints
            print("\n3. Checking foreign key constraints with CASCADE...")
            
            tables = ['odds_data', 'match_predictions', 'value_bets']
            for table in tables:
                result = await session.execute(text("""
                    SELECT tc.constraint_name, rc.delete_rule
                    FROM information_schema.referential_constraints rc
                    JOIN information_schema.table_constraints tc 
                        ON rc.constraint_name = tc.constraint_name
                    WHERE tc.table_name = :table_name
                    AND tc.constraint_type = 'FOREIGN KEY'
                """), {"table_name": table})
                fk = result.fetchone()
                if fk and fk[1] == 'CASCADE':
                    print(f"   ✓ {table}: {fk[0]} (ON DELETE {fk[1]})")
                elif fk:
                    print(f"   ⚠ {table}: {fk[0]} (ON DELETE {fk[1]}) - Expected CASCADE")
                    all_checks_passed = False
                else:
                    print(f"   ✗ {table}: No foreign key found")
                    all_checks_passed = False
            
            # 4. Check indexes on frequently queried columns
            print("\n4. Checking indexes on frequently queried columns...")
            
            expected_indexes = [
                ('odds_data', 'idx_odds_data_match_id'),
                ('odds_data', 'idx_odds_data_goal_line'),
                ('match_predictions', 'idx_match_predictions_match_id'),
                ('match_predictions', 'idx_match_predictions_goal_line'),
                ('value_bets', 'idx_value_bets_match_id'),
                ('value_bets', 'idx_value_bets_match_id_goal_line'),
                ('workflow_logs', 'idx_workflow_logs_workflow_date'),
                ('workflow_logs', 'idx_workflow_logs_status'),
            ]
            
            for table, index_name in expected_indexes:
                result = await session.execute(text("""
                    SELECT indexname 
                    FROM pg_indexes 
                    WHERE tablename = :table_name 
                    AND indexname = :index_name
                """), {"table_name": table, "index_name": index_name})
                index = result.fetchone()
                if index:
                    print(f"   ✓ {table}.{index_name}")
                else:
                    print(f"   ✗ {table}.{index_name} - Not found")
                    all_checks_passed = False
            
            # 5. Summary
            print("\n" + "="*80)
            if all_checks_passed:
                print("✅ ALL CHECKS PASSED")
                print("="*80)
                print("\nDatabase constraints and indexes are properly configured:")
                print("  • Unique constraints prevent duplicate records")
                print("  • Foreign keys ensure referential integrity with CASCADE delete")
                print("  • Indexes optimize query performance on frequently accessed columns")
            else:
                print("⚠️  SOME CHECKS FAILED")
                print("="*80)
                print("\nPlease review the output above and run the migration script if needed:")
                print("  py scripts/migrations/add_database_constraints.py")
            print()
        
    except Exception as e:
        print(f"\n✗ Verification failed: {e}\n")
        import traceback
        traceback.print_exc()
        raise
    finally:
        await db_manager.close()


if __name__ == '__main__':
    asyncio.run(main())
