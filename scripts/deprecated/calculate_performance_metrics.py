"""
Calcular métricas de rendimiento: ROI, Yield, CLV, Calibration.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.db_models import ValueBetORM, MatchPredictionORM
from sqlalchemy import select, func


async def main():
    """Calcular métricas de rendimiento."""
    
    print("\n" + "="*80)
    print("MÉTRICAS DE RENDIMIENTO DEL MODELO")
    print("="*80 + "\n")
    
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    try:
        # 1. ROI y Yield de value bets
        async with db_manager._get_session() as session:
            stmt = select(ValueBetORM).where(
                ValueBetORM.actual_result.isnot(None)
            )
            result = await session.execute(stmt)
            value_bets = result.scalars().all()
        
        if not value_bets:
            print("❌ No hay value bets con resultados aún\n")
            print("Ejecuta: py scripts/update_match_results.py\n")
            return
        
        total_bets = len(value_bets)
        won_bets = sum(1 for vb in value_bets if vb.actual_result == 'WON')
        lost_bets = sum(1 for vb in value_bets if vb.actual_result == 'LOST')
        
        total_staked = sum(vb.recommended_stake for vb in value_bets)
        total_profit = sum(float(vb.profit_loss) for vb in value_bets if vb.profit_loss)
        
        roi = (total_profit / total_staked * 100) if total_staked > 0 else 0
        win_rate = (won_bets / total_bets * 100) if total_bets > 0 else 0
        avg_odds = sum(float(vb.market_odds) for vb in value_bets) / total_bets if total_bets > 0 else 0
        
        print("📊 RENDIMIENTO DE VALUE BETS")
        print("─"*80)
        print(f"Total apuestas: {total_bets}")
        print(f"Ganadas: {won_bets} ({win_rate:.1f}%)")
        print(f"Perdidas: {lost_bets}")
        print(f"Total apostado: {total_staked:.1f}u")
        print(f"Profit/Loss: {total_profit:+.2f}u")
        print(f"ROI: {roi:+.2f}%")
        print(f"Cuota promedio: {avg_odds:.2f}")
        print()
        
        # 2. Desglose por tipo de apuesta
        over_bets = [vb for vb in value_bets if vb.bet_type == 'OVER']
        under_bets = [vb for vb in value_bets if vb.bet_type == 'UNDER']
        
        if over_bets:
            over_won = sum(1 for vb in over_bets if vb.actual_result == 'WON')
            over_profit = sum(float(vb.profit_loss) for vb in over_bets if vb.profit_loss)
            over_staked = sum(vb.recommended_stake for vb in over_bets)
            over_roi = (over_profit / over_staked * 100) if over_staked > 0 else 0
            
            print("📈 OVER BETS")
            print("─"*80)
            print(f"Total: {len(over_bets)} | Ganadas: {over_won} ({over_won/len(over_bets)*100:.1f}%)")
            print(f"ROI: {over_roi:+.2f}%")
            print()
        
        if under_bets:
            under_won = sum(1 for vb in under_bets if vb.actual_result == 'WON')
            under_profit = sum(float(vb.profit_loss) for vb in under_bets if vb.profit_loss)
            under_staked = sum(vb.recommended_stake for vb in under_bets)
            under_roi = (under_profit / under_staked * 100) if under_staked > 0 else 0
            
            print("📉 UNDER BETS")
            print("─"*80)
            print(f"Total: {len(under_bets)} | Ganadas: {under_won} ({under_won/len(under_bets)*100:.1f}%)")
            print(f"ROI: {under_roi:+.2f}%")
            print()
        
        # 3. Calibración del modelo
        async with db_manager._get_session() as session:
            stmt = select(MatchPredictionORM).join(
                ValueBetORM,
                MatchPredictionORM.match_id == ValueBetORM.match_id
            ).where(
                ValueBetORM.actual_result.isnot(None)
            )
            result = await session.execute(stmt)
            predictions = result.scalars().all()
        
        if predictions:
            print("🎯 CALIBRACIÓN DEL MODELO")
            print("─"*80)
            
            # Agrupar por rangos de probabilidad
            ranges = [
                (0.5, 0.6, "50-60%"),
                (0.6, 0.7, "60-70%"),
                (0.7, 0.8, "70-80%"),
                (0.8, 0.9, "80-90%"),
                (0.9, 1.0, "90-100%")
            ]
            
            for min_prob, max_prob, label in ranges:
                range_preds = [
                    p for p in predictions
                    if min_prob <= max(p.model_prob_over_25, p.model_prob_under_25) < max_prob
                ]
                
                if range_preds:
                    avg_model_prob = sum(
                        max(p.model_prob_over_25, p.model_prob_under_25)
                        for p in range_preds
                    ) / len(range_preds)
                    
                    print(f"Rango {label}: {len(range_preds)} predicciones")
                    print(f"  Prob modelo promedio: {avg_model_prob:.1%}")
            
            print()
        
        # 4. CLV (si hay closing odds)
        bets_with_clv = [vb for vb in value_bets if vb.closing_odds]
        
        if bets_with_clv:
            avg_clv = sum(
                float(vb.closing_line_value) for vb in bets_with_clv if vb.closing_line_value
            ) / len(bets_with_clv)
            
            print("💰 CLOSING LINE VALUE (CLV)")
            print("─"*80)
            print(f"Apuestas con CLV: {len(bets_with_clv)}")
            print(f"CLV promedio: {avg_clv:+.3f}")
            print()
        else:
            print("⚠️  CLV: No hay closing odds registradas aún")
            print("   Actualiza closing odds antes de cada partido\n")
        
        # 5. Detalle de cada apuesta
        print("="*80)
        print("DETALLE DE APUESTAS")
        print("="*80 + "\n")
        
        for i, vb in enumerate(value_bets, 1):
            result_emoji = "✅" if vb.actual_result == 'WON' else "❌"
            goal_line = float(vb.goal_line) if vb.goal_line else 2.5
            
            print(f"{result_emoji} #{i} {vb.home_team} vs {vb.away_team}")
            print(f"   {vb.bet_type} {goal_line} @ {float(vb.market_odds):.2f}")
            print(f"   Resultado: {vb.actual_home_goals}-{vb.actual_away_goals}")
            print(f"   Stake: {vb.recommended_stake}u | P/L: {float(vb.profit_loss):+.2f}u")
            print()
        
        print("="*80 + "\n")
        
    finally:
        await db_manager.close()


if __name__ == '__main__':
    asyncio.run(main())
