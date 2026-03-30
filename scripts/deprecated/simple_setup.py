"""
Simple database setup script using asyncpg.
"""

import asyncio
import sys
import os
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))


async def main():
    """Setup database and tables."""
    
    print("\n" + "="*80)
    print("SPORTS BETTING DATABASE SETUP")
    print("="*80 + "\n")
    
    # Load environment variables
    from dotenv import load_dotenv
    load_dotenv()
    
    db_host = os.getenv('DB_HOST', 'localhost')
    db_port = os.getenv('DB_PORT', '5432')
    db_name = os.getenv('DB_NAME', 'sports_betting')
    db_user = os.getenv('DB_USER', 'postgres')
    db_password = os.getenv('DB_PASSWORD')
    
    if not db_password or db_password == 'COLOCA_TU_PASSWORD_AQUI':
        print("❌ Error: DB_PASSWORD not configured in .env file")
        print("\nPlease edit .env and set your PostgreSQL password")
        sys.exit(1)
    
    api_key = os.getenv('API_KEY')
    if not api_key or api_key == 'COLOCA_TU_API_KEY_AQUI':
        print("❌ Error: API_KEY not configured in .env file")
        print("\nPlease edit .env and set your API-Football key")
        sys.exit(1)
    
    print("✓ Configuration loaded from .env")
    print(f"  Database: {db_name}")
    print(f"  Host: {db_host}:{db_port}")
    print(f"  User: {db_user}\n")
    
    # Try to connect and create database
    import asyncpg
    
    try:
        # Connect to default postgres database
        print("Connecting to PostgreSQL...")
        conn = await asyncpg.connect(
            host=db_host,
            port=int(db_port),
            database='postgres',
            user=db_user,
            password=db_password
        )
        
        print("✓ Connected to PostgreSQL\n")
        
        # Check if database exists
        result = await conn.fetchval(
            "SELECT 1 FROM pg_database WHERE datname = $1",
            db_name
        )
        
        if result:
            print(f"✓ Database '{db_name}' already exists")
        else:
            # Create database
            await conn.execute(f'CREATE DATABASE {db_name}')
            print(f"✓ Database '{db_name}' created")
        
        await conn.close()
        
    except asyncpg.InvalidPasswordError:
        print("❌ Error: Invalid password")
        print("\nPlease check your DB_PASSWORD in .env file")
        sys.exit(1)
    except asyncpg.PostgresConnectionError as e:
        print(f"❌ Error: Cannot connect to PostgreSQL")
        print(f"   {e}")
        print("\nPossible issues:")
        print("  1. PostgreSQL is not running")
        print("  2. Wrong host/port in .env file")
        sys.exit(1)
    except Exception as e:
        print(f"❌ Error: {e}")
        sys.exit(1)
    
    # Create tables
    print("\nCreating tables...")
    
    try:
        from src.configuration_manager import ConfigurationManager
        from src.database_manager import DatabaseManager
        
        config_manager = ConfigurationManager.load()
        config = config_manager._config
        
        db_manager = DatabaseManager(config.database)
        await db_manager.initialize()
        await db_manager.create_tables()
        await db_manager.close()
        
        print("✓ Tables created successfully:")
        print("  - leagues")
        print("  - matches")
        print("  - match_simulations")
        
    except Exception as e:
        print(f"❌ Error creating tables: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    
    # Success!
    print("\n" + "="*80)
    print("✅ DATABASE SETUP COMPLETED SUCCESSFULLY!")
    print("="*80)
    print("\nNext steps:")
    print("\n1. Sync leagues:")
    print("   py main.py sync-leagues --country Spain")
    print("\n2. View leagues:")
    print("   py main.py list-leagues")
    print("\n3. Sync matches:")
    print("   py main.py sync-matches --league-id 140 --season 2024")
    print("\n4. View matches:")
    print("   py main.py list-matches --league-id <UUID> --status NS")
    print("\n5. Simulate matches:")
    print("   py main.py batch-simulate --league-id <UUID> --status NS --round 25")
    print()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\nSetup interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n❌ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
