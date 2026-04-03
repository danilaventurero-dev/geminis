#!/usr/bin/env python3
"""
Sistema de actualización automática de resultados y profit/loss.

Este script:
1. Sincroniza resultados desde las APIs (API-Football y The Odds API)
2. Actualiza automáticamente el profit/loss de los picks
3. Muestra un resumen de las actualizaciones

Ejecutar manualmente o con un scheduler (cron/Task Scheduler).
"""

import asyncio
import os
import logging
import warnings
from datetime import date, datetime
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

# Suprimir logs de librerias y modulos internos
warnings.filterwarnings('ignore', message='.*Event loop is closed.*')
warnings.filterwarnings('ignore', category=ResourceWarning)
logging.basicConfig(level=logging.WARNING, format='%(message)s')
logging.getLogger('asyncio').setLevel(logging.WARNING)
logging.getLogger('sqlalchemy').setLevel(logging.WARNING)
logging.getLogger('urllib3').setLevel(logging.WARNING)
logging.getLogger('src.api_client').setLevel(logging.WARNING)
logging.getLogger('src.database_manager').setLevel(logging.WARNING)
logging.getLogger('src.team_statistics_service').setLevel(logging.WARNING)
logging.getLogger('src.league_statistics_service').setLevel(logging.WARNING)

import structlog
structlog.configure(
    wrapper_class=structlog.make_filtering_bound_logger(logging.WARNING),
)

def normalize_name(name: str) -> str:
    """Normalizar nombre a mayúsculas sin acentos."""
    import unicodedata
    # Remover acentos
    name = ''.join(
        c for c in unicodedata.normalize('NFD', name)
        if unicodedata.category(c) != 'Mn'
    )
    # Convertir a mayúsculas
    return name.upper()

async def sync_and_update():
    """Sincronizar resultados y actualizar picks automáticamente."""
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig, APIConfig
    from src.api_client import APIClient
    from src.infrastructure.database.external_id_mapping_repository import ExternalIdMappingRepository
    from src.domain.services.external_id_mapper import ExternalIdMapper, EntityType, DataSource
    from src.timezone_utils import get_chile_today, get_chile_day_range_utc
    
    db_config = DatabaseConfig(
        host=os.getenv('DB_HOST', 'localhost'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'sports_betting'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'root'),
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
    
    # Inicializar mapper para validar IDs externos
    mapper_repo = ExternalIdMappingRepository(db)
    id_mapper = ExternalIdMapper(mapper_repo)
    
    print(f"\n{'='*80}")
    print(f"SISTEMA DE ACTUALIZACIÓN AUTOMÁTICA - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*80}\n")
    
    # Usar fecha de Chile
    today_chile = get_chile_today()
    start_utc, end_utc = get_chile_day_range_utc(today_chile)
    
    # También buscar ayer para partidos que no se actualizaron
    from datetime import timedelta
    yesterday_chile = today_chile - timedelta(days=1)
    yesterday_start_utc, _ = get_chile_day_range_utc(yesterday_chile)
    
    print(f"Consultando resultados de {yesterday_chile} y {today_chile} (Chile)")
    print(f"Rango UTC: {yesterday_start_utc} a {end_utc}\n")
    
    # PASO 1: Sincronizar resultados desde API-Football
    print(f"{'='*80}")
    print("PASO 1: SINCRONIZANDO RESULTADOS DESDE API-FOOTBALL")
    print(f"{'='*80}\n")
    
    leagues_api_football = {
        'UEFA Champions League': 2,
        'UEFA Europa League': 3,
        'UEFA Europa Conference League': 848,
        'La Liga': 140,
        'Premier League': 39,
        'Bundesliga': 78,
        'Serie A': 135,
        'Ligue 1': 61,
        'Liga Argentina': 128,
        'Brasileirao': 71,
        # Competiciones internacionales de selecciones
        'WC Qualification South America': 34,
        'WC Qualification Europe': 32,
        'UEFA Nations League': 5,
        'Copa America': 9,
    }
    
    total_updated_api_football = 0
    
    for league_name, league_id in leagues_api_football.items():
        print(f"{league_name}...")
        
        try:
            # Determinar temporada segun la liga
            # Ligas europeas usan temporada 2025-2026 (season=2025)
            # Ligas sudamericanas usan temporada 2026 (season=2026)
            # Eliminatorias mundialistas usan 2026
            if league_id in [71, 128, 34]:  # Brasileirao, Liga Argentina, WC Qualifiers SA
                season = 2026
            elif league_id in [9, 32, 5]:  # Copa America, WC Qual Europe, Nations League
                season = 2024
            else:
                season = 2025
            
            response = await api.get_fixtures(
                league_id=league_id,
                season=season,
                from_date=str(yesterday_chile),
                to_date=str(today_chile)
            )
            
            if not response.success or not response.data:
                print(f"  [WAIT] Sin datos\n")
                continue
            
            fixtures = response.data.get('response', [])
            
            if not fixtures:
                print(f"  [WAIT] No hay partidos hoy\n")
                continue
            
            print(f"  [OK] {len(fixtures)} partidos encontrados")
            
            async with db._get_session() as session:
                for fixture in fixtures:
                    # VALIDAR TEMPORADA Y LIGA antes de procesar
                    fixture_season = fixture['league']['season']
                    fixture_league_id = fixture['league']['id']
                    
                    if fixture_season != season:
                        print(f"    [SKIP] Fixture {fixture['fixture']['id']} ignorado: temporada {fixture_season} != {season}")
                        continue
                    
                    if fixture_league_id != league_id:
                        print(f"    [SKIP] Fixture {fixture['fixture']['id']} ignorado: liga {fixture_league_id} != {league_id}")
                        continue
                    
                    home_team_api = fixture['teams']['home']['name']
                    away_team_api = fixture['teams']['away']['name']
                    status = fixture['fixture']['status']['short']
                    home_goals = fixture['goals']['home']
                    away_goals = fixture['goals']['away']
                    fixture_id = fixture['fixture']['id']
                    
                    # Verificar que el fixture_id existe en mappings
                    internal_match_id = await id_mapper.get_internal_id(
                        entity_type=EntityType.MATCH,
                        source=DataSource.API_FOOTBALL,
                        external_id=fixture_id
                    )
                    
                    if not internal_match_id:
                        # Si no existe mapeo, crear uno
                        # Buscar el partido por external_id en matches
                        check_query = text("SELECT id FROM matches WHERE external_id = :external_id")
                        check_result = await session.execute(check_query, {'external_id': fixture_id})
                        match_row = check_result.fetchone()
                        
                        if match_row:
                            internal_match_id = match_row[0]
                            # Crear mapeo
                            await id_mapper.create_mapping(
                                entity_type=EntityType.MATCH,
                                source=DataSource.API_FOOTBALL,
                                internal_id=internal_match_id,
                                external_id=fixture_id
                            )
                    
                    # Actualizar en la DB usando external_id
                    query = text("""
                        UPDATE matches
                        SET status = :status,
                            home_goals = :home_goals,
                            away_goals = :away_goals
                        WHERE external_id = :external_id
                    """)
                    
                    result = await session.execute(query, {
                        'status': status,
                        'home_goals': home_goals,
                        'away_goals': away_goals,
                        'external_id': fixture_id
                    })
                    
                    if result.rowcount > 0:
                        if status == 'FT' and home_goals is not None:
                            print(f"    [OK] {home_team_api} {home_goals}-{away_goals} {away_team_api} (FT)")
                            total_updated_api_football += 1
                        elif status in ('1H', '2H', 'HT'):
                            print(f"    [LIVE] {home_team_api} vs {away_team_api} ({status})")
                        else:
                            print(f"    [WAIT] {home_team_api} vs {away_team_api} ({status})")
                
                await session.commit()
            
            print()
            
        except Exception as e:
            print(f"  [ERROR] Error: {e}\n")
            continue
    
    print(f"[OK] API-Football: {total_updated_api_football} partidos finalizados actualizados\n")
    
    # PASO 2: Sincronizar resultados desde The Odds API (para ligas sudamericanas)
    print(f"{'='*80}")
    print("PASO 2: SINCRONIZANDO RESULTADOS DESDE THE ODDS API")
    print(f"{'='*80}\n")
    
    # PASO 2B: Capturar last_prematch_odds para picks que no las tengan
    print(f"{'='*80}")
    print("PASO 2B: CAPTURANDO ÚLTIMA CUOTA PRE-MATCH DE REFERENCIA")
    print(f"{'='*80}\n")
    
    async with db._get_session() as session:
        # Verificar que la columna existe
        col_check = await session.execute(text(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_name = 'value_picks' AND column_name = 'last_prematch_odds'"
        ))
        if not col_check.fetchone():
            await session.execute(text(
                "ALTER TABLE value_picks ADD COLUMN last_prematch_odds NUMERIC(6,2)"
            ))
            await session.commit()
            print("  ✓ Columna last_prematch_odds creada\n")
        
        # Buscar picks sin last_prematch_odds cuyo partido ya termino (FT)
        # Solo capturamos la cuota de cierre cuando el partido ya se jugo
        picks_query = await session.execute(text(
            "SELECT vp.pick_id, vp.home_team, vp.away_team, vp.goal_line, "
            "vp.bet_type, vp.opening_odds, "
            "mem.external_id as fixture_id "
            "FROM value_picks vp "
            "JOIN matches m ON vp.match_id = m.id "
            "JOIN match_external_mappings mem "
            "ON vp.match_id = mem.internal_match_id "
            "AND mem.source = 'api_football' "
            "WHERE vp.last_prematch_odds IS NULL "
            "AND m.status = 'FT' "
            "ORDER BY vp.match_date DESC"
        ))
        odds_picks = picks_query.fetchall()
        
        if not odds_picks:
            print("[OK] Todos los picks ya tienen last_prematch_odds\n")
        else:
            # Group by fixture_id
            fixture_groups = {}
            for pick in odds_picks:
                fid = str(pick[6])
                if fid not in fixture_groups:
                    fixture_groups[fid] = []
                fixture_groups[fid].append(pick)
            
            print(f"Consultando odds para {len(fixture_groups)} fixtures ({len(odds_picks)} picks)...\n")
            
            odds_updated = 0
            odds_skipped = 0
            
            for fixture_id, fixture_picks in fixture_groups.items():
                sample = fixture_picks[0]
                try:
                    response = await api._make_request(
                        method="GET",
                        endpoint="/odds",
                        params={"fixture": fixture_id},
                    )
                    
                    if not response.success or not response.data:
                        odds_skipped += len(fixture_picks)
                        continue
                    
                    resp_list = response.data.get("response", [])
                    if not resp_list:
                        odds_skipped += len(fixture_picks)
                        continue
                    
                    bookmakers = resp_list[0].get("bookmakers", [])
                    
                    for pick in fixture_picks:
                        pick_id = pick[0]
                        goal_line = float(pick[3])
                        bet_type = pick[4]
                        target_prefix = "Over" if bet_type.lower() == "over" else "Under"
                        target_line = str(goal_line)
                        
                        found_odds = None
                        # Prefer Bet365
                        sorted_bms = sorted(bookmakers, key=lambda b: 0 if b.get("name", "").lower() == "bet365" else 1)
                        for bm in sorted_bms:
                            for bet in bm.get("bets", []):
                                if "over/under" not in bet.get("name", "").lower():
                                    continue
                                for val in bet.get("values", []):
                                    val_str = str(val.get("value", ""))
                                    if val_str.startswith(target_prefix) and target_line in val_str:
                                        try:
                                            found_odds = float(val.get("odd"))
                                        except (ValueError, TypeError):
                                            pass
                                        break
                                if found_odds:
                                    break
                            if found_odds:
                                break
                        
                        if found_odds:
                            await session.execute(text(
                                "UPDATE value_picks SET last_prematch_odds = :odds, "
                                "updated_at = CURRENT_TIMESTAMP WHERE pick_id = :pick_id"
                            ), {"odds": found_odds, "pick_id": pick_id})
                            diff = found_odds - float(pick[5])
                            arrow = "↑" if diff > 0.005 else "↓" if diff < -0.005 else "="
                            print(f"  {pick[1]} vs {pick[2]} GL{goal_line} {bet_type}: {float(pick[5]):.2f} → {found_odds:.2f} ({arrow})")
                            odds_updated += 1
                        else:
                            odds_skipped += 1
                    
                except Exception as e:
                    odds_skipped += len(fixture_picks)
            
            await session.commit()
            print(f"\n[OK] Last prematch odds: {odds_updated} actualizados, {odds_skipped} sin datos\n")
    
    # PASO 3: Actualizar profit/loss de picks
    print(f"{'='*80}")
    print("PASO 3: ACTUALIZANDO PROFIT/LOSS DE PICKS")
    print(f"{'='*80}\n")
    
    async with db._get_session() as session:
        # Obtener picks sin resultado cuyo partido ya terminó
        query = text("""
            SELECT 
                vp.pick_id,
                vp.match_id,
                vp.home_team,
                vp.away_team,
                vp.goal_line,
                vp.bet_type,
                vp.opening_odds,
                vp.closing_odds,
                vp.stake,
                m.home_goals,
                m.away_goals,
                m.status
            FROM value_picks vp
            JOIN matches m ON vp.match_id = m.id
            WHERE vp.result IS NULL
            AND m.status = 'FT'
            ORDER BY vp.match_date
        """)
        
        result = await session.execute(query)
        picks = result.fetchall()
        
        if not picks:
            print("[WAIT] No hay picks listos para actualizar\n")
            
            # Mostrar picks pendientes
            pending_query = text("""
                SELECT 
                    vp.home_team,
                    vp.away_team,
                    vp.goal_line,
                    vp.bet_type,
                    m.status,
                    vp.match_date
                FROM value_picks vp
                JOIN matches m ON vp.match_id = m.id
                WHERE vp.result IS NULL
                ORDER BY vp.match_date
            """)
            
            result = await session.execute(pending_query)
            pending = result.fetchall()
            
            if pending:
                print("Picks pendientes:")
                for p in pending:
                    status_emoji = "[WAIT]" if p[4] in ('NS', 'TBD') else "[LIVE]"
                    print(f"  {status_emoji} {p[0]} vs {p[1]} - GL{p[2]} {p[3].upper()} - Status: {p[4]} - {p[5].strftime('%H:%M')}")
                print()
        else:
            print(f"[OK] {len(picks)} picks listos para actualizar\n")
            
            for pick in picks:
                pick_id = pick[0]
                home_team = pick[2]
                away_team = pick[3]
                goal_line = float(pick[4])
                bet_type = pick[5]
                opening_odds = float(pick[6])
                closing_odds = float(pick[7]) if pick[7] else opening_odds
                stake = float(pick[8])
                home_score = pick[9]
                away_score = pick[10]
                
                total_goals = home_score + away_score
                
                print(f"Pick #{pick_id}: {home_team} vs {away_team}")
                print(f"  Resultado: {home_score}-{away_score} (Total: {total_goals} goles)")
                print(f"  Apuesta: GL{goal_line} {bet_type.upper()} @ {opening_odds}")
                print(f"  Stake: {stake:,.0f} CLP")
                
                # Determinar si ganó o perdió
                if bet_type == 'over':
                    won = total_goals > goal_line
                elif bet_type == 'under':
                    won = total_goals < goal_line
                else:
                    print(f"  [ERROR] Tipo de apuesta desconocido: {bet_type}\n")
                    continue
                
                # Si el total es exactamente la línea, es void (push)
                if total_goals == goal_line:
                    result_str = 'void'
                    profit_loss = 0.0
                else:
                    result_str = 'won' if won else 'lost'
                    if won:
                        profit_loss = stake * (closing_odds - 1)
                    else:
                        profit_loss = -stake
                
                # Calcular CLV
                clv = (closing_odds - opening_odds) / opening_odds if closing_odds else 0.0
                
                result_emoji = "[WIN]" if won else "[LOSS]" if result_str == 'lost' else "[VOID]"
                print(f"  {result_emoji} Resultado: {result_str.upper()}")
                print(f"  [MONEY] Profit/Loss: {profit_loss:+,.0f} CLP")
                if clv != 0:
                    print(f"  [STATS] CLV: {clv:+.1%}")
                
                # Actualizar en base de datos
                update_query = text("""
                    UPDATE value_picks
                    SET 
                        actual_goals = :actual_goals,
                        result = :result,
                        profit_loss = :profit_loss,
                        clv = :clv,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE pick_id = :pick_id
                """)
                
                await session.execute(update_query, {
                    'actual_goals': total_goals,
                    'result': result_str,
                    'profit_loss': profit_loss,
                    'clv': clv,
                    'pick_id': pick_id
                })
                
                print(f"  [OK] Actualizado\n")
            
            await session.commit()
            
            # Calcular resumen
            won_count = sum(1 for p in picks if (p[5] == 'over' and p[9] + p[10] > p[4]) or (p[5] == 'under' and p[9] + p[10] < p[4]))
            void_count = sum(1 for p in picks if p[9] + p[10] == p[4])
            lost_count = len(picks) - won_count - void_count
            
            total_profit = 0.0
            for p in picks:
                total_goals = p[9] + p[10]
                if total_goals == float(p[4]):
                    continue
                won = (p[5] == 'over' and total_goals > float(p[4])) or (p[5] == 'under' and total_goals < float(p[4]))
                if won:
                    closing_odds = float(p[7]) if p[7] else float(p[6])
                    total_profit += float(p[8]) * (closing_odds - 1)
                else:
                    total_profit -= float(p[8])
            
            print(f"{'='*80}")
            print(f"RESUMEN DE PICKS ACTUALIZADOS")
            print(f"{'='*80}")
            print(f"Total: {len(picks)} picks")
            print(f"[WIN] Ganados: {won_count}")
            print(f"[LOSS] Perdidos: {lost_count}")
            if void_count > 0:
                print(f"[VOID] Void: {void_count}")
            print(f"[MONEY] Profit total: {total_profit:+,.0f} CLP")
            print(f"{'='*80}\n")
    
    await db.close()
    
    # PASO 4: Ingreso manual para picks pendientes que ya pasaron
    print(f"{'='*80}")
    print("PASO 4: VERIFICAR PICKS PENDIENTES QUE YA PASARON")
    print(f"{'='*80}\n")
    
    # Reinicializar DB para el paso manual
    db = DatabaseManager(db_config)
    await db.initialize()
    
    from src.timezone_utils import get_chile_now, chile_to_utc, format_chile_datetime
    
    now_chile = get_chile_now()
    now_utc = chile_to_utc(now_chile)
    
    async with db._get_session() as session:
        # Buscar picks pendientes que ya pasaron
        query = text("""
            SELECT 
                vp.pick_id,
                vp.match_id,
                vp.home_team,
                vp.away_team,
                vp.competition,
                vp.match_date,
                vp.goal_line,
                vp.bet_type,
                vp.opening_odds,
                vp.closing_odds,
                vp.stake,
                m.status,
                m.home_goals,
                m.away_goals
            FROM value_picks vp
            JOIN matches m ON vp.match_id = m.id
            WHERE vp.result IS NULL
            AND vp.match_date < :now_utc
            ORDER BY vp.match_date
        """)
        
        result = await session.execute(query, {'now_utc': now_utc})
        pending_picks = result.fetchall()
        
        if not pending_picks:
            print("[OK] No hay picks pendientes que ya pasaron\n")
        else:
            print(f"[WARN]  Encontrados {len(pending_picks)} picks pendientes que ya pasaron")
            print("Las APIs no tienen los resultados. Ingreso manual requerido.\n")
            
            for pick in pending_picks:
                pick_id = pick[0]
                match_id = pick[1]
                home_team = pick[2]
                away_team = pick[3]
                competition = pick[4]
                match_date = pick[5]
                goal_line = float(pick[6])
                bet_type = pick[7]
                opening_odds = float(pick[8])
                closing_odds = float(pick[9]) if pick[9] else opening_odds
                stake = float(pick[10])
                match_status = pick[11]
                home_goals = pick[12]
                away_goals = pick[13]
                
                fecha_chile = format_chile_datetime(match_date)
                
                print(f"{'='*80}")
                print(f"Pick #{pick_id}")
                print(f"{'='*80}")
                print(f"{competition}")
                print(f"{home_team} vs {away_team}")
                print(f"Fecha: {fecha_chile}")
                print(f"Apuesta: GL{goal_line} {bet_type.upper()} @ {opening_odds}")
                print(f"Stake: {stake:,.0f} CLP")
                print(f"Status del partido: {match_status}")
                
                # Si el partido tiene resultado en la DB, usarlo
                if match_status == 'FT' and home_goals is not None and away_goals is not None:
                    print(f"\n[OK] Resultado en DB: {home_goals}-{away_goals}")
                    total_goals = home_goals + away_goals
                else:
                    # Pedir resultado manual
                    print(f"\n[WARN]  No hay resultado en la base de datos")
                    print(f"Por favor ingresa el resultado:\n")
                    
                    while True:
                        try:
                            home_input = input(f"Goles {home_team}: ").strip()
                            home_goals = int(home_input)
                            if home_goals >= 0:
                                break
                            print("Los goles deben ser >= 0")
                        except ValueError:
                            print(f"Error: '{home_input}' no es válido")
                    
                    while True:
                        try:
                            away_input = input(f"Goles {away_team}: ").strip()
                            away_goals = int(away_input)
                            if away_goals >= 0:
                                break
                            print("Los goles deben ser >= 0")
                        except ValueError:
                            print(f"Error: '{away_input}' no es válido")
                    
                    total_goals = home_goals + away_goals
                    
                    # Actualizar partido en DB
                    await session.execute(text("""
                        UPDATE matches
                        SET status = 'FT',
                            home_goals = :home_goals,
                            away_goals = :away_goals,
                            updated_at = CURRENT_TIMESTAMP
                        WHERE id = :match_id
                    """), {
                        'home_goals': home_goals,
                        'away_goals': away_goals,
                        'match_id': str(match_id)
                    })
                
                print(f"\nResultado: {home_goals}-{away_goals} (Total: {total_goals} goles)")
                
                # Determinar si ganó o perdió
                if bet_type == 'over':
                    won = total_goals > goal_line
                elif bet_type == 'under':
                    won = total_goals < goal_line
                else:
                    print(f"[ERROR] Tipo de apuesta desconocido: {bet_type}\n")
                    continue
                
                # Si el total es exactamente la línea, es void (push)
                if total_goals == goal_line:
                    result_str = 'void'
                    profit_loss = 0.0
                else:
                    result_str = 'won' if won else 'lost'
                    if won:
                        profit_loss = stake * (closing_odds - 1)
                    else:
                        profit_loss = -stake
                
                # Calcular CLV
                clv = (closing_odds - opening_odds) / opening_odds if closing_odds else 0.0
                
                result_emoji = "[WIN]" if won else "[LOSS]" if result_str == 'lost' else "[VOID]"
                print(f"{result_emoji} Resultado: {result_str.upper()}")
                print(f"[MONEY] Profit/Loss: {profit_loss:+,.0f} CLP")
                if clv != 0:
                    print(f"[STATS] CLV: {clv:+.1%}")
                
                # Actualizar pick en base de datos
                await session.execute(text("""
                    UPDATE value_picks
                    SET 
                        actual_goals = :actual_goals,
                        result = :result,
                        profit_loss = :profit_loss,
                        clv = :clv,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE pick_id = :pick_id
                """), {
                    'actual_goals': total_goals,
                    'result': result_str,
                    'profit_loss': profit_loss,
                    'clv': clv,
                    'pick_id': pick_id
                })
                
                print(f"[OK] Actualizado\n")
            
            await session.commit()
            
            print(f"{'='*80}")
            print(f"[OK] {len(pending_picks)} picks actualizados manualmente")
            print(f"{'='*80}\n")
    
    await db.close()
    
    # PASO 5: Auto-retrain de calibradores si hay suficientes picks nuevos
    print(f"{'='*80}")
    print("PASO 5: VERIFICANDO REENTRENAMIENTO DE CALIBRADORES")
    print(f"{'='*80}\n")
    
    RETRAIN_THRESHOLD = 30  # Reentrenar cada 30 picks resueltos nuevos
    MIN_SAMPLES_SPECIFIC = 50
    MIN_SAMPLES_GLOBAL = 30
    
    from src.domain.services.platt_calibrator import CalibrationManager
    
    cal_manager = CalibrationManager.load()
    picks_at_training = cal_manager.resolved_picks_at_training
    
    # Contar picks resueltos actuales en DB
    db_retrain = DatabaseManager(db_config)
    await db_retrain.initialize()
    
    async with db_retrain._get_session() as session:
        r = await session.execute(text(
            "SELECT COUNT(*) FROM value_picks "
            "WHERE result IN ('won', 'lost') AND model_probability IS NOT NULL"
        ))
        current_resolved = r.scalar()
    
    new_picks = current_resolved - picks_at_training
    print(f"  Picks resueltos al entrenar: {picks_at_training}")
    print(f"  Picks resueltos ahora: {current_resolved}")
    print(f"  Picks nuevos desde ultimo entrenamiento: {new_picks}")
    print(f"  Umbral para reentrenar: {RETRAIN_THRESHOLD}\n")
    
    if new_picks >= RETRAIN_THRESHOLD:
        print(f"  Umbral alcanzado! Reentrenando calibradores...\n")
        
        import numpy as np
        
        async with db_retrain._get_session() as session:
            result = await session.execute(text("""
                SELECT bet_type, goal_line, model_probability, result
                FROM value_picks
                WHERE result IN ('won', 'lost')
                AND model_probability IS NOT NULL
                ORDER BY match_date
            """))
            rows = result.fetchall()
        
        records = []
        for row in rows:
            records.append({
                "bet_type": row[0],
                "goal_line": float(row[1]),
                "p_raw": float(row[2]),
                "result": 1 if row[3] == "won" else 0,
            })
        
        new_mgr = CalibrationManager()
        new_mgr.train_from_dataset(
            records,
            min_samples_specific=MIN_SAMPLES_SPECIFIC,
            min_samples_global=MIN_SAMPLES_GLOBAL,
        )
        
        path = new_mgr.save()
        print(new_mgr.summary())
        print(f"\n  [OK] Calibradores reentrenados y guardados en {path}")
        print(f"  Proximo reentrenamiento en ~{RETRAIN_THRESHOLD} picks resueltos\n")
    else:
        remaining = RETRAIN_THRESHOLD - new_picks
        print(f"  [OK] Faltan {remaining} picks para el proximo reentrenamiento\n")
    
    await db_retrain.close()
    
    # Resumen final
    total_matches_updated = total_updated_api_football
    
    # PASO 6: EVALUACIÓN AUTOMÁTICA DE SALUD DE LIGAS
    print(f"{'='*80}")
    print("PASO 6: EVALUACIÓN DE SALUD DE LIGAS")
    print(f"{'='*80}\n")
    
    try:
        from src.infrastructure.database.league_health_repository import LeagueHealthRepositoryImpl
        from src.application.league_lifecycle.evaluate_leagues_use_case import EvaluateLeaguesUseCase
        
        db_eval = DatabaseManager(db_config)
        await db_eval.initialize()
        
        health_repo = LeagueHealthRepositoryImpl(db_eval)
        evaluator = EvaluateLeaguesUseCase(health_repo, db_eval)
        transitions = await evaluator.execute("scheduled")
        
        if transitions:
            print(f"  {len(transitions)} transición(es) de estado:\n")
            for t in transitions:
                print(f"    {t.display_name}: {t.old_state.value} → {t.new_state.value}")
                print(f"      {t.reason}\n")
        else:
            print("  ✅ Todas las ligas mantienen su estado actual\n")
        
        await db_eval.close()
    except Exception as e:
        print(f"  ⚠️  Error en evaluación de ligas: {e}\n")
    
    print(f"{'='*80}")
    print("RESUMEN DE ACTUALIZACIÓN AUTOMÁTICA")
    print(f"{'='*80}")
    print(f"Partidos actualizados: {total_matches_updated}")
    print(f"  - API-Football: {total_updated_api_football}")
    print(f"Picks actualizados: {len(picks) if picks else 0}")
    print(f"{'='*80}\n")

if __name__ == "__main__":
    asyncio.run(sync_and_update())
