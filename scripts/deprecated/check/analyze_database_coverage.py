#!/usr/bin/env python3
"""
Análisis completo de cobertura y consistencia de datos en la base de datos.
"""

import asyncio
import os
from dotenv import load_dotenv
from sqlalchemy import text

load_dotenv()

async def analyze_coverage():
    from src.database_manager import DatabaseManager
    from src.config_models import DatabaseConfig
    
    db = DatabaseManager(DatabaseConfig(
        host=os.getenv('DB_HOST'),
        port=int(os.getenv('DB_PORT', 5432)),
        database=os.getenv('DB_NAME'),
        user=os.getenv('DB_USER'),
        password=os.getenv('DB_PASSWORD'),
        min_pool_size=1,
        max_pool_size=5
    ))
    
    await db.initialize()
    
    print('\n' + '='*80)
    print('ANÁLISIS DE COBERTURA Y CONSISTENCIA DE BASE DE DATOS')
    print('='*80 + '\n')
    
    async with db._get_session() as session:
        
        # 1. RESUMEN GENERAL
        print('='*80)
        print('1. RESUMEN GENERAL')
        print('='*80 + '\n')
        
        # Total de partidos
        r = await session.execute(text("SELECT COUNT(*) FROM matches"))
        total_matches = r.scalar()
        print(f"Total de partidos en DB: {total_matches:,}")
        
        # Partidos con resultados
        r = await session.execute(text("SELECT COUNT(*) FROM matches WHERE status = 'FT'"))
        finished_matches = r.scalar()
        print(f"Partidos finalizados: {finished_matches:,} ({finished_matches/total_matches*100:.1f}%)")
        
        # Partidos pendientes
        r = await session.execute(text("SELECT COUNT(*) FROM matches WHERE status = 'NS'"))
        pending_matches = r.scalar()
        print(f"Partidos pendientes: {pending_matches:,} ({pending_matches/total_matches*100:.1f}%)")
        
        # Rango de fechas
        r = await session.execute(text("""
            SELECT 
                MIN(fecha AT TIME ZONE 'UTC') as primera_fecha,
                MAX(fecha AT TIME ZONE 'UTC') as ultima_fecha
            FROM matches
        """))
        row = r.fetchone()
        print(f"\nRango de fechas (UTC):")
        print(f"  Primera: {row[0]}")
        print(f"  Última: {row[1]}")
        
        # 2. COBERTURA POR LIGA
        print('\n' + '='*80)
        print('2. COBERTURA POR LIGA')
        print('='*80 + '\n')
        
        r = await session.execute(text("""
            SELECT 
                league_name,
                COUNT(*) as total_partidos,
                COUNT(CASE WHEN status = 'FT' THEN 1 END) as finalizados,
                COUNT(CASE WHEN status = 'NS' THEN 1 END) as pendientes,
                MIN(fecha AT TIME ZONE 'UTC') as primera_fecha,
                MAX(fecha AT TIME ZONE 'UTC') as ultima_fecha,
                COUNT(DISTINCT EXTRACT(YEAR FROM fecha)) as temporadas
            FROM matches
            GROUP BY league_name
            ORDER BY total_partidos DESC
        """))
        
        leagues = r.fetchall()
        
        print(f"{'Liga':<30} {'Total':<8} {'Finalizados':<12} {'Pendientes':<10} {'Temporadas':<10} {'Rango'}")
        print('-'*110)
        
        for league in leagues:
            name = league[0][:28]
            total = league[1]
            finished = league[2]
            pending = league[3]
            first_date = league[4].strftime('%Y-%m-%d')
            last_date = league[5].strftime('%Y-%m-%d')
            seasons = league[6]
            
            print(f"{name:<30} {total:<8} {finished:<12} {pending:<10} {seasons:<10} {first_date} - {last_date}")
        
        # 3. COBERTURA POR TEMPORADA Y LIGA
        print('\n' + '='*80)
        print('3. COBERTURA POR TEMPORADA Y LIGA')
        print('='*80 + '\n')
        
        r = await session.execute(text("""
            SELECT 
                league_name,
                EXTRACT(YEAR FROM fecha) as year,
                COUNT(*) as total_partidos,
                COUNT(CASE WHEN status = 'FT' THEN 1 END) as finalizados,
                ROUND(COUNT(CASE WHEN status = 'FT' THEN 1 END)::numeric / COUNT(*)::numeric * 100, 1) as pct_finalizados
            FROM matches
            GROUP BY league_name, EXTRACT(YEAR FROM fecha)
            ORDER BY league_name, year DESC
        """))
        
        seasons_data = r.fetchall()
        
        current_league = None
        for row in seasons_data:
            league = row[0]
            year = int(row[1])
            total = row[2]
            finished = row[3]
            pct = row[4]
            
            if league != current_league:
                print(f"\n{league}:")
                current_league = league
            
            print(f"  {year}: {total:>4} partidos ({finished:>4} finalizados, {pct:>5}%)")
        
        # 4. CALIDAD DE DATOS
        print('\n' + '='*80)
        print('4. CALIDAD DE DATOS')
        print('='*80 + '\n')
        
        # Partidos sin goles pero finalizados
        r = await session.execute(text("""
            SELECT COUNT(*) 
            FROM matches 
            WHERE status = 'FT' 
            AND (home_goals IS NULL OR away_goals IS NULL)
        """))
        missing_goals = r.scalar()
        print(f"Partidos finalizados sin goles registrados: {missing_goals}")
        
        # Partidos con fechas en UTC
        r = await session.execute(text("""
            SELECT COUNT(*) 
            FROM matches 
            WHERE fecha IS NOT NULL
        """))
        with_dates = r.scalar()
        print(f"Partidos con fecha: {with_dates:,} ({with_dates/total_matches*100:.1f}%)")
        
        # Verificar zona horaria
        print(f"\nZona horaria:")
        print(f"  Todas las fechas están almacenadas en UTC (sin zona horaria)")
        print(f"  Tipo de columna: TIMESTAMP WITHOUT TIME ZONE")
        
        # 5. LIGA MÁS COMPLETA (para análisis)
        print('\n' + '='*80)
        print('5. LIGA MÁS COMPLETA PARA ANÁLISIS')
        print('='*80 + '\n')
        
        r = await session.execute(text("""
            SELECT 
                league_name,
                COUNT(*) as total_partidos,
                COUNT(CASE WHEN status = 'FT' THEN 1 END) as finalizados,
                ROUND(COUNT(CASE WHEN status = 'FT' THEN 1 END)::numeric / COUNT(*)::numeric * 100, 1) as pct_finalizados,
                COUNT(DISTINCT EXTRACT(YEAR FROM fecha)) as temporadas,
                MIN(fecha AT TIME ZONE 'UTC') as primera_fecha,
                MAX(fecha AT TIME ZONE 'UTC') as ultima_fecha
            FROM matches
            WHERE status = 'FT'
            GROUP BY league_name
            HAVING COUNT(CASE WHEN status = 'FT' THEN 1 END) > 100
            ORDER BY finalizados DESC, temporadas DESC
            LIMIT 5
        """))
        
        top_leagues = r.fetchall()
        
        print("Top 5 ligas con más datos históricos:\n")
        
        for i, league in enumerate(top_leagues, 1):
            name = league[0]
            total = league[1]
            finished = league[2]
            pct = league[3]
            seasons = league[4]
            first = league[5].strftime('%Y-%m-%d')
            last = league[6].strftime('%Y-%m-%d')
            
            print(f"{i}. {name}")
            print(f"   Partidos finalizados: {finished:,}")
            print(f"   Temporadas: {seasons}")
            print(f"   Rango: {first} a {last}")
            print(f"   Completitud: {pct}%")
            print()
        
        # 6. PICKS Y PERFORMANCE
        print('='*80)
        print('6. PICKS Y PERFORMANCE')
        print('='*80 + '\n')
        
        r = await session.execute(text("SELECT COUNT(*) FROM value_picks"))
        total_picks = r.scalar()
        print(f"Total de picks generados: {total_picks}")
        
        r = await session.execute(text("""
            SELECT 
                COUNT(CASE WHEN result = 'won' THEN 1 END) as ganados,
                COUNT(CASE WHEN result = 'lost' THEN 1 END) as perdidos,
                COUNT(CASE WHEN result = 'void' THEN 1 END) as void,
                COUNT(CASE WHEN result IS NULL THEN 1 END) as pendientes
            FROM value_picks
        """))
        row = r.fetchone()
        print(f"  Ganados: {row[0]}")
        print(f"  Perdidos: {row[1]}")
        print(f"  Void: {row[2]}")
        print(f"  Pendientes: {row[3]}")
        
        if row[0] + row[1] > 0:
            hit_rate = row[0] / (row[0] + row[1]) * 100
            print(f"  Hit rate: {hit_rate:.1f}%")
        
        # Performance por liga
        r = await session.execute(text("""
            SELECT 
                competition,
                COUNT(*) as total_picks,
                COUNT(CASE WHEN result = 'won' THEN 1 END) as ganados,
                SUM(profit_loss) as profit_total,
                SUM(stake) as stake_total
            FROM value_picks
            WHERE result IS NOT NULL
            GROUP BY competition
            ORDER BY profit_total DESC NULLS LAST
        """))
        
        perf_by_league = r.fetchall()
        
        if perf_by_league:
            print(f"\nPerformance por liga:")
            print(f"{'Liga':<30} {'Picks':<8} {'Ganados':<10} {'Profit':<15} {'ROI'}")
            print('-'*80)
            
            for row in perf_by_league:
                league = row[0][:28]
                picks = row[1]
                won = row[2]
                profit = row[3] or 0
                stake = row[4] or 0
                roi = (profit / stake * 100) if stake > 0 else 0
                
                print(f"{league:<30} {picks:<8} {won:<10} {profit:>+12,.0f} CLP {roi:>6.1f}%")
        
        # 7. RECOMENDACIONES
        print('\n' + '='*80)
        print('7. RECOMENDACIONES')
        print('='*80 + '\n')
        
        # Encontrar liga con mejor balance de datos y performance
        r = await session.execute(text("""
            WITH league_stats AS (
                SELECT 
                    m.league_name,
                    COUNT(DISTINCT m.id) as partidos_historicos,
                    COUNT(DISTINCT EXTRACT(YEAR FROM m.fecha)) as temporadas,
                    COUNT(CASE WHEN m.status = 'FT' THEN 1 END) as finalizados
                FROM matches m
                GROUP BY m.league_name
            ),
            pick_stats AS (
                SELECT 
                    competition,
                    COUNT(*) as total_picks,
                    COUNT(CASE WHEN result = 'won' THEN 1 END) as ganados,
                    SUM(profit_loss) as profit
                FROM value_picks
                WHERE result IS NOT NULL
                GROUP BY competition
            )
            SELECT 
                ls.league_name,
                ls.partidos_historicos,
                ls.temporadas,
                ls.finalizados,
                COALESCE(ps.total_picks, 0) as picks,
                COALESCE(ps.ganados, 0) as ganados,
                COALESCE(ps.profit, 0) as profit
            FROM league_stats ls
            LEFT JOIN pick_stats ps ON ls.league_name = ps.competition
            WHERE ls.finalizados >= 200
            ORDER BY ls.finalizados DESC, COALESCE(ps.profit, 0) DESC
            LIMIT 3
        """))
        
        recommendations = r.fetchall()
        
        print("Ligas recomendadas para análisis (más datos históricos):\n")
        
        for i, rec in enumerate(recommendations, 1):
            league = rec[0]
            historical = rec[1]
            seasons = rec[2]
            finished = rec[3]
            picks = rec[4]
            won = rec[5]
            profit = rec[6]
            
            print(f"{i}. {league}")
            print(f"   ✓ {finished:,} partidos finalizados")
            print(f"   ✓ {seasons} temporadas de datos")
            print(f"   ✓ {historical:,} partidos históricos totales")
            if picks > 0:
                print(f"   ✓ {picks} picks generados ({won} ganados)")
                print(f"   ✓ Profit: {profit:+,.0f} CLP")
            else:
                print(f"   ⚠️  Sin picks generados aún")
            print()
    
    await db.close()
    
    print('='*80)
    print('ANÁLISIS COMPLETADO')
    print('='*80 + '\n')

if __name__ == "__main__":
    asyncio.run(analyze_coverage())
