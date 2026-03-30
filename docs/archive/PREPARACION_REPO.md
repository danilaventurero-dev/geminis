# 📦 Preparación para Repositorio - Geminis

## ✅ Archivos Preparados

### 1. Seguridad
- ✅ `.gitignore` - Excluye archivos sensibles
- ✅ `.env.template` - Template sin datos reales
- ✅ `.env.example` - Ya tenía placeholders (OK)
- ⚠️ `.env` - **NO se subirá** (está en .gitignore)

### 2. Licencia
- ✅ `LICENSE` - Licencia propietaria creada

### 3. Documentación
- ✅ `README.md` - Actualizado con nombre "Geminis"
- ✅ Todos los `.md` están listos

### 4. Estructura
- ✅ `src/` - Código organizado
- ✅ `scripts/deprecated/` - Scripts antiguos organizados
- ✅ CLI unificado funcionando

## 🔒 Archivos que NO se subirán

Estos archivos están en `.gitignore` y NO se subirán al repo:

```
.env                    # ⚠️ Contiene API keys reales
__pycache__/            # Cache de Python
.hypothesis/            # Datos de testing
logs/                   # Logs locales
*.log                   # Archivos de log
.vscode/                # Configuración de IDE
```

## 📋 Pasos para Subir al Repo

### 1. Crear el repositorio en GitHub/GitLab

Ve a tu plataforma y crea un nuevo repositorio:
- **Nombre:** `geminis` o `geminis-betting`
- **Descripción:** "Sistema de Value Betting con Expected Goals"
- **Visibilidad:** Privado (recomendado por licencia propietaria)
- **NO inicialices** con README, .gitignore o LICENSE (ya los tenemos)

### 2. Inicializar Git (si no está inicializado)

```bash
# Verificar si ya está inicializado
git status

# Si no está inicializado, ejecutar:
git init
```

### 3. Configurar Git (primera vez)

```bash
# Configurar nombre y email (si no lo has hecho)
git config --global user.name "Tu Nombre"
git config --global user.email "tu@email.com"
```

### 4. Agregar archivos

```bash
# Ver qué archivos se agregarán
git status

# Agregar todos los archivos (respetando .gitignore)
git add .

# Verificar que .env NO esté en la lista
git status
```

### 5. Primer commit

```bash
git commit -m "Initial commit: Geminis v2.0 - Sistema de Value Betting con CLI unificado

- Arquitectura hexagonal implementada
- CLI unificado con 4 comandos principales
- 140+ scripts organizados en deprecated/
- Modelo xG con detección de value bets
- Sistema de backtest completo
- Documentación completa"
```

### 6. Conectar con repositorio remoto

```bash
# Reemplaza <URL_DEL_REPO> con la URL que te dé GitHub/GitLab
git remote add origin <URL_DEL_REPO>

# Verificar
git remote -v
```

### 7. Subir al repositorio

```bash
# Primera vez (crea la rama main y sube)
git push -u origin main

# O si tu rama se llama master:
git push -u origin master
```

## ⚠️ Verificación de Seguridad

Antes de hacer push, verifica que NO se suban datos sensibles:

```bash
# Ver qué archivos se subirán
git ls-files

# Verificar que .env NO esté en la lista
git ls-files | grep .env

# Si aparece .env, DETENTE y ejecuta:
git rm --cached .env
git commit -m "Remove .env from tracking"
```

## 📊 Estadísticas del Proyecto

```
Total de archivos: ~200
Scripts en raíz: 6
Scripts deprecados: 140+
Líneas de código: ~15,000
Documentación: 20+ archivos .md
```

## 🎯 Después del Push

### 1. Verificar en la web
- Ve a tu repositorio en GitHub/GitLab
- Verifica que el README se vea bien
- Confirma que `.env` NO esté visible

### 2. Configurar .gitignore global (opcional)

```bash
# Crear .gitignore global para tu sistema
git config --global core.excludesfile ~/.gitignore_global

# Agregar archivos comunes de tu OS
echo ".DS_Store" >> ~/.gitignore_global
echo "Thumbs.db" >> ~/.gitignore_global
```

### 3. Proteger rama main (recomendado)

En GitHub/GitLab:
- Settings → Branches
- Proteger rama `main`
- Requerir pull requests para cambios

## 🔄 Workflow Futuro

```bash
# Hacer cambios
git add .
git commit -m "Descripción del cambio"
git push

# Crear rama para features
git checkout -b feature/nueva-funcionalidad
# ... hacer cambios ...
git push -u origin feature/nueva-funcionalidad
```

## 📝 Notas Importantes

1. **`.env` nunca se sube** - Está en .gitignore
2. **Cada desarrollador** debe crear su propio `.env` desde `.env.template`
3. **API keys** se comparten de forma segura (no por Git)
4. **Logs** no se suben (están en .gitignore)
5. **Cache de Python** no se sube (está en .gitignore)

## ✅ Checklist Final

Antes de hacer push, verifica:

- [ ] `.gitignore` está creado
- [ ] `.env` NO está en `git status`
- [ ] `.env.template` tiene solo placeholders
- [ ] `LICENSE` está creado
- [ ] `README.md` está actualizado
- [ ] Repositorio remoto está creado
- [ ] Has hecho `git init`
- [ ] Has configurado `git config`

---

**¿Listo para subir?** Sigue los pasos 1-7 y estarás en el repo en minutos.

**¿Tienes dudas?** Revisa este documento o pregunta antes de hacer push.
