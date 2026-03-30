"""
Sprint 1 Go/No-Go Report — Cobertura de xG por liga.

Ejecuta CoverageAnalyzer.generate_report() para la temporada actual
y muestra tabla de cobertura, ligas activas/inactivas, y recomendación.

Uso:
    py scripts/sprint1_report.py [--season 2024]
"""

import asyncio
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv
load_dotenv()

from src.configuration_manager import ConfigurationManager
from src.database_manager import DatabaseManager
from src.application.sync.coverage_analyzer import CoverageAnalyzer
from src.domain.models.data_quality_config import DataQualityConfig


async def main():
    parser = argparse.ArgumentParser(description="Sprint 1 Go/No-Go Report")
    parser.add_argument(
        "--season", type=int, default=2024,
        help="Temporada a analizar (default: 2024)",
    )
    parser.add_argument(
        "--min-coverage", type=float, default=70.0,
        help="Cobertura mínima de xG para activar liga (default: 70.0)",
    )
    args = parser.parse_args()

    config_manager = ConfigurationManager.load()
    config = config_manager._config

    db = DatabaseManager(config.database)
    await db.initialize()

    try:
        dq_config = DataQualityConfig(min_xg_coverage_pct=args.min_coverage)
        analyzer = CoverageAnalyzer(db, dq_config)

        report = await analyzer.generate_report(args.season)
        print(report)
    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())
