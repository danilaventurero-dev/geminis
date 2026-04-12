#!/bin/bash

# =============================================================================
# League Sync Tester - Server Starter
# Levanta API y Frontend de forma confiable
# =============================================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$SCRIPT_DIR"

# Puertos
API_PORT=8000
FRONTEND_PORT=3000

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log_info() { echo -e "${GREEN}[INFO]${NC} $1"; }
log_warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

stop_servers() {
    log_info "Deteniendo servidores existentes..."
    API_PID=$(lsof -ti :$API_PORT 2>/dev/null || true)
    [ -n "$API_PID" ] && kill $API_PID 2>/dev/null || true
    FE_PID=$(lsof -ti :$FRONTEND_PORT 2>/dev/null || true)
    [ -n "$FE_PID" ] && kill $FE_PID 2>/dev/null || true
    sleep 1
}

run_migrations() {
    log_info "Ejecutando migraciones de base de datos..."
    cd "$PROJECT_DIR"
    PYTHONPATH=. alembic upgrade head
    log_info "Migraciones completadas"
}

start_api() {
    log_info "Iniciando API en puerto $API_PORT..."
    cd "$PROJECT_DIR"
    PYTHONPATH=. nohup python3 -m uvicorn src.presentation.api.main:app --host 0.0.0.0 --port $API_PORT > /tmp/api.log 2>&1 &
    for i in {1..10}; do
        curl -s http://localhost:$API_PORT/health >/dev/null 2>&1 && { log_info "API iniciada"; return 0; }
        sleep 1
    done
    log_error "API no respondió"
    return 1
}

start_frontend() {
    log_info "Iniciando Frontend en puerto $FRONTEND_PORT..."
    cd "$PROJECT_DIR/frontend"
    nohup npm run dev -- --host 0.0.0.0 --port $FRONTEND_PORT > /tmp/frontend.log 2>&1 &
    for i in {1..15}; do
        curl -s http://localhost:$FRONTEND_PORT >/dev/null 2>&1 && { log_info "Frontend iniciado"; return 0; }
        sleep 1
    done
    log_error "Frontend no respondió"
    return 1
}

case "${1:-start}" in
    start)
        stop_servers
        start_api && start_frontend
        echo ""
        log_info "Listo!"
        echo "   API:      http://localhost:$API_PORT"
        echo "   Frontend: http://localhost:$FRONTEND_PORT"
        ;;
    migrate)
        run_migrations
        ;;
    start-migrate)
        stop_servers
        run_migrations
        start_api && start_frontend
        echo ""
        log_info "Listo!"
        echo "   API:      http://localhost:$API_PORT"
        echo "   Frontend: http://localhost:$FRONTEND_PORT"
        ;;
    stop)  stop_servers; log_info "Detenidos" ;;
    status)
        curl -s http://localhost:$API_PORT/health >/dev/null 2>&1 && log_info "API OK" || log_warn "API down"
        curl -s http://localhost:$FRONTEND_PORT >/dev/null 2>&1 && log_info "Frontend OK" || log_warn "Frontend down"
        ;;
    *) echo "Usage: $0 {start|start-migrate|migrate|stop|status}"
       echo ""
       echo "Commands:"
       echo "  start          - Iniciar servidores sin migraciones"
       echo "  start-migrate  - Ejecutar migraciones y luego iniciar servidores"
       echo "  migrate        - Solo ejecutar migraciones"
       echo "  stop           - Detener servidores"
       echo "  status         - Ver estado de servidores"
       ;;
esac
