#!/usr/bin/env bash
# Restaura únicamente en un proyecto nuevo de recuperación, sin proxy.
set -euo pipefail
umask 077
src=$(realpath "${1:?Ruta de la copia}")
cd "$(dirname "$0")/.."
: "${RECOVERY_PROJECT:?Usa un nombre nuevo con prefijo recuperacion-}"
[[ "$RECOVERY_PROJECT" =~ ^recuperacion-[a-z0-9]+$ ]] || exit 2
[[ -z "$(docker volume ls -q --filter "label=com.docker.compose.project=$RECOVERY_PROJECT")" ]] || {
  echo "Ya existen volúmenes de ese proyecto. Usa otro nombre." >&2
  exit 1
}
(cd "$src" && sha256sum -c SHA256SUMS)
compose=(docker compose -p "$RECOVERY_PROJECT")
"${compose[@]}" up -d --wait db
# Las migraciones crean tablas vacías; no ejecutar la carga de catálogo inicial.
"${compose[@]}" run --rm --no-deps -T web alembic upgrade head
"${compose[@]}" run --rm --no-deps -T web alembic current | diff "$src/revision" -
gpg --decrypt "$src/datos.sql.gpg" | "${compose[@]}" exec -T db sh -ec '
  export MYSQL_PWD="$MYSQL_PASSWORD"
  exec mysql -u"$MYSQL_USER" "$MYSQL_DATABASE"'
gpg --decrypt "$src/fotos.tar.gpg" | "${compose[@]}" run --rm --no-deps -T web \
  tar --no-same-owner -C /app/assets/uploads -xf -
"${compose[@]}" run --rm --no-deps -T web python - <<'PY'
from pathlib import Path
from backend.models import Session, Image, Sale, Product, Variant
with Session() as s:
    missing = sum(not Path(i.ruta).is_file() for i in s.query(Image))
    if missing:
        raise SystemExit(f"Faltan {missing} imágenes")
    print("Productos, variantes y ventas:", *(s.query(t).count() for t in (Product, Variant, Sale)))
PY
echo "Recuperación aislada terminada. Verifica saldos antes de cambiar el tráfico."
