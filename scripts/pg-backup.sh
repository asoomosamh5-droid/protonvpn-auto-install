#!/usr/bin/env bash
# NEWSINTEL PRO — PostgreSQL backup (Part 20, corrected Part 21).
# Creates a custom-format pg_dump via the running db container, then
# verifies it with pg_restore --list. Refuses to overwrite an existing
# file. Secrets stay inside the container environment — never printed,
# never passed on the command line / shell history.
#
# Usage:
#   scripts/pg-backup.sh [output-dir] [compose-project]
# Compose files (space-separated, in order):
#   NEWSINTEL_COMPOSE_FILES="docker-compose.yml"                          # current dev stack
#   NEWSINTEL_COMPOSE_FILES="docker-compose.yml docker-compose.local-prod.yml"  # local prod
#   NEWSINTEL_COMPOSE_FILES="docker-compose.yml docker-compose.prod.yml"        # domain prod
# Default: docker-compose.yml only (matches the stack running today).
set -euo pipefail

OUT_DIR="${1:-./backups}"
PROJECT="${2:-newsintel}"
COMPOSE_FILES="${NEWSINTEL_COMPOSE_FILES:-docker-compose.yml}"
STAMP="$(date +%Y%m%d-%H%M%S)"
FILE="${OUT_DIR}/newsintel-${STAMP}.dump"

mkdir -p "$OUT_DIR"
chmod 700 "$OUT_DIR" 2>/dev/null || true
if [ -e "$FILE" ]; then
  echo "Refusing to overwrite existing backup: $FILE" >&2
  exit 1
fi

COMPOSE_ARGS=(-p "$PROJECT")
for f in $COMPOSE_FILES; do
  COMPOSE_ARGS+=(-f "$f")
done

umask 077
docker compose "${COMPOSE_ARGS[@]}" exec -T db \
  sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$FILE"

# Verify: file non-empty and pg_restore can list its TOC.
[ -s "$FILE" ] || { echo "Backup is empty: $FILE" >&2; exit 1; }
docker compose "${COMPOSE_ARGS[@]}" exec -T db pg_restore --list < "$FILE" > /dev/null

SIZE="$(stat -c%s "$FILE" 2>/dev/null || stat -f%z "$FILE")"
echo "Backup verified: $FILE ($SIZE bytes)"
