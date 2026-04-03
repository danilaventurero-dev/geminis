#!/usr/bin/env python3
"""
Sincronizar calendarios de competiciones desde APIs.
Obtiene fixtures futuros y los almacena en la DB.

Reads active leagues from canonical_leagues table (data-driven).
Falls back to hardcoded config if canonical tables are not yet migrated.
"""

import asyncio
import os
import warnings
from datetime import date, datetime, timedelta
from uuid import uuid4

import structlog
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

logger = structlog.get_logger()

# Legacy hardcoded config — used ONLY as fallback when canonical tables
# don't exist or have no active leagues.  Will be removed once migration
# is confirmed complete.
_LEGACY_LEAGUES_CONFIG = {
    'API-Football': {
        # Ligas europeas (temporada 2025-2026)
        'UEFA Champions League': {'id': 2, 'season': 2025},
        'UEFA Europa League': {'id': 3, 'season': 2024},
        'UEFA Europa Conference League': {'id': 848, 'season': 2024},
        'La Liga': {'id': 140, 'season': 2025},
        'Premier League': {'id': 39, 'season': 2025},
        'Bundesliga': {'id': 78, 'season': 2025},
        'Serie A': {'id': 135, 'season': 2025},
        'Ligue 1': {'id': 61, 'season': 2025},
        # Ligas sudamericanas (calendario ene-dic, temporada 2026)
        'Brasileirão': {'id': 71, 'season': 2026},
        'Liga Profesional Argentina': {'id': 128, 'season': 2026},
        'Primera División Chile': {'id': 265, 'season': 2026},
        'Liga Colombiana': {'id': 239, 'season': 2026},
        'Copa Libertadores': {'id': 13, 'season': 2026},
        'Copa Sudamericana': {'id': 11, 'season': 2026},
        # Competiciones internacionales de selecciones
        'WC Qualification South America': {'id': 34, 'season': 2026},
        'WC Qualification Europe': {'id': 32, 'season': 2024},
        'UEFA Nations League': {'id': 5, 'season': 2024},
        'Copa America': {'id': 9, 'season': 2024},
    }
}


async def _build_leagues_config_from_db(db):
    """Build leagues_config from canonical_leagues + league_source_mappings.

    Returns:
        Tuple of (leagues_config dict, mapping_lookup dict, using_canonical bool).
        - leagues_config: {display_name: {'id': external_id, 'season': current_season}}
        - mapping_lookup: {display_name: LeagueSourceMapping} for drift detection
        - using_canonical: True if canonical data was used, False if fallback
    """
    from src.infrastructure.database.canonical_league_repository import (
        CanonicalLeagueRepositoryImpl,
    )

    league_repo = CanonicalLeagueRepositoryImpl(db)

    try:
        active_leagues = await league_repo.get_active_leagues()
    except Exception as exc:
        # Tables may not exist yet (pre-migration)
        logger.warning(
            "canonical_tables_unavailable",
            error=str(exc),
        )
        return _LEGACY_LEAGUES_CONFIG.get('API-Football', {}), {}, False

    if not active_leagues:
        warnings.warn(
            "No active canonical leagues found in DB. "
            "Falling back to hardcoded leagues_config. "
            "Run the migration script to populate canonical_leagues.",
            DeprecationWarning,
            stacklevel=2,
        )
        logger.warning("canonical_leagues_empty_fallback_to_hardcoded")
        return _LEGACY_LEAGUES_CONFIG.get('API-Football', {}), {}, False

    leagues_config = {}
    mapping_lookup = {}

    for league in active_leagues:
        mapping = await league_repo.get_latest_mapping_for_league(league.id)
        if mapping:
            leagues_config[league.display_name] = {
                'id': mapping.external_id,
                'season': league.current_season,
            }
            mapping_lookup[league.display_name] = mapping
        else:
            logger.warning(
                "canonical_league_no_mapping",
                slug=league.slug,
                display_name=league.display_name,
            )

    if not leagues_config:
        warnings.warn(
            "Canonical leagues exist but none have source mappings. "
            "Falling back to hardcoded leagues_config.",
            DeprecationWarning,
            stacklevel=2,
        )
        logger.warning("canonical_leagues_no_mappings_fallback")
        return _LEGACY_LEAGUES_CONFIG.get('API-Football', {}), {}, False

    logger.info(
        "canonical_leagues_loaded",
        count=len(leagues_config),
        leagues=list(leagues_config.keys()),
    )
    return leagues_config, mapping_lookup, True


async def _detect_naming_drift(league_repo, mapping, provider_league_name, canonical_league_slug):
    """Compare provider league name with stored name; handle drift.

    If the provider changed the league name, update the mapping and
    create an alias for the old name.
    """
    from src.domain.models.canonical_identity import LeagueAlias

    if mapping.provider_league_name == provider_league_name:
        return  # No drift

    old_name = mapping.provider_league_name
    logger.info(
        "league_name_drift_detected",
        slug=canonical_league_slug,
        old_name=old_name,
        new_name=provider_league_name,
        source=mapping.source,
        external_id=mapping.external_id,
        season=mapping.season,
    )
    print(f"    ⚠️  Naming drift: '{old_name}' → '{provider_league_name}'")

    await league_repo.update_mapping_provider_name(mapping.id, provider_league_name)
    alias = LeagueAlias(
        id=uuid4(),
        canonical_league_id=mapping.canonical_league_id,
        alias_name=old_name,
        source=mapping.source,
    )
    await league_repo.save_alias(alias)


async def sync_calendars():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig, APIConfig
    from src.api_client import APIClient

    db_config = DatabaseConfig(
        host=os.getenv('DB_HOST'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        min_pool_size=1,
        max_pool_size=5
    )

    api_config = APIConfig(
        api_url=os.getenv('API_URL', 'https://v3.football.api-sports.io'),
        api_key=os.getenv('API_KEY', ''),
        connection_timeout=int(os.getenv('API_CONNECT_TIMEOUT', 5)),
        read_timeout=int(os.getenv('API_READ_TIMEOUT', 30)),
        max_retries=int(os.getenv('MAX_RETRIES', 5)),
        rate_limit_per_minute=int(os.getenv('API_RATE_LIMIT', 100))
    )

    db = DatabaseManager(db_config)
    api = APIClient(api_config)

    await db.initialize()

    print('\n' + '='*80)
    print('SINCRONIZACIÓN DE CALENDARIOS')
    print('='*80 + '\n')

    today = date.today()
    # Sincronizar próximos 30 días
    end_date = today + timedelta(days=30)

    print(f"Sincronizando fixtures desde {today} hasta {end_date}\n")

    # --- Build league list from canonical DB (or fallback) ---
    leagues_config, mapping_lookup, using_canonical = await _build_leagues_config_from_db(db)

    if using_canonical:
        print(f"📋 Usando {len(leagues_config)} ligas canónicas desde la base de datos\n")
    else:
        print("⚠️  FALLBACK: Usando configuración hardcodeada (deprecated)\n")

    # Prepare league_repo for drift detection & reconciliation
    league_repo = None
    team_svc = None
    if using_canonical:
        from src.infrastructure.database.canonical_league_repository import (
            CanonicalLeagueRepositoryImpl,
        )
        league_repo = CanonicalLeagueRepositoryImpl(db)

        # Try to set up TeamResolutionService for team resolution on new matches
        try:
            from src.infrastructure.database.canonical_team_repository import (
                CanonicalTeamRepositoryImpl,
            )
            from src.domain.services.team_resolution_service import (
                TeamResolutionService,
            )
            team_repo = CanonicalTeamRepositoryImpl(db)
            team_svc = TeamResolutionService(team_repo)
        except Exception as exc:
            logger.warning(
                "team_resolution_service_unavailable",
                error=str(exc),
            )
            team_svc = None

    total_new = 0
    total_updated = 0

    # PASO 1: API-Football
    print('='*80)
    print('SINCRONIZANDO DESDE API-FOOTBALL')
    print('='*80 + '\n')

    for league_name, config in leagues_config.items():
        print(f"{league_name}...")

        # Track whether we detected drift for this league (only once per league)
        drift_checked = False

        try:
            response = await api.get_fixtures(
                league_id=config['id'],
                season=config['season'],
                from_date=str(today),
                to_date=str(end_date)
            )

            if not response.success or not response.data:
                print(f"  ⏳ Sin datos\n")
                continue

            fixtures = response.data.get('response', [])

            if not fixtures:
                print(f"  ⏳ No hay fixtures programados\n")
                # Even with no fixtures, update reconciled_at if canonical
                if using_canonical and league_name in mapping_lookup and league_repo:
                    mapping = mapping_lookup[league_name]
                    await league_repo.update_mapping_reconciled_at(
                        mapping.id, datetime.utcnow()
                    )
                continue

            print(f"  ✓ {len(fixtures)} fixtures encontrados")

            new_count = 0
            updated_count = 0

            async with db._get_session() as session:
                for fixture in fixtures:
                    fixture_id = fixture['fixture']['id']
                    home_team = fixture['teams']['home']['name']
                    away_team = fixture['teams']['away']['name']
                    fecha_str = fixture['fixture']['date']
                    status = fixture['fixture']['status']['short']
                    venue = fixture['fixture']['venue']['name'] if fixture['fixture']['venue'] else None

                    # Validar que el fixture pertenece a la temporada correcta
                    fixture_season = fixture['league']['season']
                    if fixture_season != config['season']:
                        print(f"    ⚠️  Fixture {fixture_id} ignorado: temporada {fixture_season} != {config['season']} ({home_team} vs {away_team})")
                        continue

                    # Validar que la liga del fixture coincide con la esperada
                    fixture_league_id = fixture['league']['id']
                    if fixture_league_id != config['id']:
                        print(f"    ⚠️  Fixture {fixture_id} ignorado: liga {fixture_league_id} != {config['id']} ({home_team} vs {away_team})")
                        continue

                    # --- Naming drift detection (once per league) ---
                    if using_canonical and not drift_checked and league_name in mapping_lookup and league_repo:
                        provider_api_name = fixture['league'].get('name', '')
                        if provider_api_name:
                            await _detect_naming_drift(
                                league_repo,
                                mapping_lookup[league_name],
                                provider_api_name,
                                league_name,
                            )
                        drift_checked = True

                    # Convertir fecha a UTC (viene en formato ISO con timezone)
                    fecha_utc = datetime.fromisoformat(fecha_str.replace('Z', '+00:00')).replace(tzinfo=None)

                    # PASO 1: Verificar si este fixture_id ya tiene mapping
                    mapping_check = text("""
                        SELECT m.id, m.status FROM match_external_mappings mem
                        JOIN matches m ON m.id = mem.internal_match_id
                        WHERE mem.source = 'api_football' AND mem.external_id = :fixture_id
                    """)
                    mapping_result = await session.execute(mapping_check, {'fixture_id': fixture_id})
                    existing = mapping_result.fetchone()

                    # PASO 2: Si no hay mapping, buscar por fecha+liga+equipos similares
                    # para evitar duplicados cuando los nombres cambian entre temporadas
                    if not existing:
                        check_query = text("""
                            SELECT id, status FROM matches
                            WHERE fecha = :fecha
                            AND league_name = :league_name
                            AND (
                                (home_team = :home_team AND away_team = :away_team)
                                OR (home_team_normalized = :home_norm AND away_team_normalized = :away_norm)
                            )
                        """)
                        from src.name_normalizer import normalize_name
                        result = await session.execute(check_query, {
                            'home_team': home_team,
                            'away_team': away_team,
                            'fecha': fecha_utc,
                            'league_name': league_name,
                            'home_norm': normalize_name(home_team),
                            'away_norm': normalize_name(away_team)
                        })
                        existing = result.fetchone()

                        # Si encontramos por nombre, crear el mapping que faltaba
                        if existing:
                            await session.execute(text("""
                                INSERT INTO match_external_mappings (internal_match_id, source, external_id)
                                VALUES (:mid, 'api_football', :fid)
                                ON CONFLICT (source, external_id) DO NOTHING
                            """), {'mid': existing[0], 'fid': fixture_id})

                    if existing:
                        # Actualizar status y fecha (partidos pueden reprogramarse)
                        update_query = text("""
                            UPDATE matches
                            SET status = :status,
                                fecha = :fecha,
                                updated_at = CURRENT_TIMESTAMP
                            WHERE id = :id
                            AND (status != :status OR fecha != :fecha)
                        """)
                        result = await session.execute(update_query, {
                            'status': status,
                            'fecha': fecha_utc,
                            'id': existing[0]
                        })
                        if result.rowcount > 0:
                            updated_count += 1
                    else:
                        # Insertar nuevo fixture
                        # Obtener league_id de la DB
                        league_query = text("""
                            SELECT id FROM leagues
                            WHERE name = :name
                            LIMIT 1
                        """)
                        league_result = await session.execute(league_query, {'name': league_name})
                        league_row = league_result.fetchone()

                        if not league_row:
                            # Crear liga si no existe
                            # Clasificar contexto competitivo
                            from src.domain.services.competitive_context_classifier import CompetitiveContextClassifier
                            league_type_api = fixture['league'].get('type', 'League')
                            league_country = fixture['league'].get('country', 'Unknown')
                            ctx = CompetitiveContextClassifier.classify(config['id'], league_type_api, league_country)

                            insert_league = text("""
                                INSERT INTO leagues (id, external_id, name, country, season,
                                    league_type, team_type, competition_type, importance)
                                VALUES (gen_random_uuid(), :external_id, :name, :country, :season,
                                    :league_type, :team_type, :competition_type, :importance)
                                RETURNING id
                            """)
                            league_result = await session.execute(insert_league, {
                                'external_id': config['id'],
                                'name': league_name,
                                'country': fixture['league']['country'],
                                'season': config['season'],
                                'league_type': league_type_api,
                                'team_type': ctx.team_type,
                                'competition_type': ctx.competition_type,
                                'importance': ctx.importance,
                            })
                            league_id = league_result.scalar()
                        else:
                            league_id = league_row[0]
                            # Lazy backfill: si la liga no tiene contexto, clasificarla
                            ctx_check = await session.execute(text(
                                "SELECT competition_type FROM leagues WHERE id = :lid"
                            ), {'lid': league_id})
                            if not ctx_check.scalar():
                                from src.domain.services.competitive_context_classifier import CompetitiveContextClassifier
                                league_type_api = fixture['league'].get('type', 'League')
                                league_country = fixture['league'].get('country', 'Unknown')
                                ctx = CompetitiveContextClassifier.classify(config['id'], league_type_api, league_country)
                                await session.execute(text("""
                                    UPDATE leagues SET league_type = :lt, team_type = :tt,
                                        competition_type = :ct, importance = :imp
                                    WHERE id = :lid
                                """), {'lt': league_type_api, 'tt': ctx.team_type,
                                       'ct': ctx.competition_type, 'imp': ctx.importance, 'lid': league_id})

                        # Build canonical_league_id for the INSERT if available
                        canonical_league_id = None
                        if using_canonical and league_name in mapping_lookup:
                            canonical_league_id = str(mapping_lookup[league_name].canonical_league_id)

                        # Resolve team IDs via canonical model (best-effort)
                        home_team_id = None
                        away_team_id = None
                        if team_svc:
                            try:
                                home_api_id = fixture['teams']['home']['id']
                                away_api_id = fixture['teams']['away']['id']
                                league_country = fixture['league'].get('country', 'Unknown')

                                home_canonical = await team_svc.resolve(
                                    source="api_football",
                                    external_id=str(home_api_id),
                                    season=config['season'],
                                    provider_name=home_team,
                                    country=league_country,
                                )
                                home_team_id = str(home_canonical.id)

                                away_canonical = await team_svc.resolve(
                                    source="api_football",
                                    external_id=str(away_api_id),
                                    season=config['season'],
                                    provider_name=away_team,
                                    country=league_country,
                                )
                                away_team_id = str(away_canonical.id)
                            except Exception as exc:
                                logger.warning(
                                    "team_resolution_failed_during_sync",
                                    home_team=home_team,
                                    away_team=away_team,
                                    error=str(exc),
                                )
                                home_team_id = None
                                away_team_id = None

                        # PRE-PERSIST VALIDATION (R13.2, R13.3):
                        # After migration completes and canonical_league_id becomes NOT NULL,
                        # reject fixtures that cannot resolve to a canonical league + two canonical teams.
                        # Currently canonical_league_id is nullable during transition.

                        # Insertar partido
                        insert_query = text("""
                            INSERT INTO matches (
                                id, external_id, league_id, league_name, home_team, away_team,
                                fecha, status, canonical_league_id, home_team_id, away_team_id
                            ) VALUES (
                                gen_random_uuid(), :external_id, :league_id, :league_name, :home_team, :away_team,
                                :fecha, :status, :canonical_league_id, :home_team_id, :away_team_id
                            )
                            RETURNING id
                        """)

                        result = await session.execute(insert_query, {
                            'external_id': fixture_id,
                            'league_id': league_id,
                            'league_name': league_name,
                            'home_team': home_team,
                            'away_team': away_team,
                            'fecha': fecha_utc,
                            'status': status,
                            'canonical_league_id': canonical_league_id,
                            'home_team_id': home_team_id,
                            'away_team_id': away_team_id,
                        })
                        new_match_id = result.scalar()

                        # Crear mapeo para el nuevo partido
                        mapping_query = text("""
                            INSERT INTO match_external_mappings (internal_match_id, source, external_id)
                            VALUES (:internal_match_id, :source, :external_id)
                            ON CONFLICT (source, external_id) DO NOTHING
                        """)
                        await session.execute(mapping_query, {
                            'internal_match_id': new_match_id,
                            'source': 'api_football',
                            'external_id': fixture_id
                        })

                        new_count += 1

                await session.commit()

            print(f"    Nuevos: {new_count}, Actualizados: {updated_count}\n")
            total_new += new_count
            total_updated += updated_count

            # --- Update last_reconciled_at after successful sync ---
            if using_canonical and league_name in mapping_lookup and league_repo:
                mapping = mapping_lookup[league_name]
                await league_repo.update_mapping_reconciled_at(
                    mapping.id, datetime.utcnow()
                )

        except Exception as e:
            print(f"  ✗ Error: {e}\n")
            continue

    # The Odds API ELIMINADA - solo API-Football como fuente de datos

    await db.close()

    print('='*80)
    print('RESUMEN')
    print('='*80)
    print(f"Fixtures nuevos: {total_new}")
    print(f"Fixtures actualizados: {total_updated}")
    print(f"Total procesados: {total_new + total_updated}")
    if using_canonical:
        print(f"Fuente de ligas: canonical_leagues (DB)")
    else:
        print(f"Fuente de ligas: hardcoded (deprecated)")
    print('='*80 + '\n')

if __name__ == "__main__":
    asyncio.run(sync_calendars())
