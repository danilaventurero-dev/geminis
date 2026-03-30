"""
Example demonstrating logging and retry infrastructure.

Shows how to use WorkflowLogger and database retry logic in workflow components.
"""

import asyncio
from datetime import date
from sqlalchemy.exc import OperationalError

from src.workflow.workflow_logger import WorkflowLogger, WorkflowSummaryReporter
from src.workflow.database_retry import execute_with_retry, with_retry, DatabaseRetryError


# Example 1: Basic structured logging
def example_basic_logging():
    """Demonstrate basic structured logging."""
    print("\n" + "="*80)
    print("Example 1: Basic Structured Logging")
    print("="*80)
    
    # Create logger for a component
    logger = WorkflowLogger(component="OddsFetcher")
    
    # Log at different severity levels
    logger.info("Starting odds fetch", match_id="match_123")
    logger.debug("Fetching from Betsson", match_id="match_123", url="https://betsson.com")
    logger.warning("Rate limit approaching", match_id="match_123", requests_remaining=5)
    
    # Log with goal line context
    logger.info("Odds fetched successfully", match_id="match_123", goal_line=2.5, 
                over_odds=1.85, under_odds=2.10)
    
    # Log error with exception
    try:
        raise ValueError("Invalid odds format")
    except ValueError as e:
        logger.error("Failed to parse odds", match_id="match_123", error=e)
    
    print("\n✓ Logged messages at different severity levels with structured context")


# Example 2: Workflow summary report
def example_summary_report():
    """Demonstrate workflow summary report generation."""
    print("\n" + "="*80)
    print("Example 2: Workflow Summary Report")
    print("="*80)
    
    # Generate text summary
    report = WorkflowSummaryReporter.generate_summary_report(
        workflow_date=date(2024, 1, 15),
        matches_retrieved=47,
        matches_processed=45,
        odds_fetched=90,
        predictions_generated=90,
        value_bets_identified=12,
        errors=[
            "Match match_123: Connection timeout",
            "Match match_456: Invalid data format"
        ],
        warnings=[
            "Match match_789: No Over/Under 3.5 odds available"
        ],
        execution_time_seconds=245.5
    )
    
    print(report)
    
    # Generate JSON summary
    json_summary = WorkflowSummaryReporter.generate_json_summary(
        workflow_date=date(2024, 1, 15),
        matches_retrieved=47,
        matches_processed=45,
        odds_fetched=90,
        predictions_generated=90,
        value_bets_identified=12,
        errors=["Match match_123: Connection timeout"],
        warnings=["Match match_789: No Over/Under 3.5 odds available"],
        execution_time_seconds=245.5
    )
    
    print("\nJSON Summary:")
    import json
    print(json.dumps(json_summary, indent=2))


# Example 3: Database retry logic
async def example_database_retry():
    """Demonstrate database retry with exponential backoff."""
    print("\n" + "="*80)
    print("Example 3: Database Retry Logic")
    print("="*80)
    
    # Simulate flaky database operation
    attempt_count = 0
    
    async def flaky_database_operation():
        nonlocal attempt_count
        attempt_count += 1
        print(f"  Attempt {attempt_count}: Executing database query...")
        
        if attempt_count < 3:
            print(f"  Attempt {attempt_count}: Connection failed (transient error)")
            raise OperationalError("Connection timeout", None, None)
        
        print(f"  Attempt {attempt_count}: Success!")
        return "Query result"
    
    try:
        result = await execute_with_retry(
            flaky_database_operation,
            max_retries=3,
            base_delay=0.5,
            operation_name="fetch matches"
        )
        print(f"\n✓ Operation succeeded after {attempt_count} attempts")
        print(f"  Result: {result}")
    except DatabaseRetryError as e:
        print(f"\n✗ Operation failed: {e}")


# Example 4: Retry decorator
async def example_retry_decorator():
    """Demonstrate retry decorator usage."""
    print("\n" + "="*80)
    print("Example 4: Retry Decorator")
    print("="*80)
    
    attempt_count = 0
    
    @with_retry(max_retries=3, base_delay=0.5, operation_name="store prediction")
    async def store_prediction(match_id: str, prediction: float):
        nonlocal attempt_count
        attempt_count += 1
        print(f"  Attempt {attempt_count}: Storing prediction for {match_id}...")
        
        if attempt_count < 2:
            print(f"  Attempt {attempt_count}: Database connection failed")
            raise OperationalError("Connection lost", None, None)
        
        print(f"  Attempt {attempt_count}: Success!")
        return f"Stored prediction {prediction} for {match_id}"
    
    try:
        result = await store_prediction("match_123", 0.65)
        print(f"\n✓ Operation succeeded after {attempt_count} attempts")
        print(f"  Result: {result}")
    except DatabaseRetryError as e:
        print(f"\n✗ Operation failed: {e}")


# Example 5: Combined logging and retry
async def example_combined():
    """Demonstrate combined logging and retry in a workflow component."""
    print("\n" + "="*80)
    print("Example 5: Combined Logging and Retry")
    print("="*80)
    
    logger = WorkflowLogger(component="PredictionEngine")
    attempt_count = 0
    
    async def generate_prediction_with_retry(match_id: str):
        nonlocal attempt_count
        
        async def generate_prediction():
            nonlocal attempt_count
            attempt_count += 1
            
            logger.info("Generating prediction", match_id=match_id, attempt=attempt_count)
            
            if attempt_count < 2:
                logger.warning("Database connection failed, will retry", 
                             match_id=match_id, attempt=attempt_count)
                raise OperationalError("Connection timeout", None, None)
            
            logger.info("Prediction generated successfully", 
                       match_id=match_id, model_prob=0.65)
            return 0.65
        
        try:
            result = await execute_with_retry(
                generate_prediction,
                max_retries=3,
                base_delay=0.5,
                operation_name=f"generate prediction for {match_id}"
            )
            return result
        except DatabaseRetryError as e:
            logger.error("Failed to generate prediction after retries", 
                        match_id=match_id, error=e)
            raise
    
    try:
        prediction = await generate_prediction_with_retry("match_123")
        print(f"\n✓ Generated prediction: {prediction}")
    except DatabaseRetryError:
        print("\n✗ Failed to generate prediction")


async def main():
    """Run all examples."""
    print("\n" + "="*80)
    print("LOGGING AND RETRY INFRASTRUCTURE EXAMPLES")
    print("="*80)
    
    # Run examples
    example_basic_logging()
    example_summary_report()
    await example_database_retry()
    await example_retry_decorator()
    await example_combined()
    
    print("\n" + "="*80)
    print("ALL EXAMPLES COMPLETED")
    print("="*80 + "\n")


if __name__ == "__main__":
    asyncio.run(main())
