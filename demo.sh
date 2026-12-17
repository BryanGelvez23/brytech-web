#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
if [[ ! -e .env.demo ]]; then
  printf 'MYSQL_PASSWORD=%s\nMYSQL_ROOT_PASSWORD=%s\n' "$(openssl rand -hex 32)" "$(openssl rand -hex 32)" > .env.demo
fi
source .env.demo
export MYSQL_PASSWORD MYSQL_ROOT_PASSWORD
if ! docker container inspect brytech-demo >/dev/null 2>&1; then
  docker run -d --name brytech-demo -p 127.0.0.1:3319:3306 -e MYSQL_PASSWORD -e MYSQL_ROOT_PASSWORD -e MYSQL_DATABASE=brytech_demo -e MYSQL_USER=demo -v brytech_demo_mysql:/var/lib/mysql mysql:8.4
else
  docker start brytech-demo >/dev/null
fi
unset MYSQL_ROOT_PASSWORD
export DATABASE_URL="mysql+pymysql://demo:${MYSQL_PASSWORD}@127.0.0.1:3319/brytech_demo?charset=utf8mb4" APP_ENV=development
unset MYSQL_PASSWORD
if [[ ! -x .venv/bin/python ]]; then python3 -m venv .venv; fi
source .venv/bin/activate
if ! cmp -s requirements.txt .venv/installed-demo; then
  python -m pip install -r requirements.txt
  cp requirements.txt .venv/installed-demo
fi
for i in {1..60}; do
  if docker exec brytech-demo sh -c 'MYSQL_PWD="$MYSQL_PASSWORD" mysql -udemo brytech_demo -e "SELECT 1"' >/dev/null 2>&1; then break; fi
  sleep 1
done
alembic upgrade head
python -m tools.demo
if [[ ${1:-} == admin ]]; then exec python -m backend.cli admin "${2:-bryan}"; fi
exec uvicorn backend.main:app --host 0.0.0.0 --port 3000 --no-access-log
