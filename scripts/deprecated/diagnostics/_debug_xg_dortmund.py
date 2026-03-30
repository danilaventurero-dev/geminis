"""
Debug xG calculation for Borussia Dortmund vs FC Augsburg.
Replicates exactly what the model does and shows all data used.
"""
import asyncio, os
from dotenv import load_dotenv
load_dotenv()
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

async def debug():
    db_config = DatabaseConfig(
        host=os.getenv('DB_HOST','localhost'),
        port=int(os.getenv('DB_PORT',5432)),
        database=os.getenv('DB_NAME','sports_betting'),
        user=os.getenv('DB_USER','postgres'),
        password=os.getenv('DB_PASSWORD','root'),
        min_pool_size=1, max_pool_size=5
    )
    db = DatabaseManager(db_config)

    async with db._get_session() as session:
        # 1. Find the match
        mq = text("""
            SELECT m.id, m.home_team, m.away_team, m.home_team_id, m.away_team_id,
                   m.league_id, m.league_name, m.fecha,
                   l.season
            FROM matches m
            JOIN leagues l ON l.id = m.league_id
            WHERE m.home_team ILIKE '%dortmund%' AND m.away_team ILIKE '%augsburg%'
            AND m.status = 'NS'
            ORDER BY m.fecha DESC LIMIT 1
        """)
        match = (await session.execute(mq)).fetchone()
        if not match:
            print("Match not found")
            return

        print(f"{'='*80}")
        print(f"MATCH: {match.home_team} vs {match.away_team}")
        print(f"Fecha: {match.fecha}")
        print(f"Liga: {match.league_name}")
        print(f"League ID: {match.league_id}")
        print(f"Season (from leagues table): {match.season}")
        print(f"Home team_id: {match.home_team_id}")
        print(f"Away team_id: {match.away_team_id}")
        print(f"{'='*80}")

        home_tid = str(match.home_team_id)
        away_tid = str(match.away_team_id)
        league_id = match.league_id
        ref_date = match.fecha

        # 2. SEASON STATS - Home matches of Dortmund (as home team)
        print(f"\n{'='*80}")
        print(f"DORTMUND - SEASON STATS (home matches in league_id={league_id})")
        print(f"Query: home_team_id={home_tid}, league_id={league_id}, fecha < {ref_date}, status=FT")
        print(f"{'='*80}")
        hq = text("""
            SELECT home_team, away_team, home_goals, away_goals, fecha, league_name
            FROM matches
            WHERE home_team_id = :tid AND league_id = :lid
            AND fecha < :ref AND status = 'FT'
            AND home_goals IS NOT NULL AND away_goals IS NOT NULL
            ORDER BY fecha
        """)
        home_matches = (await session.execute(hq, {'tid': home_tid, 'lid': league_id, 'ref': ref_date})).fetchall()
        total_scored_h = 0
        total_conceded_h = 0
        for m in home_matches:
            total_scored_h += m.home_goals
            total_conceded_h += m.away_goals
            print(f"  {m.fecha.strftime('%Y-%m-%d')} | {m.home_team} {m.home_goals}-{m.away_goals} {m.away_team}")
        avg_home_scored = total_scored_h / len(home_matches) if home_matches else 0
        avg_home_conceded = total_conceded_h / len(home_matches) if home_matches else 0
        print(f"\n  Total: {len(home_matches)} home matches")
        print(f"  Avg goals scored (home): {avg_home_scored:.3f}")
        print(f"  Avg goals conceded (home): {avg_home_conceded:.3f}")

        # Away matches of Dortmund
        print(f"\n{'='*80}")
        print(f"DORTMUND - SEASON STATS (away matches)")
        print(f"{'='*80}")
        aq = text("""
            SELECT home_team, away_team, home_goals, away_goals, fecha
            FROM matches
            WHERE away_team_id = :tid AND league_id = :lid
            AND fecha < :ref AND status = 'FT'
            AND home_goals IS NOT NULL AND away_goals IS NOT NULL
            ORDER BY fecha
        """)
        away_matches = (await session.execute(aq, {'tid': home_tid, 'lid': league_id, 'ref': ref_date})).fetchall()
        total_scored_a = 0
        total_conceded_a = 0
        for m in away_matches:
            total_scored_a += m.away_goals
            total_conceded_a += m.home_goals
            print(f"  {m.fecha.strftime('%Y-%m-%d')} | {m.home_team} {m.home_goals}-{m.away_goals} {m.away_team}")
        avg_away_scored = total_scored_a / len(away_matches) if away_matches else 0
        avg_away_conceded = total_conceded_a / len(away_matches) if away_matches else 0
        print(f"\n  Total: {len(away_matches)} away matches")
        print(f"  Avg goals scored (away): {avg_away_scored:.3f}")
        print(f"  Avg goals conceded (away): {avg_away_conceded:.3f}")

        # 3. RECENT FORM - Last 5 matches of Dortmund
        print(f"\n{'='*80}")
        print(f"DORTMUND - LAST 5 MATCHES (home+away)")
        print(f"{'='*80}")
        rq = text("""
            SELECT home_team, away_team, home_goals, away_goals, fecha, home_team_id
            FROM matches
            WHERE (home_team_id = :tid OR away_team_id = :tid)
            AND league_id = :lid AND fecha < :ref AND status = 'FT'
            AND home_goals IS NOT NULL AND away_goals IS NOT NULL
            ORDER BY fecha DESC LIMIT 5
        """)
        recent = (await session.execute(rq, {'tid': home_tid, 'lid': league_id, 'ref': ref_date})).fetchall()
        r_scored = []
        r_conceded = []
        for m in recent:
            is_home = str(m.home_team_id) == home_tid
            gs = m.home_goals if is_home else m.away_goals
            gc = m.away_goals if is_home else m.home_goals
            r_scored.append(gs)
            r_conceded.append(gc)
            loc = "H" if is_home else "A"
            print(f"  {m.fecha.strftime('%Y-%m-%d')} [{loc}] {m.home_team} {m.home_goals}-{m.away_goals} {m.away_team} → scored:{gs} conceded:{gc}")
        avg_r_scored_home = sum(r_scored)/len(r_scored) if r_scored else 0
        avg_r_conceded_home = sum(r_conceded)/len(r_conceded) if r_conceded else 0
        print(f"\n  Avg last5 scored: {avg_r_scored_home:.3f}")
        print(f"  Avg last5 conceded: {avg_r_conceded_home:.3f}")

        # ============================================================
        # 4. AUGSBURG - SEASON STATS (away matches, since they're away team)
        # ============================================================
        print(f"\n{'='*80}")
        print(f"AUGSBURG - SEASON STATS (away matches in league_id={league_id})")
        print(f"Query: away_team_id={away_tid}, league_id={league_id}, fecha < {ref_date}, status=FT")
        print(f"{'='*80}")
        aug_away = (await session.execute(aq, {'tid': away_tid, 'lid': league_id, 'ref': ref_date})).fetchall()
        aug_away_scored = 0
        aug_away_conceded = 0
        for m in aug_away:
            aug_away_scored += m.away_goals
            aug_away_conceded += m.home_goals
            print(f"  {m.fecha.strftime('%Y-%m-%d')} | {m.home_team} {m.home_goals}-{m.away_goals} {m.away_team}")
        avg_aug_away_scored = aug_away_scored / len(aug_away) if aug_away else 0
        avg_aug_away_conceded = aug_away_conceded / len(aug_away) if aug_away else 0
        print(f"\n  Total: {len(aug_away)} away matches")
        print(f"  Avg goals scored (away): {avg_aug_away_scored:.3f}")
        print(f"  Avg goals conceded (away): {avg_aug_away_conceded:.3f}")

        # Augsburg home matches (for full picture)
        print(f"\n{'='*80}")
        print(f"AUGSBURG - SEASON STATS (home matches)")
        print(f"{'='*80}")
        aug_home = (await session.execute(hq, {'tid': away_tid, 'lid': league_id, 'ref': ref_date})).fetchall()
        aug_home_scored = 0
        aug_home_conceded = 0
        for m in aug_home:
            aug_home_scored += m.home_goals
            aug_home_conceded += m.away_goals
            print(f"  {m.fecha.strftime('%Y-%m-%d')} | {m.home_team} {m.home_goals}-{m.away_goals} {m.away_team}")
        avg_aug_home_scored = aug_home_scored / len(aug_home) if aug_home else 0
        avg_aug_home_conceded = aug_home_conceded / len(aug_home) if aug_home else 0
        print(f"\n  Total: {len(aug_home)} home matches")
        print(f"  Avg goals scored (home): {avg_aug_home_scored:.3f}")
        print(f"  Avg goals conceded (home): {avg_aug_home_conceded:.3f}")

        # 5. AUGSBURG - LAST 5 MATCHES
        print(f"\n{'='*80}")
        print(f"AUGSBURG - LAST 5 MATCHES (home+away)")
        print(f"{'='*80}")
        aug_recent = (await session.execute(rq, {'tid': away_tid, 'lid': league_id, 'ref': ref_date})).fetchall()
        aug_r_scored = []
        aug_r_conceded = []
        for m in aug_recent:
            is_home = str(m.home_team_id) == away_tid
            gs = m.home_goals if is_home else m.away_goals
            gc = m.away_goals if is_home else m.home_goals
            aug_r_scored.append(gs)
            aug_r_conceded.append(gc)
            loc = "H" if is_home else "A"
            print(f"  {m.fecha.strftime('%Y-%m-%d')} [{loc}] {m.home_team} {m.home_goals}-{m.away_goals} {m.away_team} → scored:{gs} conceded:{gc}")
        avg_aug_r_scored = sum(aug_r_scored)/len(aug_r_scored) if aug_r_scored else 0
        avg_aug_r_conceded = sum(aug_r_conceded)/len(aug_r_conceded) if aug_r_conceded else 0
        print(f"\n  Avg last5 scored: {avg_aug_r_scored:.3f}")
        print(f"  Avg last5 conceded: {avg_aug_r_conceded:.3f}")

        # ============================================================
        # 6. LEAGUE AVERAGES (via league_mapping for related league_ids)
        # ============================================================
        print(f"\n{'='*80}")
        print(f"LEAGUE AVERAGES")
        print(f"{'='*80}")
        lm_q = text("""
            SELECT lm1.league_id, l.name as league_name, l.season
            FROM league_mapping lm1
            JOIN leagues l ON l.id = lm1.league_id
            WHERE lm1.canonical_league_name = (
                SELECT canonical_league_name FROM league_mapping WHERE league_id = :lid
            )
        """)
        related = (await session.execute(lm_q, {'lid': league_id})).fetchall()
        related_ids = [r.league_id for r in related]
        print(f"  Related league_ids ({len(related)}):")
        for r in related:
            print(f"    {r.league_id} | {r.league_name} | season {r.season}")

        if not related_ids:
            related_ids = [league_id]
            print(f"  No mapping found, using original: {league_id}")

        lg_q = text("""
            SELECT COUNT(*) as cnt,
                   AVG(home_goals) as avg_hg,
                   AVG(away_goals) as avg_ag
            FROM matches
            WHERE league_id = ANY(:lids)
            AND status = 'FT'
            AND home_goals IS NOT NULL AND away_goals IS NOT NULL
        """)
        lg = (await session.execute(lg_q, {'lids': related_ids})).fetchone()
        league_avg_hg = float(lg.avg_hg) if lg.avg_hg else 0
        league_avg_ag = float(lg.avg_ag) if lg.avg_ag else 0
        print(f"\n  Total FT matches across all related leagues: {lg.cnt}")
        print(f"  League avg home goals: {league_avg_hg:.4f}")
        print(f"  League avg away goals: {league_avg_ag:.4f}")

        # ============================================================
        # 7. RATING CALCULATIONS
        # ============================================================
        print(f"\n{'='*80}")
        print(f"RATING CALCULATIONS")
        print(f"{'='*80}")

        # --- Dortmund (HOME) Attack Rating ---
        # weighted_season = avg_home_goals_scored / league_avg_home_goals
        # weighted_recent = last5_goals_scored / league_avg_home_goals
        # raw = 0.75 * season + 0.25 * recent
        # final = 0.70 * raw + 0.30 * 1.0
        dort_season_attack = avg_home_scored / league_avg_hg if league_avg_hg else 0
        dort_recent_attack = avg_r_scored_home / league_avg_hg if league_avg_hg else 0
        dort_raw_attack = 0.75 * dort_season_attack + 0.25 * dort_recent_attack
        dort_attack = 0.70 * dort_raw_attack + 0.30 * 1.0

        print(f"\n  DORTMUND (HOME) - Attack Rating:")
        print(f"    season_avg_home_scored = {avg_home_scored:.3f}")
        print(f"    league_avg_home_goals  = {league_avg_hg:.4f}")
        print(f"    weighted_season = {avg_home_scored:.3f} / {league_avg_hg:.4f} = {dort_season_attack:.4f}")
        print(f"    last5_avg_scored = {avg_r_scored_home:.3f}")
        print(f"    weighted_recent = {avg_r_scored_home:.3f} / {league_avg_hg:.4f} = {dort_recent_attack:.4f}")
        print(f"    raw_attack = 0.75×{dort_season_attack:.4f} + 0.25×{dort_recent_attack:.4f} = {dort_raw_attack:.4f}")
        print(f"    ATTACK RATING = 0.70×{dort_raw_attack:.4f} + 0.30×1.0 = {dort_attack:.4f}")

        # --- Dortmund (HOME) Defense Rating ---
        # For home defense: avg_home_goals_conceded / league_avg_away_goals
        dort_season_defense = avg_home_conceded / league_avg_ag if league_avg_ag else 0
        dort_recent_defense = avg_r_conceded_home / league_avg_ag if league_avg_ag else 0
        dort_raw_defense = 0.75 * dort_season_defense + 0.25 * dort_recent_defense
        dort_defense = 0.70 * dort_raw_defense + 0.30 * 1.0

        print(f"\n  DORTMUND (HOME) - Defense Rating:")
        print(f"    season_avg_home_conceded = {avg_home_conceded:.3f}")
        print(f"    league_avg_away_goals    = {league_avg_ag:.4f}")
        print(f"    weighted_season = {avg_home_conceded:.3f} / {league_avg_ag:.4f} = {dort_season_defense:.4f}")
        print(f"    last5_avg_conceded = {avg_r_conceded_home:.3f}")
        print(f"    weighted_recent = {avg_r_conceded_home:.3f} / {league_avg_ag:.4f} = {dort_recent_defense:.4f}")
        print(f"    raw_defense = 0.75×{dort_season_defense:.4f} + 0.25×{dort_recent_defense:.4f} = {dort_raw_defense:.4f}")
        print(f"    DEFENSE RATING = 0.70×{dort_raw_defense:.4f} + 0.30×1.0 = {dort_defense:.4f}")

        # --- Augsburg (AWAY) Attack Rating ---
        aug_season_attack = avg_aug_away_scored / league_avg_ag if league_avg_ag else 0
        aug_recent_attack = avg_aug_r_scored / league_avg_ag if league_avg_ag else 0
        aug_raw_attack = 0.75 * aug_season_attack + 0.25 * aug_recent_attack
        aug_attack = 0.70 * aug_raw_attack + 0.30 * 1.0

        print(f"\n  AUGSBURG (AWAY) - Attack Rating:")
        print(f"    season_avg_away_scored = {avg_aug_away_scored:.3f}")
        print(f"    league_avg_away_goals  = {league_avg_ag:.4f}")
        print(f"    weighted_season = {avg_aug_away_scored:.3f} / {league_avg_ag:.4f} = {aug_season_attack:.4f}")
        print(f"    last5_avg_scored = {avg_aug_r_scored:.3f}")
        print(f"    weighted_recent = {avg_aug_r_scored:.3f} / {league_avg_ag:.4f} = {aug_recent_attack:.4f}")
        print(f"    raw_attack = 0.75×{aug_season_attack:.4f} + 0.25×{aug_recent_attack:.4f} = {aug_raw_attack:.4f}")
        print(f"    ATTACK RATING = 0.70×{aug_raw_attack:.4f} + 0.30×1.0 = {aug_attack:.4f}")

        # --- Augsburg (AWAY) Defense Rating ---
        # For away defense: avg_away_goals_conceded / league_avg_home_goals
        aug_season_defense = avg_aug_away_conceded / league_avg_hg if league_avg_hg else 0
        aug_recent_defense = avg_aug_r_conceded / league_avg_hg if league_avg_hg else 0
        aug_raw_defense = 0.75 * aug_season_defense + 0.25 * aug_recent_defense
        aug_defense = 0.70 * aug_raw_defense + 0.30 * 1.0

        print(f"\n  AUGSBURG (AWAY) - Defense Rating:")
        print(f"    season_avg_away_conceded = {avg_aug_away_conceded:.3f}")
        print(f"    league_avg_home_goals    = {league_avg_hg:.4f}")
        print(f"    weighted_season = {avg_aug_away_conceded:.3f} / {league_avg_hg:.4f} = {aug_season_defense:.4f}")
        print(f"    last5_avg_conceded = {avg_aug_r_conceded:.3f}")
        print(f"    weighted_recent = {avg_aug_r_conceded:.3f} / {league_avg_hg:.4f} = {aug_recent_defense:.4f}")
        print(f"    raw_defense = 0.75×{aug_season_defense:.4f} + 0.25×{aug_recent_defense:.4f} = {aug_raw_defense:.4f}")
        print(f"    DEFENSE RATING = 0.70×{aug_raw_defense:.4f} + 0.30×1.0 = {aug_defense:.4f}")

        # ============================================================
        # 8. FINAL xG CALCULATION
        # ============================================================
        print(f"\n{'='*80}")
        print(f"FINAL xG CALCULATION")
        print(f"{'='*80}")

        HOME_ADV = 1.10
        raw_home_xg = league_avg_hg * dort_attack * aug_defense * HOME_ADV
        raw_away_xg = league_avg_ag * aug_attack * dort_defense

        print(f"\n  expected_home_goals = league_avg_hg × dort_attack × aug_defense × 1.10")
        print(f"                      = {league_avg_hg:.4f} × {dort_attack:.4f} × {aug_defense:.4f} × {HOME_ADV}")
        print(f"                      = {raw_home_xg:.4f}")

        print(f"\n  expected_away_goals = league_avg_ag × aug_attack × dort_defense")
        print(f"                      = {league_avg_ag:.4f} × {aug_attack:.4f} × {dort_defense:.4f}")
        print(f"                      = {raw_away_xg:.4f}")

        # Guardrails
        MIN_HG, MAX_HG = 0.5, 3.5
        MIN_AG, MAX_AG = 0.3, 3.0
        MIN_TOT, MAX_TOT = 0.8, 5.0

        hg = max(MIN_HG, min(MAX_HG, raw_home_xg))
        ag = max(MIN_AG, min(MAX_AG, raw_away_xg))
        total = hg + ag
        if total < MIN_TOT:
            scale = MIN_TOT / total; hg *= scale; ag *= scale
        elif total > MAX_TOT:
            scale = MAX_TOT / total; hg *= scale; ag *= scale

        hg = round(hg, 2)
        ag = round(ag, 2)

        guardrails_applied = (hg != round(raw_home_xg, 2)) or (ag != round(raw_away_xg, 2))
        print(f"\n  Guardrails applied: {'YES' if guardrails_applied else 'NO'}")
        if guardrails_applied:
            print(f"    Before: Home {raw_home_xg:.2f}, Away {raw_away_xg:.2f}")
            print(f"    After:  Home {hg}, Away {ag}")

        print(f"\n  ╔══════════════════════════════════════╗")
        print(f"  ║  FINAL xG: Home {hg}  |  Away {ag}  ║")
        print(f"  ╚══════════════════════════════════════╝")

    await db.close()

asyncio.run(debug())
