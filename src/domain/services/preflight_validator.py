"""
Preflight Validator — data readiness checks before predict.

Runs automatically as the first step of predict.
Classifies matches as READY / BLOCKED, auto-fixes what it can,
and registers results in match_readiness table.
"""

import logging
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import List, Optional, Tuple
from uuid import UUID

from sqlalchemy import text

logger = logging.getLogger(__name__)


@dataclass
class MatchReadiness:
    """Readiness result for a single match."""
    match_id: UUID
    home_team: str
    away_team: str
    competition: str
    is_ready: bool = False
    has_team_ids: bool = False
    has_league_mapping: bool = False
    has_league_context: bool = False
    has_sufficient_history: bool = False
    home_ft_count: int = 0
    away_ft_count: int = 0
    date_is_current: bool = False
    auto_fixes: List[str] = field(default_factory=list)
    issues: List[str] = field(default_factory=list)


@dataclass
class PreflightResult:
    """Aggregate result of preflight validation."""
    ready: List[MatchReadiness] = field(default_factory=list)
    blocked: List[MatchReadiness] = field(default_factory=list)
    total_auto_fixes: int = 0
    total_issues: int = 0


async def run_preflight(db, api_client, target_date: date) -> PreflightResult:
    """
    Run all preflight checks on NS matches for target_date.
    Auto-fixes what it can, classifies the rest.

    Args:
        db: DatabaseManager instance
        api_client: APIClient instance (for auto-fixes that need API)
        target_date: date to check matches for

    Returns:
        PreflightResult with ready and blocked matches
    """
    from src.timezone_utils import get_chile_day_range_utc
    from src.name_normalizer import normalize_name
    from uuid import uuid4

    start_utc, end_utc = get_chile_day_range_utc(target_date)
    result = PreflightResult()

    # Get all NS matches for today
    async with db._get_session() as session:
        r = await session.execute(text("""
            SELECT m.id, m.home_team, m.away_team, m.home_team_id, m.away_team_id,
                   m.league_id, m.external_id, m.fecha, m.league_name,
                   l.competition_type, l.team_type, l.importance
            FROM matches m
            JOIN match_external_mappings mem ON m.id = mem.internal_match_id AND mem.source = 'api_football'
            LEFT JOIN leagues l ON m.league_id = l.id
            WHERE m.status = 'NS'
            AND m.fecha >= :start_utc AND m.fecha <= :end_utc
            ORDER BY m.fecha
        """), {"start_utc": start_utc, "end_utc": end_utc})
        matches = r.fetchall()

    if not matches:
        return result

    for match in matches:
        mid, home, away, htid, atid, lid, ext_id, fecha, lname, ctype, ttype, imp = match
        mr = MatchReadiness(match_id=mid, home_team=home, away_team=away, competition=lname or "")

        # --- Check 1: Team IDs ---
        if htid and atid:
            mr.has_team_ids = True
        else:
            # Auto-fix: resolve from API
            try:
                resp = await api_client._make_request("GET", "/fixtures", params={"id": str(ext_id)})
                if resp.success and resp.data and resp.data.get("response"):
                    fix = resp.data["response"][0]
                    async with db._get_session() as session:
                        for role, api_tid, tname in [
                            ("home", fix["teams"]["home"]["id"], fix["teams"]["home"]["name"]),
                            ("away", fix["teams"]["away"]["id"], fix["teams"]["away"]["name"]),
                        ]:
                            r_tm = await session.execute(text(
                                "SELECT internal_team_id FROM team_external_mappings "
                                "WHERE source = 'api_football' AND external_id = :eid LIMIT 1"
                            ), {"eid": str(api_tid)})
                            tm_row = r_tm.fetchone()
                            if tm_row:
                                tid = tm_row[0]
                            else:
                                tid = uuid4()
                                tnorm = normalize_name(tname)
                                await session.execute(text(
                                    "INSERT INTO team_external_mappings "
                                    "(internal_team_id, source, external_id, team_name, team_name_normalized, season) "
                                    "VALUES (:tid, 'api_football', :eid, :tname, :tnorm, :season) "
                                    "ON CONFLICT DO NOTHING"
                                ), {"tid": tid, "eid": str(api_tid), "tname": tname, "tnorm": tnorm, "season": 2025})
                            if role == "home":
                                htid = tid
                            else:
                                atid = tid
                        await session.execute(text(
                            "UPDATE matches SET home_team_id = :htid, away_team_id = :atid WHERE id = :mid"
                        ), {"htid": htid, "atid": atid, "mid": mid})

                        # Also update date if changed
                        api_date_str = fix["fixture"]["date"]
                        api_date = datetime.fromisoformat(api_date_str.replace("Z", "+00:00")).replace(tzinfo=None)
                        if abs((api_date - fecha).total_seconds()) > 60:
                            await session.execute(text(
                                "UPDATE matches SET fecha = :fecha WHERE id = :mid"
                            ), {"fecha": api_date, "mid": mid})
                            mr.auto_fixes.append("date_updated")
                            mr.date_is_current = True

                        await session.commit()
                    mr.has_team_ids = True
                    mr.auto_fixes.append("team_ids_resolved")
            except Exception as e:
                mr.issues.append(f"team_id_fix_failed: {e}")

        # --- Check 2: League mapping ---
        async with db._get_session() as session:
            r_lm = await session.execute(text(
                "SELECT external_id FROM league_external_mappings "
                "WHERE internal_league_id = :lid AND source = 'api_football' LIMIT 1"
            ), {"lid": lid})
            if r_lm.fetchone():
                mr.has_league_mapping = True
            else:
                # Auto-fix: create from leagues.external_id
                r_ext = await session.execute(text(
                    "SELECT external_id FROM leagues WHERE id = :lid"
                ), {"lid": lid})
                ext_row = r_ext.fetchone()
                if ext_row and ext_row[0]:
                    await session.execute(text(
                        "INSERT INTO league_external_mappings (internal_league_id, source, external_id) "
                        "VALUES (:lid, 'api_football', :eid) ON CONFLICT DO NOTHING"
                    ), {"lid": lid, "eid": ext_row[0]})
                    await session.commit()
                    mr.has_league_mapping = True
                    mr.auto_fixes.append("league_mapping_created")
                else:
                    mr.issues.append("no_league_external_id")

        # --- Check 3: League context ---
        if ctype:
            mr.has_league_context = True
        else:
            # Auto-fix: classify
            try:
                from src.domain.services.competitive_context_classifier import CompetitiveContextClassifier
                async with db._get_session() as session:
                    r_li = await session.execute(text(
                        "SELECT external_id, country FROM leagues WHERE id = :lid"
                    ), {"lid": lid})
                    li_row = r_li.fetchone()
                    if li_row:
                        resp = await api_client._make_request("GET", "/leagues", params={"id": str(li_row[0])})
                        if resp.success and resp.data and resp.data.get("response"):
                            api_league = resp.data["response"][0]["league"]
                            api_country = resp.data["response"][0]["country"]
                            ctx = CompetitiveContextClassifier.classify(
                                li_row[0], api_league.get("type", "League"), api_country.get("name", "World"))
                            await session.execute(text(
                                "UPDATE leagues SET league_type = :lt, team_type = :tt, "
                                "competition_type = :ct, importance = :imp WHERE id = :lid"
                            ), {"lt": api_league.get("type"), "tt": ctx.team_type,
                                "ct": ctx.competition_type, "imp": ctx.importance, "lid": lid})
                            await session.commit()
                            mr.has_league_context = True
                            mr.auto_fixes.append("league_context_classified")
                            ctype = ctx.competition_type
                            ttype = ctx.team_type
            except Exception as e:
                mr.issues.append(f"context_fix_failed: {e}")

        # --- Check 4: Date freshness (already handled in check 1 if API was called) ---
        if not mr.date_is_current and "date_updated" not in mr.auto_fixes:
            mr.date_is_current = True  # Assume current if not checked via API

        # --- Check 5: Sufficient history ---
        if mr.has_team_ids and htid and atid:
            async with db._get_session() as session:
                # Determine which leagues to check
                if ttype == "national_team":
                    league_filter = "l.team_type = 'national_team'"
                else:
                    league_filter = "m.league_id = :lid"

                for role, tid in [("home", htid), ("away", atid)]:
                    q = f"""
                        SELECT COUNT(*) FROM matches m
                        JOIN leagues l ON m.league_id = l.id
                        WHERE (m.home_team_id = :tid OR m.away_team_id = :tid)
                        AND {league_filter}
                        AND m.status = 'FT' AND m.home_goals IS NOT NULL
                    """
                    params = {"tid": str(tid)}
                    if "lid" in league_filter:
                        params["lid"] = lid
                    r_ft = await session.execute(text(q), params)
                    count = r_ft.scalar()
                    if role == "home":
                        mr.home_ft_count = count
                    else:
                        mr.away_ft_count = count

                mr.has_sufficient_history = mr.home_ft_count >= 3 and mr.away_ft_count >= 3
                if not mr.has_sufficient_history:
                    # --- Check 5B: Legacy mapping fix ---
                    # If a team has 0 FT, it might have a legacy name-based mapping
                    # Try to fix by looking up the correct numeric ID from a fixture
                    for role, tid, ft_count in [("home", htid, mr.home_ft_count),
                                                 ("away", atid, mr.away_ft_count)]:
                        if ft_count > 0:
                            continue
                        try:
                            # Check if this team has a legacy (non-numeric) mapping
                            r_legacy = await session.execute(text(
                                "SELECT external_id FROM team_external_mappings "
                                "WHERE internal_team_id = :tid AND external_id !~ '^[0-9]+$' LIMIT 1"
                            ), {"tid": str(tid)})
                            legacy_row = r_legacy.fetchone()
                            if not legacy_row:
                                continue

                            # Find a fixture this team plays in to get correct API team_id
                            r_fix = await session.execute(text(
                                "SELECT external_id, "
                                "CASE WHEN home_team_id = :tid THEN 'home' ELSE 'away' END as role "
                                "FROM matches WHERE (home_team_id = :tid OR away_team_id = :tid) "
                                "AND external_id IS NOT NULL LIMIT 1"
                            ), {"tid": str(tid)})
                            fix_row = r_fix.fetchone()
                            if not fix_row:
                                continue

                            resp = await api_client._make_request("GET", "/fixtures",
                                params={"id": str(fix_row[0])})
                            if not resp.success or not resp.data or not resp.data.get("response"):
                                continue

                            api_fix = resp.data["response"][0]
                            correct_api_id = api_fix["teams"][fix_row[1]]["id"]

                            # Check if correct numeric mapping exists
                            r_num = await session.execute(text(
                                "SELECT internal_team_id FROM team_external_mappings "
                                "WHERE external_id = :eid AND source = 'api_football' LIMIT 1"
                            ), {"eid": str(correct_api_id)})
                            num_row = r_num.fetchone()

                            if num_row:
                                correct_tid = num_row[0]
                                if str(correct_tid) != str(tid):
                                    # Remap matches and update the match we're checking
                                    await session.execute(text(
                                        "UPDATE matches SET home_team_id = :new WHERE home_team_id = :old"
                                    ), {"new": correct_tid, "old": tid})
                                    await session.execute(text(
                                        "UPDATE matches SET away_team_id = :new WHERE away_team_id = :old"
                                    ), {"new": correct_tid, "old": tid})
                                    if role == "home":
                                        htid = correct_tid
                                    else:
                                        atid = correct_tid
                                # Delete legacy mapping
                                await session.execute(text(
                                    "DELETE FROM team_external_mappings "
                                    "WHERE internal_team_id = :tid AND external_id = :eid"
                                ), {"tid": tid, "eid": legacy_row[0]})
                            else:
                                # Update legacy to numeric
                                await session.execute(text(
                                    "UPDATE team_external_mappings SET external_id = :new "
                                    "WHERE internal_team_id = :tid AND external_id = :old"
                                ), {"new": str(correct_api_id), "tid": tid, "old": legacy_row[0]})

                            await session.commit()
                            mr.auto_fixes.append(f"legacy_mapping_fixed_{role}")

                            # Recount FT matches
                            r_recount = await session.execute(text(f"""
                                SELECT COUNT(*) FROM matches m
                                JOIN leagues l ON m.league_id = l.id
                                WHERE (m.home_team_id = :tid OR m.away_team_id = :tid)
                                AND {league_filter}
                                AND m.status = 'FT' AND m.home_goals IS NOT NULL
                            """), {"tid": str(htid if role == "home" else atid),
                                   **({"lid": lid} if "lid" in league_filter else {})})
                            new_count = r_recount.scalar()
                            if role == "home":
                                mr.home_ft_count = new_count
                            else:
                                mr.away_ft_count = new_count
                        except Exception:
                            pass

                    # Re-evaluate after fixes
                    mr.has_sufficient_history = mr.home_ft_count >= 3 and mr.away_ft_count >= 3
                    if not mr.has_sufficient_history:
                        # --- Check 5C: Backfill team history from previous league ---
                        # If a team has few FT (e.g. just promoted), fetch their
                        # recent fixtures from API regardless of league
                        for role, tid, ft_count in [("home", htid, mr.home_ft_count),
                                                     ("away", atid, mr.away_ft_count)]:
                            if ft_count >= 3:
                                continue
                            try:
                                # Get team's API id
                                r_api = await session.execute(text(
                                    "SELECT external_id FROM team_external_mappings "
                                    "WHERE internal_team_id = :tid AND external_id ~ '^[0-9]+$' LIMIT 1"
                                ), {"tid": str(tid)})
                                api_row = r_api.fetchone()
                                if not api_row:
                                    continue
                                team_api_id = api_row[0]

                                # Fetch last 20 FT fixtures for this team (1 API call)
                                resp = await api_client._make_request("GET", "/fixtures", params={
                                    "team": str(team_api_id), "last": "20"
                                })
                                if not resp.success or not resp.data:
                                    continue

                                fixtures = resp.data.get("response", [])
                                imported = 0
                                for fix in fixtures:
                                    if fix["fixture"]["status"]["short"] != "FT":
                                        continue
                                    fid = fix["fixture"]["id"]
                                    # Skip if already in DB
                                    r_ex = await session.execute(text(
                                        "SELECT 1 FROM match_external_mappings "
                                        "WHERE source='api_football' AND external_id=:fid"
                                    ), {"fid": fid})
                                    if r_ex.fetchone():
                                        continue

                                    # Ensure league exists
                                    fix_league_id = fix["league"]["id"]
                                    fix_league_name = fix["league"]["name"]
                                    fix_season = fix["league"]["season"]
                                    r_lg = await session.execute(text(
                                        "SELECT id FROM leagues WHERE external_id=:eid AND season=:s LIMIT 1"
                                    ), {"eid": fix_league_id, "s": fix_season})
                                    lg_row = r_lg.fetchone()
                                    if not lg_row:
                                        from src.domain.services.competitive_context_classifier import CompetitiveContextClassifier
                                        fix_country = fix["league"].get("country", "Unknown")
                                        fix_type = fix["league"].get("type", "League")
                                        ctx = CompetitiveContextClassifier.classify(fix_league_id, fix_type, fix_country)
                                        r_new_lg = await session.execute(text(
                                            "INSERT INTO leagues (id, external_id, name, country, season, "
                                            "league_type, team_type, competition_type, importance) "
                                            "VALUES (gen_random_uuid(), :eid, :name, :country, :season, "
                                            ":lt, :tt, :ct, :imp) RETURNING id"
                                        ), {"eid": fix_league_id, "name": fix_league_name,
                                            "country": fix_country, "season": fix_season,
                                            "lt": fix_type, "tt": ctx.team_type,
                                            "ct": ctx.competition_type, "imp": ctx.importance})
                                        db_league_id = r_new_lg.scalar()
                                        # Create league mapping
                                        await session.execute(text(
                                            "INSERT INTO league_external_mappings "
                                            "(internal_league_id, source, external_id) "
                                            "VALUES (:lid, 'api_football', :eid) ON CONFLICT DO NOTHING"
                                        ), {"lid": db_league_id, "eid": fix_league_id})
                                    else:
                                        db_league_id = lg_row[0]

                                    # Resolve team IDs for both teams in fixture
                                    home_uuid = away_uuid = None
                                    for frole, fapi_tid, fname in [
                                        ("home", fix["teams"]["home"]["id"], fix["teams"]["home"]["name"]),
                                        ("away", fix["teams"]["away"]["id"], fix["teams"]["away"]["name"])]:
                                        r_tm = await session.execute(text(
                                            "SELECT internal_team_id FROM team_external_mappings "
                                            "WHERE source='api_football' AND external_id=:eid LIMIT 1"
                                        ), {"eid": str(fapi_tid)})
                                        tm = r_tm.fetchone()
                                        if tm:
                                            ftid = tm[0]
                                        else:
                                            ftid = uuid4()
                                            await session.execute(text(
                                                "INSERT INTO team_external_mappings "
                                                "(internal_team_id, source, external_id, team_name, "
                                                "team_name_normalized, season) "
                                                "VALUES (:tid, 'api_football', :eid, :n, :nn, :s) "
                                                "ON CONFLICT DO NOTHING"
                                            ), {"tid": ftid, "eid": str(fapi_tid), "n": fname,
                                                "nn": normalize_name(fname), "s": fix_season})
                                        if frole == "home":
                                            home_uuid = ftid
                                        else:
                                            away_uuid = ftid

                                    # Insert match
                                    fecha_str = fix["fixture"]["date"]
                                    fecha_utc = datetime.fromisoformat(
                                        fecha_str.replace("Z", "+00:00")).replace(tzinfo=None)
                                    await session.execute(text(
                                        "INSERT INTO matches (id, external_id, league_id, league_name, "
                                        "home_team, away_team, home_team_normalized, away_team_normalized, "
                                        "home_team_id, away_team_id, fecha, status, home_goals, away_goals) "
                                        "VALUES (gen_random_uuid(), :eid, :lid, :ln, :h, :a, :hn, :an, "
                                        ":htid, :atid, :f, :s, :hg, :ag) "
                                        "ON CONFLICT (external_id) DO NOTHING RETURNING id"
                                    ), {"eid": fid, "lid": db_league_id, "ln": fix_league_name,
                                        "h": fix["teams"]["home"]["name"],
                                        "a": fix["teams"]["away"]["name"],
                                        "hn": normalize_name(fix["teams"]["home"]["name"]),
                                        "an": normalize_name(fix["teams"]["away"]["name"]),
                                        "htid": home_uuid, "atid": away_uuid,
                                        "f": fecha_utc, "s": "FT",
                                        "hg": fix["goals"]["home"], "ag": fix["goals"]["away"]})
                                    r_new = await session.execute(text(
                                        "SELECT id FROM matches WHERE external_id = :eid"
                                    ), {"eid": fid})
                                    new_mid = r_new.fetchone()
                                    if new_mid:
                                        await session.execute(text(
                                            "INSERT INTO match_external_mappings "
                                            "(internal_match_id, source, external_id) "
                                            "VALUES (:mid, 'api_football', :fid) "
                                            "ON CONFLICT DO NOTHING"
                                        ), {"mid": new_mid[0], "fid": fid})
                                    imported += 1

                                if imported > 0:
                                    await session.commit()
                                    mr.auto_fixes.append(f"history_backfilled_{role}({imported}_matches)")

                                # Recount — now check ALL leagues for this team (not just current)
                                r_recount = await session.execute(text("""
                                    SELECT COUNT(*) FROM matches m
                                    WHERE (m.home_team_id = :tid OR m.away_team_id = :tid)
                                    AND m.status = 'FT' AND m.home_goals IS NOT NULL
                                """), {"tid": str(tid)})
                                new_count = r_recount.scalar()
                                if role == "home":
                                    mr.home_ft_count = new_count
                                else:
                                    mr.away_ft_count = new_count
                            except Exception as e:
                                logger.warning(f"History backfill failed for {role}: {e}")

                        # Final re-evaluate
                        mr.has_sufficient_history = mr.home_ft_count >= 3 and mr.away_ft_count >= 3
                        if not mr.has_sufficient_history:
                            mr.issues.append(f"insufficient_history(home={mr.home_ft_count},away={mr.away_ft_count})")

        # --- Determine readiness ---
        mr.is_ready = (
            mr.has_team_ids
            and mr.has_league_mapping
            and mr.has_league_context
            and mr.has_sufficient_history
        )

        if mr.is_ready:
            result.ready.append(mr)
        else:
            result.blocked.append(mr)

        result.total_auto_fixes += len(mr.auto_fixes)
        result.total_issues += len(mr.issues)

    # --- Persist to match_readiness ---
    async with db._get_session() as session:
        for mr in result.ready + result.blocked:
            await session.execute(text("""
                INSERT INTO match_readiness
                    (match_id, check_date, is_ready, has_team_ids, has_league_mapping,
                     has_league_context, has_sufficient_history, home_ft_count, away_ft_count,
                     date_is_current, auto_fixes, issues)
                VALUES
                    (:mid, :cd, :ready, :tid, :lm, :lc, :sh, :hft, :aft, :dic, :af, :iss)
                ON CONFLICT (match_id, check_date) DO UPDATE SET
                    is_ready = EXCLUDED.is_ready,
                    has_team_ids = EXCLUDED.has_team_ids,
                    has_league_mapping = EXCLUDED.has_league_mapping,
                    has_league_context = EXCLUDED.has_league_context,
                    has_sufficient_history = EXCLUDED.has_sufficient_history,
                    home_ft_count = EXCLUDED.home_ft_count,
                    away_ft_count = EXCLUDED.away_ft_count,
                    date_is_current = EXCLUDED.date_is_current,
                    auto_fixes = EXCLUDED.auto_fixes,
                    issues = EXCLUDED.issues
            """), {
                "mid": mr.match_id, "cd": target_date, "ready": mr.is_ready,
                "tid": mr.has_team_ids, "lm": mr.has_league_mapping,
                "lc": mr.has_league_context, "sh": mr.has_sufficient_history,
                "hft": mr.home_ft_count, "aft": mr.away_ft_count,
                "dic": mr.date_is_current,
                "af": mr.auto_fixes if mr.auto_fixes else None,
                "iss": mr.issues if mr.issues else None,
            })
        await session.commit()

    return result
