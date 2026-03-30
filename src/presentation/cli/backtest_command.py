"""
Comando CLI para ejecutar backtests.
"""

import asyncio
from src.backtest.config import (
    BacktestConfig, 
    DEFAULT_CONFIG, 
    CONSERVATIVE_CONFIG, 
    AGGRESSIVE_CONFIG,
    HIGH_CONFIDENCE_CONFIG
)


class BacktestCommand:
    """Comando para ejecutar backtest histórico."""
    
    def run(self, args):
        """
        Ejecutar comando de backtest.
        
        Args:
            args: Argumentos del CLI
            
        Returns:
            Exit code (0 = success, 1 = error)
        """
        print("\n🔬 EJECUTANDO BACKTEST\n")
        
        try:
            # Seleccionar configuración
            if args.config == 'conservative':
                config = CONSERVATIVE_CONFIG
            elif args.config == 'aggressive':
                config = AGGRESSIVE_CONFIG
            elif args.config == 'high-confidence':
                config = HIGH_CONFIDENCE_CONFIG
            else:
                config = DEFAULT_CONFIG
            
            # Aplicar overrides de CLI
            if args.edge_min:
                config.edge_min = args.edge_min
            if args.odds_min:
                config.odds_min = args.odds_min
            if args.odds_max:
                config.odds_max = args.odds_max
            if args.leagues:
                config.allowed_leagues = args.leagues
            
            print(f"Configuración: {args.config.upper()}")
            print(config)
            print()
            
            # Ejecutar backtest
            from src.backtest.engine import BacktestEngine
            from src.database_manager import DatabaseManager
            from src.config_models import DatabaseConfig
            import os
            from dotenv import load_dotenv
            
            load_dotenv()
            
            db_config = DatabaseConfig(
                host=os.getenv('DB_HOST', 'localhost'),
                port=int(os.getenv('DB_PORT', 5432)),
                database=os.getenv('DB_NAME', 'sports_betting'),
                user=os.getenv('DB_USER', 'postgres'),
                password=os.getenv('DB_PASSWORD', 'root'),
                min_pool_size=1,
                max_pool_size=5
            )
            
            async def run_backtest():
                db = DatabaseManager(db_config)
                await db.initialize()
                
                try:
                    engine = BacktestEngine(db, config)
                    metrics = await engine.run()
                    
                    print(metrics.summary())
                    
                    return 0
                finally:
                    await db.close()
            
            return asyncio.run(run_backtest())
            
        except Exception as e:
            print(f"\n❌ Error en backtest: {e}\n")
            import traceback
            traceback.print_exc()
            return 1


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', choices=['default', 'conservative', 'aggressive', 'high-confidence'],
                       default='default')
    parser.add_argument('--edge-min', type=float)
    parser.add_argument('--odds-min', type=float)
    parser.add_argument('--odds-max', type=float)
    parser.add_argument('--leagues', nargs='+')
    args = parser.parse_args()
    
    cmd = BacktestCommand()
    exit(cmd.run(args))
