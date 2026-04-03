"""
Comando CLI para auditoría de identidad canónica.

Genera reportes de salud del sistema de identidad y aplica
auto-fixes conservadores.
"""

import asyncio
import os

from dotenv import load_dotenv


class AuditCommand:
    """Comando para auditoría de identidad del sistema."""

    def run(self, args):
        """Ejecutar comando de auditoría.

        Args:
            args: Argumentos del CLI.

        Returns:
            Exit code (0 = success, 1 = error).
        """
        try:
            if getattr(args, "identity", False):
                fix = getattr(args, "fix", False)
                asyncio.run(self._identity_audit(fix=fix))
            else:
                print("\nUso: py cli.py audit --identity [--fix]\n")
                return 1
            return 0
        except Exception as e:
            print(f"\n❌ Error en auditoría: {e}\n")
            return 1

    async def _create_use_case(self):
        """Crear IdentityAuditUseCase con dependencias inicializadas."""
        load_dotenv()
        from src.config_models import DatabaseConfig
        from src.database_manager import DatabaseManager
        from src.application.identity_audit_use_case import IdentityAuditUseCase

        db = DatabaseManager(DatabaseConfig(
            host=os.getenv("DB_HOST", "localhost"),
            port=int(os.getenv("DB_PORT", 5432)),
            database=os.getenv("DB_NAME", "sports_betting"),
            user=os.getenv("DB_USER", "postgres"),
            password=os.getenv("DB_PASSWORD", "root"),
            min_pool_size=1,
            max_pool_size=5,
        ))
        await db.initialize()

        use_case = IdentityAuditUseCase(db)
        return use_case, db

    async def _identity_audit(self, fix: bool = False):
        """Generar reporte de identidad y opcionalmente aplicar fixes."""
        use_case, db = await self._create_use_case()
        try:
            report = await use_case.generate_report()
            self._format_report(report)

            anomalies = await use_case.detect_anomalies()
            if anomalies:
                self._format_anomalies(anomalies)

            if fix:
                print("\n🔧 APLICANDO AUTO-FIXES...\n")
                fixes = await use_case.auto_fix()
                for f in fixes:
                    print(f"  ✅ {f}")
                print()
            else:
                fixable = sum(1 for a in anomalies if a.auto_fixable)
                if fixable > 0:
                    print(
                        f"Run `py cli.py audit --identity --fix` "
                        f"to auto-fix {fixable} issues.\n"
                    )
        finally:
            await db.close()

    @staticmethod
    def _format_report(report):
        """Formatear reporte de salud con indicadores de estado."""
        print(f"\n{'='*40}")
        print("IDENTITY HEALTH REPORT")
        print(f"{'='*40}\n")

        # Leagues
        print("LEAGUES:")
        tl = report.total_canonical_leagues
        lm = report.leagues_with_mapping
        print(f"  Total canonical leagues: {tl}")
        print(
            f"  With source mapping: {lm}/{tl} "
            f"{'✅' if lm == tl else '⚠️'}"
        )
        sd = report.leagues_with_season_drift
        print(
            f"  Season current: {tl - sd}/{tl} "
            f"{'✅' if sd == 0 else f'⚠️ ({sd} with drift)'}"
        )
        sl = report.stale_leagues
        print(
            f"  Stale (>30 days): {sl} "
            f"{'✅' if sl == 0 else '⚠️'}"
        )

        # Teams
        print("\nTEAMS:")
        tt = report.total_canonical_teams
        tm = report.teams_with_mapping
        print(f"  Total canonical teams: {tt}")
        print(
            f"  With source mapping: {tm}/{tt} "
            f"{'✅' if tm == tt else '⚠️'}"
        )
        ft = report.fragmented_teams
        print(
            f"  Fragmented IDs: {ft} "
            f"{'✅' if ft == 0 else '⚠️'}"
        )

        # Matches
        print("\nMATCHES:")
        total = report.total_matches
        ext = report.matches_with_external_mapping
        can = report.matches_with_canonical_league
        teams = report.matches_with_valid_team_ids
        ghosts = report.ghost_matches
        nm = report.league_name_mismatches
        print(f"  Total: {total:,}")
        print(
            f"  With external mapping: {ext:,}/{total:,} "
            f"{'✅' if ext == total else '⚠️'}"
        )
        print(
            f"  With canonical league: {can:,}/{total:,} "
            f"{'✅' if can == total else '⚠️'}"
        )
        print(
            f"  With valid team IDs: {teams:,}/{total:,} "
            f"{'✅' if teams == total else '⚠️'}"
        )
        print(
            f"  Ghost matches: {ghosts} "
            f"{'✅' if ghosts == 0 else '❌'}"
        )
        print(
            f"  Name mismatches: {nm} "
            f"{'✅' if nm == 0 else '⚠️'}"
        )
        print()

    @staticmethod
    def _format_anomalies(anomalies):
        """Formatear lista de anomalías detectadas."""
        severity_icon = {"error": "❌", "warning": "⚠️", "info": "ℹ️"}
        print("ANOMALIES DETECTED:")
        # Group by category
        by_cat = {}
        for a in anomalies:
            by_cat.setdefault(a.category, []).append(a)

        for cat, items in by_cat.items():
            print(f"\n  {cat.upper()} ({len(items)}):")
            for item in items[:10]:  # Show max 10 per category
                icon = severity_icon.get(item.severity, "?")
                fix_tag = " [auto-fixable]" if item.auto_fixable else ""
                print(f"    {icon} {item.description}{fix_tag}")
            if len(items) > 10:
                print(f"    ... and {len(items) - 10} more")
