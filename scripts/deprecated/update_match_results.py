"""
Actualizar resultados de partidos finalizados desde Football-Data API.
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime, timedelta

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.football_data_client import FootballDataClient
from src.db_models import MatchORM, ValueBetORM
from sqlalchemy import select, and_, update


async def main():
    """Actualizar resultados de partidos."""
    
    print("\n" + "="*80)
    print("ACTUALIZAR RESULTADOS DE PARTIDOS")
    print("="*80 + "\n")
    
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    # Cliente de Football-Data
    api_key = config.football_data.api_key
    client = FootballDataClient(api_key)
    
    try:
        # Buscar partidos de hoy que deberían estar finalizados
        today = datetime.now().date()
        today_start = datetime.combine(today, datetime.min.time())
        today_end = datetime.combine(today, datetime.max.time())
        
        async with db_manager._get_session() as session:
            # Partidos de hoy que aún están como 'NS' (no started)
            stmt = select(MatchORM).where(
                and_(
                    MatchORM.fecha >= today_start,
                    MatchORM.fecha <= today_end,
                    MatchORM.status == 'NS'
                )
            )
            result = await session.execute(stmt)
            pending_matches = result.scalars().all()
        
        if not pending_matches:
            print("✓ No hay partidos pendientes de actualizar\n")
            return
        
        print(f"Buscando resultados para {len(pending_matches)} partidos:\n")
        
        updated_count = 0
        
        for match in pending_matches:
            print(f"📊 {match.home_team} vs {match.away_team}")
            
            try:
                # Obtener datos actualizados de la API
                match_data = await client.get_match(match.external_id)
                
                if not match_data:
                    print(f"   ⚠️  No se encontró en API\n")
                    continue
                
                status = match_data.get('status')
                score = match_data.get('score', {})
                fulltime = score.get('fullTime', {})
                home_goals = fulltime.get('home')
                away_goals = fulltime.get('away')
                
                print(f"   Status: {status}")
                
                if status == 'FINISHED' and home_goals is not None and away_goals is not None:
                    # Actualizar partido en BD
                    async with db_manager._get_session() as session:
                        stmt = update(MatchORM).where(
                            MatchORM.id == match.id
                        ).values(
                            status='FT',
                            home_goals=home_goals,
                            away_goals=away_goals
                        )
                        await session.execute(stmt)
                        await session.commit()
                    
                    print(f"   ✓ Resultado: {home_goals} - {away_goals}")
                    updated_count += 1
                    
                    # Actualizar value bets asociadas
                    await update_value_bets(db_manager, match.id, home_goals, away_goals)
                    
                elif status in ['IN_PLAY', 'PAUSED']:
                    print(f"   ⏳ Partido en curso")
                else:
                    print(f"   ⏳ Aún no finalizado")
                
                print()
                
            except Exception as e:
                print(f"   ✗ Error: {e}\n")
                continue
        
        print("="*80)
        print("RESUMEN")
        print("="*80 + "\n")
        print(f"✓ {updated_count} partidos actualizados con resultados")
        
        if updated_count > 0:
            print("\nPróximos pasos:")
            print("  1. Verificar value bets actualizadas")
            print("  2. Calcular ROI y métricas")
            print("  3. Analizar calibración del modelo")
        
        print("\n" + "="*80 + "\n")
        
    finally:
        await db_manager.close()


async def update_value_bets(db_manager, match_id, home_goals, away_goals):
    """Actualizar value bets con resultado."""
    
    total_goals = home_goals + away_goals
    
    async with db_manager._get_session() as session:
        # Buscar value bets para este partido
        stmt = select(ValueBetORM).where(ValueBetORM.match_id == match_id)
        result = await session.execute(stmt)
        value_bets = result.scalars().all()
        
        for vb in value_bets:
            goal_line = float(vb.goal_line) if vb.goal_line else 2.5
            
            # Determinar si ganó o perdió
            if vb.bet_type == 'OVER':
                won = total_goals > goal_line
            else:  # UNDER
                won = total_goals <= goal_line
            
            # Calcular profit/loss
            if won:
                profit = (float(vb.market_odds) - 1) * vb.recommended_stake
                result_status = 'WON'
            else:
                profit = -vb.recommended_stake
                result_status = 'LOST'
            
            # Actualizar value bet
            stmt = update(ValueBetORM).where(
                ValueBetORM.id == vb.id
            ).values(
                actual_result=result_status,
                actual_home_goals=home_goals,
                actual_away_goals=away_goals,
                profit_loss=profit,
                result_updated_at=datetime.utcnow()
            )
            await session.execute(stmt)
        
        await session.commit()
        
        if value_bets:
            print(f"   ✓ {len(value_bets)} value bet(s) actualizada(s)")


if __name__ == '__main__':
    asyncio.run(main())
