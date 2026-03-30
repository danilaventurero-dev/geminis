"""
Backfill last pre-match odds from API-Football.

Para cada pick en value_picks:
1. Busca el fixture_id via match_external_mappings
2. Consulta API-Football /odds?fixture=XXXXX
3. Extrae la última cuota disponible para la goal_line y bet_type del pick
4. Guarda en value_picks.last_prematch_odds

Uso:
    py scripts/backfill_last_prematch_odds.py [--dry-run] [--limit N]
"""

import asyncio
import argparse
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
load_dotenv()

from src.config_models import APIConfig
from src.api_client import APIClient
from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from sqlalchemy import text


async def ensure_column(session):
    """Add last_prematch_odds column if it doesn't exist."""
    result = await session.execute(text(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_name = 'value_picks' AND column_name = 'last_prematch_odds'"
    ))
    if not result.fetchone():
        print("Agregando columna last_prematch_odds a value_picks...")
        await session.execute(text(
            "ALTER TABLE value_picks ADD COLUMN last_prematch_odds NUMERIC(6,2)"
        ))
        await session.commit()
        print("  ✓ Columna agregada")
    else:
        print("  ✓ Columna last_prematch_odds ya existe")


def extract_odds_for_pick(response_data, goal_line, bet_type, bookmaker_pref="Bet365"):
    """
    Extract the relevant odds from API-Football /odds response.
    Looks for 'Goals Over/Under' bet and matches goal_line + over/under.
    """
    response_list = response_data.get("response", [])
    if not response_list:
        return None, None

    fixture_odds = response_list[0]
    bookmakers = fixture_odds.get("bookmakers", [])

    # Prefer Bet365, then fallback to any
    ordered = []
    others = []
    for bm in bookmakers:
        if bm.get("name", "").lower() == bookmaker_pref.lower():
            ordered.insert(0, bm)
        else:
            others.append(bm)
    ordered.extend(others)

    target_line = str(goal_line)
    target_prefix = "Over" if bet_type.lower() == "over" else "Under"

    for bm in ordered:
        for bet in bm.get("bets", []):
            if "over/under" not in bet.get("name", "").lower():
                continue
            for val in bet.get("values", []):
                val_str = str(val.get("value", ""))
                if val_str.startswith(target_prefix) and target_line in val_str:
                    try:
                        return float(val.get("odd")), bm.get("name")
                    except (ValueError, TypeError):
                        continue
    return None, None


async def main():
    parser = argparse.ArgumentParser(description="Backfill last pre-match odds")
    parser.add_argument("--dry-run", action="store_true", help="Solo mostrar, no actualizar DB")
    parser.add_argument("--limit", type=int, default=0, help="Limitar fixtures a consultar")
    args = parser.parse_args()

    config_manager = ConfigurationManager.load()
    config = config_manager._config
    db = DatabaseManager(config.database)
    await db.initialize()

    api_config = APIConfig(
        api_key=os.getenv("API_FOOTBALL_KEY"),
        api_url="https://v3.football.api-sports.io",
        rate_limit_per_minute=30,
        timeout=30.0,
    )
    api_client = APIClient(api_config)

    try:
        async with db._get_session() as session:
            await ensure_column(session)

            # Get picks without last_prematch_odds
            result = await session.execute(text(
                "SELECT vp.pick_id, vp.home_team, vp.away_team, vp.goal_line, "
                "vp.bet_type, vp.opening_odds, vp.match_date, "
                "mem.external_id as fixture_id "
                "FROM value_picks vp "
                "JOIN match_external_mappings mem "
                "ON vp.match_id = mem.internal_match_id "
                "AND mem.source = 'api_football' "
                "WHERE vp.last_prematch_odds IS NULL "
                "ORDER BY vp.match_date DESC"
            ))
            picks = result.fetchall()
            print(f"\nPicks sin last_prematch_odds: {len(picks)}")

            if not picks:
                print("✅ Todos los picks ya tienen last_prematch_odds")
                return

            # Group by fixture_id
            fixture_picks = {}
            for pick in picks:
                fid = str(pick[7])
                if fid not in fixture_picks:
                    fixture_picks[fid] = []
                fixture_picks[fid].append(pick)

            fixture_ids = list(fixture_picks.keys())
            if args.limit > 0:
                fixture_ids = fixture_ids[:args.limit]

            print(f"Fixtures únicos a consultar: {len(fixture_ids)}")
            if args.limit > 0:
                print(f"  (limitado a {args.limit})")

            updated = 0
            skipped = 0
            errors = 0

            for i, fixture_id in enumerate(fixture_ids):
                picks_for_fixture = fixture_picks[fixture_id]
                sample = picks_for_fixture[0]
                match_label = f"{sample[1]} vs {sample[2]}"

                print(f"\n[{i+1}/{len(fixture_ids)}] Fixture {fixture_id}: {match_label}")

                try:
                    response = await api_client._make_request(
                        method="GET",
                        endpoint="/odds",
                        params={"fixture": fixture_id},
                    )

                    if not response.success or not response.data:
                        print(f"  ⚠ Sin datos de odds")
                        skipped += len(picks_for_fixture)
                        continue

                    for pick in picks_for_fixture:
                        pick_id = pick[0]
                        goal_line = float(pick[3])
                        bet_type = pick[4]
                        opening_odds = float(pick[5])

                        last_odds, bm_name = extract_odds_for_pick(
                            response.data, goal_line, bet_type
                        )

                        if last_odds:
                            diff = last_odds - opening_odds
                            arrow = "↑" if diff > 0.005 else "↓" if diff < -0.005 else "="
                            print(f"  GL{goal_line} {bet_type}: opening={opening_odds:.2f} → last={last_odds:.2f} ({arrow}{abs(diff):.2f}) [{bm_name}]")

                            if not args.dry_run:
                                await session.execute(text(
                                    "UPDATE value_picks SET last_prematch_odds = :odds, "
                                    "updated_at = CURRENT_TIMESTAMP "
                                    "WHERE pick_id = :pick_id"
                                ), {"odds": last_odds, "pick_id": pick_id})
                            updated += 1
                        else:
                            print(f"  GL{goal_line} {bet_type}: no encontrada en respuesta")
                            skipped += 1

                except Exception as e:
                    print(f"  ❌ Error: {e}")
                    errors += len(picks_for_fixture)

            if not args.dry_run:
                await session.commit()

            print(f"\n{'='*60}")
            print(f"RESUMEN")
            print(f"{'='*60}")
            print(f"  Actualizados: {updated}")
            print(f"  Sin datos:    {skipped}")
            print(f"  Errores:      {errors}")
            if args.dry_run:
                print(f"  (DRY RUN - nada guardado en DB)")

    finally:
        await api_client.close()
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
