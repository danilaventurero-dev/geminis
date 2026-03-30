import asyncio
from uuid import UUID
from datetime import datetime
from src.database_manager import DatabaseManager
from src.configuration_manager import ConfigurationManager
from src.team_statistics_service import TeamStatisticsService
from sqlalchemy import text

async def debug():
    config_manager = ConfigurationManager.load()
    db = DatabaseManager(config_manager.get_database_config())
    stats_service = TeamStatisticsService(db)
    
    async with db._get_session() as session:
        # Find ESTUDIANTES L.P. vs LANUS match
        result = await session.execute(text("""
            SELECT m.id, m.home_team, m.away_team, m.home_team_id, m.away_team_id, m.league_id, m.fecha, l.season
            FROM matches m
            JOIN leagues l ON m.league_id = l.id
            WHERE m.home_team LIKE '%ESTUDIANTES%'
            AND m.away_team LIKE '%LANUS%'
            AND m.status = 'NS'
            ORDER BY m.fecha DESC
            LIMIT 1
        """))
        match = result.fetchone()
        
        if not match:
            print("❌ Partido no encontrado")
            return
        
        print(f"✅ Partido encontrado:")
        print(f"  ID: {match[0]}")
        print(f"  Home: {match[1]} (ID: {match[3]})")
        print(f"  Away: {match[2]} (ID: {match[4]})")
        print(f"  League ID: {match[5]}")
        print(f"  Fecha: {match[6]}")
        print(f"  Season: {match[7]}")
        print()
        
        home_team_id = match[3] if isinstance(match[3], UUID) else UUID(match[3])
        away_team_id = match[4] if isinstance(match[4], UUID) else UUID(match[4])
        league_id = match[5] if isinstance(match[5], UUID) else UUID(match[5])
        reference_date = match[6]
        season = match[7]
        
        # Check home team matches
        print(f"Buscando partidos de {match[1]}...")
        result2 = await session.execute(text("""
            SELECT COUNT(*)
            FROM matches
            WHERE home_team_id = :team_id
            AND league_id = :league_id
            AND fecha < :reference_date
            AND status = 'FT'
        """), {
            'team_id': str(home_team_id),
            'league_id': str(league_id),
            'reference_date': reference_date
        })
        home_count = result2.scalar()
        print(f"  Partidos como local: {home_count}")
        
        result3 = await session.execute(text("""
            SELECT COUNT(*)
            FROM matches
            WHERE away_team_id = :team_id
            AND league_id = :league_id
            AND fecha < :reference_date
            AND status = 'FT'
        """), {
            'team_id': str(home_team_id),
            'league_id': str(league_id),
            'reference_date': reference_date
        })
        away_count = result3.scalar()
        print(f"  Partidos como visitante: {away_count}")
        print(f"  Total: {home_count + away_count}")
        print()
        
        # Check away team matches
        print(f"Buscando partidos de {match[2]}...")
        result4 = await session.execute(text("""
            SELECT COUNT(*)
            FROM matches
            WHERE home_team_id = :team_id
            AND league_id = :league_id
            AND fecha < :reference_date
            AND status = 'FT'
        """), {
            'team_id': str(away_team_id),
            'league_id': str(league_id),
            'reference_date': reference_date
        })
        home_count2 = result4.scalar()
        print(f"  Partidos como local: {home_count2}")
        
        result5 = await session.execute(text("""
            SELECT COUNT(*)
            FROM matches
            WHERE away_team_id = :team_id
            AND league_id = :league_id
            AND fecha < :reference_date
            AND status = 'FT'
        """), {
            'team_id': str(away_team_id),
            'league_id': str(league_id),
            'reference_date': reference_date
        })
        away_count2 = result5.scalar()
        print(f"  Partidos como visitante: {away_count2}")
        print(f"  Total: {home_count2 + away_count2}")
        print()
        
        # Try to get season statistics
        print("Intentando obtener estadísticas de temporada...")
        try:
            home_stats = await stats_service.get_season_statistics(
                home_team_id, league_id, reference_date, season
            )
            print(f"✅ Estadísticas de temporada de {match[1]}:")
            print(f"  Home matches: {home_stats.home_matches_count}")
            print(f"  Away matches: {home_stats.away_matches_count}")
            print(f"  Total: {home_stats.home_matches_count + home_stats.away_matches_count}")
            print(f"  avg_home_goals_scored: {home_stats.avg_home_goals_scored}")
            print(f"  avg_home_goals_conceded: {home_stats.avg_home_goals_conceded}")
            print(f"  avg_away_goals_scored: {home_stats.avg_away_goals_scored}")
            print(f"  avg_away_goals_conceded: {home_stats.avg_away_goals_conceded}")
            print()
            
            home_form = await stats_service.get_recent_form(
                home_team_id, league_id, reference_date, season
            )
            print(f"✅ Forma reciente de {match[1]}:")
            print(f"  Matches: {home_form.matches_count}")
            print(f"  last5_goals_scored: {home_form.last5_goals_scored}")
            print(f"  last5_goals_conceded: {home_form.last5_goals_conceded}")
            print()
            
            away_stats = await stats_service.get_season_statistics(
                away_team_id, league_id, reference_date, season
            )
            print(f"✅ Estadísticas de temporada de {match[2]}:")
            print(f"  Home matches: {away_stats.home_matches_count}")
            print(f"  Away matches: {away_stats.away_matches_count}")
            print(f"  Total: {away_stats.home_matches_count + away_stats.away_matches_count}")
            print(f"  avg_home_goals_scored: {away_stats.avg_home_goals_scored}")
            print(f"  avg_home_goals_conceded: {away_stats.avg_home_goals_conceded}")
            print(f"  avg_away_goals_scored: {away_stats.avg_away_goals_scored}")
            print(f"  avg_away_goals_conceded: {away_stats.avg_away_goals_conceded}")
            print()
            
            away_form = await stats_service.get_recent_form(
                away_team_id, league_id, reference_date, season
            )
            print(f"✅ Forma reciente de {match[2]}:")
            print(f"  Matches: {away_form.matches_count}")
            print(f"  last5_goals_scored: {away_form.last5_goals_scored}")
            print(f"  last5_goals_conceded: {away_form.last5_goals_conceded}")
        except Exception as e:
            print(f"❌ Error obteniendo estadísticas: {e}")
            import traceback
            traceback.print_exc()

asyncio.run(debug())
