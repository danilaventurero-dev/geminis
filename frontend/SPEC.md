# SPEC: League Sync Frontend

## Objective

Crear un frontend ligero en React para testing del módulo de sincronización de ligas. El usuario puede:
1. Ver listado de ligas disponibles en API-Football
2. Analizar una liga específica (equipos, mappings, partidos)
3. Activar/importar una nueva liga
4. Ver estado de ligas ya importadas en DB

**Usuario:** Operador/tester que necesita verificar que el pipeline de sync funciona correctamente.

---

## Tech Stack

- **Framework:** React 18 (Vite para build)
- **Styling:** CSS Modules o Tailwind (minimal)
- **State:** React Query (para API calls) o Zustand
- **HTTP:** Fetch API
- **Build:** Vite (dev server + build optimizado)

---

## Commands

```bash
# Install dependencies
npm install

# Run development
npm run dev

# Build for production
npm run build
```

---

## Project Structure

```
frontend/
├── public/
│   └── index.html
├── src/
│   ├── main.jsx              # Entry point
│   ├── App.jsx               # Main app
│   ├── components/
│   │   ├── LeagueList.jsx    # Lista de ligas disponibles
│   │   ├── LeagueCard.jsx    # Card individual de liga
│   │   ├── LeagueDetail.jsx  # Panel de análisis
│   │   ├── LeagueStatus.jsx  # Estado de liga en DB
│   │   ├── ActivateModal.jsx # Modal para activar
│   │   └── LoadingSpinner.jsx
│   ├── hooks/
│   │   └── useLeagueApi.js   # Custom hooks para API
│   ├── services/
│   │   └── api.js            # API client
│   └── styles/
│       └── App.css           # Estilos globales
├── package.json
└── vite.config.js
```

---

## UI/UX Design

### Layout

```
┌─────────────────────────────────────────────────────────────┐
│  HEADER: "League Sync Tester"                    [Refresh] │
├─────────────────────────────────────────────────────────────┤
│  TABS: [Disponibles] [En DB] [Análisis]                      │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  ┌─────────────────────────────────────────────────────┐     │
│  │  LISTA DE LIGAS                                     │     │
│  │  ┌─────────┐ ┌─────────┐ ┌─────────┐               │     │
│  │  │ Liga 1  │ │ Liga 2  │ │ Liga 3  │  ...          │     │
│  │  │ 🟢 DB   │ │ 🔴 Nueva│ │ 🟡 Parcial│             │     │
│  │  └─────────┘ └─────────┘ └─────────┘               │     │
│  └─────────────────────────────────────────────────────┘     │
│                                                             │
│  ┌─────────────────────────────────────────────────────┐     │
│  │  PANEL DE DETALLE (cuando selecciona una liga)      │     │
│  │  - Nombre, país, temporada                          │     │
│  │  - Equipos: X con mapping, Y sin mapping             │     │
│  │  - Partidos: total, FT, NS                          │     │
│  │  - Readiness: READY / PARTIAL / NOT_READY          │     │
│  │  - [Activar Liga] [Ver en DB]                       │     │
│  └─────────────────────────────────────────────────────┘     │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

### UX Principles

1. **Feedback inmediato** - Loading states, success/error toasts
2. **Información progresiva** - Primero muestra overview, detalle al click
3. **Estados visuales claros** - Colores para estados (verde=DB, rojo=nuevo, amarillo=parcial)
4. **Keyboard accessible** - Navigation con tabs

---

## API Integration

El frontend consume:

| Endpoint | Método | Uso |
|----------|--------|-----|
| `/api/leagues/available` | GET | Listar ligas disponibles |
| `/api/leagues/{id}/analyze` | GET | Analizar una liga |
| `/api/leagues/{id}/activate` | POST | Activar/importar liga |
| `/api/leagues/{id}/status` | GET | Ver estado en DB |
| `/health` | GET | Verificar API disponible |

---

## Success Criteria

- [ ] Muestra lista de ligas disponibles con su estado (en DB / nueva)
- [ ] Al clickear una liga, muestra análisis completo (equipos, partidos, readiness)
- [ ] Botón para activar una nueva liga
- [ ] Feedback visual durante operaciones (loading, success, error)
- [ ] Tab para ver todas las ligas en DB
- [ ] Refrescar datos manualmente
- [ ] Responsive (funciona en desktop y tablet)

---

## Boundaries

### Always do:
- Usar la REST API existente (no duplicar lógica)
- Manejar errores gracefully
- Mostrar loading states
- Usar CSS minimal (no libs pesadas)

### Ask first:
- Agregar más features de las listadas
- Cambiar el stack
- Agregar autenticación

### Never do:
- Conectar directo a DB (solo via API)
- Guardar data local (todo via API/DB)