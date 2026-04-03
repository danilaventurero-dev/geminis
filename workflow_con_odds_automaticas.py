#!/usr/bin/env python3
"""
Workflow completo con modelo xG REAL y odds automáticas desde API-Football.
"""

import asyncio
import os
import logging
import warnings
from datetime import date, datetime
from dotenv import load_dotenv

load_dotenv()

# Suprimir warnings de asyncio sobre event loop cerrado (problema conocido en Windows)
warnings.filterwarnings('ignore', message='.*Event loop is closed.*')
warnings.filterwarnings('ignore', category=ResourceWarning)

# Configurar logging para suprimir logs debug
logging.basicConfig(level=logging.WARNING, format='%(message)s')
# Silenciar logs de librerías externas y módulos internos
logging.getLogger('asyncio').setLevel(logging.WARNING)
logging.getLogger('sqlalchemy').setLevel(logging.WARNING)
logging.getLogger('urllib3').setLevel(logging.WARNING)
logging.getLogger('src.api_client').setLevel(logging.WARNING)
logging.getLogger('src.odds_extractor').setLevel(logging.WARNING)
logging.getLogger('src.workflow').setLevel(logging.WARNING)
logging.getLogger('src.expected_goals_engine').setLevel(logging.WARNING)
logging.getLogger('src.team_statistics_service').setLevel(logging.WARNING)
logging.getLogger('src.league_statistics_service').setLevel(logging.WARNING)

# Configurar structlog para solo mostrar WARNING y superiores
import structlog
structlog.configure(
    wrapper_class=structlog.make_filtering_bound_logger(logging.WARNING),
)

async def run_complete_workflow_with_auto_odds(high_confidence_only: bool = False, force_replace: bool = False):
    """
    Ejecutar workflow completo con modelo xG real y odds automaticas.
    
    Args:
        high_confidence_only: Si True, solo procesa ligas con >=50 partidos historicos finalizados
        force_replace: Si True, reemplaza picks existentes sin preguntar
    """
    import math
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig, APIConfig
    from src.workflow.match_retriever import MatchRetriever
    from src.workflow.models import OddsData
    from src.workflow.margin_remover import MarginRemover
    from src.expected_goals_engine import ExpectedGoalsEngine
    from src.prediction_models import MatchPredictionRequest
    from src.timezone_utils import get_chile_today, format_chile_time, get_current_chile_offset
    from src.api_client import APIClient
    from src.odds_extractor import OddsExtractor
    from sqlalchemy import text
    
    # Modelo Poisson bivariado (matriz de resultados)
    from src.domain.services.poisson_model import PoissonModel
    
    # Configuración de base de datos
    db_config = DatabaseConfig(
        host=os.getenv('DB_HOST', 'localhost'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'sports_betting'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'root'),
        min_pool_size=1,
        max_pool_size=5
    )
    
    # Configuración de API
    api_config = APIConfig(
        api_key=os.getenv('API_FOOTBALL_KEY'),
        api_url='https://v3.football.api-sports.io',
        rate_limit_per_minute=30,
        timeout=30.0
    )
    
    db = DatabaseManager(db_config)
    api_client = APIClient(api_config)
    
    try:
        await db.initialize()
        
        # Obtener fecha actual en Chile
        today_chile = get_chile_today()
        chile_offset = get_current_chile_offset()
        
        print(f"\n{'='*80}")
        print(f"WORKFLOW CON ODDS AUTOMATICAS - {today_chile} ({chile_offset})")
        if high_confidence_only:
            print("MODO: Alta Confianza (solo ligas con >=50 partidos historicos)")
        print(f"{'='*80}\n")
        
        # PASO 0-PRE: PREFLIGHT VALIDATION (automatic)
        print(f"{'='*80}")
        print("PREFLIGHT: VALIDACION DE DATA READINESS")
        print(f"{'='*80}\n")
        
        from src.domain.services.preflight_validator import run_preflight
        preflight_result = await run_preflight(db, api_client, today_chile)
        
        ready_count = len(preflight_result.ready)
        blocked_count = len(preflight_result.blocked)
        fixes = preflight_result.total_auto_fixes
        
        print(f"  Partidos listos: {ready_count}")
        if fixes > 0:
            print(f"  Auto-fixes aplicados: {fixes}")
            for mr in preflight_result.ready + preflight_result.blocked:
                for fix in mr.auto_fixes:
                    print(f"    {mr.home_team} vs {mr.away_team}: {fix}")
        if blocked_count > 0:
            print(f"  Partidos bloqueados: {blocked_count}")
            for mr in preflight_result.blocked:
                issues_str = ", ".join(mr.issues) if mr.issues else "unknown"
                print(f"    {mr.home_team} vs {mr.away_team}: {issues_str}")
        if ready_count == 0 and blocked_count == 0:
            print("  No hay partidos NS para hoy")
        print()
        
        # Collect ready match IDs for filtering later
        preflight_ready_ids = {str(mr.match_id) for mr in preflight_result.ready}
        
        # PASO 0A: Validar integridad de mappings y datos historicos
        print(f"{'='*80}")
        print("PASO 0A: VALIDACION DE INTEGRIDAD")
        print(f"{'='*80}\n")
        
        from src.timezone_utils import get_chile_day_range_utc
        start_utc, end_utc = get_chile_day_range_utc(today_chile)
        
        async with db._get_session() as session:
            # Verificar partidos sin mapping a API-Football
            val_query = text("""
                SELECT COUNT(*) FROM matches m
                WHERE m.fecha >= :start_utc AND m.fecha <= :end_utc
                AND m.status = 'NS'
                AND NOT EXISTS (
                    SELECT 1 FROM match_external_mappings mem
                    WHERE mem.internal_match_id = m.id
                    AND mem.source = 'api_football'
                )
            """)
            result = await session.execute(val_query, {'start_utc': start_utc, 'end_utc': end_utc})
            matches_without_mapping = result.scalar()
            
            # Verificar equipos con datos insuficientes
            val_query2 = text("""
                WITH today_teams AS (
                    SELECT DISTINCT unnest(ARRAY[home_team_id, away_team_id]) as team_id
                    FROM matches
                    WHERE fecha >= :start_utc AND fecha <= :end_utc
                    AND status = 'NS' AND home_team_id IS NOT NULL
                ),
                team_counts AS (
                    SELECT tt.team_id, COUNT(DISTINCT m.id) as cnt
                    FROM today_teams tt
                    LEFT JOIN matches m ON (m.home_team_id = tt.team_id OR m.away_team_id = tt.team_id)
                        AND m.status = 'FT' AND m.home_goals IS NOT NULL
                    GROUP BY tt.team_id
                )
                SELECT COUNT(*) FROM team_counts WHERE cnt < 20
            """)
            result = await session.execute(val_query2, {'start_utc': start_utc, 'end_utc': end_utc})
            teams_insufficient = result.scalar()
        
        if matches_without_mapping > 0:
            print(f"⚠️  {matches_without_mapping} partidos sin mapping a API-Football")
        else:
            print("✅ Todos los partidos tienen mapping")
        
        if teams_insufficient > 0:
            print(f"⚠️  {teams_insufficient} equipos con <20 partidos históricos (xG puede fallar)")
        else:
            print("✅ Todos los equipos tienen datos históricos suficientes")
        
        print()
        
        # PASO 0B: Sincronizar fixtures del día (solo persiste lo que no existe)
        print(f"{'='*80}")
        print("PASO 0B: SINCRONIZANDO FIXTURES DEL DÍA")
        print(f"{'='*80}\n")
        
        from sync_calendars import sync_calendars
        
        print("Ejecutando sincronización de calendarios...")
        await sync_calendars()
        print("✓ Sincronización completada\n")
        
        # PASO 0C: Limpiar partidos fantasma (fixture IDs de temporadas anteriores y huérfanos)
        print(f"{'='*80}")
        print("PASO 0C: LIMPIEZA DE PARTIDOS FANTASMA")
        print(f"{'='*80}\n")
        
        async with db._get_session() as session:
            # Eliminar NS de hoy con fixture IDs viejos (< 1M = temporada anterior)
            r_ghosts = await session.execute(text("""
                SELECT m.id, mem.external_id, m.home_team, m.away_team
                FROM matches m
                JOIN match_external_mappings mem ON mem.internal_match_id = m.id 
                    AND mem.source = 'api_football'
                WHERE m.status = 'NS'
                AND m.fecha >= :start_utc AND m.fecha <= :end_utc
                AND mem.external_id < 1000000
            """), {'start_utc': start_utc, 'end_utc': end_utc})
            ghosts = r_ghosts.fetchall()
            
            # Eliminar NS de hoy sin mapping
            r_orphans = await session.execute(text("""
                SELECT m.id, m.home_team, m.away_team
                FROM matches m
                WHERE m.status = 'NS'
                AND m.fecha >= :start_utc AND m.fecha <= :end_utc
                AND NOT EXISTS (
                    SELECT 1 FROM match_external_mappings mem
                    WHERE mem.internal_match_id = m.id AND mem.source = 'api_football'
                )
            """), {'start_utc': start_utc, 'end_utc': end_utc})
            orphans = r_orphans.fetchall()
            
            bad_ids = [g.id for g in ghosts] + [o.id for o in orphans]
            
            if bad_ids:
                for mid in bad_ids:
                    await session.execute(text("DELETE FROM value_picks WHERE match_id = :mid"), {'mid': str(mid)})
                    await session.execute(text("DELETE FROM odds_data WHERE match_id = :mid"), {'mid': str(mid)})
                    await session.execute(text("DELETE FROM match_external_mappings WHERE internal_match_id = :mid"), {'mid': mid})
                    await session.execute(text("DELETE FROM matches WHERE id = :mid"), {'mid': mid})
                await session.commit()
                print(f"🗑️  Eliminados {len(ghosts)} fantasmas (fixture ID viejo) + {len(orphans)} huérfanos (sin mapping)")
            else:
                print("✅ No hay partidos fantasma")
        
        print()
        
        # PASO 0D: Resolver team_ids faltantes o incorrectos para partidos de hoy
        print(f"{'='*80}")
        print("PASO 0D: RESOLUCIÓN DE TEAM IDs")
        print(f"{'='*80}\n")
        
        from src.name_normalizer import normalize_name as _normalize_name
        
        async with db._get_session() as session:
            # Obtener partidos NS de hoy
            r_ns = await session.execute(text("""
                SELECT m.id, m.home_team, m.away_team, m.league_id,
                       m.home_team_id, m.away_team_id,
                       mem.external_id as fixture_id
                FROM matches m
                JOIN match_external_mappings mem ON mem.internal_match_id = m.id
                    AND mem.source = 'api_football'
                WHERE m.status = 'NS'
                AND m.fecha >= :start_utc AND m.fecha <= :end_utc
            """), {'start_utc': start_utc, 'end_utc': end_utc})
            ns_matches = r_ns.fetchall()
            
            fixed_teams = 0
            for ns in ns_matches:
                new_htid = ns.home_team_id
                new_atid = ns.away_team_id
                needs_fix = False
                
                # Verificar cada team_id tiene datos FT en la liga
                for role, tid, team_name in [('home', ns.home_team_id, ns.home_team), 
                                              ('away', ns.away_team_id, ns.away_team)]:
                    has_data = False
                    if tid:
                        r_ft = await session.execute(text("""
                            SELECT COUNT(*) FROM matches
                            WHERE (home_team_id = :tid OR away_team_id = :tid)
                            AND league_id = :lid AND status = 'FT' AND home_goals IS NOT NULL
                        """), {'tid': tid, 'lid': ns.league_id})
                        has_data = r_ft.scalar() > 0
                    
                    if not has_data:
                        # Buscar team_id correcto por nombre normalizado en partidos FT de la liga
                        tn = _normalize_name(team_name)
                        r_fix = await session.execute(text("""
                            SELECT home_team_id as tid, COUNT(*) as cnt FROM matches
                            WHERE league_id = :lid AND status = 'FT' AND home_goals IS NOT NULL
                            AND home_team_normalized = :norm AND home_team_id IS NOT NULL
                            GROUP BY home_team_id
                            UNION ALL
                            SELECT away_team_id, COUNT(*) FROM matches
                            WHERE league_id = :lid AND status = 'FT' AND home_goals IS NOT NULL
                            AND away_team_normalized = :norm AND away_team_id IS NOT NULL
                            GROUP BY away_team_id
                            ORDER BY cnt DESC LIMIT 1
                        """), {'lid': ns.league_id, 'norm': tn})
                        best = r_fix.fetchone()
                        
                        if best:
                            if role == 'home':
                                new_htid = best.tid
                            else:
                                new_atid = best.tid
                            needs_fix = True
                
                if needs_fix:
                    await session.execute(text("""
                        UPDATE matches SET home_team_id = :htid, away_team_id = :atid
                        WHERE id = :mid
                    """), {'htid': new_htid, 'atid': new_atid, 'mid': ns.id})
                    fixed_teams += 1
            
            if fixed_teams > 0:
                await session.commit()
                print(f"🔧 Corregidos team_ids en {fixed_teams} partidos")
            else:
                print("✅ Todos los team_ids son correctos")
        
        print()
        
        # PASO 1: Obtener ligas con suficientes datos
        async with db._get_session() as session:
            if high_confidence_only:
                # Try canonical model first: filter by canonical_league_id
                canonical_league_ids = []
                synced_competitions = []
                display_names = []
                try:
                    query = text("""
                        SELECT DISTINCT m.canonical_league_id, cl.display_name
                        FROM matches m
                        JOIN canonical_leagues cl ON cl.id = m.canonical_league_id
                        WHERE m.status = 'NS'
                        AND cl.is_active = true
                        AND EXISTS (
                            SELECT 1
                            FROM matches m2
                            WHERE m2.canonical_league_id = m.canonical_league_id
                            AND m2.status = 'FT'
                            AND m2.fecha >= '2025-07-01'
                            GROUP BY m2.canonical_league_id
                            HAVING COUNT(*) >= 50
                        )
                    """)
                    result = await session.execute(query)
                    rows = result.fetchall()
                    canonical_league_ids = [row[0] for row in rows]
                    display_names = [row[1] for row in rows]
                except Exception:
                    canonical_league_ids = []

                # Fallback: if canonical_league_id is NULL on any NS match, or no results,
                # fall back to league_name filtering
                if not canonical_league_ids:
                    query = text("""
                        SELECT DISTINCT m.league_name
                        FROM matches m
                        WHERE m.status = 'NS'
                        AND EXISTS (
                            SELECT 1
                            FROM matches m2
                            WHERE m2.league_name = m.league_name
                            AND m2.status = 'FT'
                            AND m2.fecha >= '2025-07-01'
                            GROUP BY m2.league_name
                            HAVING COUNT(*) >= 50
                        )
                    """)
                    result = await session.execute(query)
                    synced_competitions = [row[0] for row in result.fetchall()]
                    display_names = synced_competitions
                
                if canonical_league_ids or synced_competitions:
                    print(f"✓ Ligas con alta confianza: {', '.join(display_names)}\n")
                else:
                    print("❌ No hay ligas con suficientes datos históricos para hoy")
                    return
            else:
                canonical_league_ids = []
                synced_competitions = []
                query = text("""
                    SELECT DISTINCT league_name 
                    FROM matches 
                    WHERE status = 'NS'
                """)
                result = await session.execute(query)
                synced_competitions = [row[0] for row in result.fetchall()]
                
                if not synced_competitions:
                    print("❌ No hay ligas con partidos para hoy")
                    return
                
                print(f"Ligas detectadas: {', '.join(synced_competitions)}\n")
        
        retriever = MatchRetriever(
            db,
            synced_competitions=synced_competitions or None,
            canonical_league_ids=canonical_league_ids or None,
        )
        matches = await retriever.get_todays_matches()
        
        if not matches:
            print("❌ No hay partidos para hoy")
            return
        
        print(f"Partidos encontrados: {len(matches)}\n")
        
        # PASO 1.5: VERIFICAR SI YA HAY PICKS PARA ESTOS PARTIDOS ESPECÍFICOS
        print(f"{'='*80}")
        print("VERIFICANDO PICKS EXISTENTES")
        print(f"{'='*80}\n")
        
        matches_to_process = []
        skipped_matches = []
        
        async with db._get_session() as session:
            # Verificar si ya hay picks para cada partido
            match_ids = [str(m.match_id) for m in matches]
            
            if match_ids:
                placeholders = ','.join([f':match_id_{i}' for i in range(len(match_ids))])
                query = text(f"""
                    SELECT DISTINCT match_id
                    FROM value_picks
                    WHERE match_id IN ({placeholders})
                    AND match_date >= CURRENT_DATE
                """)
                
                params = {f'match_id_{i}': match_id for i, match_id in enumerate(match_ids)}
                result = await session.execute(query, params)
                existing_match_ids = {row[0] for row in result.fetchall()}
                
                # Separar partidos con y sin picks
                for match in matches:
                    if str(match.match_id) in existing_match_ids:
                        skipped_matches.append(match)
                    else:
                        matches_to_process.append(match)
                
                if skipped_matches:
                    # Agrupar por liga para mostrar mejor
                    skipped_by_league = {}
                    for match in skipped_matches:
                        league = match.competition
                        if league not in skipped_by_league:
                            skipped_by_league[league] = []
                        skipped_by_league[league].append(f"{match.home_team} vs {match.away_team}")
                    
                    print(f"⏭️  Skipeando {len(skipped_matches)} partidos que ya tienen picks:\n")
                    for league, matches_list in skipped_by_league.items():
                        print(f"   {league}: {len(matches_list)} partidos")
                    print()
                
                # Si force_replace está activado, eliminar picks existentes y procesar todo
                if force_replace and skipped_matches:
                    print(f"🔄 Modo force-replace: Eliminando picks existentes y reprocesando...\n")
                    # Eliminar picks existentes
                    delete_placeholders = ','.join([f':del_match_id_{i}' for i in range(len(skipped_matches))])
                    delete_params = {f'del_match_id_{i}': str(m.match_id) for i, m in enumerate(skipped_matches)}
                    delete_query = text(f"""
                        DELETE FROM value_picks
                        WHERE match_id IN ({delete_placeholders})
                        AND match_date >= CURRENT_DATE
                    """)
                    await session.execute(delete_query, delete_params)
                    await session.commit()
                    print(f"✓ {len(skipped_matches)} picks existentes eliminados\n")
                    # Agregar los skipped a la lista de procesamiento
                    matches_to_process.extend(skipped_matches)
                
                # Mostrar resumen de lo que se va a procesar
                if matches_to_process:
                    # Agrupar por liga para mostrar mejor
                    to_process_by_league = {}
                    for match in matches_to_process:
                        league = match.competition
                        if league not in to_process_by_league:
                            to_process_by_league[league] = []
                        to_process_by_league[league].append(f"{match.home_team} vs {match.away_team}")
                    
                    print(f"✅ Procesando {len(matches_to_process)} partidos:\n")
                    for league, matches_list in to_process_by_league.items():
                        print(f"   {league}: {len(matches_list)} partidos")
                    print()
                else:
                    print(f"✓ Todos los partidos encontrados ya tienen picks generados\n")
                    print(f"💡 Consejos:")
                    print(f"   - Usa --force-replace para regenerar todos los picks")
                    if skipped_by_league:
                        print(f"   - Los picks existentes son de: {', '.join(skipped_by_league.keys())}\n")
                    return
            else:
                matches_to_process = matches
                print(f"✓ No hay picks existentes, procesando todos los partidos\n")
        
        # Actualizar la lista de partidos a procesar
        matches = matches_to_process
        
        # PASO 2: Obtener odds automáticamente desde API-Football
        print(f"{'='*80}")
        print("PASO 2: OBTENIENDO ODDS DESDE API-FOOTBALL")
        print(f"{'='*80}\n")
        
        # Inicializar mapper para IDs externos
        from src.infrastructure.database.external_id_mapping_repository import ExternalIdMappingRepository
        from src.domain.services.external_id_mapper import ExternalIdMapper, EntityType, DataSource
        
        mapper_repo = ExternalIdMappingRepository(db)
        id_mapper = ExternalIdMapper(mapper_repo)
        
        # Agrupar partidos por liga para optimizar requests
        matches_by_league = {}
        for match in matches:
            # Obtener external_id de la liga usando mapper
            league_external_id = await id_mapper.get_external_id(
                entity_type=EntityType.LEAGUE,
                source=DataSource.API_FOOTBALL,
                internal_id=match.league_id
            )
            
            if league_external_id:
                if league_external_id not in matches_by_league:
                    matches_by_league[league_external_id] = []
                matches_by_league[league_external_id].append(match)
            else:
                print(f"  ⚠️  Liga sin mapeo: {match.competition}")
        
        all_odds = []
        odds_count = 0
        
        for league_id, league_matches in matches_by_league.items():
            print(f"Obteniendo odds de liga ID {league_id}...")
            
            # Determinar season segun la liga
            # Ligas sudamericanas (71=Brasileirao, 128=Liga Argentina) usan 2026
            # Eliminatorias mundialistas SA (34) usan 2026
            # Ligas europeas usan 2025 (temporada 2025-2026)
            if league_id in [71, 128, 34]:
                season = 2026
            elif league_id in [9, 32, 5]:  # Copa America, WC Qual Europe, Nations League
                season = 2024
            else:
                season = 2025
            
            # Obtener odds de toda la liga con paginación
            page = 1
            odds_list = []
            
            while True:
                response = await api_client._make_request(
                    method="GET",
                    endpoint='/odds',
                    params={
                        'league': league_id,
                        'season': season,
                        'page': page
                    }
                )
                
                if not response.success or not response.data:
                    if page == 1:
                        print(f"  ✗ Error obteniendo odds: {response.error if not response.success else 'Sin datos'}")
                    break
                
                paging = response.data.get('paging', {})
                page_odds = response.data.get('response', [])
                odds_list.extend(page_odds)
                
                print(f"  Página {page}/{paging.get('total', 1)}: {len(page_odds)} fixtures")
                
                # Si ya procesamos todas las páginas, salir
                if page >= paging.get('total', 1):
                    break
                
                page += 1
            
            if odds_list:
                
                # Buscar odds para cada partido de esta liga
                for match in league_matches:
                    # Obtener external_id del match usando mapper
                    match_external_id = await id_mapper.get_external_id(
                        entity_type=EntityType.MATCH,
                        source=DataSource.API_FOOTBALL,
                        internal_id=match.match_id
                    )
                    
                    if not match_external_id:
                        print(f"  ⚠️  {match.home_team} vs {match.away_team}: Sin mapeo a API-Football")
                        continue
                    
                    # Buscar odds para este fixture
                    odds_data = None
                    for odds_item in odds_list:
                        if odds_item['fixture']['id'] == match_external_id:
                            odds_data = odds_item
                            break
                    
                    # Fallback: si no se encontró en la consulta por liga, consultar por fixture individual
                    if not odds_data or 'bookmakers' not in odds_data or not odds_data.get('bookmakers'):
                        fb_resp = await api_client._make_request(
                            method="GET", endpoint="/odds",
                            params={"fixture": str(match_external_id)}
                        )
                        if fb_resp.success and fb_resp.data:
                            fb_list = fb_resp.data.get("response", [])
                            if fb_list and 'bookmakers' in fb_list[0] and fb_list[0]['bookmakers']:
                                odds_data = fb_list[0]
                                print(f"  (fallback por fixture) ", end="")
                    
                    if odds_data and 'bookmakers' in odds_data and odds_data['bookmakers']:
                        # Extraer cuotas de totales
                        totals_odds = OddsExtractor.extract_totals_odds(odds_data)
                        
                        if totals_odds:
                            print(f"  ✓ {match.home_team} vs {match.away_team}: {len(totals_odds)} lineas")
                            
                            for odds in totals_odds:
                                odds_obj = OddsData(
                                    match_id=str(match.match_id),
                                    goal_line=odds['goal_line'],
                                    over_odds=odds['over_odds'],
                                    under_odds=odds['under_odds'],
                                    bookmaker=odds['bookmaker'],
                                    odds_type='opening',
                                    fetched_at=datetime.utcnow()
                                )
                                all_odds.append(odds_obj)
                                odds_count += 1
                        else:
                            print(f"  ⚠️  {match.home_team} vs {match.away_team}: Sin odds de totales")
                    else:
                        print(f"  ⚠️  {match.home_team} vs {match.away_team}: Sin odds disponibles")
            else:
                print(f"  ⚠️  Liga {league_id}: Sin odds por liga, intentando por fixture individual...")
                for match in league_matches:
                    match_external_id = await id_mapper.get_external_id(
                        entity_type=EntityType.MATCH,
                        source=DataSource.API_FOOTBALL,
                        internal_id=match.match_id
                    )
                    if not match_external_id:
                        continue
                    fb_resp = await api_client._make_request(
                        method="GET", endpoint="/odds",
                        params={"fixture": str(match_external_id)}
                    )
                    if fb_resp.success and fb_resp.data:
                        fb_list = fb_resp.data.get("response", [])
                        if fb_list and fb_list[0].get("bookmakers"):
                            totals_odds = OddsExtractor.extract_totals_odds(fb_list[0])
                            if totals_odds:
                                print(f"  ✓ {match.home_team} vs {match.away_team}: {len(totals_odds)} lineas (fallback)")
                                for odds in totals_odds:
                                    all_odds.append(OddsData(
                                        match_id=str(match.match_id),
                                        goal_line=odds['goal_line'],
                                        over_odds=odds['over_odds'],
                                        under_odds=odds['under_odds'],
                                        bookmaker=odds['bookmaker'],
                                        odds_type='opening',
                                        fetched_at=datetime.utcnow()
                                    ))
                                    odds_count += 1
                                continue
                    print(f"  ⚠️  {match.home_team} vs {match.away_team}: Sin odds disponibles")
        
        print(f"\n✓ Total odds obtenidas: {odds_count}\n")
        
        # Guardar odds en DB
        if all_odds:
            print(f"{'='*80}")
            print("GUARDANDO ODDS EN BASE DE DATOS")
            print(f"{'='*80}\n")
            
            async with db._get_session() as session:
                for odds in all_odds:
                    query = text("""
                        INSERT INTO odds_data (match_id, goal_line, over_odds, under_odds, 
                                              bookmaker, odds_type, fetched_at)
                        VALUES (:match_id, :goal_line, :over_odds, :under_odds, 
                               :bookmaker, :odds_type, :fetched_at)
                        ON CONFLICT (match_id, goal_line, odds_type) 
                        DO UPDATE SET 
                            over_odds = EXCLUDED.over_odds,
                            under_odds = EXCLUDED.under_odds,
                            bookmaker = EXCLUDED.bookmaker,
                            fetched_at = EXCLUDED.fetched_at
                    """)
                    
                    await session.execute(query, {
                        'match_id': odds.match_id,
                        'goal_line': odds.goal_line,
                        'over_odds': odds.over_odds,
                        'under_odds': odds.under_odds,
                        'bookmaker': odds.bookmaker,
                        'odds_type': odds.odds_type,
                        'fetched_at': odds.fetched_at
                    })
                
                await session.commit()
            
            print(f"✓ {len(all_odds)} odds guardadas\n")
        
        # PASO 3: CALCULAR xG Y SIMULAR CON MODELO REAL
        print(f"{'='*80}")
        print("CALCULANDO EXPECTED GOALS Y SIMULANDO PARTIDOS")
        print(f"{'='*80}\n")
        
        # Inicializar servicios del modelo xG
        from src.team_statistics_service import TeamStatisticsService
        from src.league_statistics_service import LeagueStatisticsService
        from src.domain.services.lambda_calculator import LambdaCalculator
        from src.prediction_models import LambdaConfig
        
        lambda_config = LambdaConfig()
        print(f"Inicializando servicios del modelo xG (LambdaCalculator v{lambda_config.model_version})...")
        team_stats_service = TeamStatisticsService(db)
        league_stats_service = LeagueStatisticsService(db)
        lambda_calculator = LambdaCalculator(lambda_config)
        
        xg_engine = ExpectedGoalsEngine(
            team_stats_service,
            league_stats_service,
            lambda_calculator=lambda_calculator,
        )
        print("✓ Servicios inicializados\n")
        
        margin_remover = MarginRemover()
        value_bets = []
        rejected_picks = []
        
        # Cargar calibradores Platt (si existen)
        from src.domain.services.platt_calibrator import CalibrationManager
        cal_manager = CalibrationManager.load()
        if cal_manager.calibrators:
            print(f"🎯 Calibradores cargados: {len(cal_manager.calibrators)} segmentos")
            for key, cal in cal_manager.calibrators.items():
                if cal.is_fitted:
                    print(f"   ✓ {key}: N={cal.params.n_samples}, Brier {cal.params.brier_raw:.4f}→{cal.params.brier_calibrated:.4f}")
            print()
        else:
            print("⚠️  Sin calibradores — usando probabilidades raw\n")
        
        # Agrupar odds por partido
        matches_odds = {}
        for odds in all_odds:
            if odds.match_id not in matches_odds:
                matches_odds[odds.match_id] = []
            matches_odds[odds.match_id].append(odds)
        
        for match in matches:
            match_id_str = str(match.match_id)
            if match_id_str not in matches_odds:
                continue
            
            # Preflight filter: only process matches that passed readiness checks
            if preflight_result.ready or preflight_result.blocked:
                if match_id_str not in preflight_ready_ids:
                    continue
            
            # Cargar contexto competitivo de la liga
            from src.domain.models.competitive_context import CompetitiveContext, get_rules_for_context
            match_context = None
            context_rules = get_rules_for_context(None)  # default: league
            async with db._get_session() as session:
                ctx_query = text("SELECT competition_type, team_type, importance FROM leagues WHERE id = :lid")
                ctx_result = await session.execute(ctx_query, {'lid': match.league_id})
                ctx_row = ctx_result.fetchone()
                if ctx_row and ctx_row[0]:
                    match_context = CompetitiveContext(ctx_row[1] or 'club', ctx_row[0], ctx_row[2] or 'high')
                    context_rules = get_rules_for_context(match_context)
            
            # Filtrar por contexto
            ctx_excluded = False
            if not context_rules.include_in_predictions:
                ctx_excluded = True
                ctx_label = match_context.competition_type if match_context else 'unknown'
                print(f"\n{match.home_team} vs {match.away_team} [{ctx_label}] (excluido, calculando para registro):")
            else:
                ctx_tag = f" [{match_context.competition_type}]" if match_context and match_context.competition_type != 'league' else ""
                print(f"\n{match.home_team} vs {match.away_team}:{ctx_tag}")
            
            try:
                # Obtener season de la liga
                async with db._get_session() as session:
                    league_query = text("SELECT season FROM leagues WHERE id = :league_id")
                    league_result = await session.execute(league_query, {'league_id': match.league_id})
                    league_row = league_result.fetchone()
                    season = league_row[0] if league_row else 2024
                
                # Calcular Expected Goals usando UUIDs
                request = MatchPredictionRequest(
                    match_id=match.match_id,
                    home_team=match.home_team,  # Mantener para display
                    away_team=match.away_team,  # Mantener para display
                    home_team_id=match.home_team_id,  # UUID para queries eficientes
                    away_team_id=match.away_team_id,  # UUID para queries eficientes
                    league_id=match.league_id,
                    reference_date=match.kickoff_time,
                    season=season
                )
                
                xg_result = await xg_engine.calculate_expected_goals(request)
                
                if xg_result.expected_home_goals is None or xg_result.expected_away_goals is None:
                    print(f"  ⚠️  No se pudo calcular xG (datos insuficientes)")
                    continue
                
                print(f"  xG: Home {xg_result.expected_home_goals:.2f}, Away {xg_result.expected_away_goals:.2f}")
                
                # Persistir lambdas en matches (columnas separadas, no sobrescribir home_xg/away_xg)
                async with db._get_session() as session:
                    await session.execute(text("""
                        UPDATE matches SET home_lambda = :hl, away_lambda = :al,
                        lambda_model_version = :ver,
                        lambda_season_weight = :sw, lambda_recent_weight = :rw
                        WHERE id = :mid
                    """), {
                        'hl': xg_result.expected_home_goals,
                        'al': xg_result.expected_away_goals,
                        'ver': getattr(xg_result, 'lambda_home_struct', None) and '1.0.0' or '1.0.0',
                        'sw': 0.70,
                        'rw': 0.30,
                        'mid': match.match_id
                    })
                    await session.commit()
                
                # Simular con Poisson bivariado (matriz de resultados)
                for odds in matches_odds[match_id_str]:
                    poisson = PoissonModel.calculate_over_under(
                        xg_result.expected_home_goals,
                        xg_result.expected_away_goals,
                        odds.goal_line,
                        rho=lambda_config.rho_dixon_coles,
                    )
                    model_prob_over = poisson.prob_over
                    model_prob_under = poisson.prob_under
                    
                    # Calibrar probabilidades
                    p_cal_over, cal_method_over = cal_manager.calibrate(model_prob_over, 'over', odds.goal_line)
                    p_cal_under, cal_method_under = cal_manager.calibrate(model_prob_under, 'under', odds.goal_line)
                    
                    market_prob_over, market_prob_under = margin_remover.remove_margin(
                        odds.over_odds, odds.under_odds
                    )
                    
                    # Edge y EV con probabilidades CALIBRADAS (sin penalty)
                    # El contexto actua como filtro de decision, no como corrector de probabilidad
                    edge_over = p_cal_over - market_prob_over
                    edge_under = p_cal_under - market_prob_under
                    ev_over = (p_cal_over * odds.over_odds - 1) * 5000.0
                    ev_under = (p_cal_under * odds.under_odds - 1) * 5000.0
                    
                    # Edge y EV raw (para auditoria)
                    edge_raw_over = model_prob_over - market_prob_over
                    edge_raw_under = model_prob_under - market_prob_under
                    ev_raw_over = (model_prob_over * odds.over_odds - 1) * 5000.0
                    ev_raw_under = (model_prob_under * odds.under_odds - 1) * 5000.0
                    
                    cal_tag = f" [cal:{cal_method_over}]" if cal_method_over != "raw" else ""
                    print(f"  GL{odds.goal_line}: Raw={model_prob_over:.1%}, Cal={p_cal_over:.1%}, Mercado={market_prob_over:.1%}{cal_tag}")
                    
                    # Detectar value bets (edge calibrado >= umbral del contexto)
                    min_edge = context_rules.min_edge_threshold
                    if edge_over >= min_edge and not ctx_excluded:
                        stake = 5000.0
                        value_bets.append({
                            'match': f"{match.home_team} vs {match.away_team}",
                            'goal_line': odds.goal_line,
                            'bet_type': 'OVER',
                            'odds': odds.over_odds,
                            'model_prob': p_cal_over,
                            'model_prob_raw': model_prob_over,
                            'model_prob_calibrated': p_cal_over,
                            'market_prob': market_prob_over,
                            'edge': edge_over,
                            'edge_raw': edge_raw_over,
                            'expected_value': ev_over,
                            'ev_raw': ev_raw_over,
                            'calibration_method': cal_method_over,
                            'stake': stake,
                            'xg_home': xg_result.expected_home_goals,
                            'xg_away': xg_result.expected_away_goals,
                            'bookmaker': odds.bookmaker,
                            'kickoff_time': match.kickoff_time,
                            'competition': match.competition,
                            'competition_type': match_context.competition_type if match_context else 'league',
                            'team_type': match_context.team_type if match_context else 'club',
                            'context_penalty': 1.0,
                            'min_edge_used': min_edge,
                        })
                        print(f"  ✓ GL{odds.goal_line} OVER @ {odds.over_odds} ({odds.bookmaker}): Edge {edge_over:.1%} (raw {edge_raw_over:.1%}) - VALUE BET")
                    elif edge_under >= min_edge and not ctx_excluded:
                        stake = 5000.0
                        value_bets.append({
                            'match': f"{match.home_team} vs {match.away_team}",
                            'goal_line': odds.goal_line,
                            'bet_type': 'UNDER',
                            'odds': odds.under_odds,
                            'model_prob': p_cal_under,
                            'model_prob_raw': model_prob_under,
                            'model_prob_calibrated': p_cal_under,
                            'market_prob': market_prob_under,
                            'edge': edge_under,
                            'edge_raw': edge_raw_under,
                            'expected_value': ev_under,
                            'ev_raw': ev_raw_under,
                            'calibration_method': cal_method_under,
                            'stake': stake,
                            'xg_home': xg_result.expected_home_goals,
                            'xg_away': xg_result.expected_away_goals,
                            'bookmaker': odds.bookmaker,
                            'kickoff_time': match.kickoff_time,
                            'competition': match.competition,
                            'competition_type': match_context.competition_type if match_context else 'league',
                            'team_type': match_context.team_type if match_context else 'club',
                            'context_penalty': 1.0,
                            'min_edge_used': min_edge,
                        })
                        print(f"  ✓ GL{odds.goal_line} UNDER @ {odds.under_odds} ({odds.bookmaker}): Edge {edge_under:.1%} (raw {edge_raw_under:.1%}) - VALUE BET")
                    else:
                        # Log rejected picks: edge insuficiente O contexto excluido
                        best_edge = max(edge_over, edge_under)
                        best_edge_raw = max(edge_raw_over, edge_raw_under)
                        if best_edge_raw >= 0.05 or ctx_excluded:
                            bt = 'over' if edge_over >= edge_under else 'under'
                            p_cal_best = p_cal_over if bt == 'over' else p_cal_under
                            e_cal = edge_over if bt == 'over' else edge_under
                            e_raw = edge_raw_over if bt == 'over' else edge_raw_under
                            o = odds.over_odds if bt == 'over' else odds.under_odds
                            if ctx_excluded:
                                reason = 'context_excluded'
                            else:
                                reason = 'edge_below_context_threshold'
                            rejected_picks.append({
                                'match_id': str(match.match_id),
                                'home_team': match.home_team,
                                'away_team': match.away_team,
                                'competition': match.competition,
                                'match_date': match.kickoff_time,
                                'goal_line': odds.goal_line,
                                'bet_type': bt,
                                'model_probability': round(p_cal_best, 4),
                                'edge_raw': round(e_raw, 4),
                                'edge_adjusted': round(e_cal, 4),
                                'opening_odds': o,
                                'rejection_reason': reason,
                                'competition_type': match_context.competition_type if match_context else 'league',
                                'team_type': match_context.team_type if match_context else 'club',
                                'context_penalty': 1.0,
                                'min_edge_threshold': min_edge,
                            })
                
            except Exception as e:
                print(f"  ✗ Error: {e}")
                continue
        
        # PASO 4: Mostrar resumen de value bets
        print(f"\n{'='*80}")
        print("RESUMEN DE VALUE BETS")
        print(f"{'='*80}\n")
        
        if not value_bets:
            print("❌ No se encontraron value bets con edge >= 10%")
        else:
            # SELECCIONAR SOLO EL MEJOR PICK POR PARTIDO
            from src.pick_selector import PickSelector
            
            print(f"✓ {len(value_bets)} value bets detectados en total")
            print(f"🎯 Seleccionando el mejor pick por partido (basado en valor esperado)...\n")
            
            # Seleccionar el mejor pick por partido
            value_bets = PickSelector.select_best_pick_per_match(value_bets)
            
            print(f"✓ {len(value_bets)} picks seleccionados (1 por partido)\n")
            
            value_bets_sorted = sorted(value_bets, key=lambda x: x['edge'], reverse=True)
            
            high_confidence = sorted([b for b in value_bets_sorted if b['edge'] >= 0.15], key=lambda x: x.get('kickoff_time') or datetime.max)
            medium_confidence = sorted([b for b in value_bets_sorted if 0.08 <= b['edge'] < 0.15], key=lambda x: x.get('kickoff_time') or datetime.max)
            
            print(f"✓ {len(value_bets)} value bets encontrados\n")
            
            if high_confidence:
                print(f"{'='*80}")
                print(f"🔥 ALTA CONFIANZA (Edge >= 15%) - {len(high_confidence)} picks")
                print(f"{'='*80}\n")
                
                for bet in high_confidence:
                    ev = bet.get('expected_value', 0)
                    kickoff_str = format_chile_time(bet['kickoff_time']) if bet.get('kickoff_time') else '??:??'
                    comp_str = bet.get('competition', '')
                    print(f"⭐ {bet['match']}")
                    print(f"   🕐 {kickoff_str} | 🏆 {comp_str}")
                    print(f"   xG: Home {bet['xg_home']:.2f}, Away {bet['xg_away']:.2f}")
                    print(f"   📊 Goal Line {bet['goal_line']} {bet['bet_type']} @ {bet['odds']} ({bet['bookmaker']})")
                    print(f"   Prob Raw: {bet.get('model_prob_raw', bet['model_prob']):.1%} → Cal: {bet['model_prob']:.1%} | Mercado: {bet['market_prob']:.1%}")
                    print(f"   🎯 Edge: {bet['edge']:.1%} (raw {bet.get('edge_raw', bet['edge']):.1%}) | 💰 Stake: {bet['stake']:,.0f} CLP | 📈 EV: {ev:+,.0f} CLP")
                    print()
            
            if medium_confidence:
                print(f"{'='*80}")
                print(f"✅ CONFIANZA MEDIA (Edge 8-15%) - {len(medium_confidence)} picks")
                print(f"{'='*80}\n")
                
                for bet in medium_confidence:
                    ev = bet.get('expected_value', 0)
                    kickoff_str = format_chile_time(bet['kickoff_time']) if bet.get('kickoff_time') else '??:??'
                    comp_str = bet.get('competition', '')
                    print(f"• {bet['match']}")
                    print(f"   🕐 {kickoff_str} | 🏆 {comp_str}")
                    print(f"   xG: Home {bet['xg_home']:.2f}, Away {bet['xg_away']:.2f}")
                    print(f"   📊 Goal Line {bet['goal_line']} {bet['bet_type']} @ {bet['odds']} ({bet['bookmaker']})")
                    print(f"   Prob Raw: {bet.get('model_prob_raw', bet['model_prob']):.1%} → Cal: {bet['model_prob']:.1%} | Mercado: {bet['market_prob']:.1%}")
                    print(f"   🎯 Edge: {bet['edge']:.1%} (raw {bet.get('edge_raw', bet['edge']):.1%}) | 💰 Stake: {bet['stake']:,.0f} CLP | 📈 EV: {ev:+,.0f} CLP")
                    print()
            
            total_stake = sum(b['stake'] for b in value_bets)
            print(f"{'='*80}")
            print(f"💵 TOTAL A APOSTAR: {total_stake:,.0f} CLP")
            print(f"{'='*80}\n")
            
            # PASO 5: GUARDAR PICKS EN BASE DE DATOS
            print(f"{'='*80}")
            print("GUARDANDO PICKS EN BASE DE DATOS")
            print(f"{'='*80}\n")
            
            # Determinar league_state para rutear picks
            from src.domain.models.sandbox_models import SandboxPickData
            from src.domain.models.league_lifecycle import LeagueState
            from src.domain.services.league_health_evaluator import route_pick
            from src.infrastructure.database.sandbox_repository import SandboxRepository
            
            sandbox_repo = SandboxRepository(db)
            
            # Build league_state map from canonical_leagues
            league_state_map = {}  # canonical_league_id → LeagueState
            try:
                async with db._get_session() as session:
                    r = await session.execute(text(
                        "SELECT id, league_state FROM canonical_leagues"
                    ))
                    for row in r.fetchall():
                        league_state_map[row[0]] = LeagueState(row[1]) if row[1] else LeagueState.ACTIVE
            except Exception:
                pass  # If fails, default to ACTIVE (production)
            
            production_count = 0
            sandbox_count = 0
            skipped_disabled = 0
            
            async with db._get_session() as session:
                for bet in value_bets:
                    match_info = next((m for m in matches if f"{m.home_team} vs {m.away_team}" == bet['match']), None)
                    
                    if not match_info:
                        continue
                    
                    # Get league_state for this match's canonical league
                    match_canonical_id = getattr(match_info, 'canonical_league_id', None)
                    state = league_state_map.get(match_canonical_id, LeagueState.ACTIVE)
                    target = route_pick(state)
                    
                    if target is None:
                        # DISABLED → skip
                        skipped_disabled += 1
                        print(f"⛔ {bet['match']} - liga disabled, skip")
                        continue
                    
                    if state == LeagueState.WATCHLIST:
                        print(f"⚠️  {bet['match']} - liga en watchlist")
                    
                    if target == "sandbox_picks":
                        match_date = match_info.kickoff_time.replace(tzinfo=None) if match_info.kickoff_time.tzinfo else match_info.kickoff_time
                        sandbox_pick = SandboxPickData(
                            match_id=match_info.match_id,
                            league_id=match_info.league_id,
                            home_team=match_info.home_team,
                            away_team=match_info.away_team,
                            match_date=match_date,
                            goal_line=bet['goal_line'],
                            bet_type=bet['bet_type'].lower(),
                            model_probability=bet['model_prob'],
                            market_odds=bet.get('odds'),
                            edge=bet.get('edge'),
                            pipeline_version='D-1.0',
                        )
                        await sandbox_repo.save_sandbox_pick(sandbox_pick)
                        sandbox_count += 1
                        print(f"🧪 {bet['match']} - GL{bet['goal_line']} {bet['bet_type']} guardado en sandbox")
                    else:
                        xg_total = bet['xg_home'] + bet['xg_away']
                        
                        query = text("""
                            INSERT INTO value_picks (
                                match_id, home_team, away_team, competition, match_date,
                                goal_line, bet_type, 
                                xg_home, xg_away, xg_total,
                                opening_odds, model_probability, market_probability,
                                edge, stake,
                                model_probability_raw, model_probability_calibrated,
                                edge_raw, edge_calibrated,
                                ev_raw, ev_calibrated,
                                calibration_method,
                                competition_type, team_type, context_penalty,
                                system_version
                            ) VALUES (
                                :match_id, :home_team, :away_team, :competition, :match_date,
                                :goal_line, :bet_type,
                                :xg_home, :xg_away, :xg_total,
                                :opening_odds, :model_probability, :market_probability,
                                :edge, :stake,
                                :model_probability_raw, :model_probability_calibrated,
                                :edge_raw, :edge_calibrated,
                                :ev_raw, :ev_calibrated,
                                :calibration_method,
                                :competition_type, :team_type, :context_penalty,
                                :system_version
                            )
                            ON CONFLICT (match_id, goal_line, bet_type) 
                            DO UPDATE SET
                                xg_home = EXCLUDED.xg_home,
                                xg_away = EXCLUDED.xg_away,
                                xg_total = EXCLUDED.xg_total,
                                opening_odds = EXCLUDED.opening_odds,
                                model_probability = EXCLUDED.model_probability,
                                market_probability = EXCLUDED.market_probability,
                                edge = EXCLUDED.edge,
                                stake = EXCLUDED.stake,
                                model_probability_raw = EXCLUDED.model_probability_raw,
                                model_probability_calibrated = EXCLUDED.model_probability_calibrated,
                                edge_raw = EXCLUDED.edge_raw,
                                edge_calibrated = EXCLUDED.edge_calibrated,
                                ev_raw = EXCLUDED.ev_raw,
                                ev_calibrated = EXCLUDED.ev_calibrated,
                                calibration_method = EXCLUDED.calibration_method,
                                competition_type = EXCLUDED.competition_type,
                                team_type = EXCLUDED.team_type,
                                context_penalty = EXCLUDED.context_penalty,
                                system_version = EXCLUDED.system_version,
                                updated_at = CURRENT_TIMESTAMP
                        """)
                        
                        await session.execute(query, {
                            'match_id': str(match_info.match_id),
                            'home_team': match_info.home_team,
                            'away_team': match_info.away_team,
                            'competition': match_info.competition,
                            'match_date': match_info.kickoff_time.replace(tzinfo=None) if match_info.kickoff_time.tzinfo else match_info.kickoff_time,
                            'goal_line': bet['goal_line'],
                            'bet_type': bet['bet_type'].lower(),
                            'xg_home': bet['xg_home'],
                            'xg_away': bet['xg_away'],
                            'xg_total': xg_total,
                            'opening_odds': bet['odds'],
                            'model_probability': bet['model_prob'],
                            'market_probability': bet['market_prob'],
                            'edge': bet['edge'],
                            'stake': bet['stake'],
                            'model_probability_raw': bet.get('model_prob_raw', bet['model_prob']),
                            'model_probability_calibrated': bet.get('model_prob_calibrated'),
                            'edge_raw': bet.get('edge_raw', bet['edge']),
                            'edge_calibrated': bet['edge'],
                            'ev_raw': bet.get('ev_raw', bet['expected_value']),
                            'ev_calibrated': bet['expected_value'],
                            'calibration_method': bet.get('calibration_method', 'raw'),
                            'competition_type': bet.get('competition_type', 'league'),
                            'team_type': bet.get('team_type', 'club'),
                            'context_penalty': bet.get('context_penalty', 1.0),
                            'system_version': 'D-1.0',
                        })
                        production_count += 1
                        print(f"✓ {bet['match']} - GL{bet['goal_line']} {bet['bet_type']} guardado")
                
                await session.commit()
            
            print(f"\n✓ {production_count} picks de producción guardados")
            if sandbox_count > 0:
                print(f"🧪 {sandbox_count} picks sandbox guardados en sandbox_picks")
            if skipped_disabled > 0:
                print(f"⛔ {skipped_disabled} picks omitidos (ligas disabled)")
        
        # Guardar picks rechazados para analisis
        if rejected_picks:
            async with db._get_session() as session:
                for rp in rejected_picks:
                    rp_date = rp['match_date']
                    if rp_date and hasattr(rp_date, 'tzinfo') and rp_date.tzinfo:
                        rp['match_date'] = rp_date.replace(tzinfo=None)
                    await session.execute(text("""
                        INSERT INTO rejected_picks (
                            match_id, home_team, away_team, competition, match_date,
                            goal_line, bet_type, model_probability,
                            edge_raw, edge_adjusted, opening_odds,
                            rejection_reason, competition_type, team_type,
                            context_penalty, min_edge_threshold
                        ) VALUES (
                            :match_id, :home_team, :away_team, :competition, :match_date,
                            :goal_line, :bet_type, :model_probability,
                            :edge_raw, :edge_adjusted, :opening_odds,
                            :rejection_reason, :competition_type, :team_type,
                            :context_penalty, :min_edge_threshold
                        )
                    """), rp)
                await session.commit()
            print(f"✓ {len(rejected_picks)} picks rechazados registrados para analisis")
        
        print(f"\n{'='*80}")
        print("WORKFLOW COMPLETADO")
        print(f"{'='*80}\n")
        
    finally:
        await api_client.close()
        await db.close()

if __name__ == "__main__":
    import sys
    
    print("\n[*] WORKFLOW CON ODDS AUTOMATICAS")
    print("Obtiene cuotas automaticamente desde API-Football\n")
    
    high_confidence = '--high-confidence' in sys.argv
    force_replace = '--force-replace' in sys.argv
    
    if high_confidence:
        print("[!] Modo Alta Confianza: Solo ligas con >=50 partidos historicos\n")
    
    if force_replace:
        print("[!] Modo Force Replace: Reemplazara picks existentes sin preguntar\n")
    
    # NOTA: En Windows con Python 3.9, puede aparecer un warning sobre "Event loop is closed"
    # al finalizar el programa. Este es un bug conocido de asyncio y es completamente inofensivo.
    # El warning ocurre en el destructor de objetos asyncio después de que el programa termina.
    # Solución: Actualizar a Python 3.10+ o ignorar el warning.
    
    try:
        asyncio.run(run_complete_workflow_with_auto_odds(
            high_confidence_only=high_confidence,
            force_replace=force_replace
        ))
    except KeyboardInterrupt:
        print("\n\n[!] Workflow interrumpido por el usuario")
        sys.exit(1)
