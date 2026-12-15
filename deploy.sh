#!/usr/bin/env bash
# ============================================================
# ABBAD INTEL — Production Deploy Script
# Run on VPS after: domain pointed, certbot installed, .env.production ready
# ============================================================
set -euo pipefail

# --- Color codes ---
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'; BLUE='\033[0;34m'; NC='\033[0m'
log()  { echo -e "${GREEN}[+]${NC} $*"; }
warn() { echo -e "${YELLOW}[!]${NC} $*"; }
err()  { echo -e "${RED}[x]${NC} $*"; }
info() { echo -e "${BLUE}[i]${NC} $*"; }

# --- Config ---
PROJECT_ROOT="${PROJECT_ROOT:-/opt/abbad-intel}"
DOMAIN="${DOMAIN:-newsintel.example.com}"
COMPOSE_FILES=("-f" "docker-compose.yml" "-f" "docker-compose.production.yml")
ENV_FILE="${ENV_FILE:-.env.production}"
DC="docker compose --env-file ${ENV_FILE} -p newsintel ${COMPOSE_FILES[*]}"

# --- Pre-flight checks ---
check_root() {
  [[ $EUID -eq 0 ]] || { err "Run as root (sudo)"; exit 1; }
}

check_domain() {
  [[ "$DOMAIN" != "newsintel.example.com" ]] || { err "Set DOMAIN env var to your real domain"; exit 1; }
}

check_env() {
  [[ -f "$PROJECT_ROOT/$ENV_FILE" ]] || { err "Missing $PROJECT_ROOT/$ENV_FILE (copy from .env.production.example)"; exit 1; }
  # Verify no CHANGE_ME placeholders
  if grep -q "CHANGE_ME" "$PROJECT_ROOT/$ENV_FILE"; then
    err "$ENV_FILE contains CHANGE_ME placeholders — generate real secrets first"
    exit 1
  fi
}

check_certbot() {
  command -v certbot >/dev/null || { err "certbot not installed (apt install certbot)"; exit 1; }
}

check_dns() {
  local resolved
  resolved=$(dig +short "$DOMAIN" | head -1)
  [[ -n "$resolved" ]] || { warn "DNS for $DOMAIN not resolved yet (continuing anyway)"; return 0; }
  info "DNS resolves to: $resolved"
}

# --- Certbot ---
get_certs() {
  log "Obtaining/renewing TLS certificates for $DOMAIN"
  certbot certonly --standalone --non-interactive --agree-tos -m "admin@$DOMAIN" -d "$DOMAIN" || {
    warn "certbot failed — trying webroot mode (nginx must be running on port 80)"
    mkdir -p /var/www/certbot
    certbot certonly --webroot -w /var/www/certbot --non-interactive --agree-tos -m "admin@$DOMAIN" -d "$DOMAIN" || {
      err "Certificate acquisition failed"
      exit 1
    }
  }
  # Ensure nginx can read certs (mounted read-only)
  chmod 644 "/etc/letsencrypt/live/$DOMAIN/fullchain.pem"
  chmod 640 "/etc/letsencrypt/live/$DOMAIN/privkey.pem"
}

# --- Build & deploy ---
build_images() {
  log "Building production images"
  $DC build --no-cache backend frontend
}

validate_configs() {
  log "Validating compose and nginx configs"
  $DC config -q
  DOMAIN="$DOMAIN" envsubst '${DOMAIN}' < infrastructure/nginx.production.conf > /tmp/nginx_test.conf
  docker run --rm -v /tmp/nginx_test.conf:/etc/nginx/conf.d/default.conf:ro nginx:1.27-alpine nginx -t 2>&1 | grep -q "syntax is ok" || { err "nginx config test failed"; exit 1; }
}

stop_dev() {
  log "Stopping development stack (if running)"
  docker compose -p newsintel -f docker-compose.yml stop backend frontend nginx 2>/dev/null || true
}

apply_migrations() {
  log "Starting DB/Redis and applying migrations"
  $DC up -d db redis
  $DC run --rm backend alembic upgrade head
  $DC run --rm backend alembic current
}

start_services() {
  log "Starting backend, frontend, nginx"
  $DC up -d backend frontend nginx
}

health_check() {
  log "Running health checks"
  local max=30 i=0
  while (( i < max )); do
    if curl -fsS http://127.0.0.1:8000/api/v1/health >/dev/null 2>&1; then break; fi
    sleep 2; ((i++))
  done
  (( i == max )) && { err "Backend health check timed out"; exit 1; }

  if curl -fsS http://127.0.0.1:3000/ >/dev/null 2>&1; then
    log "Frontend OK"
  else
    err "Frontend health check failed"
    exit 1
  fi

  if curl -kfsS "https://$DOMAIN/api/v1/health" >/dev/null 2>&1; then
    log "HTTPS via Nginx OK"
  else
    warn "HTTPS check failed (may need DNS propagation or cert issue)"
  fi
}

post_deploy() {
  log "Deployment complete"
  info "URLs:"
  info "  https://$DOMAIN"
  info "  https://$DOMAIN/dashboard"
  info "  https://$DOMAIN/api/v1/health"
  info ""
  info "Next steps:"
  info "  1. Register admin: INITIAL_ADMIN_PASSWORD=... $DC run --rm backend python bootstrap_admin.py"
  info "  2. Enable scheduler in $ENV_FILE if needed (ENABLE_SCHEDULER=true)"
  info "  3. Setup backup cron: 0 2 * * * cd $PROJECT_ROOT && ./scripts/pg-backup.sh ./backups newsintel"
}

# --- Main ---
main() {
  cd "$PROJECT_ROOT"
  check_root
  check_domain
  check_env
  check_certbot
  check_dns
  get_certs
  build_images
  validate_configs
  stop_dev
  apply_migrations
  start_services
  health_check
  post_deploy
}

# --- Help ---
if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  cat <<EOF
Usage: sudo DOMAIN=your-domain.com $0

Environment variables:
  DOMAIN         Your real domain (required)
  PROJECT_ROOT   Project directory on VPS (default: /opt/abbad-intel)
  ENV_FILE       Env file name (default: .env.production)

Prerequisites on VPS:
  - Docker + docker compose plugin
  - certbot (apt install certbot)
  - Domain DNS A record pointing to this VPS
  - $PROJECT_ROOT/$ENV_FILE created from .env.production.example with real secrets

Examples:
  # First deploy (get certs, build, start):
  sudo DOMAIN=newsintel.mycompany.com ./deploy.sh

  # Subsequent deploys (skip certs, just rebuild images):
  sudo DOMAIN=newsintel.mycompany.com SKIP_CERTS=1 ./deploy.sh

EOF
  exit 0
fi

# Allow skipping certbot for quick rebuilds
if [[ "${SKIP_CERTS:-0}" == "1" ]]; then
  log "Skipping certbot (SKIP_CERTS=1)"
  get_certs() { log "Certbot skipped"; }
fi

main "$@"
