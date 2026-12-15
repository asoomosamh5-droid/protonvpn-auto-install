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
# Standalone production stack (never overlay docker-compose.yml: compose
# unions `ports:`, which would publish backend/frontend on the host).
COMPOSE_FILES=("-f" "docker-compose.production.yml")
ENV_FILE="${ENV_FILE:-.env.production}"
DC="docker compose --env-file ${ENV_FILE} -p newsintel ${COMPOSE_FILES[*]}"
# DOMAIN may be preset in the environment or read from $ENV_FILE below.
DOMAIN="${DOMAIN:-}"

# --- Pre-flight checks ---
check_root() {
  [[ $EUID -eq 0 ]] || { err "Run as root (sudo)"; exit 1; }
}

check_domain() {
  [[ -n "$DOMAIN" && "$DOMAIN" != "newsintel.example.com" ]] || { err "Set DOMAIN (env or $ENV_FILE) to your real domain"; exit 1; }
}

load_domain_from_env() {
  # Prefer an explicit $DOMAIN; fall back to the DOMAIN= line in the env file.
  if [[ -z "$DOMAIN" && -f "$PROJECT_ROOT/$ENV_FILE" ]]; then
    DOMAIN=$(grep -E '^DOMAIN=' "$PROJECT_ROOT/$ENV_FILE" | tail -1 | cut -d= -f2- | tr -d '"\r' | xargs)
  fi
}

check_env() {
  [[ -f "$PROJECT_ROOT/$ENV_FILE" ]] || { err "Missing $PROJECT_ROOT/$ENV_FILE (copy from .env.production.example)"; exit 1; }
  # Verify no CHANGE_ME placeholders
  if grep -q "CHANGE_ME" "$PROJECT_ROOT/$ENV_FILE"; then
    err "$ENV_FILE contains CHANGE_ME placeholders — generate real secrets first"
    exit 1
  fi
  # Public origin must match the TLS domain or CORS/login redirects break.
  if ! grep -E '^FRONTEND_URL=' "$PROJECT_ROOT/$ENV_FILE" | grep -q "$DOMAIN"; then
    err "FRONTEND_URL in $ENV_FILE must contain DOMAIN=$DOMAIN"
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
# Certificates live INSIDE the project (./certbot/conf) because that is
# what docker-compose.production.yml mounts to /etc/letsencrypt.
CERTBOT_CONF="$PROJECT_ROOT/certbot/conf"
CERTBOT_WORK="$PROJECT_ROOT/certbot/work"
CERTBOT_LOGS="$PROJECT_ROOT/certbot/logs"
CERTBOT_WWW="$PROJECT_ROOT/certbot/www"

get_certs() {
  log "Obtaining/renewing TLS certificates for $DOMAIN"
  mkdir -p "$CERTBOT_CONF" "$CERTBOT_WORK" "$CERTBOT_LOGS" "$CERTBOT_WWW"
  if [[ -f "$CERTBOT_CONF/live/$DOMAIN/fullchain.pem" ]]; then
    log "Certificate already present for $DOMAIN (renewal is handled by cron certbot renew)"
    return 0
  fi
  certbot certonly --standalone --non-interactive --agree-tos -m "admin@$DOMAIN" -d "$DOMAIN" \
      --config-dir "$CERTBOT_CONF" --work-dir "$CERTBOT_WORK" --logs-dir "$CERTBOT_LOGS" || {
    warn "certbot standalone failed — trying webroot mode (nginx must be running on port 80)"
    certbot certonly --webroot -w "$CERTBOT_WWW" --non-interactive --agree-tos -m "admin@$DOMAIN" -d "$DOMAIN" \
        --config-dir "$CERTBOT_CONF" --work-dir "$CERTBOT_WORK" --logs-dir "$CERTBOT_LOGS" || {
      err "Certificate acquisition failed"
      exit 1
    }
  }
}

# --- Build & deploy ---
build_images() {
  log "Building production images"
  $DC build --no-cache backend frontend
}

validate_configs() {
  log "Validating compose and nginx configs"
  $DC config -q
  # nginx -t needs resolvable upstreams + existing cert files. Use the
  # template mount (entrypoint envsubst resolves ${DOMAIN}), stub DNS
  # entries, and either real certs or a throwaway self-signed pair.
  local certs_dir="$CERTBOT_CONF"
  if [[ ! -f "$certs_dir/live/$DOMAIN/fullchain.pem" ]]; then
    local stub="/tmp/nginx_stub_certs"
    rm -rf "$stub"
    mkdir -p "$stub/live/$DOMAIN"
    # nginx:alpine ships libssl but no openssl CLI — use alpine + apk.
    docker run --rm -v "$stub:/certs" alpine:3.20 sh -c \
      "apk add --no-cache openssl >/dev/null && openssl req -x509 -nodes -days 1 -newkey rsa:2048 \
         -keyout /certs/live/$DOMAIN/privkey.pem \
         -out /certs/live/$DOMAIN/fullchain.pem -subj /CN=$DOMAIN" >/dev/null 2>&1 \
      || { err "Could not generate stub cert for nginx validation (need docker pull alpine:3.20)"; exit 1; }
    certs_dir="$stub"
  fi
  docker run --rm \
    -e DOMAIN="$DOMAIN" \
    --add-host backend:127.0.0.1 --add-host frontend:127.0.0.1 \
    -v "$PROJECT_ROOT/infrastructure/nginx.production.conf:/etc/nginx/templates/default.conf.template:ro" \
    -v "$certs_dir:/etc/letsencrypt:ro" \
    nginx:1.27-alpine sh -c \
      '/docker-entrypoint.sh nginx -t' 2>&1 | grep -q "syntax is ok" || { err "nginx config test failed"; exit 1; }
  log "nginx config OK"
}

stop_dev() {
  log "Stopping development stack (if running)"
  # Fixed container_name values — stop by name regardless of project label.
  docker stop newsintel_backend newsintel_frontend newsintel_nginx 2>/dev/null || true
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
  log "Running health checks (via local Nginx on 443; backend/frontend publish no host ports)"
  local max=30 i=0
  while (( i < max )); do
    if curl -kfsS --resolve "$DOMAIN:443:127.0.0.1" "https://$DOMAIN/api/v1/health" >/dev/null 2>&1; then break; fi
    sleep 2; ((i++))
  done
  (( i == max )) && { err "Backend health check via Nginx timed out"; exit 1; }
  log "Backend API via Nginx OK"

  if curl -kfsS --resolve "$DOMAIN:443:127.0.0.1" "https://$DOMAIN/" >/dev/null 2>&1; then
    log "Frontend via Nginx OK"
  else
    err "Frontend health check via Nginx failed"
    exit 1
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
  info "  4. Cert renewal cron: 0 3 * * * certbot renew --webroot -w $CERTBOT_WWW --config-dir $CERTBOT_CONF --work-dir $CERTBOT_WORK --logs-dir $CERTBOT_LOGS && $DC exec nginx nginx -s reload"
}

# --- Main ---
main() {
  cd "$PROJECT_ROOT"
  load_domain_from_env
  check_root
  check_env
  check_domain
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
