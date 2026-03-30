#!/usr/bin/env python3
"""
Sistema de sincronización multi-fuente con validación cruzada.
Solo para fixtures/partidos, NO para cuotas.
"""

import asyncio
import os
import uuid
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from dotenv import load_dotenv
from src.database_manager import DatabaseManager
from src.config_models import DatabaseConfig, APIConfig
from src.api_client import APIClient
from src.the_odds_api_client import TheOddsAPIClient
from sqlalchemy import text

load_dotenv()

# Configuración de fuentes
SOURCES = {
    'api_football': {
        'priority': 1,
        'leagues': {
            'Champions League': {'id': 2, 'type': 'api_football'},
            'La Liga': {'id': 140, 'type': 'api_football'},
            'Premier League': {'id': 39, 'type': 'api_football'},
            'Bundesliga': {'id': 78, 'type': 'api_football'},
            'Serie A': {'id': 135, 'type': 'api_football'},
        }
    },
    'the_odds_api': {
        'priority': 2,
        'leagues': {
            'Copa Libertadores': {'key': 'soccer_conmebol_copa_libertadores', 'type': 'the_odds_api'},
            'Brasileirão': {'key': 'soccer_brazil_campeonato', 'type': 'the_odds_api'},
            'Liga Argentina': {'key': 'soccer_argentina_primera_division', 'type': 'the_odds_api'},
            'Primera División Chile': {'key': 'soccer_chile_campeonato', 'type': 'the_odds_api'},
        }
    }
}

class MultiSourceSync:
    def __init__(self):
        self.db_config = DatabaseConfig(
            host=os.getenv('DB_HOST', 'localhost'),
            port=int(os.getenv('DB_PORT', 5432)),
            database=os.getenv('DB_NAME', 'sports_betting'),
            user=os.getenv('DB_USER', 'postgres'),
            password=os.getenv('DB_PASSWORD', 'root'),
            min_pool_size=1,
            max_pool_size=5
        )
        
        self.api_config = APIConfig(
            api_url=os.getenv('API_URL', 'https://v3.football.api-sports.io'),
            api_key=os.getenv('API_KEY', ''),
            connection_timeout=int(os.getenv('API_CONNECT_TIMEOUT', 5)),
            read_timeout=int(os.getenv('API_READ_TIMEOUT', 30)),
            max_retries=int(os.getenv('MAX_RETRIES', 5)),
            rate_limit_per_minute=int(os.getenv('API_RATE_LIMIT', 100))
        )
        
        self.db = DatabaseManager(self.db_config)
        self.api_football = APIClient(self.api_config)
        self.the_odds_api = TheOddsAPIClient(os.getenv('THE_ODDS_API_KEY', ''))
        
        self.stats = {
            'api_football': 0,
            'the_odds_api': 0,
            'validated': 0,
            'conflicts': 0,
            'saved': 0
        }
    
    async def fetch_from_api_football(self, league_id: int, date: str) -> List[Dict]:
        """Obtener partidos de API-Football."""
        try:
            response = await self.api_football.get_fixtures(
                league_id=league_id,
                season=2026,
                from_date=date,
                to_date=date
            )
            
            if response.success and response.data:
                fixtures = response.data.get('response', [])
                self.stats['api_football'] += 1
                
                # Normalizar formato
                normalized = []
                for f in fixtures:
                    normalized.append({
                        'source': 'api_football',
                        'external_id': f['fixture']['id'],
                        'home_team': f['teams']['home']['name'],
                        'away_team': f['teams']['away']['name'],
                        'date': datetime.fromisoformat(f['fixture']['date'].replace('Z', '+00:00')),
                        'status': f['fixture']['status']['short'],
                        'league_name': f['league']['name'],
                        'home_goals': f['goals']['home'],
                        'away_goals': f['goals']['away']
                    })
                
                return normalized
        except Exception as e:
            print(f"    ✗ Error en API-Football: {e}")
        
        return []
    
    async def fetch_from_the_odds_api(self, league_key: str, date: str) -> List[Dict]:
        """Obtener partidos de The Odds API."""
        try:
            matches = await self.the_odds_api.get_odds(league_key)
            self.stats['the_odds_api'] += 1
            
            if not matches:
                return []
            
            # Usar zona horaria de Chile
            from datetime import datetime, timezone
            import pytz
            
            chile_tz = pytz.timezone('America/Santiago')
            target_date = datetime.fromisoformat(date)
            
            # Convertir la fecha objetivo a hora de Chile
            target_date_chile = chile_tz.localize(datetime.combine(target_date.date(), datetime.min.time()))
            target_date_chile_end = chile_tz.localize(datetime.combine(target_date.date(), datetime.max.time()))
            
            normalized = []
            
            for m in matches:
                match_date_utc = datetime.fromisoformat(m['commence_time'].replace('Z', '+00:00'))
                
                # Convertir a hora de Chile
                match_date_chile = match_date_utc.astimezone(chile_tz)
                
                # Verificar si el partido es "hoy" en hora de Chile
                if target_date_chile.date() == match_date_chile.date():
                    # Convertir el ID de string a un hash numérico
                    external_id = abs(hash(m['id'])) % (10**9)  # Convertir a int de 9 dígitos
                    
                    normalized.append({
                        'source': 'the_odds_api',
                        'external_id': external_id,
                        'home_team': m['home_team'],
                        'away_team': m['away_team'],
                        'date': match_date_utc,  # Guardar en UTC en la DB
                        'status': 'NS',
                        'league_name': league_key.replace('soccer_', '').replace('_', ' ').title(),
                        'home_goals': None,
                        'away_goals': None
                    })
            
            return normalized
        except Exception as e:
            print(f"    ✗ Error en The Odds API: {e}")
        
        return []
    
    def validate_match(self, match1: Dict, match2: Dict) -> bool:
        """Validar que dos partidos de diferentes fuentes sean el mismo."""
        # Normalizar nombres de equipos para comparación
        def normalize(name: str) -> str:
            return name.lower().replace(' ', '').replace('-', '')
        
        home1 = normalize(match1['home_team'])
        away1 = normalize(match1['away_team'])
        home2 = normalize(match2['home_team'])
        away2 = normalize(match2['away_team'])
        
        # Verificar equipos
        teams_match = (home1 == home2 and away1 == away2)
        
        # Verificar fecha (tolerancia de 1 hora)
        time_diff = abs((match1['date'] - match2['date']).total_seconds())
        time_match = time_diff < 3600  # 1 hora
        
        return teams_match and time_match
    
    async def ensure_league_exists(self, session, league_name: str, league_id: int, season: int):
        """Asegurar que la liga existe en la DB."""
        league_uuid = uuid.uuid5(uuid.NAMESPACE_DNS, f'league.{league_id}.{season}')
        
        check_query = text("""
            SELECT id FROM leagues 
            WHERE external_id = :external_id AND season = :season
        """)
        result = await session.execute(check_query, {
            'external_id': league_id,
            'season': season
        })
        
        if not result.fetchone():
            insert_query = text("""
                INSERT INTO leagues (id, external_id, name, country, season)
                VALUES (:id, :external_id, :name, :country, :season)
            """)
            await session.execute(insert_query, {
                'id': str(league_uuid),
                'external_id': league_id,
                'name': league_name,
                'country': 'International',
                'season': season
            })
            await session.commit()
        
        return league_uuid
    
    async def save_match(self, match: Dict, league_uuid: str):
        """Guardar partido en la DB."""
        async with self.db._get_session() as session:
            # Verificar si ya existe
            check_query = text("""
                SELECT id FROM matches 
                WHERE home_team = :home_team 
                AND away_team = :away_team 
                AND DATE(fecha) = DATE(:fecha)
            """)
            result = await session.execute(check_query, {
                'home_team': match['home_team'],
                'away_team': match['away_team'],
                'fecha': match['date']
            })
            
            if result.fetchone():
                return False  # Ya existe
            
            # Insertar
            insert_query = text("""
                INSERT INTO matches (
                    id, external_id, league_id, league_name,
                    fecha, home_team, away_team, status,
                    home_goals, away_goals
                ) VALUES (
                    gen_random_uuid(), :external_id, :league_id, :league_name,
                    :fecha, :home_team, :away_team, :status,
                    :home_goals, :away_goals
                )
            """)
            
            await session.execute(insert_query, {
                'external_id': match['external_id'],
                'league_id': str(league_uuid),
                'league_name': match['league_name'],
                'fecha': match['date'],
                'home_team': match['home_team'],
                'away_team': match['away_team'],
                'status': match['status'],
                'home_goals': match['home_goals'],
                'away_goals': match['away_goals']
            })
            
            await session.commit()
            return True
    
    async def sync_league(self, league_name: str, date: str):
        """Sincronizar una liga específica."""
        print(f"\n{'='*80}")
        print(f"Sincronizando: {league_name} - {date}")
        print(f"{'='*80}\n")
        
        all_matches = []
        
        # Intentar con API-Football
        for source_name, source_config in SOURCES.items():
            if league_name in source_config['leagues']:
                league_info = source_config['leagues'][league_name]
                
                print(f"  Fuente: {source_name} (prioridad {source_config['priority']})")
                
                if league_info['type'] == 'api_football':
                    matches = await self.fetch_from_api_football(league_info['id'], date)
                elif league_info['type'] == 'the_odds_api':
                    matches = await self.fetch_from_the_odds_api(league_info['key'], date)
                else:
                    matches = []
                
                if matches:
                    print(f"    ✓ {len(matches)} partidos encontrados")
                    all_matches.extend(matches)
                else:
                    print(f"    ⚠️  No hay partidos")
        
        # Validación cruzada si hay múltiples fuentes
        if len(all_matches) > 1:
            print(f"\n  Validando entre fuentes...")
            validated_matches = []
            
            for i, match1 in enumerate(all_matches):
                for match2 in all_matches[i+1:]:
                    if self.validate_match(match1, match2):
                        print(f"    ✓ Validado: {match1['home_team']} vs {match1['away_team']}")
                        self.stats['validated'] += 1
                        # Usar el de mayor prioridad
                        if match1['source'] == 'api_football':
                            validated_matches.append(match1)
                        else:
                            validated_matches.append(match2)
            
            # Agregar partidos que solo están en una fuente
            for match in all_matches:
                if not any(self.validate_match(match, v) for v in validated_matches):
                    validated_matches.append(match)
            
            all_matches = validated_matches
        
        # Guardar en DB
        if all_matches:
            print(f"\n  Guardando en base de datos...")
            
            # Determinar league_id basado en la fuente
            league_id = 999  # ID temporal para ligas de The Odds API
            for source_config in SOURCES.values():
                if league_name in source_config['leagues']:
                    league_info = source_config['leagues'][league_name]
                    if league_info['type'] == 'api_football':
                        league_id = league_info['id']
                    break
            
            async with self.db._get_session() as session:
                league_uuid = await self.ensure_league_exists(session, league_name, league_id, 2026)
            
            for match in all_matches:
                if await self.save_match(match, league_uuid):
                    self.stats['saved'] += 1
            
            print(f"    ✓ {self.stats['saved']} partidos guardados")
    
    async def sync_today(self):
        """Sincronizar partidos de hoy de todas las ligas."""
        await self.db.initialize()
        
        today = datetime.now().strftime('%Y-%m-%d')
        
        print(f"\n{'='*80}")
        print(f"SINCRONIZACIÓN MULTI-FUENTE - {today}")
        print(f"{'='*80}")
        
        # Sincronizar cada liga
        all_leagues = set()
        for source_config in SOURCES.values():
            all_leagues.update(source_config['leagues'].keys())
        
        for league_name in all_leagues:
            await self.sync_league(league_name, today)
        
        # Resumen
        print(f"\n{'='*80}")
        print("RESUMEN DE SINCRONIZACIÓN")
        print(f"{'='*80}")
        print(f"Requests API-Football: {self.stats['api_football']}")
        print(f"Requests The Odds API: {self.stats['the_odds_api']}")
        print(f"Partidos validados entre fuentes: {self.stats['validated']}")
        print(f"Conflictos detectados: {self.stats['conflicts']}")
        print(f"Partidos guardados: {self.stats['saved']}")
        print(f"\n✓ Sincronización completada\n")
        
        await self.db.close()

async def main():
    syncer = MultiSourceSync()
    await syncer.sync_today()

if __name__ == "__main__":
    asyncio.run(main())
