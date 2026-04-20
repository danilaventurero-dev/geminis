# SPEC: Mejorar Progress Modal de Sincronización

## Status
**En Progreso** - Migration ID: MIGR_20260419_SYNC_PROGRESS

## Fecha
2026-04-19

## Contexto

El modal de sincronización de ligas presenta problemas de UX:
1. No indica progreso claro - no dice "X de Y partidos"
2. La barra de progreso no funciona - siempre muestra 0% o incorrecto
3. Los contadores no se actualizan correctamente

El sistema está sincronizando la Liga Argentina con 480 partidos, lo que evidencia la necesidad de mostrar progreso claro.

## Migración Relacionada
- ORIGIN: SPEC_LEAGUE_SYNC_20260419
- TYPE: UX Enhancement

## Decisión de Diseño

### Opción A: UI Simple (Seleccionada)
- Una barra que muestra progreso acumulativo usando los datos actuales del código
- Texto dinámico: "Partidos: X/Y, xG: A/B, Equipos: M/N"
- Notificación simple al completar

### Alternativa Considerada
**Opción B**: Modificar código para separar en 3 fases (equipos → partidos → xG)
- Requiere cambios significativos en backend
- Más riesgo de regresiones
- Descartada por ahora

## Arquitectura Técnica

### Flujo Actual del Código
```
1. Para cada fixture:
   a. Buscar xG si status == "FT"
   b. Crear equipo home si no existe
   c. Crear equipo away si no existe
   d. Insertar partido
```

**No hay fases separadas** - todo ocurre secuencialmente dentro del loop.

### Datos Disponibles
- `fixtures_total`: Total de fixtures del API (enviado en `fixtures-fetched`)
- `matches_imported`: Contador acumulativo de partidos
- `xg_fetched`: Contador de xG obtenidos (solo FT)
- `teams_created`: Contador de equipos

### Backend Events
| Evento | Datos | Status |
|--------|-------|--------|
| `fixtures-fetched` | `{total: N}` | Envía total al inicio |
| `fixture-imported` | `{matches_imported, teams_created, xg_fetched}` | Cada match |
| `job-completed` | `{matches_imported, teams_created, xg_fetched}` | Al final |

## Task List

### Task 1: Mejorar eventos del backend
**Archivo:** `src/presentation/api/main.py`

**Criterios de Aceptación:**
- [ ] Evento inicial `fixtures-fetched` envía `total` al comenzar
- [ ] Evento `fixture-imported` incluye `matches_imported`, `xg_fetched`, `teams_created`
- [ ] Evento `job-completed` al finalizar

### Task 2: Enhanced Job State
**Archivo:** `src/application/activation/jobs.py`

**Criterios de Aceptación:**
- [ ] Campo `xg_fetched` existe en el estado
- [ ] Campo `teams_created` existe en el estado
- [ ] Los valores se actualizan correctamente

### Task 3: Enhanced Frontend Hook
**Archivo:** `frontend/src/hooks/useLeagueApi.js`

**Criterios de Aceptación:**
- [ ] Hook procesa eventos correctamente
- [ ] Todos los campos disponibles para UI

### Task 4: Improved UI Modal
**Archivos:**
- `frontend/src/components/DiscoveryPanel.jsx`
- `frontend/src/styles/App.css`

**Criterios de Aceptación:**
- [ ] Progress bar: `(matches_imported / fixtures_total) * 100%`
- [ ] Mostrar: "Partidos: {matches}/{total}, xG: {xg}/{ft}, Equipos: {teams}"
- [ ] Notificación cuando complete
- [ ] Estilos funcionales

## Estimación
| Task | Scope | Tamaño |
|------|-------|--------|
| 1 | Backend events | S |
| 2 | Job state | S |
| 3 | Frontend hook | S |
| 4 | UI modal | M |

**Total: ~4 tareas, ~5 archivos**

## Verification Checklist
- [ ] Tests pasan después de cambios
- [ ] Build sin errores
- [ ] Manual: Sincronizar una liga y verificar progreso
- [ ] Manual: Ver mensaje de completado

## Notas de Implementación
- No modificar lógica de sincronización - solo mejorar eventos y UI
- Mantener compatibilidad backwards con jobs existentes
- Usar valores acumulativos del código actual