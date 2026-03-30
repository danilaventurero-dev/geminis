"""
Script para ver las value bets guardadas en la base de datos.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.db_models import ValueBetORM
from sqlalchemy import select


async def main():
    """Ver value bets guardadas."""
    
    print("\n" + "="*80)
    print("VALUE BETS GUARDADAS EN BASE DE DATOS")
    print("="*80 + "\n")
    
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    try:
        async with db_manager._get_session() as session:
            # Obtener todas las value bets ordenadas por fecha
            stmt = select(ValueBetORM).order_by(
                ValueBetORM.match_date.asc(),
                ValueBetORM.edge.desc()
            )
            
            result = await session.execute(stmt)
            value_bets = result.scalars().all()
            
            if not value_bets:
                print("No hay value bets guardadas\n")
                return
            
            print(f"Total value bets: {len(value_bets)}\n")
            
            # Agrupar por estado
            pending = [vb for vb in value_bets if vb.actual_result == 'PENDING']
            won = [vb for vb in value_bets if vb.actual_result == 'WON']
            lost = [vb for vb in value_bets if vb.actual_result == 'LOST']
            
            print(f"Pendientes: {len(pending)}")
            print(f"Ganadas: {len(won)}")
            print(f"Perdidas: {len(lost)}\n")
            
            print("="*80)
            print("VALUE BETS PENDIENTES")
            print("="*80 + "\n")
            
            for i, vb in enumerate(pending, 1):
                # Emoji según edge
                if vb.edge >= 0.15:
                    emoji = "🔥 VERY HIGH"
                elif vb.edge >= 0.10:
                    emoji = "⭐ HIGH"
                elif vb.edge >= 0.07:
                    emoji = "👍 MEDIUM"
                else:
                    emoji = "⚠️ LOW"
                
                print(f"#{i} {emoji} | Edge: {vb.edge*100:.2f}% | EV: {vb.expected_value*100:.2f}%")
                print(f"   {vb.home_team} vs {vb.away_team}")
                print(f"   Fecha: {vb.match_date.strftime('%Y-%m-%d %H:%M')} UTC")
                print(f"   xG: {vb.expected_home_goals:.2f} - {vb.expected_away_goals:.2f} (Total: {vb.expected_home_goals + vb.expected_away_goals:.2f})")
                print()
                print(f"   Model: {vb.bet_type} {vb.model_probability*100:.1f}%")
                print(f"   Market: {vb.bet_type} @ {vb.market_odds:.2f} (implied {vb.implied_probability*100:.1f}%)")
                print(f"   Edge: {vb.edge*100:.2f}%")
                print(f"   Stake: {vb.recommended_stake} units")
                print(f"   Bookmaker: {vb.bookmaker}")
                print(f"   Detectada: {vb.detected_at.strftime('%Y-%m-%d %H:%M')}")
                print()
            
            if won or lost:
                print("="*80)
                print("VALUE BETS RESUELTAS")
                print("="*80 + "\n")
                
                total_stake = 0
                total_profit = 0
                
                for vb in won + lost:
                    result_emoji = "✅" if vb.actual_result == 'WON' else "❌"
                    print(f"{result_emoji} {vb.home_team} vs {vb.away_team}")
                    print(f"   {vb.bet_type} @ {vb.market_odds:.2f} | Stake: {vb.recommended_stake}u")
                    print(f"   Resultado: {vb.actual_home_goals}-{vb.actual_away_goals}")
                    print(f"   P/L: {vb.profit_loss:+.2f} units")
                    
                    if vb.closing_line_value:
                        print(f"   CLV: {vb.closing_line_value:+.2f}")
                    
                    print()
                    
                    total_stake += vb.recommended_stake
                    if vb.profit_loss:
                        total_profit += float(vb.profit_loss)
                
                if total_stake > 0:
                    roi = (total_profit / total_stake) * 100
                    print("="*80)
                    print(f"ROI: {roi:+.2f}%")
                    print(f"Profit/Loss: {total_profit:+.2f} units (de {total_stake} apostadas)")
                    print("="*80)
            
            print()
        
    finally:
        await db_manager.close()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n\nOperación interrumpida por el usuario")
    except Exception as e:
        print(f"\n\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
