"""
Resumen de apuestas de valor encontradas hoy.
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.db_models import ValueBetORM, MatchORM
from sqlalchemy import select, and_


async def main():
    """Mostrar resumen de value bets de hoy."""
    
    print("\n" + "="*80)
    print("RESUMEN DE APUESTAS DE VALOR - HOY")
    print("="*80 + "\n")
    
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    try:
        today = datetime.now().date()
        today_start = datetime.combine(today, datetime.min.time())
        today_end = datetime.combine(today, datetime.max.time())
        
        async with db_manager._get_session() as session:
            # Obtener value bets de hoy
            stmt = select(ValueBetORM, MatchORM).join(
                MatchORM, ValueBetORM.match_id == MatchORM.id
            ).where(
                and_(
                    ValueBetORM.match_date >= today_start,
                    ValueBetORM.match_date <= today_end
                )
            ).order_by(ValueBetORM.edge.desc())
            
            result = await session.execute(stmt)
            value_bets = result.all()
        
        if not value_bets:
            print("❌ No hay value bets registradas para hoy\n")
            return
        
        print(f"🎯 {len(value_bets)} APUESTAS DE VALOR ENCONTRADAS\n")
        
        for i, (vb, match) in enumerate(value_bets, 1):
            print(f"{'─'*80}")
            print(f"#{i} {vb.home_team} vs {vb.away_team}")
            print(f"{'─'*80}")
            print(f"⏰ Hora: {vb.match_date.strftime('%H:%M UTC')}")
            print(f"🎲 Apuesta: {vb.bet_type} @ {float(vb.market_odds):.2f}")
            print(f"📊 Predicción modelo:")
            print(f"   xG: {float(vb.expected_home_goals):.2f} - {float(vb.expected_away_goals):.2f}")
            print(f"   Prob modelo: {float(vb.model_probability):.1%}")
            print(f"   Prob mercado: {float(vb.implied_probability):.1%}")
            print(f"💰 Análisis de valor:")
            print(f"   Edge: {float(vb.edge):.1%}")
            print(f"   EV: {float(vb.expected_value):.1%}")
            print(f"   Confianza: {float(vb.confidence):.1%}")
            print(f"   Stake recomendado: {vb.recommended_stake}u")
            print()
        
        print("="*80)
        print("EXPLICACIÓN")
        print("="*80 + "\n")
        print("Edge = Ventaja del modelo sobre el mercado")
        print("  → Diferencia entre probabilidad del modelo y probabilidad implícita")
        print("  → Cuanto mayor, mejor\n")
        print("EV (Expected Value) = Valor esperado de la apuesta")
        print("  → Ganancia esperada a largo plazo")
        print("  → EV positivo = apuesta rentable\n")
        print("Confianza = Certeza del modelo en su predicción")
        print("  → Diferencia entre prob_over y prob_under")
        print("  → Mayor confianza = predicción más clara\n")
        print("Stake = Unidades a apostar (0-3)")
        print("  → Basado en edge y confianza")
        print("  → 3u = máxima convicción\n")
        print("="*80 + "\n")
        
    finally:
        await db_manager.close()


if __name__ == '__main__':
    asyncio.run(main())
