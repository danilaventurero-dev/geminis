# SPEC: Mejoras al Frontend - Filtros y Calendario

## Objective

Mejorar el frontend de League Sync Tester con:
1. Sistema de filtros rápidos para encontrar ligas
2. Paginación para optimizar rendimiento
3. Vista de calendario de partidos por jornada

---

## Issue 1: Bug - "No hay ligas en DB"

**Problema:** La tab "En DB" muestra mensaje de error pero hay 10 ligas en la DB.

**Causa:** El endpoint `/api/leagues/{id}/status` requiere un league_id específico, no lista todas.

**Solución:** Crear nuevo endpoint `/api/leagues/all/status` que retorne todas las ligas.

---

## Feature 1: Filtros Rápidos

### UI Design
```
┌─────────────────────────────────────────────────────────┐
│ 🔍 Buscar por nombre...  │  Country: [Todos ▼]  │  [🔍] │
├─────────────────────────────────────────────────────────┤
│  FILTROS ACTIVOS: nombre="Chile"                       │
└─────────────────────────────────────────────────────────┘
```

### Funcionalidad
- **Search por nombre:** Input texto que filtra localmente (más rápido)
- **Filtro por país:** Dropdown con países únicos de las ligas disponibles
- **Combinable:** Puede usar ambos filtros insieme

---

## Feature 2: Paginación

### UI Design
```
┌─────────────────────────────────────────────────────────┐
│  [1] [2] [3] ... [10]  │  Showing 1-20 of 384  │  ⟳ │
└─────────────────────────────────────────────────────────┘
```

### Configuración
- 20 ligas por página
- Skip server calls - filtrar localmente cuando sea posible

---

## Feature 3: Vista de Calendario

### UI Design
```
┌─────────────────────────────────────────────────────────────┐
│ JORNADA 15 - 2026                                          │
├─────────────────────────────────────────────────────────────┤
│ ┌──────────────┐  ┌──────────────┐  ┌──────────────┐    │
│ │ Colo-Colo    │ - │ U. Chile    │  │ HORA: 18:00  │    │
│ │    2-1      │  │             │  │ ⚽ FT        │    │
│ └──────────────┘  └──────────────┘  └──────────────┘    │
├─────────────────────────────────────────────────────────────┤
│ JORNADA 16 - 2026                                          │
├─────────────────────────────────────────────────────────────┤
│ ┌──────────────┐  ┌──────────────┐  ┌──────────────┐    │
│ │ Everton     │ - │ S. Morning  │  │ HORA: 20:00  │    │
│ │             │  │             │  │ ⏳ NS        │    │
│ └──────────────┘  └──────────────┘  └──────────────┘    │
└─────────────────────────────────────────────────────────────┘
```

### Match States
- **FT (Full Time):** Score en verde, resultado conocido
- **NS (Not Started):** Gris, pendiente
- **LIVE:** Rojo, partido en curso

---

## Tech

### Nuevo Endpoint API
```bash
GET /api/leagues/all/status  # Todas las ligas en DB
GET /api/leagues/{id}/calendar?season=2026  # Calendario por jornada
```

### Componentes nuevos
- `LeagueFilters.jsx` - Input de búsqueda y dropdown país
- `Pagination.jsx` - Controles de paginación
- `MatchCalendar.jsx` - Vista de partidos por jornada
- `MatchCard.jsx` - Card individual de partido

---

## Success Criteria

- [ ] Fix bug "En DB" carga correctamente las 10 ligas
- [ ] Filtro por nombre filtra instantáneamente
- [ ] Dropdown países muestra países únicos de las ligas
- [ ] Paginación showing 1-20 con controles
- [ ] Vista calendario muestra jornadas agrupadas
- [ ] Partidos FT muestran score, NS muestran horario
- [ ] Responsive - funciona en tablet/desktop