# Guía Rápida de Configuración

## 🚀 Configuración en 5 Pasos

### Paso 1: Obtener API Key de API-Football

1. Ve a https://www.api-football.com/
2. Crea una cuenta (plan gratuito disponible)
3. Ve a "Dashboard" → "My Access"
4. Copia tu API Key

**Plan Gratuito incluye:**
- ✅ 100 requests por día
- ✅ Acceso a todas las ligas principales
- ✅ Datos históricos

### Paso 2: Instalar PostgreSQL (si no lo tienes)

**Windows:**
1. Descarga desde: https://www.postgresql.org/download/windows/
2. Ejecuta el instalador
3. Durante la instalación:
   - Puerto: `5432` (por defecto)
   - Usuario: `postgres` (por defecto)
   - Contraseña: Elige una y recuérdala

**Verificar instalación:**
```bash
psql --version
```

### Paso 3: Configurar el Archivo .env

Abre el archivo `.env` que se creó en la raíz del proyecto y edita:

```env
# Reemplaza con tu API Key de API-Football
API_KEY=TU_API_KEY_AQUI

# Reemplaza con tu contraseña de PostgreSQL
DB_PASSWORD=TU_PASSWORD_AQUI
```

**Ejemplo:**
```env
API_KEY=a1b2c3d4e5f6g7h8i9j0k1l2m3n4o5p6
DB_PASSWORD=miPassword123
```

### Paso 4: Ejecutar el Script de Configuración

```bash
py scripts/setup_database.py
```

Este script:
- ✅ Verifica que PostgreSQL esté instalado
- ✅ Verifica que el .env esté configurado
- ✅ Crea la base de datos `sports_betting`
- ✅ Crea todas las tablas necesarias

**Output esperado:**
```
================================================================================
SPORTS BETTING DATABASE SETUP
================================================================================

Step 1: Checking PostgreSQL installation
--------------------------------------------------------------------------------
✓ PostgreSQL found: psql (PostgreSQL) 14.x

Step 2: Checking configuration
--------------------------------------------------------------------------------
✓ .env file configured

Step 3: Creating database
--------------------------------------------------------------------------------
✓ Database 'sports_betting' created

Step 4: Creating tables
--------------------------------------------------------------------------------
✓ All tables created successfully
  - leagues
  - matches
  - match_simulations

================================================================================
✅ DATABASE SETUP COMPLETED SUCCESSFULLY!
================================================================================
```

### Paso 5: Sincronizar Datos y Simular

```bash
# 1. Sincronizar ligas de España
py main.py sync-leagues --country Spain

# 2. Ver las ligas disponibles
py main.py list-leagues

# 3. Sincronizar partidos de La Liga (external_id: 140)
py main.py sync-matches --league-id 140 --season 2024

# 4. Ver partidos disponibles (copia el UUID de la liga)
py main.py list-matches --league-id <UUID_DE_LA_LIGA> --status NS

# 5. Simular partidos de la próxima jornada
py main.py batch-simulate --league-id <UUID_DE_LA_LIGA> --status NS --round 25
```

## 📊 Ejemplo Completo

```bash
# Sincronizar La Liga
py main.py sync-leagues --country Spain

# Output:
# ✓ Synchronized 3 leagues

# Ver ligas
py main.py list-leagues --country Spain

# Output:
# Spain:
#   • La Liga (Season 2024)
#     ID: 550e8400-e29b-41d4-a716-446655440000
#     External ID: 140

# Sincronizar partidos
py main.py sync-matches --league-id 140 --season 2024

# Output:
# ✓ Synchronized 380 matches

# Ver partidos próximos
py main.py list-matches --league-id 550e8400-e29b-41d4-a716-446655440000 --status NS --round 25

# Output:
# [R25] 2024-03-15 20:00 | NS   | Real Madrid vs Barcelona
# [R25] 2024-03-15 18:00 | NS   | Atletico Madrid vs Sevilla

# Simular jornada 25
py main.py batch-simulate --league-id 550e8400-e29b-41d4-a716-446655440000 --status NS --round 25

# Output:
# ✓ [R25] Real Madrid vs Barcelona
#   xG: 1.78 - 1.21
#   1X2: 45.2% / 26.5% / 28.3%
#   O/U 2.5: 58.7% / 41.3%
#   BTTS: 52.3%
```

## 🔧 Troubleshooting

### Error: "PostgreSQL not found"
**Solución:** Instala PostgreSQL desde https://www.postgresql.org/download/

### Error: "connection refused"
**Solución:** PostgreSQL no está corriendo. Inicia el servicio:
```bash
# Windows
net start postgresql-x64-14
```

### Error: "password authentication failed"
**Solución:** Verifica que la contraseña en `.env` sea correcta

### Error: "API credentials validation failed"
**Solución:** 
1. Verifica tu API key en https://www.api-football.com/dashboard
2. Asegúrate de tener requests disponibles (plan gratuito: 100/día)

### Error: "Insufficient data" al calcular xG
**Solución:** El equipo necesita al menos 5 partidos históricos. Sincroniza más partidos de la temporada.

## 📚 Documentación Completa

- **Configuración detallada**: `docs/DATABASE_SETUP.md`
- **Guía paso a paso**: `docs/GETTING_STARTED_REAL_DATA.md`
- **Motor de simulación**: `docs/SIMULATION_ENGINE.md`
- **Filtros avanzados**: `docs/ROUND_AND_DATE_FILTERS.md`

## 🎯 Próximos Pasos

Una vez que tengas datos sincronizados y simulaciones funcionando:

1. **Sincronizar cuotas**: `py main.py sync-odds`
2. **Comparar con mercado**: Step 4 - Probability Calculator (próximo)
3. **Detectar value bets**: Identificar oportunidades
4. **Gestión de bankroll**: Kelly Criterion

## 💡 Consejos

- **Plan gratuito**: 100 requests/día es suficiente para 1-2 ligas
- **Sincronización**: Hazlo 1-2 veces por semana
- **Jornadas**: Simula solo las jornadas que te interesan con `--round`
- **Fechas**: Usa `--from-date` y `--to-date` para filtrar por fin de semana

## ❓ ¿Necesitas Ayuda?

1. Revisa los logs en `logs/`
2. Consulta `docs/DATABASE_SETUP.md` para troubleshooting detallado
3. Verifica tu configuración: `py main.py status`
