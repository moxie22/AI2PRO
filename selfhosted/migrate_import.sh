#!/usr/bin/env bash
# Import the Windows migration bundle into a Linux ECS and start the full stack.
# Usage:
#   bash migrate_import.sh /opt/cs-bot/cs-bot-migrate.tar.gz
set -euo pipefail

BUNDLE="${1:-/opt/cs-bot/cs-bot-migrate.tar.gz}"
BASE="${BASE:-/opt/cs-bot}"
REPO="$BASE/repo"
SELF="$REPO/selfhosted"
MIG="$BASE/migrate"

if ! command -v docker >/dev/null 2>&1; then
  echo "ERROR: docker not installed" >&2
  exit 1
fi
docker compose version >/dev/null 2>&1 || { echo "ERROR: docker compose v2 required" >&2; exit 1; }
[ -e "$BUNDLE" ] || { echo "ERROR: bundle not found: $BUNDLE" >&2; exit 1; }
[ -f "$SELF/docker-compose.yml" ] || { echo "ERROR: repo not found at $REPO" >&2; exit 1; }

mkdir -p "$BASE/models" "$BASE/files" "$BASE/web/dist" "$SELF/data" "$MIG"

if [ -d "$BUNDLE" ]; then
  MIG="$BUNDLE"
else
  rm -rf "$MIG"
  mkdir -p "$MIG"
  tar -xzf "$BUNDLE" -C "$MIG"
fi

for d in data models files web/dist; do
  if [ -d "$MIG/$d" ]; then
    cp -a "$MIG/$d/." "$(
      case "$d" in
        data) echo "$SELF/data" ;;
        *) echo "$BASE/$d" ;;
      esac
    )/"
    echo "IMPORT $d"
  fi
done

[ -f "$MIG/env.txt" ] || { echo "ERROR: env.txt missing in bundle" >&2; exit 1; }
cp "$MIG/env.txt" "$SELF/.env"
chmod 600 "$SELF/.env"
# Containerized MySQL is reached by compose service name on the internal network.
sed -i 's/^MYSQL_HOST=.*/MYSQL_HOST=mysql/' "$SELF/.env"
sed -i 's/^EMBEDDING_MODEL_DIR=.*/EMBEDDING_MODEL_DIR=\/app\/models/' "$SELF/.env"
if [ -f "$MIG/services/changelog_data.json" ]; then
  cp "$MIG/services/changelog_data.json" "$SELF/services/changelog_data.json"
  echo "IMPORT services/changelog_data.json"
fi
echo "ENV    $SELF/.env (MYSQL_HOST=mysql, EMBEDDING_MODEL_DIR=/app/models)"

get_env() {
  grep -E "^$1=" "$SELF/.env" | head -1 | cut -d= -f2- || true
}
MYSQL_USER="$(get_env MYSQL_USER)"
MYSQL_PASSWORD="$(get_env MYSQL_PASSWORD)"
MYSQL_DB="$(get_env MYSQL_DB)"
[ -n "$MYSQL_USER" ] && [ -n "$MYSQL_PASSWORD" ] && [ -n "$MYSQL_DB" ] || {
  echo "ERROR: MYSQL_USER / MYSQL_PASSWORD / MYSQL_DB required in .env" >&2
  exit 1
}

cd "$SELF"
docker compose --profile infra --env-file .env up -d --build

echo "WAIT   mysql healthcheck"
for i in $(seq 1 30); do
  if docker compose exec -T -e MYSQL_PWD="$MYSQL_PASSWORD" mysql mysqladmin ping -uroot >/dev/null 2>&1; then
    echo "MYSQL  ready"
    break
  fi
  [ "$i" -eq 30 ] && { echo "ERROR: mysql did not become ready" >&2; exit 1; }
  sleep 2
done

if [ -f "$MIG/cs_bot.sql" ]; then
  echo "IMPORT cs_bot.sql"
  docker compose exec -T -e MYSQL_PWD="$MYSQL_PASSWORD" mysql mysql -uroot < "$MIG/cs_bot.sql"
else
  echo "ERROR: cs_bot.sql missing in bundle" >&2
  exit 1
fi

cat > "$MIG/grant.sql" <<SQL
CREATE USER IF NOT EXISTS '${MYSQL_USER}'@'%' IDENTIFIED BY '${MYSQL_PASSWORD}';
GRANT SELECT, INSERT, UPDATE, DELETE ON \`${MYSQL_DB}\`.* TO '${MYSQL_USER}'@'%';
FLUSH PRIVILEGES;
SQL
docker compose exec -T -e MYSQL_PWD="$MYSQL_PASSWORD" mysql mysql -uroot < "$MIG/grant.sql"
rm -f "$MIG/grant.sql"

docker compose --env-file .env restart gateway chat kb product admin file
echo "WAIT   application services"
sleep 6
docker compose --env-file .env ps --format "table {{.Name}}\t{{.Status}}"
curl -fsS http://127.0.0.1:8000/api/status || true
echo ""
echo "IMPORT DONE"
