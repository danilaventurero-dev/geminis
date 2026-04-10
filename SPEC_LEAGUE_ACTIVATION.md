# Spec: Sistema de Activación de Nuevas Competiciones

## Objective

Crear un sistema CLI que permita a un operador importar una nueva competición (liga) al sistema, analizando el pipeline actual para determinar qué datos son necesarios y verificando que la liga esté lista para generar picks.

El objetivo es que el operador pueda:
1. Ver un listado de competiciones disponibles en API-Football
2. Filtrar por país
3. Seleccionar una competición para importar
4. El sistema analice si laliga tiene todos los datos necesarios
5. El sistema verifique y corrija el mapping de nombres de equipos

**Problema clave a resolver:** Actualmente los nombres de equipos no matching entre fuentes (Valencia CF vs Valencia vs Valencia Club de Fútbol) generan errores en los cálculos porque no encuentra la data necesaria.

## Tech Stack

- **Language:** Python 3.9+
- **DB:** PostgreSQL (SQLAlchemy async)
- **API:** API-Football (https://v3.football.api-sports.io)
- **CLI:** Click o argparse (basado en cli.py existente)
- **Testing:** pytest

## Commands

```bash
# Ver listado de competiciones disponibles (mañana)
py cli.py league list --available

# Ver todas las competiciones (año específico)
py cli.py league list --country "Chile"

# Importar una competición
py cli.py league add --league-id 272 --season 2026

# Verificar estado de una competición
py cli.py league status --league-id 272

# Ver equipos de una competición con estado de mapping
py cli.py league teams --league-id 272

# Ejecutar análisis completo del pipeline
py cli.py league analyze --league-id 272

# Generar picks para una competición específica
py cli.py predict --leagues "Copa Chile"
```

## Project Structure

```
apps/geminis/
├── src/
│   ├── presentation/
│   │   └── cli/
│   │       ├── league_command.py      # NUEVO: Comandos para manage ligas
│   │       └── predict_command.py     # (existente)
│   ├── application/
│   │   └── league_activation/         # NUEVO: Caso de uso de activación
│   │       ├── activate_league_use_case.py
│   │       └── analyze_league_use_case.py
│   ├── domain/
│   │   └── services/
│   │       ├── pipeline_analyzer.py   # NUEVO: Analiza datos necesarios
│   │       └── enhanced_name_matcher.py # NUEVO: Fuzzy matching para nombres
│   └── infrastructure/
│       └── database/
│           └── league_activation_repository.py
├── scripts/
│   └── sync_new_competition.py        # (existente, migrar funcionalidad)
└── tests/
    └── test_league_activation/        # NUEVO
```

## Code Style

Seguir las convenciones existentes del proyecto:

```python
# Ejemplo de estructura de servicio
from src.name_normalizer import normalize_name

class EnhancedNameMatcher:
    """Matches team names with fuzzy logic."""
    
    def __init__(self, repository):
        self.repository = repository
    
    async def find_canonical_team(
        self, 
        provider_name: str, 
        country: str,
        source: str = "api_football"
    ) -> Optional[CanonicalTeam]:
        # Implementar fuzzy matching
        pass
```

## Testing Strategy

- **Unit tests:** EnhancedNameMatcher, PipelineAnalyzer
- **Integration tests:** LeagueActivationUseCase end-to-end
- **Coverage:** Minimum 80% for new code
- **Location:** `tests/test_league_activation/`

## Boundaries

### Always do:
- Usar normalize_name() existente del proyecto
- Mantener backward compatibility con sync_new_competition.py
- Loguear cada paso del proceso
- Validar datos antes de insertar en DB

### Ask first:
- Cambios en el schema de DB
- Modificar TeamResolutionService existente
- Agregar nuevas dependencias

### Never do:
- Eliminar datos existentes de la DB
- Modificar mappings existentes sin crear nuevos
- Ignorar errores de mapping

## Success Criteria

- [ ] Operador puede ver listado de ligas disponibles en API-Football
- [ ] Operador puede filtrar ligas por país
- [ ] Sistema analiza pipeline y determina si la liga está lista para picks
- [ ] Sistema detecta y reporta equipos con nombres que no hacen match
- [ ] Sistema sugiere correcciones de mapping antes de activación
- [ ] Una vez activada, la liga puede generar picks sin errores por falta de datos
- [ ] El sistema muestra qué datos faltan si la liga no está lista

## Pipeline Analysis (Data Requirements)

Para que una liga genere picks, necesita:

```
League Required Data:
├── League info (name, country, season, type)
├── Context (competition_type, team_type, importance)
│
├── Teams (mínimo 2)
│   ├── CanonicalTeam (id, name, country)
│   └── TeamSourceMapping (provider_name normalizado)
│
├── Historical matches (mínimo 50 para high-confidence)
│   ├── Match data (home/away teams, goals, date)
│   └── Team mappings resolved
│
└── External mappings
    ├── LeagueExternalMapping
    ├── TeamExternalMapping
    └── MatchExternalMapping
```

## Open Questions

1. ¿Cuántos partidos históricos se consideran mínimo para "lista" (50 como high-confidence)?
2. ¿El operador puede editar/crear mappings manualmente o solo sugiere?
3. ¿Qué pasa si un equipo no tiene ningún match histórico? ¿Se salta o se marca para revisión?