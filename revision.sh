#!/usr/bin/env bash
# Reinicio del entorno privado ya provisionado. No crea ni sustituye bases.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
source .env.revision
: "${REVIEW_OWNER_ID:?Falta el identificador del administrador autorizado}"
: "${REVIEW_ACCOUNT_PIN:?Falta la huella de la cuenta autorizada}"
export REVIEW_OWNER_ID REVIEW_ACCOUNT_PIN
export REVIEW_DATABASE_URL="mysql+pymysql://revision:${MYSQL_PASSWORD}@127.0.0.1:3320/brytech_revision?charset=utf8mb4"
export DATABASE_URL="$REVIEW_DATABASE_URL" APP_ENV=development
unset MYSQL_ROOT_PASSWORD MYSQL_PASSWORD
docker start brytech-revision >/dev/null
docker start brytech-demo >/dev/null
for i in {1..60}; do
  if docker exec brytech-revision sh -c 'MYSQL_PWD="$MYSQL_PASSWORD" mysql -urevision brytech_revision -e "SELECT 1"' >/dev/null 2>&1; then break; fi
  sleep 1
done
.venv/bin/alembic upgrade head
exec bash demo.sh
