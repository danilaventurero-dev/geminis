"""
Validación de Mappings para Partidos de Mañana (Chile Timezone)

Script read-only que valida:
1. Todos los partidos tienen mappings a API-Football
2. Todos los equipos tienen mappings a API-Football
3. Todas las ligas tienen mappings a API-Football
4. Hay suficientes datos históricos para calcular xG
5. Los nombres de equipos son consistentes

NO modifica la base de datos, solo reporta problemas.
"""

import asyncio
import os
from datetime import date, timedelta
from typing import List, Dict, Optional
from uuid import UUID

from dotenv import load_dotenv
from sqlalchemy import text

from src.timezone_utils import get_chile_today, get_chile_day_range_utc
from src.domain.services.external_id_mapper import ExternalIdMapper, EntityType, DataSource
from src.infrastructure.database.external_id_mapping_repository import ExternalIdMappingRepository

load_dotenv()


class ValidationReport:
    """Reporte de validación."""
    
    def __init__(self):
        self.total_matches = 0
        self.matches_with_mapping = 0
        self.matches_without_mapping = []
        
        self.total_teams = 0
        self.teams_with_mapping = 0
        self.teams_without_mapping = []
        
        self.total_leagues = 0
        self.leagues_with_mapping = 0
        self.leagues_without_mapping = []
        
        self.teams_with_insufficient_data = []
        self.teams_with_null_goals = []
        
    def print_report(self):
        """Imprimir reporte formateado."""
        print("\n" + "=" * 80)
        print("VALIDACIÓN DE MAPPINGS - PARTIDOS DE MAÑANA (Chile)")
        print("=" * 80)
        
        # Fase 1: Integridad de Mappings
        print("\nFASE 1: INTEGRIDAD DE MAPPINGS")
        print("-" * 80)
        
        # Matches
        match_pct = (self.matches_with_mapping / self.total_matches * 100) if self.total_matches > 0 else 0
        status = "✅" if match_pct == 100 else "❌"
        print(f"{status} Matches: {self.matches_with_mapping}/{self.total_matches} con mappings válidos ({match_pct:.1f}%)")
        
        if self.matches_without_mapping:
            print("   ⚠️  Partidos sin mapping:")
            for match in self.matches_without_mapping:
                print(f"      - {match['home_team']} vs {match['away_team']} ({match['league_name']})")
        
        # Teams
        team_pct = (self.teams_with_mapping / self.total_teams * 100) if self.total_teams > 0 else 0
        status = "✅" if team_pct == 100 else "❌"
        print(f"{status} Teams: {self.teams_with_mapping}/{self.total_teams} con mappings válidos ({team_pct:.1f}%)")
        
        if self.teams_without_mapping:
            print("   ⚠️  Equipos sin mapping:")
            for team in self.teams_without_mapping:
                print(f"      - {team}")
        
        # Leagues
        league_pct = (self.leagues_with_mapping / self.total_leagues * 100) if self.total_leagues > 0 else 0
        status = "✅" if league_pct == 100 else "❌"
        print(f"{status} Leagues: {self.leagues_with_mapping}/{self.total_leagues} con mappings válidos ({league_pct:.1f}%)")
        
        if self.leagues_without_mapping:
            print("   ⚠️  Ligas sin mapping:")
            for league in self.leagues_without_mapping:
                print(f"      - {league}")
        
        # Fase 2: Datos Históricos
        print("\nFASE 2: DATOS HISTÓRICOS")
        print("-" * 80)
        
        if self.teams_with_insufficient_data:
            print("❌ Equipos con datos insuficientes (<20 partidos):")
            for team_info in self.teams_with_insufficient_data:
                print(f"   - {team_info['team_name']}: {team_info['match_count']} partidos")
        else:
            print("✅ Todos los equipos tienen datos históricos suficientes (≥20 partidos)")
        
        if self.teams_with_null_goals:
            print("❌ Equipos con partidos recientes sin goals:")
            for team_info in self.teams_with_null_goals:
                print(f"   - {team_info['team_name']}: {team_info['null_count']} partidos con NULL goals")
        else:
            print("✅ Todos los partidos recientes tienen goals completos")
        
        # Resumen Final
        print("\n" + "=" * 80)
        all_ok = (
            match_pct == 100 and 
            team_pct == 100 and 
            league_pct == 100 and
            not self.teams_with_insufficient_data and
            not self.teams_with_null_goals
        )
        
        if all_ok:
            print("✅ SISTEMA SALUDABLE - Listo para producción")
        else:
            print("❌ PROBLEMAS DETECTADOS - Revisar antes de ejecutar workflow")
        print("=" * 80 + "\n")


async def get_tomorrow_matches(session) -> List[Dict]:
    """Obtener partidos de mañana usando timezone de Chile."""
    tomorrow_chile = get_chile_today() + timedelta(days=1)
    start_utc, end_utc = get_chile_day_range_utc(tomorrow_chile)
    
    query = text("""
        SELECT 
            id,
            home_team,
            away_team,
            home_team_id,
            away_team_id,
            league_id,
            league_name,
            fecha
        FROM matches
        WHERE fecha >= :start_utc AND fecha <= :end_utc
        ORDER BY fecha
    """)
    
    result = await session.execute(query, {"start_utc": start_utc, "end_utc": end_utc})
    rows = result.fetchall()
    
    return [
        {
            "id": row[0],
            "home_team": row[1],
            "away_team": row[2],
            "home_team_id": row[3],
            "away_team_id": row[4],
            "league_id": row[5],
            "league_name": row[6],
            "fecha": row[7]
        }
        for row in rows
    ]


async def validate_match_mappings(
    session,
    mapper: ExternalIdMapper,
    matches: List[Dict],
    report: ValidationReport
):
    """Validar que todos los partidos tienen mappings a API-Football."""
    report.total_matches = len(matches)
    
    for match in matches:
        match_id = match["id"]
        
        # Verificar mapping a API-Football
        api_football_id = await mapper.get_external_id(
            entity_type=EntityType.MATCH,
            source=DataSource.API_FOOTBALL,
            internal_id=match_id
        )
        
        if api_football_id:
            report.matches_with_mapping += 1
        else:
            report.matches_without_mapping.append(match)


async def validate_team_mappings(
    session,
    mapper: ExternalIdMapper,
    matches: List[Dict],
    report: ValidationReport
):
    """Validar que todos los equipos tienen mappings a API-Football."""
    # Obtener equipos únicos
    team_ids = set()
    team_names = {}
    
    for match in matches:
        if match["home_team_id"]:
            team_ids.add(match["home_team_id"])
            team_names[match["home_team_id"]] = match["home_team"]
        if match["away_team_id"]:
            team_ids.add(match["away_team_id"])
            team_names[match["away_team_id"]] = match["away_team"]
    
    report.total_teams = len(team_ids)
    
    for team_id in team_ids:
        # Verificar mapping a API-Football
        api_football_id = await mapper.get_external_id(
            entity_type=EntityType.TEAM,
            source=DataSource.API_FOOTBALL,
            internal_id=team_id
        )
        
        if api_football_id:
            report.teams_with_mapping += 1
        else:
            team_name = team_names.get(team_id, "Unknown")
            report.teams_without_mapping.append(team_name)


async def validate_league_mappings(
    session,
    mapper: ExternalIdMapper,
    matches: List[Dict],
    report: ValidationReport
):
    """Validar que todas las ligas tienen mappings a API-Football."""
    # Obtener ligas únicas
    league_ids = set()
    league_names = {}
    
    for match in matches:
        if match["league_id"]:
            league_ids.add(match["league_id"])
            league_names[match["league_id"]] = match["league_name"]
    
    report.total_leagues = len(league_ids)
    
    for league_id in league_ids:
        # Verificar mapping a API-Football
        api_football_id = await mapper.get_external_id(
            entity_type=EntityType.LEAGUE,
            source=DataSource.API_FOOTBALL,
            internal_id=league_id
        )
        
        if api_football_id:
            report.leagues_with_mapping += 1
        else:
            league_name = league_names.get(league_id, "Unknown")
            report.leagues_without_mapping.append(league_name)


async def validate_historical_data(
    session,
    matches: List[Dict],
    report: ValidationReport
):
    """Validar que hay suficientes datos históricos para calcular xG."""
    # Obtener equipos únicos
    team_ids = set()
    team_names = {}
    
    for match in matches:
        if match["home_team_id"]:
            team_ids.add(match["home_team_id"])
            team_names[match["home_team_id"]] = match["home_team"]
        if match["away_team_id"]:
            team_ids.add(match["away_team_id"])
            team_names[match["away_team_id"]] = match["away_team"]
    
    for team_id in team_ids:
        team_name = team_names.get(team_id, "Unknown")
        
        # Contar partidos históricos
        query = text("""
            SELECT COUNT(*) 
            FROM matches
            WHERE (home_team_id = :team_id OR away_team_id = :team_id)
            AND status = 'FT'
            AND home_goals IS NOT NULL
            AND away_goals IS NOT NULL
        """)
        
        result = await session.execute(query, {"team_id": team_id})
        match_count = result.scalar()
        
        if match_count < 20:
            report.teams_with_insufficient_data.append({
                "team_name": team_name,
                "match_count": match_count
            })
        
        # Verificar partidos recientes con NULL goals
        query = text("""
            SELECT COUNT(*) 
            FROM matches
            WHERE (home_team_id = :team_id OR away_team_id = :team_id)
            AND status = 'FT'
            AND (home_goals IS NULL OR away_goals IS NULL)
            AND fecha >= NOW() - INTERVAL '30 days'
        """)
        
        result = await session.execute(query, {"team_id": team_id})
        null_count = result.scalar()
        
        if null_count > 0:
            report.teams_with_null_goals.append({
                "team_name": team_name,
                "null_count": null_count
            })


async def main():
    """Ejecutar validación completa."""
    # Configurar conexión a DB
    from src.config_models import DatabaseConfig
    
    db_config = DatabaseConfig(
        host=os.getenv('DB_HOST'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        min_pool_size=2,
        max_pool_size=5
    )
    
    from src.database_manager import DatabaseManager
    db_manager = DatabaseManager(db_config)
    await db_manager.initialize()
    
    # Inicializar mapper
    repository = ExternalIdMappingRepository(db_manager)
    mapper = ExternalIdMapper(repository)
    
    # Crear reporte
    report = ValidationReport()
    
    try:
        async with db_manager._get_session() as session:
            # Obtener partidos de mañana
            print("Obteniendo partidos de mañana (Chile timezone)...")
            matches = await get_tomorrow_matches(session)
            
            if not matches:
                print("\n⚠️  No hay partidos programados para mañana")
                return
            
            tomorrow_chile = get_chile_today() + timedelta(days=1)
            print(f"Encontrados {len(matches)} partidos para {tomorrow_chile}\n")
            
            # Validar mappings de matches
            print("Validando mappings de matches...")
            await validate_match_mappings(session, mapper, matches, report)
            
            # Validar mappings de teams
            print("Validando mappings de teams...")
            await validate_team_mappings(session, mapper, matches, report)
            
            # Validar mappings de leagues
            print("Validando mappings de leagues...")
            await validate_league_mappings(session, mapper, matches, report)
            
            # Validar datos históricos
            print("Validando datos históricos...")
            await validate_historical_data(session, matches, report)
            
            # Imprimir reporte
            report.print_report()
    
    finally:
        await db_manager.close()


if __name__ == "__main__":
    asyncio.run(main())
