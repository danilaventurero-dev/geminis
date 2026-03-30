"""
Validación diaria antes de ejecutar el workflow.

Este script verifica:
1. Mappings de partidos del día
2. Mappings de equipos
3. Datos históricos suficientes
4. Duplicados de team_ids

Uso:
    py daily_validation.py              # Validar hoy
    py daily_validation.py --tomorrow   # Validar mañana
"""

import asyncio
import os
import sys
from datetime import timedelta
from dotenv import load_dotenv
from sqlalchemy import text
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from src.timezone_utils import get_chile_today, get_chile_day_range_utc

load_dotenv()

async def main():
    tomorrow = '--tomorrow' in sys.argv
    
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        min_pool_size=2,
        max_pool_size=5
    ))
    await db.initialize()
    
    today_chile = get_chile_today()
    target_date = today_chile + timedelta(days=1 if tomorrow else 0)
    start_utc, end_utc = get_chile_day_range_utc(target_date)
    
    date_label = "MAÑANA" if tomorrow else "HOY"
    
    print("=" * 80)
    print(f"VALIDACIÓN DIARIA - {date_label} {target_date}")
    print("=" * 80 + "\n")
    
    issues = []
    
    async with db._get_session() as session:
        # 1. Verificar partidos
        query = text("""
            SELECT COUNT(*) FROM matches
            WHERE fecha >= :start_utc AND fecha <= :end_utc
            AND status = 'NS'
        """)
        result = await session.execute(query, {'start_utc': start_utc, 'end_utc': end_utc})
        match_count = result.scalar()
        
        print(f"1. Partidos programados: {match_count}")
        
        if match_count == 0:
            print("   ⚠️  No hay partidos programados\n")
        else:
            # 2. Verificar mappings de partidos
            query = text("""
                SELECT COUNT(*) FROM matches m
                WHERE m.fecha >= :start_utc AND m.fecha <= :end_utc
                AND m.status = 'NS'
                AND NOT EXISTS (
                    SELECT 1 FROM match_external_mappings mem
                    WHERE mem.internal_match_id = m.id
                    AND mem.source = 'api_football'
                )
            """)
            result = await session.execute(query, {'start_utc': start_utc, 'end_utc': end_utc})
            matches_without_mapping = result.scalar()
            
            if matches_without_mapping > 0:
                print(f"   ❌ {matches_without_mapping} partidos sin mapping a API-Football")
                issues.append(f"{matches_without_mapping} partidos sin mapping")
            else:
                print(f"   ✅ Todos los partidos tienen mapping")
            
            # 3. Verificar equipos con datos insuficientes
            query = text("""
                WITH target_teams AS (
                    SELECT DISTINCT unnest(ARRAY[home_team_id, away_team_id]) as team_id
                    FROM matches
                    WHERE fecha >= :start_utc AND fecha <= :end_utc
                    AND status = 'NS'
                    AND home_team_id IS NOT NULL
                )
                SELECT COUNT(*) FROM target_teams tt
                WHERE (
                    SELECT COUNT(DISTINCT m.id)
                    FROM matches m
                    WHERE (m.home_team_id = tt.team_id OR m.away_team_id = tt.team_id)
                    AND m.status = 'FT'
                    AND m.home_goals IS NOT NULL
                ) < 20
            """)
            result = await session.execute(query, {'start_utc': start_utc, 'end_utc': end_utc})
            teams_insufficient_data = result.scalar()
            
            if teams_insufficient_data > 0:
                print(f"   ⚠️  {teams_insufficient_data} equipos con <20 partidos históricos")
                issues.append(f"{teams_insufficient_data} equipos con datos insuficientes")
            else:
                print(f"   ✅ Todos los equipos tienen datos suficientes")
            
            # 4. Verificar duplicados potenciales
            query = text("""
                WITH team_stats AS (
                    SELECT 
                        tem.internal_team_id,
                        tem.team_name,
                        COUNT(DISTINCT m.id) as match_count
                    FROM team_external_mappings tem
                    LEFT JOIN matches m ON (
                        m.home_team_id = tem.internal_team_id 
                        OR m.away_team_id = tem.internal_team_id
                    )
                    AND m.status = 'FT'
                    AND m.home_goals IS NOT NULL
                    WHERE tem.source = 'api_football'
                    GROUP BY tem.internal_team_id, tem.team_name
                    HAVING COUNT(DISTINCT m.id) < 20
                )
                SELECT COUNT(*) FROM team_stats
            """)
            result = await session.execute(query)
            potential_duplicates = result.scalar()
            
            if potential_duplicates > 5:
                print(f"   ⚠️  {potential_duplicates} equipos con <20 partidos (posibles duplicados)")
                print(f"      Ejecutar: py auto_consolidate_teams.py")
                issues.append(f"{potential_duplicates} posibles duplicados")
            else:
                print(f"   ✅ Pocos equipos con datos insuficientes ({potential_duplicates})")
            
            print()
    
    await db.close()
    
    # Resumen
    print("=" * 80)
    if issues:
        print("⚠️  VALIDACIÓN CON ADVERTENCIAS")
        print("=" * 80)
        for issue in issues:
            print(f"  • {issue}")
        print("\nRecomendación: Revisar y corregir antes de ejecutar el workflow\n")
        sys.exit(1)
    else:
        print("✅ VALIDACIÓN EXITOSA - SISTEMA LISTO")
        print("=" * 80 + "\n")
        sys.exit(0)

if __name__ == "__main__":
    asyncio.run(main())
