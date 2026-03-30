"""
Ingresar cuotas manualmente desde Betsson u otra fuente.

Dado que:
1. The Odds API aún no tiene las cuotas O/U 2.5
2. API-Football tampoco tiene las cuotas
3. Betsson tiene las cuotas pero no podemos acceder por scraping

Este script permite ingresar las cuotas manualmente para detectar value bets.
"""

import asyncio
import sys
from pathlib import Path
from datetime import datetime, timedelta

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.db_models import LeagueORM, MatchORM
from src.logging_config import setup_logging
from sqlalchemy import select, and_


async def get_today_matches(db_manager: DatabaseManager):
    """Obtener partidos de HOY."""
    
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
                LeagueORM.external_id == 2001  # Champions League
            )
        ).order_by(MatchORM.fecha)
        
        result = await session.execute(stmt)
        matches_with_leagues = result.all()
    
    return matches_with_leagues


async def update_match_odds(db_manager: DatabaseManager, match_id, odds_over, odds_under):
    """Actualizar cuotas de un partido."""
    
    await db_manager.update_match_odds(
        match_id=match_id,
        odds_over=odds_over,
        odds_under=odds_under,
        odds_timestamp=datetime.utcnow()
    )


async def main():
    """Ingresar cuotas manualmente."""
    
    print("\n" + "="*80)
    print("INGRESO MANUAL DE CUOTAS - BETSSON")
    print("="*80 + "\n")
    
    print("Este script te permite ingresar las cuotas Over/Under 2.5 manualmente")
    print("desde Betsson u otra fuente.\n")
    
    # Cargar configuración
    config_manager = ConfigurationManager.load()
    config = config_manager._config
    
    setup_logging(
        log_level=config.logging.level,
        log_dir="logs",
        max_bytes=config.logging.max_file_size_mb * 1024 * 1024
    )
    
    db_manager = DatabaseManager(config.database)
    await db_manager.initialize()
    
    try:
        # Obtener partidos de hoy
        matches_with_leagues = await get_today_matches(db_manager)
        
        if not matches_with_leagues:
            print("❌ No hay partidos de Champions League mañana")
            return
        
        print(f"Partidos de hoy ({len(matches_with_leagues)}):\n")
        
        # Mostrar partidos
        for i, (match, league) in enumerate(matches_with_leagues, 1):
            hora = match.fecha.strftime('%H:%M')
            print(f"{i}. {hora} | {match.home_team} vs {match.away_team}")
        
        print("\n" + "="*80)
        print("INSTRUCCIONES:")
        print("="*80 + "\n")
        print("1. Abre Betsson en tu navegador:")
        print("   https://www.betsson.com/es/apuestas/futbol/uefa-champions-league")
        print()
        print("2. Para cada partido, busca las cuotas Over/Under 2.5")
        print()
        print("3. Ingresa las cuotas cuando se te solicite")
        print("   (Presiona Enter sin valor para saltar un partido)")
        print()
        
        input("Presiona Enter cuando estés listo para comenzar...")
        print()
        
        # Ingresar cuotas para cada partido
        updated_count = 0
        
        for i, (match, league) in enumerate(matches_with_leagues, 1):
            print("\n" + "-"*80)
            print(f"PARTIDO {i}/{len(matches_with_leagues)}")
            print("-"*80)
            print(f"{match.home_team} vs {match.away_team}")
            print(f"Hora: {match.fecha.strftime('%H:%M UTC')}")
            print()
            
            # Solicitar cuotas
            try:
                over_input = input("  Over 2.5 (ej: 1.85): ").strip()
                if not over_input:
                    print("  ⏭️  Saltando partido...")
                    continue
                
                under_input = input("  Under 2.5 (ej: 2.10): ").strip()
                if not under_input:
                    print("  ⏭️  Saltando partido...")
                    continue
                
                odds_over = float(over_input)
                odds_under = float(under_input)
                
                # Validar cuotas
                if odds_over < 1.01 or odds_over > 50:
                    print("  ❌ Cuota Over inválida (debe estar entre 1.01 y 50)")
                    continue
                
                if odds_under < 1.01 or odds_under > 50:
                    print("  ❌ Cuota Under inválida (debe estar entre 1.01 y 50)")
                    continue
                
                # Guardar en base de datos
                await update_match_odds(db_manager, match.id, odds_over, odds_under)
                
                print(f"  ✅ Cuotas guardadas: Over {odds_over:.2f} | Under {odds_under:.2f}")
                updated_count += 1
                
            except ValueError:
                print("  ❌ Formato inválido. Usa números decimales (ej: 1.85)")
                continue
            except KeyboardInterrupt:
                print("\n\n⏸️  Proceso interrumpido por el usuario")
                break
        
        # Resumen
        print("\n" + "="*80)
        print("RESUMEN")
        print("="*80 + "\n")
        print(f"✅ {updated_count} partidos actualizados con cuotas")
        print()
        
        if updated_count > 0:
            print("Ahora puedes ejecutar la detección de value bets:")
            print("  py scripts/detect_value_all_leagues.py")
        else:
            print("No se actualizaron cuotas. Intenta de nuevo cuando tengas los datos.")
        print()
        
    finally:
        await db_manager.close()


if __name__ == '__main__':
    asyncio.run(main())
