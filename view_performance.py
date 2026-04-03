#!/usr/bin/env python3
"""
Vista de performance extendida con analisis por contexto competitivo.

Secciones:
1. Performance general
2. Performance por competicion
3. Performance por contexto competitivo (team_type + competition_type)
4. Performance por buckets de edge
5. Performance por buckets de probabilidad
6. Performance por penalty aplicado
7. Performance por goal line
8. Distribucion de picks
9. Comparativa pre-contexto vs post-contexto
10. Ultimos 10 picks
"""

import asyncio
import os
import logging
import warnings
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

load_dotenv()

# Suprimir logs
warnings.filterwarnings('ignore', message='.*Event loop is closed.*')
logging.basicConfig(level=logging.WARNING, format='%(message)s')
logging.getLogger('asyncio').setLevel(logging.WARNING)
logging.getLogger('sqlalchemy').setLevel(logging.WARNING)
logging.getLogger('src.database_manager').setLevel(logging.WARNING)

import structlog
structlog.configure(
    wrapper_class=structlog.make_filtering_bound_logger(logging.WARNING),
)


def _pct(n, total):
    """Helper: porcentaje seguro."""
    return round(100.0 * n / total, 1) if total else 0.0


async def view_performance():
    """Ver metricas de performance detalladas."""
    db_config = DatabaseConfig(
        host=os.getenv('DB_HOST', 'localhost'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'sports_betting'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'root'),
        min_pool_size=1, max_pool_size=5,
    )
    db = DatabaseManager(db_config)

    try:
        await db.initialize()
        async with db._get_session() as session:

            # ============================================================
            # 1. PERFORMANCE GENERAL
            # ============================================================
            print(f"\n{'='*80}")
            print("1. PERFORMANCE GENERAL")
            print(f"{'='*80}\n")

            query = text("SELECT * FROM picks_performance")
            result = await session.execute(query)
            perf = result.fetchone()

            if not perf or perf[0] == 0:
                print("No hay picks con resultados aun\n")
            else:
                print(f"Total picks: {perf[0]}")
                print(f"Ganados: {perf[1]} | Perdidos: {perf[2]} | Void: {perf[3]}")
                print(f"Hit rate: {perf[4]}%")
                print(f"Total apostado: {perf[5]:,.0f} CLP")
                print(f"Profit total: {perf[6]:+,.0f} CLP")
                print(f"ROI: {perf[7]}%")
                print(f"Profit promedio por apuesta: {perf[8]:+,.0f} CLP")
                print(f"CLV promedio: {perf[9]}%")
                print(f"Edge promedio: {perf[10]}%")
                print()

            # ============================================================
            # 2. PERFORMANCE POR COMPETICION
            # ============================================================
            print(f"{'='*80}")
            print("2. PERFORMANCE POR COMPETICION")
            print(f"{'='*80}\n")

            query = text("SELECT * FROM picks_performance_by_competition")
            result = await session.execute(query)
            comps = result.fetchall()

            if not comps:
                print("No hay datos por competicion aun\n")
            else:
                for comp in comps:
                    print(f"{comp[0]}:")
                    print(f"  Picks: {comp[1]} | Ganados: {comp[2]} | Hit rate: {comp[3]}%")
                    print(f"  Apostado: {comp[4]:,.0f} CLP | Profit: {comp[5]:+,.0f} CLP | ROI: {comp[6]}%")
                    print()

            # ============================================================
            # 3. PERFORMANCE POR CONTEXTO COMPETITIVO
            # ============================================================
            print(f"{'='*80}")
            print("3. PERFORMANCE POR CONTEXTO COMPETITIVO")
            print(f"{'='*80}\n")

            # 3A. Por team_type
            print("--- Por tipo de equipo ---\n")
            r = await session.execute(text("""
                SELECT COALESCE(team_type, 'club') as tt,
                    COUNT(*) as total,
                    SUM(CASE WHEN result='won' THEN 1 ELSE 0 END) as won,
                    SUM(CASE WHEN result='lost' THEN 1 ELSE 0 END) as lost,
                    ROUND(100.0 * SUM(CASE WHEN result='won' THEN 1 ELSE 0 END) /
                        NULLIF(SUM(CASE WHEN result IN ('won','lost') THEN 1 ELSE 0 END), 0), 1) as hit_rate,
                    SUM(stake) as staked,
                    SUM(COALESCE(profit_loss,0)) as profit,
                    ROUND(100.0 * SUM(COALESCE(profit_loss,0)) / NULLIF(SUM(stake),0), 2) as roi,
                    ROUND(AVG(CASE WHEN result IN ('won','lost') THEN edge END)*100, 1) as avg_edge
                FROM value_picks WHERE result IS NOT NULL
                GROUP BY 1 ORDER BY total DESC
            """))
            for row in r.fetchall():
                tt, total, won, lost, hr, staked, profit, roi, avg_edge = row
                print(f"  {tt}: {total} picks | W:{won} L:{lost} | HR:{hr or 0}% | Profit:{profit:+,.0f} | ROI:{roi or 0}% | Edge:{avg_edge or 0}%")
            print()

            # 3B. Por competition_type
            print("--- Por tipo de competicion ---\n")
            r = await session.execute(text("""
                SELECT COALESCE(competition_type, 'league') as ct,
                    COALESCE(team_type, 'club') as tt,
                    COUNT(*) as total,
                    SUM(CASE WHEN result='won' THEN 1 ELSE 0 END) as won,
                    SUM(CASE WHEN result='lost' THEN 1 ELSE 0 END) as lost,
                    ROUND(100.0 * SUM(CASE WHEN result='won' THEN 1 ELSE 0 END) /
                        NULLIF(SUM(CASE WHEN result IN ('won','lost') THEN 1 ELSE 0 END), 0), 1) as hit_rate,
                    SUM(stake) as staked,
                    SUM(COALESCE(profit_loss,0)) as profit,
                    ROUND(100.0 * SUM(COALESCE(profit_loss,0)) / NULLIF(SUM(stake),0), 2) as roi,
                    ROUND(AVG(CASE WHEN result IN ('won','lost') THEN edge END)*100, 1) as avg_edge,
                    COUNT(CASE WHEN result IS NULL THEN 1 END) as pending
                FROM value_picks
                GROUP BY 1, 2 ORDER BY total DESC
            """))
            for row in r.fetchall():
                ct, tt, total, won, lost, hr, staked, profit, roi, avg_edge, pending = row
                resolved = won + lost
                pend_str = f" +{pending} pend" if pending else ""
                print(f"  {ct} ({tt}): {resolved} resueltos{pend_str} | W:{won} L:{lost} | HR:{hr or 0}% | Profit:{profit:+,.0f} | ROI:{roi or 0}% | Edge:{avg_edge or 0}%")
            print()

            # ============================================================
            # 4. PERFORMANCE POR BUCKETS DE EDGE
            # ============================================================
            print(f"{'='*80}")
            print("4. PERFORMANCE POR BUCKETS DE EDGE")
            print(f"{'='*80}\n")

            r = await session.execute(text("""
                SELECT
                    CASE
                        WHEN edge < 0.05 THEN '00-05%'
                        WHEN edge < 0.10 THEN '05-10%'
                        WHEN edge < 0.15 THEN '10-15%'
                        WHEN edge < 0.20 THEN '15-20%'
                        ELSE '20%+'
                    END as bucket,
                    COUNT(*) as total,
                    SUM(CASE WHEN result='won' THEN 1 ELSE 0 END) as won,
                    SUM(CASE WHEN result='lost' THEN 1 ELSE 0 END) as lost,
                    ROUND(100.0 * SUM(CASE WHEN result='won' THEN 1 ELSE 0 END) /
                        NULLIF(SUM(CASE WHEN result IN ('won','lost') THEN 1 ELSE 0 END), 0), 1) as hit_rate,
                    SUM(stake) as staked,
                    SUM(COALESCE(profit_loss,0)) as profit,
                    ROUND(100.0 * SUM(COALESCE(profit_loss,0)) / NULLIF(SUM(stake),0), 2) as roi,
                    ROUND(AVG(edge)*100, 1) as avg_edge
                FROM value_picks WHERE result IS NOT NULL
                GROUP BY 1 ORDER BY 1
            """))
            rows = r.fetchall()
            if not rows:
                print("No hay datos\n")
            else:
                print(f"  {'Bucket':<10} {'Picks':>6} {'W':>4} {'L':>4} {'HR%':>6} {'Profit':>12} {'ROI%':>7} {'AvgEdge':>8}")
                print(f"  {'-'*60}")
                for row in rows:
                    bucket, total, won, lost, hr, staked, profit, roi, avg_edge = row
                    print(f"  {bucket:<10} {total:>6} {won:>4} {lost:>4} {hr or 0:>5.1f}% {profit:>+11,.0f} {roi or 0:>6.1f}% {avg_edge or 0:>7.1f}%")
                print()

            # ============================================================
            # 5. PERFORMANCE POR BUCKETS DE PROBABILIDAD
            # ============================================================
            print(f"{'='*80}")
            print("5. PERFORMANCE POR BUCKETS DE PROBABILIDAD (p ajustada)")
            print(f"{'='*80}\n")

            r = await session.execute(text("""
                SELECT
                    CASE
                        WHEN model_probability < 0.50 THEN '<50%'
                        WHEN model_probability < 0.60 THEN '50-60%'
                        WHEN model_probability < 0.70 THEN '60-70%'
                        WHEN model_probability < 0.80 THEN '70-80%'
                        ELSE '80%+'
                    END as bucket,
                    COUNT(*) as total,
                    SUM(CASE WHEN result='won' THEN 1 ELSE 0 END) as won,
                    SUM(CASE WHEN result='lost' THEN 1 ELSE 0 END) as lost,
                    ROUND(100.0 * SUM(CASE WHEN result='won' THEN 1 ELSE 0 END) /
                        NULLIF(SUM(CASE WHEN result IN ('won','lost') THEN 1 ELSE 0 END), 0), 1) as hit_rate,
                    ROUND(AVG(model_probability)*100, 1) as avg_prob,
                    SUM(COALESCE(profit_loss,0)) as profit,
                    ROUND(100.0 * SUM(COALESCE(profit_loss,0)) / NULLIF(SUM(stake),0), 2) as roi
                FROM value_picks WHERE result IS NOT NULL
                GROUP BY 1 ORDER BY 1
            """))
            rows = r.fetchall()
            if not rows:
                print("No hay datos\n")
            else:
                print(f"  {'Bucket':<10} {'Picks':>6} {'W':>4} {'L':>4} {'HR%':>6} {'AvgProb':>8} {'Profit':>12} {'ROI%':>7}")
                print(f"  {'-'*60}")
                for row in rows:
                    bucket, total, won, lost, hr, avg_prob, profit, roi = row
                    print(f"  {bucket:<10} {total:>6} {won:>4} {lost:>4} {hr or 0:>5.1f}% {avg_prob or 0:>7.1f}% {profit:>+11,.0f} {roi or 0:>6.1f}%")
                print()

            # ============================================================
            # 6. PERFORMANCE POR PENALTY APLICADO
            # ============================================================
            print(f"{'='*80}")
            print("6. PERFORMANCE POR CONFIDENCE PENALTY")
            print(f"{'='*80}\n")

            r = await session.execute(text("""
                SELECT
                    CASE
                        WHEN COALESCE(context_penalty, 1.0) >= 1.0 THEN 'Sin penalty (1.00)'
                        WHEN context_penalty >= 0.95 THEN 'Leve (0.95-0.99)'
                        WHEN context_penalty >= 0.90 THEN 'Moderado (0.90-0.94)'
                        ELSE 'Alto (<0.90)'
                    END as grupo,
                    ROUND(AVG(COALESCE(context_penalty, 1.0)), 3) as avg_penalty,
                    COUNT(*) as total,
                    SUM(CASE WHEN result='won' THEN 1 ELSE 0 END) as won,
                    SUM(CASE WHEN result='lost' THEN 1 ELSE 0 END) as lost,
                    ROUND(100.0 * SUM(CASE WHEN result='won' THEN 1 ELSE 0 END) /
                        NULLIF(SUM(CASE WHEN result IN ('won','lost') THEN 1 ELSE 0 END), 0), 1) as hit_rate,
                    SUM(COALESCE(profit_loss,0)) as profit,
                    ROUND(100.0 * SUM(COALESCE(profit_loss,0)) / NULLIF(SUM(stake),0), 2) as roi
                FROM value_picks WHERE result IS NOT NULL
                GROUP BY 1 ORDER BY avg_penalty DESC
            """))
            rows = r.fetchall()
            if not rows:
                print("No hay datos\n")
            else:
                for row in rows:
                    grupo, avg_pen, total, won, lost, hr, profit, roi = row
                    print(f"  {grupo} (avg={avg_pen}):")
                    print(f"    Picks: {total} | W:{won} L:{lost} | HR:{hr or 0}% | Profit:{profit:+,.0f} | ROI:{roi or 0}%")
                print()

            # ============================================================
            # 7. PERFORMANCE POR GOAL LINE
            # ============================================================
            print(f"{'='*80}")
            print("7. PERFORMANCE POR GOAL LINE")
            print(f"{'='*80}\n")

            query = text("SELECT * FROM picks_performance_by_goal_line")
            result = await session.execute(query)
            lines = result.fetchall()

            if not lines:
                print("No hay datos por goal line aun\n")
            else:
                for line in lines:
                    print(f"GL{line[0]} {line[1].upper()}:")
                    print(f"  Picks: {line[2]} | Ganados: {line[3]} | Hit rate: {line[4]}%")
                    print(f"  Apostado: {line[5]:,.0f} CLP | Profit: {line[6]:+,.0f} CLP | ROI: {line[7]}%")
                    print()

            # ============================================================
            # 8. DISTRIBUCION DE PICKS
            # ============================================================
            print(f"{'='*80}")
            print("8. DISTRIBUCION DE PICKS")
            print(f"{'='*80}\n")

            # Total picks (resueltos + pendientes)
            r_total = await session.execute(text("SELECT COUNT(*) FROM value_picks"))
            total_all = r_total.scalar()
            r_resolved = await session.execute(text("SELECT COUNT(*) FROM value_picks WHERE result IS NOT NULL"))
            total_resolved = r_resolved.scalar()
            r_pending = await session.execute(text("SELECT COUNT(*) FROM value_picks WHERE result IS NULL"))
            total_pending = r_pending.scalar()
            print(f"  Total: {total_all} picks ({total_resolved} resueltos, {total_pending} pendientes)\n")

            # Por contexto
            print("  --- Por contexto ---")
            r = await session.execute(text("""
                SELECT COALESCE(competition_type,'league') as ct, COUNT(*) as n
                FROM value_picks GROUP BY 1 ORDER BY n DESC
            """))
            for row in r.fetchall():
                pct = _pct(row[1], total_all)
                print(f"    {row[0]}: {row[1]} ({pct}%)")

            # Por rango de odds
            print("\n  --- Por rango de odds ---")
            r = await session.execute(text("""
                SELECT
                    CASE
                        WHEN opening_odds < 1.50 THEN '<1.50'
                        WHEN opening_odds < 2.00 THEN '1.50-2.00'
                        WHEN opening_odds < 2.50 THEN '2.00-2.50'
                        WHEN opening_odds < 3.00 THEN '2.50-3.00'
                        ELSE '3.00+'
                    END as rango, COUNT(*) as n
                FROM value_picks GROUP BY 1 ORDER BY 1
            """))
            for row in r.fetchall():
                pct = _pct(row[1], total_all)
                print(f"    {row[0]}: {row[1]} ({pct}%)")

            # Por bet_type
            print("\n  --- Por tipo de apuesta ---")
            r = await session.execute(text("""
                SELECT bet_type, COUNT(*) as n FROM value_picks GROUP BY 1 ORDER BY n DESC
            """))
            for row in r.fetchall():
                pct = _pct(row[1], total_all)
                print(f"    {row[0]}: {row[1]} ({pct}%)")
            print()

            # ============================================================
            # 9. COMPARATIVA PRE-CONTEXTO vs POST-CONTEXTO
            # ============================================================
            print(f"{'='*80}")
            print("9. COMPARATIVA: EDGE RAW vs EDGE AJUSTADO (impacto del contexto)")
            print(f"{'='*80}\n")

            r = await session.execute(text("""
                SELECT
                    COUNT(*) as total,
                    ROUND(AVG(edge_raw)*100, 2) as avg_edge_raw,
                    ROUND(AVG(edge)*100, 2) as avg_edge_adj,
                    ROUND(AVG(model_probability_raw)*100, 1) as avg_prob_raw,
                    ROUND(AVG(model_probability)*100, 1) as avg_prob_adj,
                    SUM(CASE WHEN result='won' THEN 1 ELSE 0 END) as won,
                    SUM(CASE WHEN result='lost' THEN 1 ELSE 0 END) as lost,
                    ROUND(100.0 * SUM(CASE WHEN result='won' THEN 1 ELSE 0 END) /
                        NULLIF(SUM(CASE WHEN result IN ('won','lost') THEN 1 ELSE 0 END), 0), 1) as hit_rate,
                    SUM(COALESCE(profit_loss,0)) as profit,
                    ROUND(100.0 * SUM(COALESCE(profit_loss,0)) / NULLIF(SUM(stake),0), 2) as roi
                FROM value_picks WHERE result IS NOT NULL
            """))
            row = r.fetchone()
            if row and row[0] > 0:
                print(f"  Picks resueltos: {row[0]}")
                print(f"  Edge promedio raw: {row[1]}% -> ajustado: {row[2]}%")
                print(f"  Prob promedio raw: {row[3]}% -> ajustada: {row[4]}%")
                print(f"  Hit rate: {row[7] or 0}% | Profit: {row[8]:+,.0f} CLP | ROI: {row[9] or 0}%")
                print()
                # Simular: que hubiera pasado con edge_raw como criterio
                r2 = await session.execute(text("""
                    SELECT
                        COUNT(*) as total,
                        SUM(CASE WHEN result='won' THEN 1 ELSE 0 END) as won,
                        SUM(CASE WHEN result='lost' THEN 1 ELSE 0 END) as lost,
                        ROUND(100.0 * SUM(CASE WHEN result='won' THEN 1 ELSE 0 END) /
                            NULLIF(SUM(CASE WHEN result IN ('won','lost') THEN 1 ELSE 0 END), 0), 1) as hit_rate,
                        SUM(COALESCE(profit_loss,0)) as profit,
                        ROUND(100.0 * SUM(COALESCE(profit_loss,0)) / NULLIF(SUM(stake),0), 2) as roi,
                        ROUND(AVG(edge_raw)*100, 2) as avg_edge_raw
                    FROM value_picks
                    WHERE result IS NOT NULL AND edge_raw >= 0.10
                """))
                r2_row = r2.fetchone()
                if r2_row and r2_row[0] > 0:
                    print(f"  Hipotetico (solo edge_raw >= 10%, sin penalty):")
                    print(f"    Picks: {r2_row[0]} | HR: {r2_row[3] or 0}% | Profit: {r2_row[4]:+,.0f} | ROI: {r2_row[5] or 0}% | AvgEdge: {r2_row[6]}%")
            else:
                print("  No hay datos para comparar\n")
            print()

            # ============================================================
            # 9B. PICKS RECHAZADOS (analisis de filtros)
            # ============================================================
            print(f"{'='*80}")
            print("9B. PICKS RECHAZADOS POR REGLAS DE CONTEXTO")
            print(f"{'='*80}\n")

            # Check if table exists
            tbl_check = await session.execute(text(
                "SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = 'rejected_picks')"
            ))
            if tbl_check.scalar():
                r = await session.execute(text("SELECT COUNT(*) FROM rejected_picks"))
                total_rejected = r.scalar()

                if total_rejected == 0:
                    print("  No hay picks rechazados registrados aun\n")
                    print("  (Se registraran en el proximo predict)\n")
                else:
                    # Por motivo de rechazo
                    print(f"  Total rechazados: {total_rejected}\n")
                    print("  --- Por motivo ---")
                    r = await session.execute(text("""
                        SELECT rejection_reason, COUNT(*) as n,
                            ROUND(AVG(edge_raw)*100, 1) as avg_edge_raw,
                            ROUND(AVG(edge_adjusted)*100, 1) as avg_edge_adj
                        FROM rejected_picks GROUP BY 1 ORDER BY n DESC
                    """))
                    for row in r.fetchall():
                        print(f"    {row[0]}: {row[1]} picks (edge_raw avg: {row[2]}%, edge_adj avg: {row[3]}%)")

                    # Por contexto
                    print("\n  --- Por contexto ---")
                    r = await session.execute(text("""
                        SELECT COALESCE(competition_type,'league'), COUNT(*) as n
                        FROM rejected_picks GROUP BY 1 ORDER BY n DESC
                    """))
                    for row in r.fetchall():
                        print(f"    {row[0]}: {row[1]} picks")

                    # Resultado hipotetico: cuantos hubieran ganado?
                    print("\n  --- Resultado hipotetico (si se hubieran jugado) ---")
                    r = await session.execute(text("""
                        SELECT
                            COUNT(*) as total,
                            SUM(CASE WHEN
                                (rp.bet_type = 'over' AND m.home_goals + m.away_goals > rp.goal_line) OR
                                (rp.bet_type = 'under' AND m.home_goals + m.away_goals < rp.goal_line)
                                THEN 1 ELSE 0 END) as would_won,
                            SUM(CASE WHEN
                                (rp.bet_type = 'over' AND m.home_goals + m.away_goals <= rp.goal_line) OR
                                (rp.bet_type = 'under' AND m.home_goals + m.away_goals >= rp.goal_line)
                                THEN 1 ELSE 0 END) as would_lost
                        FROM rejected_picks rp
                        JOIN matches m ON rp.match_id = m.id
                        WHERE m.status = 'FT' AND m.home_goals IS NOT NULL
                    """))
                    hyp = r.fetchone()
                    if hyp and hyp[0] > 0:
                        total_h, won_h, lost_h = hyp
                        hr_h = _pct(won_h, won_h + lost_h) if (won_h + lost_h) > 0 else 0
                        print(f"    Partidos terminados: {total_h}")
                        print(f"    Hubieran ganado: {won_h} | Hubieran perdido: {lost_h} | HR hipotetico: {hr_h}%")
                        if hr_h < 45:
                            print(f"    -> Los filtros estan protegiendo correctamente")
                        else:
                            print(f"    -> Atencion: HR hipotetico alto, revisar si los filtros son muy estrictos")
                    else:
                        print("    No hay partidos terminados para evaluar")
                    print()
            else:
                print("  Tabla rejected_picks no existe aun\n")

            # ============================================================
            # 9C. PERFORMANCE POR VERSION DEL SISTEMA
            # ============================================================
            print(f"{'='*80}")
            print("9C. PERFORMANCE POR VERSION DEL SISTEMA")
            print(f"{'='*80}\n")

            # Check if column exists
            ver_check = await session.execute(text(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name='value_picks' AND column_name='system_version'"
            ))
            if ver_check.fetchone():
                # ACUMULADO por version
                print("--- Acumulado por version ---\n")
                r_acc = await session.execute(text("""
                    SELECT
                        COALESCE(system_version, 'legacy') as version,
                        COUNT(*) as picks,
                        SUM(CASE WHEN result='won' THEN 1 ELSE 0 END) as won,
                        SUM(CASE WHEN result='lost' THEN 1 ELSE 0 END) as lost,
                        ROUND(100.0 * SUM(CASE WHEN result='won' THEN 1 ELSE 0 END) /
                            NULLIF(SUM(CASE WHEN result IN ('won','lost') THEN 1 ELSE 0 END), 0), 1) as hit_rate,
                        SUM(COALESCE(profit_loss, 0)) as profit,
                        ROUND(100.0 * SUM(COALESCE(profit_loss, 0)) / NULLIF(SUM(stake), 0), 2) as roi,
                        ROUND(AVG(opening_odds)::numeric, 2) as avg_odds,
                        ROUND(AVG(CASE WHEN result IN ('won','lost') THEN edge END) * 100, 1) as avg_edge,
                        MIN(match_date)::date as first_pick,
                        MAX(match_date)::date as last_pick,
                        COUNT(CASE WHEN result IS NULL THEN 1 END) as pending
                    FROM value_picks
                    GROUP BY 1
                    ORDER BY first_pick
                """))
                acc_rows = r_acc.fetchall()
                if acc_rows:
                    for row in acc_rows:
                        ver, picks, won, lost, hr, profit, roi, avg_odds, avg_edge, first, last, pend = row
                        resolved = won + lost
                        pend_str = f" (+{pend} pendientes)" if pend else ""
                        print(f"  {ver}:{pend_str}")
                        print(f"    Periodo: {first} a {last}")
                        print(f"    Picks: {resolved} resueltos | W:{won} L:{lost} | HR: {hr or 0}%")
                        print(f"    Profit: {profit:+,.0f} CLP | ROI: {roi or 0}%")
                        print(f"    Odds avg: {avg_odds or 0} | Edge avg: {avg_edge or 0}%")
                        print()

                # SEMANAL por version
                print("--- Desglose semanal ---\n")
                r = await session.execute(text("""
                    SELECT
                        EXTRACT(ISOYEAR FROM match_date)::int as iso_year,
                        EXTRACT(WEEK FROM match_date)::int as iso_week,
                        COALESCE(system_version, 'legacy') as version,
                        COUNT(*) as picks,
                        SUM(CASE WHEN result='won' THEN 1 ELSE 0 END) as won,
                        SUM(CASE WHEN result='lost' THEN 1 ELSE 0 END) as lost,
                        SUM(CASE WHEN result='void' THEN 1 ELSE 0 END) as void,
                        ROUND(100.0 * SUM(CASE WHEN result='won' THEN 1 ELSE 0 END) /
                            NULLIF(SUM(CASE WHEN result IN ('won','lost') THEN 1 ELSE 0 END), 0), 1) as hit_rate,
                        SUM(COALESCE(profit_loss, 0)) as profit,
                        ROUND(100.0 * SUM(COALESCE(profit_loss, 0)) / NULLIF(SUM(stake), 0), 2) as roi,
                        ROUND(AVG(opening_odds)::numeric, 2) as avg_odds,
                        ROUND(AVG(CASE WHEN result IN ('won','lost') THEN edge END) * 100, 1) as avg_edge,
                        COUNT(CASE WHEN result IS NULL THEN 1 END) as pending
                    FROM value_picks
                    GROUP BY 1, 2, 3
                    ORDER BY 1, 2, 3
                """))
                rows = r.fetchall()
                if not rows:
                    print("  No hay datos\n")
                else:
                    print(f"  {'Semana':<12} {'Version':<12} {'Picks':>6} {'W':>4} {'L':>4} {'HR%':>6} {'Profit':>12} {'ROI%':>7} {'AvgOdds':>8} {'AvgEdge':>8} {'Pend':>5}")
                    print(f"  {'-'*90}")
                    for row in rows:
                        yr, wk, ver, picks, won, lost, void, hr, profit, roi, avg_odds, avg_edge, pend = row
                        pend_str = f"{pend}" if pend else ""
                        print(f"  {yr}-W{wk:02d}     {ver:<12} {picks:>6} {won:>4} {lost:>4} {hr or 0:>5.1f}% {profit:>+11,.0f} {roi or 0:>6.1f}% {avg_odds or 0:>7.2f} {avg_edge or 0:>7.1f}% {pend_str:>5}")
                    print()
            else:
                print("  Columna system_version no existe aun\n")

            # ============================================================
            # 10. ULTIMOS 10 PICKS
            # ============================================================
            print(f"{'='*80}")
            print("10. ULTIMOS 10 PICKS")
            print(f"{'='*80}\n")

            query = text("""
                SELECT
                    home_team, away_team, goal_line, bet_type,
                    opening_odds, edge, stake, result, profit_loss,
                    clv, match_date, competition,
                    COALESCE(competition_type, 'league') as ctx,
                    COALESCE(context_penalty, 1.0) as penalty
                FROM value_picks
                ORDER BY match_date DESC, created_at DESC
                LIMIT 10
            """)
            result = await session.execute(query)
            picks = result.fetchall()

            if not picks:
                print("No hay picks guardados\n")
            else:
                for i, p in enumerate(picks, 1):
                    home, away, gl, bt, odds, edge, stake, res, pl, clv, mdate, comp, ctx, pen = p
                    if res == 'won':
                        sym, rtxt = "[W]", "GANADO"
                    elif res == 'lost':
                        sym, rtxt = "[L]", "PERDIDO"
                    elif res == 'void':
                        sym, rtxt = "[V]", "VOID"
                    else:
                        sym, rtxt = "[?]", "PENDIENTE"

                    profit_str = f" | P/L: {pl:+,.0f}" if pl is not None else ""
                    clv_str = f" | CLV: {clv:+.1%}" if clv is not None else ""
                    pen_str = f" pen={pen:.2f}" if pen < 1.0 else ""
                    ctx_str = f" [{ctx}]" if ctx != 'league' else ""

                    print(f"{i}. {sym} {home} vs {away}{ctx_str}")
                    print(f"   {comp or 'N/A'} | {mdate.strftime('%Y-%m-%d %H:%M')}")
                    print(f"   GL{gl} {bt.upper()} @ {odds} | Edge: {edge:.1%}{pen_str} | Stake: {stake:,.0f}")
                    print(f"   {rtxt}{profit_str}{clv_str}")
                    print()

    except Exception as e:
        print(f"Error: {e}")
        raise
    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(view_performance())
