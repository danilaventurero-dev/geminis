"""
Consolidación v2: Equipos con múltiples UUIDs por variaciones de nombre.
Ejemplo: "Napoli" (id=e330ca63, 8 FT) → consolidar a "SSC Napoli" (id=0821a29d, 36 FT)

Estrategia: Para cada par, el team_id con MÁS partidos históricos gana.
Actualiza home_team_id/away_team_id en matches para usar el UUID ganador.
"""
import asyncio
import os
from dotenv import load_dotenv
load_dotenv()

from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig
from sqlalchemy import text

async def consolidate():
    db_config = DatabaseConfig(
        host=os.getenv('DB_HOST', 'localhost'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME', 'sports_betting'),
        user=os.getenv('DB_USER', 'postgres'),
        password=os.getenv('DB_PASSWORD', 'root'),
        min_pool_size=1, max_pool_size=5
    )
    db = DatabaseManager(db_config)
    
    async with db._get_session() as session:
        # Find teams that share the same API-Football team ID but have different UUIDs
        print(f"{'='*80}")
        print("BUSCANDO EQUIPOS CON MÚLTIPLES UUIDs (mismo API-Football team)")
        print(f"{'='*80}\n")

        # Strategy: Find team_ids that appear in the same league but with few matches,
        # and match them to team_ids with more matches for the same team
        # We use team_external_mappings to find teams with same external_id but different internal_team_id
        
        dup_query = text("""
            SELECT t1.internal_team_id as id1, t1.team_name as name1, t1.external_id as ext1,
                   t2.internal_team_id as id2, t2.team_name as name2, t2.external_id as ext2
            FROM team_external_mappings t1
            JOIN team_external_mappings t2 
                ON t1.external_id = t2.external_id 
                AND t1.source = t2.source
                AND t1.internal_team_id != t2.internal_team_id
            WHERE t1.source = 'api_football'
            ORDER BY t1.external_id
        """)
        dup_result = await session.execute(dup_query)
        dup_rows = dup_result.fetchall()
        
        if dup_rows:
            print(f"Encontrados {len(dup_rows)} pares con mismo external_id:\n")
            for r in dup_rows:
                print(f"  ext_id={r.ext1}: {r.name1} ({r.id1}) vs {r.name2} ({r.id2})")
        else:
            print("No hay duplicados por external_id en team_external_mappings.")
            print("Buscando por similitud de nombre...\n")
        
        # Alternative: Find by looking at matches table directly
        # Teams that appear in same league with few matches vs many matches
        problem_query = text("""
            WITH team_match_counts AS (
                SELECT team_id, league_id, COUNT(*) as match_count
                FROM (
                    SELECT home_team_id as team_id, league_id FROM matches WHERE status = 'FT' AND home_goals IS NOT NULL
                    UNION ALL
                    SELECT away_team_id as team_id, league_id FROM matches WHERE status = 'FT' AND home_goals IS NOT NULL
                ) sub
                WHERE team_id IS NOT NULL
                GROUP BY team_id, league_id
            ),
            low_count_teams AS (
                SELECT tmc.team_id, tmc.league_id, tmc.match_count,
                       tem.team_name, tem.external_id
                FROM team_match_counts tmc
                JOIN team_external_mappings tem ON tem.internal_team_id = tmc.team_id
                WHERE tmc.match_count < 10
            )
            SELECT lct.team_id as low_id, lct.team_name as low_name, lct.match_count as low_count,
                   lct.external_id as low_ext_id, lct.league_id,
                   tem2.internal_team_id as high_id, tem2.team_name as high_name,
                   tmc2.match_count as high_count
            FROM low_count_teams lct
            JOIN team_external_mappings tem2 
                ON tem2.external_id = lct.external_id 
                AND tem2.internal_team_id != lct.team_id
            JOIN team_match_counts tmc2 
                ON tmc2.team_id = tem2.internal_team_id 
                AND tmc2.league_id = lct.league_id
            WHERE tmc2.match_count >= 10
            ORDER BY lct.team_name
        """)
        problem_result = await session.execute(problem_query)
        problems = problem_result.fetchall()
        
        if not problems:
            print("No se encontraron equipos con el mismo external_id y diferentes UUIDs.")
            print("\nBuscando directamente en matches por team_ids con pocos partidos...\n")

        # Direct approach: find team_ids with <10 matches and see if there's another
        # team_id with same external_id in team_external_mappings that has more matches
        direct_query = text("""
            WITH team_counts AS (
                SELECT team_id, COUNT(*) as cnt
                FROM (
                    SELECT home_team_id as team_id FROM matches WHERE status = 'FT' AND home_goals IS NOT NULL AND home_team_id IS NOT NULL
                    UNION ALL
                    SELECT away_team_id FROM matches WHERE status = 'FT' AND home_goals IS NOT NULL AND away_team_id IS NOT NULL
                ) sub
                GROUP BY team_id
            ),
            low_teams AS (
                SELECT tc.team_id, tc.cnt, tem.team_name, tem.external_id
                FROM team_counts tc
                JOIN team_external_mappings tem ON tem.internal_team_id = tc.team_id AND tem.source = 'api_football'
                WHERE tc.cnt < 15
            ),
            high_teams AS (
                SELECT tc.team_id, tc.cnt, tem.team_name, tem.external_id
                FROM team_counts tc
                JOIN team_external_mappings tem ON tem.internal_team_id = tc.team_id AND tem.source = 'api_football'
                WHERE tc.cnt >= 15
            )
            SELECT lt.team_id as from_id, lt.team_name as from_name, lt.cnt as from_count, lt.external_id,
                   ht.team_id as to_id, ht.team_name as to_name, ht.cnt as to_count
            FROM low_teams lt
            JOIN high_teams ht ON lt.external_id = ht.external_id
            ORDER BY lt.team_name
        """)
        direct_result = await session.execute(direct_query)
        directs = direct_result.fetchall()
        
        if directs:
            print(f"Encontrados {len(directs)} equipos para consolidar:\n")
            for d in directs:
                print(f"  {d.from_name} ({d.from_count} FT, id={str(d.from_id)[:8]})")
                print(f"    → {d.to_name} ({d.to_count} FT, id={str(d.to_id)[:8]})")
                print(f"    external_id: {d.external_id}")
                print()
            
            print(f"\n¿Consolidar estos {len(directs)} equipos? (s/n): ", end="")
            confirm = input().strip().lower()
            if confirm != 's':
                print("Cancelado.")
                return
            
            total_updated = 0
            for d in directs:
                # Update home_team_id
                upd_home = text("""
                    UPDATE matches SET home_team_id = :to_id
                    WHERE home_team_id = :from_id
                """)
                r1 = await session.execute(upd_home, {'to_id': str(d.to_id), 'from_id': str(d.from_id)})
                
                # Update away_team_id
                upd_away = text("""
                    UPDATE matches SET away_team_id = :to_id
                    WHERE away_team_id = :from_id
                """)
                r2 = await session.execute(upd_away, {'to_id': str(d.to_id), 'from_id': str(d.from_id)})
                
                updated = r1.rowcount + r2.rowcount
                total_updated += updated
                print(f"  ✅ {d.from_name} → {d.to_name}: {updated} matches actualizados")
            
            await session.commit()
            print(f"\n✅ Consolidación completada. {total_updated} matches actualizados en total.")
        else:
            print("No se encontraron equipos para consolidar por external_id.")
            print("El problema puede ser que los team_ids no comparten external_id.")

asyncio.run(consolidate())
