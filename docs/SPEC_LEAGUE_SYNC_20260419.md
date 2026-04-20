# Spec: Sincronización Universal de Ligas y Generación de Picks (2026-04-19)

## Objective
Habilitar la capacidad de sincronizar cualquier liga disponible en API-Football de forma automatizada, asegurando que la liga sea "analizable" (Readiness: READY) para que el motor de predicción pueda generar picks basados en datos reales y normalizados.

## Success Criteria
- [x] **Auto-Resolución de Temporada:** El sistema identifica y usa la temporada actual o la última disponible sin intervención del usuario.
- [x] **Sincronización Histórica Automática:** Si la temporada actual no alcanza la cuota de datos (mínimo 10 partidos FT), el sistema debe importar automáticamente la temporada anterior para asegurar que la liga sea analizable.
- [x] **Pipeline de Importación Completo:** Al activar una liga, se crean correctamente: Liga → Mappings de Equipos → Calendario (Fixtures) → Resultados (FT).
- [x] **Validación de Readiness:** La liga debe alcanzar el estado `READY` (mínimo 10 partidos finalizaron) para ser considerada apta para el pipeline de picks.
- [x] **Integración con Picks:** El comando `predict` debe reconocer la nueva liga y generar picks basados en el historial importado.
- [x] **Mapeo Robusto:** Los equipos deben ser normalizados mediante `normalize_name` para evitar duplicados y errores de cálculo de xG.
- [x] **Independencia de Season:** Los mappings de equipos NO dependen de una temporada específica. Un equipo tiene un solo `internal_team_id` independientemente de la temporada en que se sincronizó.

## Tech Stack
- **Language:** Python 3.9+
- **Data Source:** API-Football
- **Database:** PostgreSQL / SQLAlchemy (Async)
- **Core Logic:** `ActivateLeagueUseCase`, `AnalyzeLeagueUseCase`
- **Frontend:** React + Vite

## Commands
- **Listar Ligas:** `GET /api/leagues/available` o UI "Descubrir Nuevas Ligas"
- **Activar Liga:** `POST /api/leagues/{id}/activate` (sin parámetro season - se resuelve automáticamente)
- **Analizar Estado:** `GET /api/leagues/{id}/analyze`
- **Generar Picks:** `py cli.py predict --high-confidence`

## Project Structure
- `src/application/league_activation/`: Lógica de orquestación de la activación.
- `src/domain/services/`: Servicios de normalización y resolución de identidad.
- `src/infrastructure/database/`: Repositorios para persistencia de ligas, equipos y partidos.
- `src/presentation/api/`: Endpoints para control desde la web.
- `frontend/src/components/DiscoveryPanel.jsx`: Panel de sincronización UI.
- `frontend/src/hooks/useLeagueApi.js`: Hooks de API.
- `frontend/src/services/api.js`: Cliente API.

## Code Style
Se seguirá el patrón de Arquitectura Hexagonal. 
Ejemplo de flujo de activación:
```python
# El flujo debe asegurar que la temporada se resuelva antes de llamar al repo
current_season = await league_port.resolve_current_season(external_id)
result = await activate_use_case.execute(external_id, current_season)
```

## Critical Implementation Details

### Fix: Independencia de Season en Mapeo de Equipos
**Problema:** El motor de xG buscaba equipos por `team_name_normalized` + `season`, causando errores cuando se sincronizaban múltiples temporadas.

**Solución:**
1. `use_cases.py`: Los mappings de equipos se guardan con `season = None`
2. `expected_goals_engine.py`: La búsqueda ahora usa `season IS NULL OR season = :season`

### Frontend: Remoción de Season
- `DiscoveryPanel.jsx`: Envía solo `leagueId` (sin season)
- `useLeagueApi.js`: `season` es opcional (null por defecto)
- `api.js`: Body condicional `{ season }` solo si existe

## Testing Strategy
- **Unit Tests:** Validar que `normalize_name` maneja correctamente los nombres.
- **Integration Tests:** Ejecutar flujo completo: UI → Activar → Verificar READY → Generar Picks.
- **Data Validation:** Verificar que equipos se mapean correctamente independientes de la season.

## Boundaries
- **Always:** Usar `normalize_name` para cualquier equipo importado.
- **Always:** Mapeos de equipos con `season = None` para independencia.
- **Ask first:** Cambios en el esquema de la tabla `leagues` o `matches`.
- **Never:** Ignorar el estado de `AnalyzeLeagueUseCase` antes de intentar generar picks.
- **Never:** Guardar mappings de equipos con season específica (causa errores en predicción).
