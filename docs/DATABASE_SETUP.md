# Configuración de Base de Datos PostgreSQL

## Opción 1: Instalar PostgreSQL en Windows

### 1.1 Descargar PostgreSQL

1. Ve a https://www.postgresql.org/download/windows/
2. Descarga el instalador de PostgreSQL (versión 14 o superior recomendada)
3. Ejecuta el instalador

### 1.2 Durante la Instalación

1. **Puerto**: Deja el puerto por defecto `5432`
2. **Superusuario**: El usuario por defecto es `postgres`
3. **Contraseña**: Elige una contraseña segura (la necesitarás después)
4. **Locale**: Deja el por defecto
5. **Componentes**: Asegúrate de instalar:
   - PostgreSQL Server
   - pgAdmin 4 (herramienta gráfica)
   - Command Line Tools

### 1.3 Verificar Instalación

Abre PowerShell y ejecuta:

```powershell
psql --version
```

Deberías ver algo como: `psql (PostgreSQL) 14.x`

## Opción 2: Usar PostgreSQL con Docker (Alternativa)

Si prefieres usar Docker:

```bash
# Descargar e iniciar PostgreSQL
docker run --name sports-betting-db -e POSTGRES_PASSWORD=tu_password -p 5432:5432 -d postgres:14

# Verificar que está corriendo
docker ps
```

## Crear la Base de Datos

### Opción A: Usando pgAdmin (Interfaz Gráfica)

1. Abre pgAdmin 4
2. Conecta al servidor local (localhost)
3. Click derecho en "Databases" → "Create" → "Database"
4. Nombre: `sports_betting`
5. Owner: `postgres`
6. Click "Save"

### Opción B: Usando Línea de Comandos

```powershell
# Conectar a PostgreSQL
psql -U postgres

# Crear la base de datos
CREATE DATABASE sports_betting;

# Verificar
\l

# Salir
\q
```

### Opción C: Usando el Script Automático

```bash
py scripts/setup_database.py
```

## Configurar Variables de Entorno

### 1. Copiar el archivo de ejemplo

```bash
copy .env.example .env
```

### 2. Editar el archivo `.env`

Abre `.env` y configura:

```env
# API Configuration
API_URL=https://v3.football.api-sports.io
API_KEY=TU_API_KEY_AQUI  # ← Reemplaza con tu API key de API-Football

# Database Configuration
DB_HOST=localhost
DB_PORT=5432
DB_NAME=sports_betting
DB_USER=postgres
DB_PASSWORD=TU_PASSWORD_AQUI  # ← Reemplaza con tu contraseña de PostgreSQL

# Logging Configuration
LOG_LEVEL=INFO
```

## Obtener API Key de API-Football

1. Ve a https://www.api-football.com/
2. Crea una cuenta (tienen plan gratuito)
3. Ve a "Dashboard" → "My Access"
4. Copia tu API Key
5. Pégala en el archivo `.env`

**Plan Gratuito incluye:**
- 100 requests por día
- Acceso a todas las ligas principales
- Datos históricos

## Crear las Tablas

Una vez configurado el `.env`, ejecuta:

```bash
# Crear todas las tablas
py scripts/create_simulation_tables.py
```

Esto creará:
- Tabla `leagues` - Ligas deportivas
- Tabla `matches` - Partidos
- Tabla `match_simulations` - Simulaciones

## Verificar la Configuración

```bash
# Verificar que todo está configurado correctamente
py main.py status
```

Deberías ver:

```
=== Sports Betting API Integration Status ===

API URL: https://v3.football.api-sports.io
Rate Limit: 100 requests/minute
...
Database Host: localhost
Database Port: 5432
Database Name: sports_betting
...
```

## Troubleshooting

### Error: "connection refused"

**Problema**: PostgreSQL no está corriendo

**Solución**:
```powershell
# Verificar servicios de Windows
services.msc
# Buscar "postgresql" y asegurarte que está "Running"

# O reiniciar el servicio
net stop postgresql-x64-14
net start postgresql-x64-14
```

### Error: "password authentication failed"

**Problema**: Contraseña incorrecta en `.env`

**Solución**:
1. Verifica la contraseña en `.env`
2. Si olvidaste la contraseña, puedes resetearla:
   - Edita `pg_hba.conf` (en `C:\Program Files\PostgreSQL\14\data\`)
   - Cambia `md5` a `trust` temporalmente
   - Reinicia PostgreSQL
   - Cambia la contraseña con: `ALTER USER postgres PASSWORD 'nueva_password';`
   - Vuelve a cambiar `trust` a `md5`
   - Reinicia PostgreSQL

### Error: "database does not exist"

**Problema**: No se creó la base de datos

**Solución**:
```bash
psql -U postgres -c "CREATE DATABASE sports_betting;"
```

### Error: "API credentials validation failed"

**Problema**: API key incorrecta o sin créditos

**Solución**:
1. Verifica tu API key en https://www.api-football.com/dashboard
2. Verifica que tienes requests disponibles
3. Asegúrate de copiar la key completa (sin espacios)

## Próximos Pasos

Una vez configurado:

1. **Sincronizar datos**:
   ```bash
   py main.py sync-leagues --country Spain
   py main.py sync-matches --league-id 140 --season 2024
   ```

2. **Ver datos**:
   ```bash
   py main.py list-leagues
   py main.py list-matches --league-id <uuid> --status NS
   ```

3. **Simular partidos**:
   ```bash
   py main.py batch-simulate --league-id <uuid> --status NS
   ```

## Recursos Adicionales

- **PostgreSQL Docs**: https://www.postgresql.org/docs/
- **pgAdmin Docs**: https://www.pgadmin.org/docs/
- **API-Football Docs**: https://www.api-football.com/documentation-v3
