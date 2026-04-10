#!/usr/bin/env python3
"""
CLI Principal del Sistema de Value Betting.

Punto de entrada único para todas las operaciones del sistema.
Sigue el patrón Command para organizar comandos.
"""

import sys
import argparse
from typing import Optional


def main():
    """Punto de entrada principal del CLI."""
    parser = argparse.ArgumentParser(
        description='Sistema de Value Betting - CLI Principal',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Comandos disponibles:
  sync        Sincronizar datos desde APIs (ligas, partidos, resultados)
  predict     Generar picks para hoy con odds automáticas
  performance Ver métricas de performance del sistema
  audit       Auditoría de identidad canónica del sistema
  backtest    Ejecutar backtest histórico del modelo
  leagues     Gestión del ciclo de vida de ligas
  league      Activación y análisis de nuevas ligas

Ejemplos:
  %(prog)s sync --leagues "Champions League" "La Liga"
  %(prog)s predict --high-confidence
  %(prog)s performance --last-30-days
  %(prog)s league --list-available
  %(prog)s league --analyze 272 --season 2026
  %(prog)s league --add 272 --season 2026
        """
    )
    
    subparsers = parser.add_subparsers(dest='command', help='Comando a ejecutar')
    
    # Comando: sync
    sync_parser = subparsers.add_parser('sync', help='Sincronizar datos desde APIs')
    sync_parser.add_argument('--leagues', nargs='+', help='Ligas específicas a sincronizar')
    sync_parser.add_argument('--update-results', action='store_true', help='Actualizar resultados de ayer')
    sync_parser.add_argument('--calendars', action='store_true', help='Sincronizar calendarios completos')
    sync_parser.add_argument('--discover-leagues', action='store_true', help='Descubrir ligas candidatas en API-Football')
    sync_parser.add_argument('--activate-sandbox', type=int, metavar='LEAGUE_ID', help='Activar liga en sandbox (ID externo)')
    sync_parser.add_argument('--season', type=int, help='Temporada para activación sandbox (requiere --activate-sandbox)')
    sync_parser.add_argument('--deactivate-sandbox', type=int, metavar='LEAGUE_ID', help='Desactivar liga del sandbox (ID externo)')
    sync_parser.add_argument('--check-seasons', action='store_true', help='Verificar temporadas activas contra el proveedor')
    sync_parser.add_argument('--update-season', nargs=2, metavar=('LEAGUE_SLUG', 'SEASON'), help='Actualizar current_season de una liga canónica')
    
    # Comando: predict
    predict_parser = subparsers.add_parser('predict', help='Generar picks para hoy')
    predict_parser.add_argument('--high-confidence', action='store_true', 
                               help='Solo ligas con ≥50 partidos históricos')
    predict_parser.add_argument('--force-replace', action='store_true',
                               help='Reemplazar picks existentes sin preguntar')
    predict_parser.add_argument('--date', help='Fecha específica (YYYY-MM-DD)')
    
    # Comando: performance
    perf_parser = subparsers.add_parser('performance', help='Ver métricas de performance')
    perf_parser.add_argument('--last-30-days', action='store_true', help='Solo últimos 30 días')
    perf_parser.add_argument('--by-league', action='store_true', help='Agrupar por liga')
    perf_parser.add_argument('--by-edge', action='store_true', help='Agrupar por edge range')
    perf_parser.add_argument('--sandbox-scorecard', action='store_true', help='Scorecard de ligas sandbox')
    perf_parser.add_argument('--league-id', type=int, metavar='LEAGUE_ID', help='ID externo de liga (con --sandbox-scorecard)')
    
    # Comando: audit
    audit_parser = subparsers.add_parser('audit', help='Auditoría de identidad del sistema')
    audit_parser.add_argument('--identity', action='store_true', help='Generar reporte de identidad canónica')
    audit_parser.add_argument('--fix', action='store_true', help='Auto-fix anomalías detectadas (requiere --identity)')

    # Comando: backtest
    backtest_parser = subparsers.add_parser('backtest', help='Ejecutar backtest histórico')
    backtest_parser.add_argument('--config', choices=['default', 'conservative', 'aggressive', 'high-confidence'],
                                default='default', help='Configuración predefinida')
    backtest_parser.add_argument('--edge-min', type=float, help='Edge mínimo')
    backtest_parser.add_argument('--odds-min', type=float, help='Odds mínimas')
    backtest_parser.add_argument('--odds-max', type=float, help='Odds máximas')
    backtest_parser.add_argument('--leagues', nargs='+', help='Ligas permitidas')

    # Comando: leagues
    leagues_parser = subparsers.add_parser('leagues', help='Gestión del ciclo de vida de ligas')
    leagues_parser.add_argument('--status', action='store_true', help='Mostrar ligas agrupadas por estado')
    leagues_parser.add_argument('--evaluate', action='store_true', help='Evaluar salud de ligas')
    leagues_parser.add_argument('--set-state', nargs=2, metavar=('SLUG', 'STATE'), help='Override manual de estado')
    leagues_parser.add_argument('--history', metavar='SLUG', help='Historial de evaluaciones de una liga')
    
    # Comando: league (activación)
    league_parser = subparsers.add_parser('league', help='Activación y análisis de nuevas ligas')
    league_parser.add_argument('--list-available', action='store_true', help='Listar ligas disponibles para mañana')
    league_parser.add_argument('--list-country', help='Filtrar ligas por país')
    league_parser.add_argument('--analyze', type=int, metavar='LEAGUE_ID', help='Analizar disponibilidad de pipeline')
    league_parser.add_argument('--add', type=int, metavar='LEAGUE_ID', help='Agregar/activar nueva liga')
    league_parser.add_argument('--status', type=int, metavar='LEAGUE_ID', help='Ver estado de liga en DB')
    league_parser.add_argument('--season', type=int, default=2026, help='Temporada (default: 2026)')
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return 1
    
    # Importar y ejecutar comando
    if args.command == 'sync':
        from src.presentation.cli.sync_command import SyncCommand
        return SyncCommand().run(args)
    elif args.command == 'predict':
        from src.presentation.cli.predict_command import PredictCommand
        return PredictCommand().run(args)
    elif args.command == 'performance':
        from src.presentation.cli.performance_command import PerformanceCommand
        return PerformanceCommand().run(args)
    elif args.command == 'audit':
        from src.presentation.cli.audit_command import AuditCommand
        return AuditCommand().run(args)
    elif args.command == 'backtest':
        from src.presentation.cli.backtest_command import BacktestCommand
        return BacktestCommand().run(args)
    elif args.command == 'leagues':
        from src.presentation.cli.leagues_command import LeaguesCommand
        return LeaguesCommand().run(args)
    elif args.command == 'league':
        from src.presentation.cli.league_command import LeagueCommand
        return LeagueCommand().run(args)
    else:
        parser.print_help()
        return 1


if __name__ == '__main__':
    sys.exit(main())
