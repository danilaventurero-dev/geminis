"""
Corregir las cuotas y líneas de goles para los partidos de hoy.
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.db_models import MatchORM
from sqlalchemy import select, and_, update


async def main():
    """Corregir cuotas y líneas."""
    
    print("\n" + "="*80)
    print("CORREGIR CUOTAS Y LÍNEAS DE GOLES")
    print("="*80 + "\n")
    
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    try:
        today = datetime.now().date()
        today_start = datetime.combine(today, datetime.min.time())
        today_end = datetime.combine(today, datetime.max.time())
        
        # Datos correctos según Betsson
        correct_data = {
            'Galatasaray SK': {
                'goal_line': 3.5,
                'message': 'Over/Under 3.5'
            },
            'Newcastle United FC': {
                'goal_line': 3.5,
                'message': 'Over/Under 3.5'
            },
            'Club Atlético de Madrid': {
                'goal_line': 2.5,
                'message': 'Over/Under 2.5'
            },
            'Atalanta BC': {
                'goal_line': 3.5,
                'message': 'Over/Under 3.5'
            }
        }
        
        async with db_manager._get_session() as session:
            # Obtener partidos de hoy
            stmt = select(MatchORM).where(
                and_(
                    MatchORM.status == 'NS',
                    MatchORM.fecha >= today_start,
                    MatchORM.fecha <= today_end
                )
            )
            result = await session.execute(stmt)
            matches = result.scalars().all()
            
            if not matches:
                print("❌ No hay partidos hoy\n")
                return
            
            print(f"Actualizando {len(matches)} partidos:\n")
            
            for match in matches:
                if match.home_team in correct_data:
                    data = correct_data[match.home_team]
                    
                    # Actualizar goal_line
                    stmt = update(MatchORM).where(
                        MatchORM.id == match.id
                    ).values(
                        goal_line=data['goal_line']
                    )
                    await session.execute(stmt)
                    
                    print(f"✓ {match.home_team} vs {match.away_team}")
                    print(f"  Línea actualizada: {data['message']}")
                    print(f"  Cuotas: Over {float(match.odds_over_25):.2f} / Under {float(match.odds_under_25):.2f}")
                    print()
            
            await session.commit()
        
        print("="*80)
        print("RESUMEN")
        print("="*80 + "\n")
        print("✓ Líneas de goles actualizadas correctamente")
        print("\nAhora el sistema sabe qué línea usar para cada partido:")
        print("  - Galatasaray vs Liverpool: Over/Under 3.5")
        print("  - Newcastle vs Barcelona: Over/Under 3.5")
        print("  - Atlético vs Tottenham: Over/Under 2.5")
        print("  - Atalanta vs Bayern: Over/Under 3.5")
        print("\n⚠️  SIGUIENTE PASO:")
        print("  Necesitamos modificar el sistema para calcular P(over 3.5)")
        print("  además de P(over 2.5)")
        print("\n" + "="*80 + "\n")
        
    finally:
        await db_manager.close()


if __name__ == '__main__':
    asyncio.run(main())
