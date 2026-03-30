#!/usr/bin/env python3
"""
Script para crear la tabla value_picks y sus vistas.
"""

import asyncio
import os
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()

async def setup_picks_table():
    """Crear tabla value_picks con índices, triggers y vistas."""
    
    db_config = DatabaseConfig(
        host=os.getenv('DB_HOST', 'localhost'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'sports_betting'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'root'),
        min_pool_size=1,
        max_pool_size=5
    )
    
    db = DatabaseManager(db_config)
    
    try:
        await db.initialize()
        
        print("Creando tabla value_picks y componentes...\n")
        
        async with db._get_session() as session:
            
            # 1. Crear tabla
            print("1. Creando tabla value_picks...")
            await session.execute(text("""
                CREATE TABLE IF NOT EXISTS value_picks (
                    pick_id SERIAL PRIMARY KEY,
                    match_id UUID NOT NULL REFERENCES matches(id),
                    home_team VARCHAR(255) NOT NULL,
                    away_team VARCHAR(255) NOT NULL,
                    competition VARCHAR(100) NOT NULL,
                    match_date TIMESTAMP NOT NULL,
                    goal_line DECIMAL(3,1) NOT NULL,
                    bet_type VARCHAR(10) NOT NULL,
                    xg_home DECIMAL(5,2) NOT NULL,
                    xg_away DECIMAL(5,2) NOT NULL,
                    xg_total DECIMAL(5,2) NOT NULL,
                    opening_odds DECIMAL(6,2) NOT NULL,
                    closing_odds DECIMAL(6,2),
                    model_probability DECIMAL(5,4) NOT NULL,
                    market_probability DECIMAL(5,4) NOT NULL,
                    edge DECIMAL(6,4) NOT NULL,
                    stake DECIMAL(10,2) NOT NULL,
                    actual_goals INTEGER,
                    result VARCHAR(10),
                    profit_loss DECIMAL(10,2),
                    clv DECIMAL(6,4),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(match_id, goal_line, bet_type)
                )
            """))
            await session.commit()
            print("   ✓ Tabla creada\n")
            
            # 2. Crear índices
            print("2. Creando índices...")
            indices = [
                "CREATE INDEX IF NOT EXISTS idx_picks_match_date ON value_picks(match_date)",
                "CREATE INDEX IF NOT EXISTS idx_picks_competition ON value_picks(competition)",
                "CREATE INDEX IF NOT EXISTS idx_picks_result ON value_picks(result)",
                "CREATE INDEX IF NOT EXISTS idx_picks_edge ON value_picks(edge)"
            ]
            for idx in indices:
                await session.execute(text(idx))
            await session.commit()
            print("   ✓ Índices creados\n")
            
            # 3. Crear función para trigger
            print("3. Creando función de trigger...")
            await session.execute(text("""
                CREATE OR REPLACE FUNCTION update_picks_updated_at()
                RETURNS TRIGGER AS $$
                BEGIN
                    NEW.updated_at = CURRENT_TIMESTAMP;
                    RETURN NEW;
                END;
                $$ LANGUAGE plpgsql
            """))
            await session.commit()
            print("   ✓ Función creada\n")
            
            # 4. Crear trigger
            print("4. Creando trigger...")
            await session.execute(text("""
                DROP TRIGGER IF EXISTS trigger_update_picks_timestamp ON value_picks
            """))
            await session.execute(text("""
                CREATE TRIGGER trigger_update_picks_timestamp
                    BEFORE UPDATE ON value_picks
                    FOR EACH ROW
                    EXECUTE FUNCTION update_picks_updated_at()
            """))
            await session.commit()
            print("   ✓ Trigger creado\n")
            
            # 5. Crear vista de performance general
            print("5. Creando vista picks_performance...")
            await session.execute(text("""
                CREATE OR REPLACE VIEW picks_performance AS
                SELECT 
                    COUNT(*) as total_picks,
                    COUNT(CASE WHEN result = 'won' THEN 1 END) as won,
                    COUNT(CASE WHEN result = 'lost' THEN 1 END) as lost,
                    COUNT(CASE WHEN result = 'void' THEN 1 END) as void,
                    ROUND(COUNT(CASE WHEN result = 'won' THEN 1 END)::DECIMAL / 
                          NULLIF(COUNT(CASE WHEN result IN ('won', 'lost') THEN 1 END), 0) * 100, 2) as hit_rate,
                    SUM(stake) as total_staked,
                    SUM(profit_loss) as total_profit,
                    ROUND(SUM(profit_loss) / NULLIF(SUM(stake), 0) * 100, 2) as roi,
                    ROUND(AVG(profit_loss), 2) as avg_profit_per_bet,
                    ROUND(AVG(clv) * 100, 2) as avg_clv_pct,
                    ROUND(AVG(edge) * 100, 2) as avg_edge_pct
                FROM value_picks
                WHERE result IS NOT NULL
            """))
            await session.commit()
            print("   ✓ Vista creada\n")
            
            # 6. Crear vista por competición
            print("6. Creando vista picks_performance_by_competition...")
            await session.execute(text("""
                CREATE OR REPLACE VIEW picks_performance_by_competition AS
                SELECT 
                    competition,
                    COUNT(*) as total_picks,
                    COUNT(CASE WHEN result = 'won' THEN 1 END) as won,
                    ROUND(COUNT(CASE WHEN result = 'won' THEN 1 END)::DECIMAL / 
                          NULLIF(COUNT(CASE WHEN result IN ('won', 'lost') THEN 1 END), 0) * 100, 2) as hit_rate,
                    SUM(stake) as total_staked,
                    SUM(profit_loss) as total_profit,
                    ROUND(SUM(profit_loss) / NULLIF(SUM(stake), 0) * 100, 2) as roi
                FROM value_picks
                WHERE result IS NOT NULL
                GROUP BY competition
                ORDER BY roi DESC
            """))
            await session.commit()
            print("   ✓ Vista creada\n")
            
            # 7. Crear vista por rango de edge
            print("7. Creando vista picks_performance_by_edge_range...")
            await session.execute(text("""
                CREATE OR REPLACE VIEW picks_performance_by_edge_range AS
                SELECT 
                    CASE 
                        WHEN edge < 0.08 THEN '5-8%'
                        WHEN edge < 0.12 THEN '8-12%'
                        WHEN edge < 0.20 THEN '12-20%'
                        ELSE '20%+'
                    END as edge_range,
                    COUNT(*) as total_picks,
                    COUNT(CASE WHEN result = 'won' THEN 1 END) as won,
                    ROUND(COUNT(CASE WHEN result = 'won' THEN 1 END)::DECIMAL / 
                          NULLIF(COUNT(CASE WHEN result IN ('won', 'lost') THEN 1 END), 0) * 100, 2) as hit_rate,
                    SUM(stake) as total_staked,
                    SUM(profit_loss) as total_profit,
                    ROUND(SUM(profit_loss) / NULLIF(SUM(stake), 0) * 100, 2) as roi,
                    ROUND(AVG(edge) * 100, 2) as avg_edge_pct
                FROM value_picks
                WHERE result IS NOT NULL
                GROUP BY 1
                ORDER BY 1
            """))
            await session.commit()
            print("   ✓ Vista creada\n")
            
            # 8. Crear vista por goal line
            print("8. Creando vista picks_performance_by_goal_line...")
            await session.execute(text("""
                CREATE OR REPLACE VIEW picks_performance_by_goal_line AS
                SELECT 
                    goal_line,
                    bet_type,
                    COUNT(*) as total_picks,
                    COUNT(CASE WHEN result = 'won' THEN 1 END) as won,
                    ROUND(COUNT(CASE WHEN result = 'won' THEN 1 END)::DECIMAL / 
                          NULLIF(COUNT(CASE WHEN result IN ('won', 'lost') THEN 1 END), 0) * 100, 2) as hit_rate,
                    SUM(stake) as total_staked,
                    SUM(profit_loss) as total_profit,
                    ROUND(SUM(profit_loss) / NULLIF(SUM(stake), 0) * 100, 2) as roi
                FROM value_picks
                WHERE result IS NOT NULL
                GROUP BY goal_line, bet_type
                ORDER BY goal_line, bet_type
            """))
            await session.commit()
            print("   ✓ Vista creada\n")
        
        print("="*80)
        print("✓ TABLA value_picks CONFIGURADA EXITOSAMENTE")
        print("="*80)
        print("\nComponentes creados:")
        print("  - Tabla: value_picks")
        print("  - Índices: 4")
        print("  - Trigger: update_picks_updated_at")
        print("  - Vistas: 4 (performance, by_competition, by_edge_range, by_goal_line)")
        
    except Exception as e:
        print(f"\n✗ Error: {e}")
        raise
    finally:
        await db.close()

if __name__ == "__main__":
    asyncio.run(setup_picks_table())
