"""
Comando CLI para gestión del ciclo de vida de ligas.

Subcomandos:
  --status      Mostrar ligas agrupadas por estado
  --evaluate    Ejecutar evaluación de salud
  --set-state   Override manual de estado
  --history     Historial de evaluaciones
"""

import asyncio
import os
from datetime import datetime
from uuid import uuid4

from dotenv import load_dotenv


class LeaguesCommand:
    """Comando para gestión del ciclo de vida de ligas."""

    def run(self, args):
        """Execute leagues command."""
        try:
            if args.status:
                asyncio.run(self._status())
            elif args.evaluate:
                asyncio.run(self._evaluate())
            elif args.set_state:
                slug, state = args.set_state
                asyncio.run(self._set_state(slug, state))
            elif args.history:
                asyncio.run(self._history(args.history))
            else:
                print("❌ Usa --status, --evaluate, --set-state o --history")
                return 1
            return 0
        except Exception as e:
            print(f"\n❌ Error: {e}\n")
            return 1

    async def _get_deps(self):
        """Create dependencies."""
        load_dotenv()
        from src.config_models import DatabaseConfig
        from src.database_manager import DatabaseManager
        from src.infrastructure.database.league_health_repository import (
            LeagueHealthRepositoryImpl,
        )

        db = DatabaseManager(DatabaseConfig(
            host=os.getenv("DB_HOST", "localhost"),
            port=int(os.getenv("DB_PORT", 5432)),
            database=os.getenv("DB_NAME", "sports_betting"),
            user=os.getenv("DB_USER", "postgres"),
            password=os.getenv("DB_PASSWORD", "root"),
            min_pool_size=1,
            max_pool_size=3,
        ))
        await db.initialize()
        repo = LeagueHealthRepositoryImpl(db)
        return db, repo

    async def _status(self):
        """Display all leagues grouped by state."""
        from sqlalchemy import text
        from src.domain.models.league_lifecycle import LeagueState

        db, repo = await self._get_deps()
        try:
            async with db._get_session() as session:
                result = await session.execute(text("""
                    SELECT cl.slug, cl.display_name, cl.league_state,
                           (SELECT COUNT(*) FROM value_picks vp
                            WHERE vp.match_id::uuid IN (
                                SELECT id FROM matches WHERE canonical_league_id = cl.id
                            ) AND vp.result IN ('won', 'lost')) AS resolved
                    FROM canonical_leagues cl
                    ORDER BY cl.league_state, cl.display_name
                """))
                rows = result.fetchall()

            print(f"\n{'='*60}")
            print("LEAGUE STATUS")
            print(f"{'='*60}\n")

            by_state = {}
            for row in rows:
                state = row[2] or "active"
                by_state.setdefault(state, []).append(row)

            icons = {"active": "✅", "watchlist": "⚠️", "sandbox": "🧪", "disabled": "❌"}

            for state in ["active", "watchlist", "sandbox", "disabled"]:
                leagues = by_state.get(state, [])
                icon = icons.get(state, "")
                print(f"{icon} {state.upper()} ({len(leagues)}):")
                for row in leagues:
                    slug, name, _, resolved = row
                    print(f"  {slug:<40} Picks: {resolved}")
                print()
        finally:
            await db.close()

    async def _evaluate(self):
        """Trigger league health evaluation."""
        from src.application.league_lifecycle.evaluate_leagues_use_case import (
            EvaluateLeaguesUseCase,
        )

        db, repo = await self._get_deps()
        try:
            use_case = EvaluateLeaguesUseCase(repo, db)
            transitions = await use_case.execute("scheduled")

            print(f"\n{'='*60}")
            print("EVALUATION RESULTS")
            print(f"{'='*60}\n")

            if transitions:
                for t in transitions:
                    print(f"  {t.league_slug}: {t.old_state.value} → {t.new_state.value}")
                    print(f"    {t.reason}\n")
                print(f"Total transitions: {len(transitions)}")
            else:
                print("No state transitions applied.")
        finally:
            await db.close()

    async def _set_state(self, slug: str, state_str: str):
        """Manual state override with audit record."""
        from src.domain.models.league_lifecycle import (
            HealthEvaluation,
            HealthMetrics,
            LeagueState,
        )
        from src.infrastructure.database.canonical_league_repository import (
            CanonicalLeagueRepositoryImpl,
        )

        # Validate state
        valid_states = {s.value for s in LeagueState}
        if state_str not in valid_states:
            print(f"❌ Invalid state '{state_str}'. Valid: {', '.join(valid_states)}")
            raise SystemExit(1)

        new_state = LeagueState(state_str)
        db, repo = await self._get_deps()
        try:
            league_repo = CanonicalLeagueRepositoryImpl(db)
            league = await league_repo.get_by_slug(slug)
            if not league:
                print(f"❌ League '{slug}' not found")
                raise SystemExit(1)

            old_state = league.league_state

            # Create audit record
            evaluation = HealthEvaluation(
                id=uuid4(),
                canonical_league_id=league.id,
                state_before=old_state,
                state_after=new_state,
                transition_reason=f"Manual override: {old_state.value} → {new_state.value}",
                metrics=HealthMetrics(
                    resolved_picks=0, total_matches=0, roi=None,
                    brier_score=None, hit_rate=None, odds_coverage=None,
                    days_inactive=0, data_integrity_score=None,
                ),
                evaluation_type="manual",
                evaluated_at=datetime.utcnow(),
            )
            await repo.save_evaluation(evaluation)
            await repo.update_league_state(league.id, new_state)

            print(f"✅ {slug}: {old_state.value} → {new_state.value} (manual)")
        finally:
            await db.close()

    async def _history(self, slug: str):
        """Show evaluation history for a league."""
        from src.infrastructure.database.canonical_league_repository import (
            CanonicalLeagueRepositoryImpl,
        )

        db, repo = await self._get_deps()
        try:
            league_repo = CanonicalLeagueRepositoryImpl(db)
            league = await league_repo.get_by_slug(slug)
            if not league:
                print(f"❌ League '{slug}' not found")
                raise SystemExit(1)

            history = await repo.get_evaluation_history(league.id)

            print(f"\n{'='*60}")
            print(f"EVALUATION HISTORY: {league.display_name}")
            print(f"{'='*60}\n")

            if not history:
                print("No evaluations found.")
                return

            for ev in history:
                arrow = "→" if ev.state_before != ev.state_after else "="
                print(f"  {ev.evaluated_at:%Y-%m-%d %H:%M} [{ev.evaluation_type}]")
                print(f"    {ev.state_before.value} {arrow} {ev.state_after.value}")
                print(f"    {ev.transition_reason}")
                m = ev.metrics
                if m.roi is not None:
                    print(f"    ROI: {m.roi:.2%}  Brier: {m.brier_score:.4f}  "
                          f"Picks: {m.resolved_picks}")
                print()
        finally:
            await db.close()
