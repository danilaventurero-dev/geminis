# League Lifecycle Management — Design Proposal

## Autor: Data Platform Architect
## Fecha: 2026-04-02

---

## 1. Problema

El sistema actual tiene una lógica binaria: ligas en producción (`is_sandbox = false`) o en sandbox (`is_sandbox = true`). Las ligas nuevas entran a sandbox por defecto, lo que limita el volumen de picks y reduce la muestra disponible para evaluar si una liga tiene señal.

La filosofía debe invertirse: **todas las ligas empiezan ACTIVAS y se degradan basándose en datos observados**, no en filtros previos.

## 2. State Machine

```mermaid
stateDiagram-v2
    [*] --> ACTIVE: Liga onboarded
    
    ACTIVE --> WATCHLIST: Señales de degradación
    WATCHLIST --> ACTIVE: Métricas recuperan
    WATCHLIST --> SANDBOX: Degradación confirmada
    SANDBOX --> WATCHLIST: Métricas mejoran
    SANDBOX --> DISABLED: Sin datos / sin valor
    DISABLED --> SANDBOX: Reactivación manual
    
    ACTIVE --> DISABLED: Fallo crítico de datos
    WATCHLIST --> DISABLED: Fallo crítico de datos
```

### Estados

| Estado | Descripción | Picks | Reportes |
|--------|-------------|-------|----------|
| `ACTIVE` | Liga en producción plena. Picks van a `value_picks`. | ✅ Producción | Performance principal |
| `WATCHLIST` | Liga bajo observación. Picks van a `value_picks` pero con flag de advertencia. | ✅ Producción (con warning) | Performance + warning |
| `SANDBOX` | Liga en paper trading. Picks van a `sandbox_picks`. | 🧪 Paper trading | Sandbox scorecard |
| `DISABLED` | Liga deshabilitada. No genera picks. | ❌ Ninguno | Solo histórico |

## 3. Métricas de Evaluación

Reutilizamos las métricas de `SandboxScorecardService` (ya implementado):

| Métrica | Fórmula | Umbral mínimo de muestra |
|---------|---------|--------------------------|
| `roi` | `sum(profit_loss) / sum(stakes)` | 30 picks resueltos |
| `brier_score` | `mean((p - outcome)^2)` | 30 picks resueltos |
| `hit_rate` | `won / resolved_picks` | 30 picks resueltos |
| `odds_coverage` | `matches_with_odds / total_matches` | 20 matches |
| `days_inactive` | Días desde último pick | N/A |
| `resolved_picks` | Total picks con resultado | N/A |
| `data_integrity_score` | `1 - (orphan_matches + missing_mappings) / total_matches` | 10 matches |

### Regla de muestra mínima

**No se evalúa una liga para degradación hasta que tenga al menos 30 picks resueltos.** Antes de eso, la liga permanece en su estado actual con `sample_warning = true`.

Para promoción (SANDBOX → WATCHLIST → ACTIVE), el umbral es también 30 picks resueltos.

## 4. Reglas de Transición

### ACTIVE → WATCHLIST
Condiciones (cualquiera):
- `roi < -15%` con `resolved_picks >= 30`
- `brier_score > 0.28` con `resolved_picks >= 30`
- `odds_coverage < 30%` con `total_matches >= 20`

Cooldown: 7 días desde última evaluación.

### WATCHLIST → ACTIVE (recuperación)
Condiciones (todas):
- `roi >= -5%` con `resolved_picks >= 30`
- `brier_score <= 0.26` con `resolved_picks >= 30`
- `odds_coverage >= 30%`
- Liga en WATCHLIST por al menos 14 días

### WATCHLIST → SANDBOX (degradación confirmada)
Condiciones (cualquiera):
- `roi < -25%` con `resolved_picks >= 50`
- `brier_score > 0.32` con `resolved_picks >= 50`
- `odds_coverage < 15%` con `total_matches >= 30`
- Liga en WATCHLIST por más de 30 días sin mejora

### SANDBOX → WATCHLIST (mejora)
Condiciones (todas):
- `roi >= 0%` con `resolved_picks >= 30`
- `brier_score <= 0.25` con `resolved_picks >= 30`
- `odds_coverage >= 25%`

### Cualquier estado → DISABLED
Condiciones (cualquiera):
- `odds_coverage < 5%` con `total_matches >= 30` (liga sin odds)
- `days_inactive >= 60` (liga muerta)
- `data_integrity_score < 0.5` (más de 50% de datos corruptos)

### DISABLED → SANDBOX (reactivación)
- Solo por acción manual del operador: `py cli.py leagues --reactivate <slug>`
- Empieza en SANDBOX, no en ACTIVE

## 5. Schema Changes

### Modificar `canonical_leagues`

```sql
-- Reemplazar is_active boolean por league_state enum
CREATE TYPE league_state AS ENUM ('active', 'watchlist', 'sandbox', 'disabled');

ALTER TABLE canonical_leagues 
    ADD COLUMN league_state league_state NOT NULL DEFAULT 'active';

-- Migrar datos existentes
UPDATE canonical_leagues SET league_state = 'active' WHERE is_active = true;
UPDATE canonical_leagues SET league_state = 'disabled' WHERE is_active = false;

-- Eventualmente: DROP COLUMN is_active (después de migrar todo el código)
```

### Nueva tabla: `league_health_evaluations`

```sql
CREATE TABLE league_health_evaluations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    canonical_league_id UUID NOT NULL REFERENCES canonical_leagues(id),
    
    -- Estado
    state_before league_state NOT NULL,
    state_after league_state NOT NULL,
    transition_reason VARCHAR(500),  -- descripción legible de por qué cambió
    
    -- Métricas al momento de evaluación
    resolved_picks INT NOT NULL,
    total_matches INT NOT NULL,
    roi NUMERIC(8,4),
    brier_score NUMERIC(6,4),
    hit_rate NUMERIC(6,4),
    odds_coverage NUMERIC(6,4),
    days_inactive INT NOT NULL,
    data_integrity_score NUMERIC(6,4),
    
    -- Metadata
    evaluation_type VARCHAR(20) NOT NULL,  -- 'scheduled', 'manual'
    evaluated_at TIMESTAMP NOT NULL DEFAULT NOW(),
    
    CONSTRAINT valid_state_transition CHECK (
        state_before != state_after 
        OR evaluation_type = 'scheduled'  -- allow no-change evaluations for logging
    )
);

CREATE INDEX idx_lhe_league ON league_health_evaluations(canonical_league_id);
CREATE INDEX idx_lhe_date ON league_health_evaluations(evaluated_at);
```

### Modificar ruteo de picks

El ruteo actual en `workflow_con_odds_automaticas.py` usa `is_sandbox` en la tabla `leagues`. Con el nuevo modelo:

```python
# ANTES: binary routing
if match_info.league_id in sandbox_league_ids:
    # → sandbox_picks
else:
    # → value_picks

# DESPUÉS: state-based routing
league_state = canonical_league.league_state
if league_state in ('active', 'watchlist'):
    # → value_picks (watchlist picks get a warning flag)
elif league_state == 'sandbox':
    # → sandbox_picks
else:  # disabled
    # → skip, no pick generated
```

## 6. Evaluation Logic

### Cuándo se ejecuta

**Diariamente**, después de `sync --update-results`, como un paso adicional:

```bash
# Workflow diario
py cli.py sync --update-results
py cli.py leagues --evaluate        # NUEVO: evalúa salud de ligas
py cli.py predict --high-confidence
```

### Pseudocódigo

```python
class LeagueHealthEvaluator:
    """Evalúa salud de ligas y aplica transiciones de estado."""
    
    async def evaluate_all(self) -> List[StateTransition]:
        transitions = []
        
        for league in await self.get_evaluable_leagues():
            # Calcular métricas usando SandboxScorecardService
            metrics = await self.calculate_metrics(league)
            
            # Verificar muestra mínima
            if metrics.resolved_picks < 30:
                continue  # No evaluar aún
            
            # Verificar cooldown
            last_eval = await self.get_last_evaluation(league.id)
            if last_eval and (now - last_eval.evaluated_at).days < 7:
                continue  # Cooldown activo
            
            # Determinar nuevo estado
            new_state = self.determine_state(league.league_state, metrics)
            
            if new_state != league.league_state:
                reason = self.build_reason(league.league_state, new_state, metrics)
                await self.apply_transition(league, new_state, reason, metrics)
                transitions.append(StateTransition(league, new_state, reason))
            else:
                # Log evaluación sin cambio
                await self.log_evaluation(league, metrics, "no_change")
        
        return transitions
    
    def determine_state(self, current: str, metrics: Metrics) -> str:
        """Aplica reglas de transición basadas en estado actual y métricas."""
        
        # Reglas de DISABLED (aplican desde cualquier estado)
        if metrics.odds_coverage < 0.05 and metrics.total_matches >= 30:
            return 'disabled'
        if metrics.days_inactive >= 60:
            return 'disabled'
        if metrics.data_integrity_score < 0.5:
            return 'disabled'
        
        if current == 'active':
            if metrics.roi < -0.15 and metrics.resolved_picks >= 30:
                return 'watchlist'
            if metrics.brier_score > 0.28 and metrics.resolved_picks >= 30:
                return 'watchlist'
            if metrics.odds_coverage < 0.30 and metrics.total_matches >= 20:
                return 'watchlist'
            return 'active'
        
        elif current == 'watchlist':
            # Promoción a ACTIVE
            if (metrics.roi >= -0.05 and metrics.brier_score <= 0.26 
                and metrics.odds_coverage >= 0.30 and metrics.resolved_picks >= 30):
                return 'active'
            # Degradación a SANDBOX
            if metrics.roi < -0.25 and metrics.resolved_picks >= 50:
                return 'sandbox'
            if metrics.brier_score > 0.32 and metrics.resolved_picks >= 50:
                return 'sandbox'
            if metrics.odds_coverage < 0.15 and metrics.total_matches >= 30:
                return 'sandbox'
            return 'watchlist'
        
        elif current == 'sandbox':
            # Promoción a WATCHLIST
            if (metrics.roi >= 0 and metrics.brier_score <= 0.25
                and metrics.odds_coverage >= 0.25 and metrics.resolved_picks >= 30):
                return 'watchlist'
            return 'sandbox'
        
        return current  # DISABLED stays DISABLED
```

## 7. Integration Points

### Pick Generation Pipeline

```python
# En workflow_con_odds_automaticas.py:
# 1. Obtener canonical_league para cada match
# 2. Filtrar por league_state:
#    - ACTIVE: generar pick → value_picks
#    - WATCHLIST: generar pick → value_picks (con warning en log)
#    - SANDBOX: generar pick → sandbox_picks
#    - DISABLED: skip match
```

### Performance Reporting

```
py cli.py performance                    # Solo ACTIVE + WATCHLIST
py cli.py performance --sandbox-scorecard # Solo SANDBOX
py cli.py performance --all-states       # Todas las ligas con su estado
```

### CLI Commands

```bash
# Ver estado de todas las ligas
py cli.py leagues --status

# Evaluar salud (batch)
py cli.py leagues --evaluate

# Override manual
py cli.py leagues --set-state <slug> <state>  # Logged como 'manual'
py cli.py leagues --reactivate <slug>          # DISABLED → SANDBOX

# Historial de transiciones
py cli.py leagues --history <slug>
```

### Output de `leagues --status`

```
=== LEAGUE STATUS ===

ACTIVE (24):
  premier-league-england          ROI: +8.2%  Brier: 0.22  Picks: 145  ✅
  serie-a-italy                   ROI: +3.1%  Brier: 0.24  Picks: 132  ✅
  brasileirao-south-america       ROI: +1.5%  Brier: 0.23  Picks: 89   ✅
  ...

WATCHLIST (3):
  super-league-switzerland        ROI: -12.3% Brier: 0.27  Picks: 45   ⚠️
  superliga-denmark               ROI: -18.1% Brier: 0.29  Picks: 38   ⚠️
  ...

SANDBOX (5):
  eredivisie-netherlands          ROI: +2.1%  Brier: 0.24  Picks: 22   🧪 (evaluating)
  ...

DISABLED (4):
  friendlies-world                Reason: odds_coverage < 5%            ❌
  ...
```

## 8. Migration Strategy

### Paso 1: Agregar `league_state` column
```sql
CREATE TYPE league_state AS ENUM ('active', 'watchlist', 'sandbox', 'disabled');
ALTER TABLE canonical_leagues ADD COLUMN league_state league_state NOT NULL DEFAULT 'active';
```

### Paso 2: Migrar estados existentes
```sql
-- Ligas de producción actuales → ACTIVE
UPDATE canonical_leagues cl
SET league_state = 'active'
FROM leagues l
JOIN league_source_mappings lsm ON lsm.external_id = l.external_id
WHERE lsm.canonical_league_id = cl.id
  AND COALESCE(l.is_sandbox, false) = false;

-- Ligas sandbox actuales → SANDBOX  
UPDATE canonical_leagues cl
SET league_state = 'sandbox'
FROM leagues l
JOIN league_source_mappings lsm ON lsm.external_id = l.external_id
WHERE lsm.canonical_league_id = cl.id
  AND l.is_sandbox = true;

-- Friendlies → DISABLED
UPDATE canonical_leagues SET league_state = 'disabled' 
WHERE slug LIKE '%friendlies%';
```

### Paso 3: Invertir lógica de sandbox
- Las 12 ligas sandbox actuales pasan a ACTIVE (ya tienen datos suficientes)
- Nuevas ligas onboarded empiezan en ACTIVE
- El evaluador las degrada si no rinden

### Paso 4: Deprecar `is_sandbox` y `is_active`
- Reemplazar todas las queries que usan `is_sandbox` por `league_state`
- Reemplazar `is_active` por `league_state != 'disabled'`
- Eventualmente eliminar ambas columnas

## 9. Principios de Diseño

1. **Conservador por defecto**: El sistema prefiere mantener ligas ACTIVE. Los umbrales de degradación son altos (ROI < -15%, Brier > 0.28).

2. **Data-driven**: Todas las transiciones se basan en métricas observadas. No hay flags manuales para degradar (solo para reactivar).

3. **Transparente**: Cada transición se logea con las métricas que la causaron. El historial es auditable.

4. **Gradual**: ACTIVE → WATCHLIST → SANDBOX → DISABLED. No hay saltos de ACTIVE a DISABLED (excepto por fallo crítico de datos).

5. **Reversible**: Cualquier liga puede recuperarse si sus métricas mejoran. DISABLED requiere reactivación manual.

6. **Reutiliza infraestructura existente**: Usa `SandboxScorecardService` para métricas, `canonical_leagues` para estado, `sandbox_picks`/`value_picks` para ruteo.
