"""
Script de re-sincronización de xG real desde API-Football (Task 4.2).

Consulta partidos FT con mapping a API-Football, llama a /fixtures?id={id}
para extraer score.xg.home / score.xg.away, y actualiza home_xg/away_xg.

Uso:
    py scripts/resync_real_xg.py [--batch-size 100] [--dry-run] [--force] [--all]

--force: Re-procesar TODOS los FT (incluso con xG existente), para corregir
         datos contaminados del pipeline anterior.

Rate limit: respeta 100 req/min con sleep entre requests.
Retry: backoff exponencial (3 intentos) para errores de red.
Pausa 60s al recibir HTTP 429.
"""

import asyncio
import os
import sys
import time
import argparse
import logging

from dotenv import load_dotenv

load_dotenv()

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.database_manager import DatabaseManager
from src.config_models import APIConfig
from src.api_client import APIClient

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


class XgResyncService:
    """Servicio para re-sincronizar xG real desde API-Football."""

    def __init__(self, db: DatabaseManager, api: APIClient, dry_run: bool = False, force: bool = False):
        self.db = db
        self.api = api
        self.dry_run = dry_run
        self.force = force
        # Stats
        self.updated = 0
        self.no_xg = 0
        self.errors = 0
        self.skipped = 0
        self.api_calls = 0

    async def get_matches_to_resync(self, batch_size: int = 100):
        """Obtiene partidos FT con mapping API-Football que necesitan xG.

        Si self.force=True, re-procesa TODOS los FT con mapping (incluso
        los que ya tienen xG), para corregir datos contaminados.
        """
        async with self.db._get_session() as session:
            from sqlalchemy import text

            null_filter = "" if self.force else "AND m.home_xg IS NULL"

            rows = await session.execute(text(f"""
                SELECT m.id, mem.external_id::int as fixture_id,
                       m.home_team, m.away_team, m.home_xg, m.away_xg
                FROM matches m
                INNER JOIN match_external_mappings mem
                    ON mem.internal_match_id = m.id
                    AND mem.source = 'api_football'
                WHERE m.status = 'FT'
                {null_filter}
                ORDER BY m.fecha DESC
                LIMIT :limit
            """), {'limit': batch_size})
            return rows.fetchall()

    async def fetch_xg_from_api(self, fixture_id: int) -> dict:
        """Llama a API-Football /fixtures?id={id} y extrae xG.

        Returns:
            dict con 'home_xg', 'away_xg' (float o None), 'error' (str o None)
        """
        for attempt in range(3):
            try:
                self.api_calls += 1
                response = await self.api._make_request(
                    "GET", "/fixtures", params={"id": fixture_id}
                )

                if not response.success:
                    if response.status_code == 429:
                        logger.warning("Rate limit 429, esperando 60s...")
                        await asyncio.sleep(60)
                        continue
                    return {'home_xg': None, 'away_xg': None,
                            'error': f"HTTP {response.status_code}: {response.error}"}

                data = response.data
                if not data or 'response' not in data or not data['response']:
                    return {'home_xg': None, 'away_xg': None,
                            'error': "Respuesta vacía"}

                fixture = data['response'][0]
                score = fixture.get('score', {})
                # xG está en score.xg (no siempre disponible)
                xg_data = score.get('xg', {}) if score else {}

                home_xg = xg_data.get('home') if xg_data else None
                away_xg = xg_data.get('away') if xg_data else None

                # Convertir a float si no es None
                if home_xg is not None:
                    home_xg = float(home_xg)
                if away_xg is not None:
                    away_xg = float(away_xg)

                return {'home_xg': home_xg, 'away_xg': away_xg, 'error': None}

            except Exception as e:
                wait = 2 ** attempt
                logger.warning(f"Error fixture {fixture_id} (intento {attempt+1}/3): {e}. "
                               f"Retry en {wait}s...")
                await asyncio.sleep(wait)

        return {'home_xg': None, 'away_xg': None, 'error': "Max retries exceeded"}

    async def update_match_xg(self, match_id, home_xg: float, away_xg: float):
        """Actualiza home_xg y away_xg en la DB."""
        if self.dry_run:
            return
        async with self.db._get_session() as session:
            from sqlalchemy import text
            await session.execute(text("""
                UPDATE matches
                SET home_xg = :home_xg, away_xg = :away_xg
                WHERE id = :match_id
            """), {'match_id': match_id, 'home_xg': home_xg, 'away_xg': away_xg})
            await session.commit()

    async def resync_batch(self, batch_size: int = 100):
        """Procesa un lote de partidos."""
        matches = await self.get_matches_to_resync(batch_size)

        if not matches:
            logger.info("No hay partidos pendientes de xG resync.")
            return

        logger.info(f"Procesando {len(matches)} partidos...")
        start = time.time()

        for i, match in enumerate(matches):
            match_id = match[0]
            fixture_id = match[1]
            home_team = match[2]
            away_team = match[3]

            result = await self.fetch_xg_from_api(fixture_id)

            if result['error']:
                self.errors += 1
                logger.error(f"  [{i+1}/{len(matches)}] {home_team} vs {away_team} "
                             f"(fixture {fixture_id}): {result['error']}")
                continue

            if result['home_xg'] is None or result['away_xg'] is None:
                self.no_xg += 1
                logger.debug(f"  [{i+1}/{len(matches)}] {home_team} vs {away_team}: "
                             f"sin xG disponible")
                continue

            await self.update_match_xg(match_id, result['home_xg'], result['away_xg'])
            self.updated += 1

            if (i + 1) % 20 == 0:
                logger.info(f"  ... {i+1}/{len(matches)} procesados "
                            f"(updated={self.updated}, no_xg={self.no_xg}, "
                            f"errors={self.errors})")

            # Rate limit: ~100 req/min → 0.6s entre requests
            await asyncio.sleep(0.6)

        elapsed = time.time() - start
        logger.info(
            f"\nResync completado en {elapsed:.1f}s:\n"
            f"  Actualizados: {self.updated}\n"
            f"  Sin xG disponible: {self.no_xg}\n"
            f"  Errores: {self.errors}\n"
            f"  API calls: {self.api_calls}"
        )

    async def clean_future_xg(self):
        """Limpia home_xg/away_xg de partidos NS (futuros) dejándolos como NULL."""
        async with self.db._get_session() as session:
            from sqlalchemy import text
            result = await session.execute(text("""
                UPDATE matches
                SET home_xg = NULL, away_xg = NULL
                WHERE status = 'NS'
                AND (home_xg IS NOT NULL OR away_xg IS NOT NULL)
                RETURNING id
            """))
            cleaned = len(result.fetchall())
            await session.commit()
            if cleaned > 0:
                logger.info(f"Limpiados {cleaned} partidos NS con xG espurio.")
            return cleaned


async def main():
    parser = argparse.ArgumentParser(description="Re-sincronizar xG real desde API-Football")
    parser.add_argument("--batch-size", type=int, default=100,
                        help="Partidos por lote (default: 100)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Solo consultar, no actualizar DB")
    parser.add_argument("--clean-future", action="store_true",
                        help="Limpiar xG de partidos futuros (NS)")
    parser.add_argument("--force", action="store_true",
                        help="Re-procesar TODOS los FT, incluso con xG existente")
    parser.add_argument("--all", action="store_true",
                        help="Procesar todos los lotes hasta completar")
    args = parser.parse_args()

    api_key = os.getenv('API_FOOTBALL_KEY')
    if not api_key:
        logger.error("API_FOOTBALL_KEY no configurada en .env")
        sys.exit(1)

    api_config = APIConfig(
        api_key=api_key,
        api_url='https://v3.football.api-sports.io',
        rate_limit_per_minute=100,
    )

    db = DatabaseManager()
    api = APIClient(api_config)

    try:
        service = XgResyncService(db, api, dry_run=args.dry_run, force=args.force)

        if args.clean_future:
            await service.clean_future_xg()

        if args.all:
            # Procesar en lotes hasta que no queden más
            batch_num = 0
            while True:
                batch_num += 1
                logger.info(f"\n=== Lote {batch_num} ===")
                matches = await service.get_matches_to_resync(args.batch_size)
                if not matches:
                    logger.info("No quedan partidos pendientes.")
                    break
                await service.resync_batch(args.batch_size)
        else:
            await service.resync_batch(args.batch_size)

        # Resumen final
        prefix = "[DRY RUN] " if args.dry_run else ""
        logger.info(
            f"\n{prefix}Resumen final:\n"
            f"  Actualizados: {service.updated}\n"
            f"  Sin xG: {service.no_xg}\n"
            f"  Errores: {service.errors}\n"
            f"  API calls: {service.api_calls}"
        )
    finally:
        await api.close()


if __name__ == "__main__":
    asyncio.run(main())
