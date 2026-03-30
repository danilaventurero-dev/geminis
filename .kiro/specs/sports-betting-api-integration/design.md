# Design Document: Sports Betting API Integration

## Overview

Este documento describe el diseño técnico del sistema de integración con API externa de deportes. El sistema es el primer paso de un flujo de 8 pasos para predicciones deportivas, enfocándose exclusivamente en la recolección y almacenamiento de datos esenciales.

### Objetivos del Sistema

1. Conectarse de forma segura a una API externa de deportes (API-Football)
2. Obtener datos esenciales de partidos: equipos, fecha, estado, goles, cuotas
3. Transformar los datos al formato interno simplificado
4. Almacenar los datos en una base de datos PostgreSQL (solo 2 tablas: leagues, matches)
5. Manejar errores y límites de rate de forma robusta
6. Proporcionar logging y monitoreo completo

### Decisiones Técnicas Clave

- **API Externa**: API-Football (api-football.com) - Proporciona datos completos de fútbol con buena documentación
- **Base de Datos**: PostgreSQL - Ofrece robustez, ACID compliance y buen soporte para datos relacionales
- **Lenguaje**: Python 3.11+ - Excelente ecosistema para integración de APIs y manejo de datos
- **Framework HTTP**: httpx - Cliente HTTP moderno con soporte async y connection pooling
- **ORM**: SQLAlchemy 2.0 - ORM maduro con excelente soporte para PostgreSQL
- **Logging**: structlog - Logging estructurado para mejor análisis y debugging

### Modelo de Datos Simplificado

**CRÍTICO**: Este diseño implementa un modelo mínimo viable enfocado en el Paso 1 del roadmap (recolección de datos). 

**Campos esenciales incluidos**:
- league_id / league_name
- match_id
- fecha
- home_team / away_team
- estado del partido
- goles local / visitante
- xG local / visitante (si la fuente lo permite)
- cuotas over/under 2.5
- timestamp de captura de cuotas

**Complejidad eliminada**:
- Tabla de equipos separada (nombres almacenados directamente en matches)
- Tabla de jugadores
- Eventos detallados (goles individuales, tarjetas, sustituciones)
- Estadísticas detalladas por equipo (posesión, tiros, faltas, etc.)

**Beneficio**: Permite avanzar rápidamente al Paso 2 (calcular goles esperados) sin retrabajo posterior.

### Estrategia de Optimización de Requests a la API

**CRÍTICO**: La API tiene límites de peticiones, por lo que el sistema debe minimizar el número de requests y maximizar la reutilización de datos almacenados en la base de datos.

**Principios de Optimización**:

1. **Fetch Once, Use Many**: Obtener datos una sola vez de la API y almacenarlos en DB para consultas posteriores
2. **Batch Requests**: Usar endpoints que retornan múltiples entidades en una sola petición
3. **Smart Caching**: Verificar en DB antes de hacer request a la API
4. **Incremental Updates**: Solo actualizar datos que han cambiado desde la última sincronización
5. **Prioritize Critical Data**: Obtener primero los datos esenciales para predicciones

## Architecture

### Arquitectura de Alto Nivel (Modelo Simplificado)

```mermaid
graph TB
    subgraph "External"
        API[API-Football]
    end
    
    subgraph "Application Layer"
        Client[API Client]
        Mapper[Data Mapper]
        Manager[Database Manager]
        Config[Configuration Manager]
        Sync[Sync Orchestrator]
    end
    
    subgraph "Data Layer - Simplified"
        DB[(PostgreSQL<br/>2 tables:<br/>leagues, matches)]
    end
    
    subgraph "Infrastructure"
        Logger[Logging System]
        Monitor[Metrics Collector]
    end
    
    Sync -->|Check DB First| Manager
    Sync -->|Fetch if Missing| Client
    API -->|HTTPS| Client
    Client -->|Raw JSON<br/>fixtures + odds| Mapper
    Mapper -->|Normalized Data<br/>League, Match| Manager
    Manager -->|SQL| DB
    
    Client -.->|Logs| Logger
    Mapper -.->|Logs| Logger
    Manager -.->|Logs| Logger
    Sync -.->|Logs| Logger
    
    Client -.->|Metrics| Monitor
    Manager -.->|Metrics| Monitor
    Sync -.->|Metrics| Monitor
    
    Config -->|Configuration| Client
    Config -->|Configuration| Manager
```

### Flujo de Sincronización Optimizado (Modelo Simplificado)

**Objetivo**: Minimizar requests a la API verificando primero la base de datos y obteniendo solo datos esenciales.

**Flujo para Sincronización Inicial (Primera Vez)**:
1. Sync Orchestrator solicita ligas disponibles
2. Database Manager verifica si ya existen en DB
3. Si NO existen: API Client hace 1 request para obtener ligas
4. Data Mapper transforma los datos
5. Database Manager almacena las ligas en batch
6. Total: 1 request para obtener todas las ligas

**Flujo para Sincronización de Partidos (Diaria)**:
1. Sync Orchestrator solicita partidos de una liga/temporada
2. Database Manager verifica última fecha de sincronización
3. API Client hace request con filtro from_date (solo partidos nuevos/actualizados)
4. Data Mapper transforma solo los partidos nuevos (extrae: league_id, league_name, fecha, equipos, estado, goles)
5. Database Manager hace upsert (actualiza existentes, inserta nuevos)
6. Total: 1 request para obtener solo partidos que cambiaron

**Flujo para Actualización de Cuotas (Antes de Partidos)**:
1. Database Manager consulta partidos próximos sin cuotas (status='NS')
2. Para cada partido sin cuotas:
   - API Client hace request de cuotas (1 request por partido)
   - Data Mapper extrae cuotas over/under 2.5
   - Database Manager actualiza el partido con cuotas y timestamp
3. Partidos ya con cuotas: 0 requests adicionales

**Flujo para Consultas (Análisis de Datos)**:
1. Sistema de análisis consulta directamente la base de datos
2. NO se hacen requests a la API
3. Todos los datos están disponibles localmente
4. Total: 0 requests a la API

### Estrategia de Sincronización por Tipo de Dato

**Modelo Simplificado - Solo Datos Esenciales**

| Tipo de Dato | Frecuencia de Sync | Estrategia | Requests Estimados |
|--------------|-------------------|------------|-------------------|
| Ligas | Una vez por temporada | Batch completo inicial, luego solo consultas a DB | 1 request inicial |
| Partidos (próximos) | Diaria | Incremental con filtro de fecha | 1 request/liga/día |
| Partidos (en vivo) | Cada 5 minutos | Solo partidos con status != 'FT' | 1 request/liga cada 5min |
| Cuotas | Antes del partido | Solo para partidos próximos sin cuotas | 1 request/partido |

**Ejemplo de Uso Eficiente para 1 Liga, 1 Temporada**:
- Sincronización inicial: ~2 requests (1 ligas + 1 partidos de la temporada)
- Sincronización diaria: ~2 requests (1 partidos nuevos + 1 cuotas para partidos del día)
- Consultas para análisis: 0 requests (todo desde DB)

### Flujo de Datos Principal

1. **Inicialización**: El sistema carga configuración y valida credenciales
2. **Petición**: API Client realiza petición HTTPS a API-Football
3. **Rate Limiting**: Se verifica y respeta el límite de peticiones
4. **Recepción**: Se recibe respuesta JSON de la API
5. **Transformación**: Data Mapper normaliza los datos al formato interno
6. **Validación**: Se validan campos obligatorios y tipos de datos
7. **Almacenamiento**: Database Manager persiste los datos en PostgreSQL
8. **Logging**: Cada paso registra eventos y métricas

### Patrones de Diseño

- **Repository Pattern**: Database Manager actúa como repositorio para abstraer el acceso a datos
- **Adapter Pattern**: Data Mapper adapta el formato de API externa al formato interno
- **Singleton Pattern**: Configuration Manager mantiene una única instancia de configuración
- **Retry Pattern**: Implementación de reintentos con backoff exponencial
- **Circuit Breaker**: Protección contra fallos en cascada de la API externa

## Components and Interfaces

### 1. API Client

**Responsabilidad**: Gestionar todas las comunicaciones con la API externa, enfocándose en obtener datos esenciales de partidos y cuotas.

**Interfaz Pública Simplificada**:

```python
class APIClient:
    def __init__(self, config: APIConfig):
        """Inicializa el cliente con configuración."""
        
    async def get_leagues(self, country: Optional[str] = None) -> APIResponse:
        """Obtiene ligas disponibles, opcionalmente filtradas por país."""
        
    async def get_fixtures(self, league_id: int, season: int, from_date: Optional[str] = None, to_date: Optional[str] = None) -> APIResponse:
        """Obtiene partidos de una liga y temporada con datos básicos (equipos, fecha, estado, goles).
        Soporta filtrado por rango de fechas para updates incrementales."""
        
    async def get_fixture_odds(self, fixture_id: int) -> APIResponse:
        """Obtiene cuotas de apuestas para un partido específico (over/under 2.5)."""
    
    async def check_if_exists_in_db(self, entity_type: str, external_id: int) -> bool:
        """Verifica si una entidad ya existe en DB antes de hacer request a la API."""
        
    def get_rate_limit_status(self) -> RateLimitStatus:
        """Retorna el estado actual del rate limiting."""
```

**Estrategias de Optimización Implementadas**:

1. **Check DB First**: Antes de hacer request a la API, verificar si los datos ya existen en la base de datos
2. **Batch Endpoints**: Usar endpoints que retornan múltiples partidos en 1 request
3. **Date Range Filtering**: Para fixtures, usar parámetros from/to para obtener solo partidos nuevos o actualizados
4. **Conditional Requests**: Solo actualizar fixtures que estén en estado "in-progress" o "not started"
5. **Cuotas bajo demanda**: Solo obtener cuotas para partidos que realmente se van a analizar

**Dependencias**:
- httpx: Cliente HTTP async
- Configuration Manager: Para obtener credenciales y URLs
- Logger: Para registrar peticiones y errores

**Detalles de Implementación**:
- Mantiene un pool de conexiones HTTP reutilizables
- Implementa rate limiting con token bucket algorithm
- Añade automáticamente headers de autenticación
- Maneja timeouts (5s para conexión, 30s para lectura)
- Implementa retry con backoff exponencial (1s, 2s, 4s, 8s, 16s)

### 2. Data Mapper

**Responsabilidad**: Transformar datos de la API al formato interno simplificado del sistema.

**Interfaz Pública Simplificada**:

```python
class DataMapper:
    def map_league(self, api_league: dict) -> League:
        """Transforma datos de liga de API a modelo interno."""
        
    def map_match(self, api_fixture: dict) -> Match:
        """Transforma datos de partido de API a modelo interno.
        Incluye: league_id, league_name, fecha, equipos, estado, goles."""
        
    def map_odds(self, api_odds: dict, match_id: UUID) -> Match:
        """Actualiza un Match con datos de cuotas (over/under 2.5) y timestamp de captura."""
```

**Dependencias**:
- Logger: Para registrar transformaciones y errores
- Validation utilities: Para validar datos transformados

**Detalles de Implementación**:
- Normaliza nombres (elimina espacios extra, capitalización consistente)
- Convierte fechas a ISO 8601 (UTC)
- Genera UUIDs para identificadores internos
- Valida campos obligatorios antes de retornar
- Maneja valores nulos y campos opcionales con defaults seguros

### 3. Database Manager

**Responsabilidad**: Gestionar todas las operaciones de base de datos con el modelo simplificado.

**Interfaz Pública Simplificada**:

```python
class DatabaseManager:
    def __init__(self, config: DatabaseConfig):
        """Inicializa el manager con configuración de BD."""
        
    async def save_league(self, league: League) -> None:
        """Guarda o actualiza una liga."""
        
    async def save_match(self, match: Match) -> None:
        """Guarda o actualiza un partido con todos sus datos esenciales."""
        
    async def update_match_odds(self, match_id: UUID, odds_over: float, odds_under: float, odds_timestamp: datetime) -> None:
        """Actualiza las cuotas de un partido existente."""
    
    async def get_league_by_external_id(self, external_id: int, season: int) -> Optional[League]:
        """Obtiene una liga por su ID externo y temporada."""
        
    async def get_match_by_external_id(self, external_id: int) -> Optional[Match]:
        """Obtiene un partido por su ID externo."""
    
    async def get_matches_by_league_season(self, league_id: UUID, season: int) -> List[Match]:
        """Obtiene todos los partidos de una liga/temporada desde DB."""
    
    async def get_matches_by_status(self, status: str) -> List[Match]:
        """Obtiene partidos por estado (ej: 'NS' para not started, 'FT' para finished)."""
    
    async def get_matches_needing_odds(self) -> List[Match]:
        """Obtiene partidos que aún no tienen cuotas almacenadas."""
```

**Dependencias**:
- SQLAlchemy: ORM para operaciones de base de datos
- asyncpg: Driver async para PostgreSQL
- Logger: Para registrar operaciones y errores

**Detalles de Implementación**:
- Mantiene connection pool (min: 5, max: 20 conexiones)
- Usa transacciones para operaciones múltiples
- Implementa upsert (INSERT ... ON CONFLICT UPDATE)
- Retry automático en errores transitorios (max 3 intentos)
- Registra timestamps automáticamente (created_at, updated_at)

### 4. Configuration Manager

**Responsabilidad**: Cargar y validar configuración del sistema.

**Interfaz Pública**:

```python
class ConfigurationManager:
    @classmethod
    def load(cls) -> Configuration:
        """Carga configuración desde archivo y variables de entorno."""
        
    def get_api_config(self) -> APIConfig:
        """Retorna configuración de API."""
        
    def get_database_config(self) -> DatabaseConfig:
        """Retorna configuración de base de datos."""
        
    def get_logging_config(self) -> LoggingConfig:
        """Retorna configuración de logging."""
```

**Detalles de Implementación**:
- Lee de archivo YAML y variables de entorno (env vars tienen prioridad)
- Valida todos los parámetros obligatorios al cargar
- Usa pydantic para validación de tipos y valores
- Falla rápido si falta configuración obligatoria

## Data Models

### Modelo Simplificado - Enfoque en Datos Esenciales

**IMPORTANTE**: Este modelo está diseñado específicamente para el Paso 1 del roadmap (recolección de datos). Se enfoca únicamente en los campos esenciales necesarios para avanzar al Paso 2 (cálculo de goles esperados) sin retrabajo.

**Campos eliminados**: Jugadores, eventos detallados (goles individuales, tarjetas, sustituciones), estadísticas detalladas por equipo que no son necesarias para predicciones básicas.

### Modelos de Dominio Interno

```python
from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from uuid import UUID

@dataclass
class League:
    id: UUID
    external_id: int  # ID de la API externa
    name: str
    country: str
    season: int
    created_at: datetime
    updated_at: datetime

@dataclass
class Match:
    id: UUID
    external_id: int  # match_id de la API
    league_id: UUID
    league_name: str
    fecha: datetime
    home_team: str
    away_team: str
    status: str  # "NS" (not started), "LIVE", "FT" (finished), "CANC" (cancelled), "POSTP" (postponed)
    home_goals: Optional[int]
    away_goals: Optional[int]
    home_xg: Optional[float]  # Expected Goals local (si la fuente lo permite)
    away_xg: Optional[float]  # Expected Goals visitante (si la fuente lo permite)
    odds_over_25: Optional[float]  # Cuota para Over 2.5 goles
    odds_under_25: Optional[float]  # Cuota para Under 2.5 goles
    odds_timestamp: Optional[datetime]  # Timestamp de captura de cuotas
    created_at: datetime
    updated_at: datetime
```

### Esquema de Base de Datos PostgreSQL

```sql
-- Tabla de ligas
CREATE TABLE leagues (
    id UUID PRIMARY KEY,
    external_id INTEGER UNIQUE NOT NULL,
    name VARCHAR(255) NOT NULL,
    country VARCHAR(100) NOT NULL,
    season INTEGER NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    UNIQUE(external_id, season)
);

CREATE INDEX idx_leagues_external_id ON leagues(external_id);
CREATE INDEX idx_leagues_country ON leagues(country);
CREATE INDEX idx_leagues_season ON leagues(season);

-- Tabla de partidos (simplificada)
CREATE TABLE matches (
    id UUID PRIMARY KEY,
    external_id INTEGER UNIQUE NOT NULL,
    league_id UUID NOT NULL REFERENCES leagues(id) ON DELETE CASCADE,
    league_name VARCHAR(255) NOT NULL,
    fecha TIMESTAMP WITH TIME ZONE NOT NULL,
    home_team VARCHAR(255) NOT NULL,
    away_team VARCHAR(255) NOT NULL,
    status VARCHAR(20) NOT NULL,
    home_goals INTEGER,
    away_goals INTEGER,
    home_xg DECIMAL(4,2),  -- Expected Goals local
    away_xg DECIMAL(4,2),  -- Expected Goals visitante
    odds_over_25 DECIMAL(6,2),  -- Cuota Over 2.5
    odds_under_25 DECIMAL(6,2),  -- Cuota Under 2.5
    odds_timestamp TIMESTAMP WITH TIME ZONE,  -- Cuándo se capturaron las cuotas
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_matches_external_id ON matches(external_id);
CREATE INDEX idx_matches_league_id ON matches(league_id);
CREATE INDEX idx_matches_fecha ON matches(fecha);
CREATE INDEX idx_matches_status ON matches(status);
CREATE INDEX idx_matches_home_team ON matches(home_team);
CREATE INDEX idx_matches_away_team ON matches(away_team);
```

### Estructura de Respuesta de API-Football (Simplificada)

**Respuesta de Fixtures (Partidos)**:

```json
{
  "get": "fixtures",
  "parameters": {
    "league": "39",
    "season": "2023"
  },
  "errors": [],
  "results": 380,
  "response": [
    {
      "fixture": {
        "id": 867946,
        "date": "2023-08-11T19:00:00+00:00",
        "status": {
          "short": "FT"
        }
      },
      "league": {
        "id": 39,
        "name": "Premier League",
        "country": "England",
        "season": 2023
      },
      "teams": {
        "home": {
          "id": 33,
          "name": "Manchester United"
        },
        "away": {
          "id": 34,
          "name": "Newcastle"
        }
      },
      "goals": {
        "home": 1,
        "away": 0
      }
    }
  ]
}
```

**Respuesta de Cuotas (Odds)**:

```json
{
  "get": "odds",
  "parameters": {
    "fixture": "867946"
  },
  "errors": [],
  "results": 1,
  "response": [
    {
      "fixture": {
        "id": 867946
      },
      "bookmakers": [
        {
          "name": "Bet365",
          "bets": [
            {
              "name": "Goals Over/Under",
              "values": [
                {
                  "value": "Over 2.5",
                  "odd": "1.85"
                },
                {
                  "value": "Under 2.5",
                  "odd": "2.00"
                }
              ]
            }
          ]
        }
      ]
    }
  ]
}
```


## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Authentication Token Inclusion

*For any* HTTP request made by the API Client to the external API, the request headers must include a valid Authentication Token.

**Validates: Requirements 1.4**

### Property 2: HTTP Method Correctness

*For any* request to retrieve sports data (teams, players, fixtures, statistics, events), the API Client must use the GET HTTP method.

**Validates: Requirements 2.1**

### Property 3: JSON Parsing Round-Trip

*For any* valid API response in JSON format, parsing the response and then serializing it back to JSON should preserve the data structure and values.

**Validates: Requirements 2.2**

### Property 4: Rate Limit Request Tracking

*For any* sequence of API requests, the rate limiter must accurately track and increment the request count for each request made within the time window.

**Validates: Requirements 3.1**

### Property 5: Rate Limit Metrics Logging

*For any* rate limiting operation (allowing or throttling a request), the system must log metrics including current request count, limit threshold, and action taken.

**Validates: Requirements 3.4**

### Property 6: Database Storage Round-Trip

*For any* valid sports data entity (team, player, fixture, statistic, event), saving it to the database and then retrieving it by its identifier should return an equivalent entity with the same field values.

**Validates: Requirements 4.2**

### Property 7: Automatic Timestamp Recording

*For any* record saved to the database, the system must automatically populate both created_at and updated_at timestamp fields with valid datetime values.

**Validates: Requirements 4.5**

### Property 8: Upsert Behavior on Duplicates

*For any* entity with a unique external_id, attempting to insert it twice should result in exactly one record in the database with the updated values from the second insertion.

**Validates: Requirements 4.6**

### Property 9: Data Transformation Field Extraction and Validation

*For any* API response, the Data Mapper must extract all required fields and validate that all mandatory fields are present before returning the transformed entity, rejecting any response missing required fields.

**Validates: Requirements 5.1, 5.4**

### Property 10: Name Normalization

*For any* team or player name containing extra whitespace or inconsistent capitalization, the Data Mapper must normalize it to a standard format (single spaces, consistent capitalization).

**Validates: Requirements 5.2**

### Property 11: ISO 8601 Date Conversion

*For any* date or datetime value in the API response, the Data Mapper must convert it to ISO 8601 format (YYYY-MM-DDTHH:MM:SSZ in UTC).

**Validates: Requirements 5.3**

### Property 12: Unique Identifier Assignment

*For any* set of entities (teams, players, fixtures) transformed in a single operation, each entity must be assigned a unique UUID identifier with no duplicates within the set.

**Validates: Requirements 5.6**

### Property 13: Error Logging with Stack Trace

*For any* error or exception that occurs in the system, the logging system must record an entry with ERROR level that includes the complete stack trace and error context.

**Validates: Requirements 6.4**

### Property 14: API Request Logging

*For any* HTTP request made to the external API, the system must log an entry containing the timestamp, endpoint URL, HTTP method, and response status code.

**Validates: Requirements 7.1**

### Property 15: Database Operation Logging

*For any* database write operation (insert, update, upsert), the system must log an entry containing the timestamp, operation type, table name, and number of records affected.

**Validates: Requirements 7.2**

### Property 16: Performance Metrics Recording

*For any* API request or database operation, the system must record performance metrics including the operation start time, end time, and duration.

**Validates: Requirements 7.4**

### Property 17: Configuration Validation

*For any* configuration loaded at system startup, all required parameters must be validated for presence and correct type, with the system refusing to start if validation fails.

**Validates: Requirements 8.2**


## Error Handling

### Categorías de Errores

El sistema maneja los siguientes tipos de errores:

1. **Errores de Red**
   - Timeout de conexión
   - Timeout de lectura
   - Pérdida de conexión
   - DNS resolution failure

2. **Errores de API**
   - 401 Unauthorized (credenciales inválidas)
   - 429 Too Many Requests (rate limit excedido)
   - 500 Internal Server Error
   - 503 Service Unavailable
   - Respuesta JSON malformada

3. **Errores de Validación**
   - Campos obligatorios faltantes
   - Tipos de datos incorrectos
   - Valores fuera de rango
   - Formato de fecha inválido

4. **Errores de Base de Datos**
   - Connection pool exhausted
   - Constraint violation
   - Deadlock
   - Timeout de query

5. **Errores de Configuración**
   - Parámetros obligatorios faltantes
   - Valores de configuración inválidos
   - Archivo de configuración no encontrado

### Estrategias de Recuperación

#### Retry con Backoff Exponencial

Para errores transitorios (red, API 5xx, DB deadlock):

```python
max_retries = 5
base_delay = 1.0  # segundos
max_delay = 32.0  # segundos

for attempt in range(max_retries):
    try:
        result = perform_operation()
        return result
    except TransientError as e:
        if attempt == max_retries - 1:
            raise
        delay = min(base_delay * (2 ** attempt), max_delay)
        # Añadir jitter para evitar thundering herd
        delay = delay * (0.5 + random.random() * 0.5)
        await asyncio.sleep(delay)
        logger.warning(f"Retry {attempt + 1}/{max_retries} after {delay}s")
```

#### Circuit Breaker

Para proteger contra fallos en cascada de la API externa:

```python
class CircuitBreaker:
    states = ["CLOSED", "OPEN", "HALF_OPEN"]
    
    # CLOSED: funcionamiento normal
    # OPEN: demasiados fallos, rechazar peticiones
    # HALF_OPEN: permitir peticiones de prueba
    
    failure_threshold = 5  # fallos consecutivos para abrir
    success_threshold = 2  # éxitos para cerrar desde half-open
    timeout = 60  # segundos antes de pasar a half-open
```

#### Transacciones de Base de Datos

Todas las operaciones de escritura múltiple usan transacciones:

```python
async def save_fixture_with_stats(fixture, statistics, events):
    async with db.transaction():
        await db.save_fixture(fixture)
        await db.save_statistics(statistics)
        await db.save_events(events)
    # Si cualquier operación falla, se hace rollback automático
```

#### Fail-Fast para Configuración

El sistema valida toda la configuración al inicio y falla inmediatamente si hay problemas:

```python
def validate_config(config):
    required_fields = ["api_url", "api_key", "db_host", "db_name"]
    for field in required_fields:
        if not config.get(field):
            raise ConfigurationError(f"Missing required field: {field}")
    # Sistema no inicia si falta configuración
```

### Logging de Errores

Todos los errores se registran con:
- Timestamp
- Nivel de severidad (ERROR, CRITICAL)
- Stack trace completo
- Contexto de la operación (qué se estaba intentando hacer)
- Valores de parámetros relevantes (sanitizados)
- ID de correlación para tracing

Ejemplo de log de error:

```json
{
  "timestamp": "2024-01-15T10:30:45.123Z",
  "level": "ERROR",
  "logger": "api_client",
  "message": "Failed to fetch fixture data",
  "correlation_id": "abc123",
  "context": {
    "operation": "get_fixtures",
    "league_id": 39,
    "season": 2023,
    "attempt": 3,
    "max_retries": 5
  },
  "error": {
    "type": "HTTPTimeoutError",
    "message": "Request timeout after 30s",
    "stack_trace": "..."
  }
}
```

## Testing Strategy

### Enfoque Dual: Unit Tests + Property-Based Tests

El sistema utiliza dos tipos complementarios de testing:

1. **Unit Tests**: Verifican ejemplos específicos, casos edge y condiciones de error
2. **Property-Based Tests**: Verifican propiedades universales a través de múltiples inputs generados

Ambos son necesarios para cobertura completa:
- Unit tests capturan bugs concretos y casos específicos
- Property tests verifican correctitud general y descubren casos edge inesperados

### Herramientas de Testing

- **Framework de Testing**: pytest (Python)
- **Property-Based Testing**: Hypothesis (biblioteca madura para Python)
- **Mocking**: pytest-mock, httpx-mock
- **Database Testing**: pytest-postgresql (base de datos temporal para tests)
- **Async Testing**: pytest-asyncio

### Configuración de Property-Based Tests

Cada property test debe:
- Ejecutar mínimo 100 iteraciones (configurado en Hypothesis)
- Incluir un comentario con tag: `Feature: sports-betting-api-integration, Property {N}: {descripción}`
- Referenciar la propiedad del documento de diseño
- Usar generadores (strategies) apropiados para los tipos de datos

Ejemplo de configuración:

```python
from hypothesis import given, settings, strategies as st

@settings(max_examples=100)
@given(
    team_name=st.text(min_size=1, max_size=100),
    external_id=st.integers(min_value=1, max_value=999999)
)
def test_property_6_database_round_trip(team_name, external_id):
    """
    Feature: sports-betting-api-integration, Property 6: Database Storage Round-Trip
    
    For any valid sports data entity, saving it to the database and then
    retrieving it should return an equivalent entity.
    """
    # Test implementation
    pass
```

### Estrategias de Generación de Datos (Modelo Simplificado)

Para property-based testing, definimos strategies para cada tipo de dato:

```python
# Strategies para entidades del dominio simplificado
league_strategy = st.builds(
    League,
    id=st.uuids(),
    external_id=st.integers(min_value=1, max_value=999999),
    name=st.text(min_size=1, max_size=100),
    country=st.sampled_from(['England', 'Spain', 'Germany', 'Italy', 'France']),
    season=st.integers(min_value=2020, max_value=2024)
)

match_strategy = st.builds(
    Match,
    id=st.uuids(),
    external_id=st.integers(min_value=1, max_value=999999),
    league_id=st.uuids(),
    league_name=st.text(min_size=1, max_size=100),
    fecha=st.datetimes(min_value=datetime(2020, 1, 1), max_value=datetime(2024, 12, 31)),
    home_team=st.text(min_size=1, max_size=100),
    away_team=st.text(min_size=1, max_size=100),
    status=st.sampled_from(['NS', 'LIVE', 'FT', 'CANC', 'POSTP']),
    home_goals=st.integers(min_value=0, max_value=10) | st.none(),
    away_goals=st.integers(min_value=0, max_value=10) | st.none(),
    home_xg=st.floats(min_value=0.0, max_value=5.0) | st.none(),
    away_xg=st.floats(min_value=0.0, max_value=5.0) | st.none(),
    odds_over_25=st.floats(min_value=1.01, max_value=10.0) | st.none(),
    odds_under_25=st.floats(min_value=1.01, max_value=10.0) | st.none()
)

# Strategies para respuestas de API
api_fixture_response_strategy = st.fixed_dictionaries({
    'get': st.just('fixtures'),
    'parameters': st.dictionaries(st.text(), st.text()),
    'errors': st.lists(st.text(), max_size=0),
    'results': st.integers(min_value=0),
    'response': st.lists(fixture_api_data_strategy)
})

api_odds_response_strategy = st.fixed_dictionaries({
    'get': st.just('odds'),
    'parameters': st.dictionaries(st.text(), st.text()),
    'errors': st.lists(st.text(), max_size=0),
    'results': st.integers(min_value=0),
    'response': st.lists(odds_api_data_strategy)
})

# Strategies para casos edge
malformed_json_strategy = st.text().filter(lambda x: not is_valid_json(x))
missing_field_strategy = st.builds(
    lambda d: {k: v for k, v in d.items() if k != 'home_team'},
    fixture_api_data_strategy
)
```

### Plan de Testing por Componente (Modelo Simplificado)

#### API Client

**Unit Tests**:
- Inicialización con credenciales válidas (ejemplo)
- Inicialización con credenciales inválidas (edge case)
- Manejo de error 429 con backoff exponencial (ejemplo)
- Timeout después de 30 segundos (edge case)
- Circuit breaker abre después de 5 fallos (ejemplo)

**Property Tests**:
- Property 1: Token en cada petición
- Property 2: Método GET para peticiones
- Property 4: Rastreo de peticiones
- Property 5: Logging de métricas de rate limit
- Property 14: Logging de peticiones

#### Data Mapper

**Unit Tests**:
- Transformación de partido con todos los campos (ejemplo)
- Transformación con campo obligatorio faltante (edge case)
- Normalización de nombre de equipo con espacios múltiples (ejemplo)
- Conversión de fecha en formato específico (ejemplo)
- Extracción de cuotas over/under 2.5 (ejemplo)

**Property Tests**:
- Property 9: Extracción y validación de campos
- Property 10: Normalización de nombres
- Property 11: Conversión a ISO 8601
- Property 12: IDs únicos

#### Database Manager

**Unit Tests**:
- Creación de tablas al inicializar (ejemplo)
- Connection pool mantiene 5 conexiones (ejemplo)
- Retry en error de escritura (edge case)
- Rollback en error de transacción (edge case)

**Property Tests**:
- Property 6: Round-trip de almacenamiento
- Property 7: Timestamps automáticos
- Property 8: Upsert de duplicados
- Property 15: Logging de operaciones

#### Configuration Manager

**Unit Tests**:
- Carga desde archivo YAML (ejemplo)
- Carga desde variables de entorno (ejemplo)
- Falla con parámetro obligatorio faltante (edge case)
- Timeout personalizado se respeta (ejemplo)

**Property Tests**:
- Property 17: Validación de configuración

#### Error Handling

**Unit Tests**:
- Retry con backoff exponencial (ejemplo)
- Circuit breaker transiciones de estado (ejemplo)
- Logging de error con stack trace (edge case)

**Property Tests**:
- Property 13: Logging de errores con stack trace

### Cobertura de Testing

Objetivos de cobertura:
- **Line Coverage**: Mínimo 80%
- **Branch Coverage**: Mínimo 75%
- **Property Coverage**: 100% de las propiedades del diseño deben tener tests

### Integración Continua

Los tests se ejecutan automáticamente en CI/CD:
- En cada commit: unit tests + property tests (100 ejemplos)
- Nightly: property tests extendidos (1000 ejemplos)
- Pre-release: property tests exhaustivos (10000 ejemplos)

### Testing de Base de Datos

Para tests que requieren base de datos:
- Usar pytest-postgresql para crear DB temporal
- Cada test corre en una transacción que se hace rollback
- Fixtures de pytest proveen DB limpia para cada test
- No usar base de datos de producción o desarrollo

```python
@pytest.fixture
def db_manager(postgresql):
    """Provee un DatabaseManager con BD temporal."""
    config = DatabaseConfig(
        host=postgresql.info.host,
        port=postgresql.info.port,
        database=postgresql.info.dbname,
        user=postgresql.info.user,
        password=postgresql.info.password
    )
    manager = DatabaseManager(config)
    manager.create_tables()
    yield manager
    manager.close()
```

### Balance entre Unit y Property Tests

**Usar Unit Tests para**:
- Ejemplos concretos que demuestran funcionalidad
- Casos edge específicos conocidos
- Condiciones de error específicas
- Integración entre componentes
- Casos que requieren setup complejo

**Usar Property Tests para**:
- Propiedades universales (round-trip, invariantes)
- Validación de transformaciones
- Comportamiento con inputs variados
- Descubrimiento de casos edge inesperados
- Verificación de correctitud general

**Evitar**:
- Demasiados unit tests que solo verifican casos específicos que property tests ya cubren
- Property tests para comportamiento que es inherentemente específico a un caso
- Tests que duplican exactamente la lógica de implementación

---

## Resumen de Simplificación del Modelo

### Cambios Realizados

Este diseño implementa un **modelo mínimo viable** enfocado exclusivamente en el Paso 1 del roadmap (recolección de datos).

**Modelo Original (Complejo)**:
- 5 tablas: teams, players, fixtures, fixture_statistics, fixture_events
- Múltiples relaciones entre tablas
- Datos detallados de jugadores individuales
- Eventos granulares (goles, tarjetas, sustituciones)
- Estadísticas detalladas por equipo (posesión, tiros, pases, etc.)

**Modelo Simplificado (Actual)**:
- 2 tablas: leagues, matches
- Sin relaciones complejas
- Nombres de equipos almacenados directamente en matches
- Solo datos agregados del partido (goles totales, xG)
- Cuotas de apuestas (over/under 2.5)

### Beneficios de la Simplificación

1. **Desarrollo más rápido**: Menos código, menos complejidad
2. **Menos requests a la API**: Solo 2-3 requests por liga/día vs 20+ en el modelo complejo
3. **Más fácil de mantener**: Menos tablas, menos joins, menos puntos de fallo
4. **Suficiente para el objetivo**: Contiene todos los datos necesarios para el Paso 2 (calcular goles esperados)
5. **Sin retrabajo**: El modelo puede extenderse en el futuro si se necesitan más datos

### Datos Esenciales Incluidos

✅ league_id / league_name  
✅ match_id  
✅ fecha  
✅ home_team / away_team  
✅ estado del partido  
✅ goles local / visitante  
✅ xG local / visitante (si disponible)  
✅ cuotas over/under 2.5  
✅ timestamp de captura de cuotas  

### Próximos Pasos

Con este modelo simplificado, el sistema puede:
1. Recolectar datos de partidos de forma eficiente
2. Almacenar información esencial para predicciones
3. Avanzar al Paso 2: Calcular goles esperados usando los datos recolectados
4. Extenderse en el futuro si se necesitan datos adicionales (jugadores, eventos detallados, etc.)

