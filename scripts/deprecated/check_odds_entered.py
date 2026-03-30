"""
Verificar qué cuotas se ingresaron para los partidos de hoy.
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.db_models import MatchORM, LeagueORM
from sqlalchemy import select, and_


async def main():
    """Verificar cuotas ingresadas."""
    
    print("\n" + "="*80)
    print("VERIFICACIÓN DE CUOTAS INGRESADAS")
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
            stmt = select(MatchORM, LeagueORM).join(
                LeagueORM, MatchORM.league_id == LeagueORM.id
            ).where(
                and_(
                    MatchORM.status == 'NS',
                    MatchORM.fecha >= today_start,
                    MatchORM.fecha <= today_end,
                    MatchORM.odds_over_25.isnot(None)
                )
            ).order_by(MatchORM.fecha)
            
            result = await session.execute(stmt)
            matches = result.all()
        
        if not matches:
            print("❌ No hay partidos con cuotas\n")
            return
        
        print(f"Partidos con cuotas: {len(matches)}\n")
        
        for match, league in matches:
            print(f"{'─'*80}")
            print(f"📊 {match.home_team} vs {match.away_team}")
            print(f"   {league.name} | {match.fecha.strftime('%H:%M UTC')}")
            print(f"{'─'*80}")
            print(f"   Over 2.5: {float(match.odds_over_25):.2f}")
            print(f"   Under 2.5: {float(match.odds_under_25):.2f}")
            print(f"   Timestamp: {match.odds_timestamp}")
            print()
        
        print("="*80)
        print("⚠️  IMPORTANTE")
        print("="*80 + "\n")
        print("El sistema está configurado para Over/Under 2.5 goles.")
        print("\nSi ingresaste cuotas de Over/Under 3.5 por error:")
        print("  → Los cálculos están COMPLETAMENTE EQUIVOCADOS")
        print("  → Necesitas corregir las cuotas en la base de datos")
        print("\nPara verificar en Betsson:")
        print("  - Over/Under 2.5: Línea más común")
        print("  - Over/Under 3.5: Línea alternativa (menos común)")
        print("\nLas cuotas típicas de Over 2.5 en Champions suelen ser:")
        print("  - Partidos ofensivos: 1.50 - 1.80")
        print("  - Partidos equilibrados: 1.80 - 2.20")
        print("  - Partidos defensivos: 2.20 - 3.00")
        print("\nSi tus cuotas están en el rango 2.05 - 2.37, podrían ser:")
        print("  ✓ Over/Under 2.5 (correcto)")
        print("  ✗ Over/Under 3.5 (incorrecto)")
        print("\n" + "="*80 + "\n")
        
    finally:
        await db_manager.close()


if __name__ == '__main__':
    asyncio.run(main())
