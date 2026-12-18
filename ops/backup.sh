#!/usr/bin/env bash
# Ejecutar desde el proyecto en un servidor Linux con Docker Compose y GnuPG.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
: "${BACKUP_DIR:?Directorio privado fuera del proyecto}"
: "${BACKUP_RECIPIENT:?Huella de la clave pública GPG de recuperación}"
[[ "$BACKUP_RECIPIENT" =~ ^[A-Fa-f0-9]{40,64}$ ]] || exit 2
dir=$(realpath -m "$BACKUP_DIR")
[[ "$dir" != "$PWD" && "$dir" != "$PWD/"* && "$dir" != / ]] || exit 2
mkdir -p "$dir"
exec 9>"$dir/.lock"
flock -n 9 || exit 1
compose=(docker compose -p "${COMPOSE_PROJECT_NAME:-brytechprod}")
stamp=$(date -u +%Y%m%dT%H%M%SZ)
name="brytech-$stamp"
temp=$(mktemp -d "$dir/.working.XXXXXXXX")
trap 'rm -rf -- "$temp"' EXIT
# No se almacenan contraseñas, .env, sesiones activas ni tokens de invitación.
encrypt() {
  gpg --batch --trust-model always --compress-algo zlib --encrypt \
      --recipient "$BACKUP_RECIPIENT" --output "$temp/$1.gpg"
}
"${compose[@]}" exec -T db sh -ec '
  export MYSQL_PWD="$MYSQL_PASSWORD"
  exec mysqldump -u"$MYSQL_USER" --single-transaction --quick --no-tablespaces \
    --skip-lock-tables --set-gtid-purged=OFF --hex-blob --no-create-info \
    --skip-add-locks --ignore-table=brytech.sesiones --ignore-table=brytech.fallos \
    --ignore-table=brytech.configuracion_inicial --ignore-table=brytech.alembic_version \
    "$MYSQL_DATABASE"' | encrypt datos.sql
"${compose[@]}" exec -T web tar -C /app/assets/uploads -cf - . | encrypt fotos.tar
"${compose[@]}" exec -T web alembic current > "$temp/revision"
grep -q '(head)' "$temp/revision"
git rev-parse HEAD > "$temp/commit"
(cd "$temp" && sha256sum datos.sql.gpg fotos.tar.gpg revision commit > SHA256SUMS)
mv -T "$temp" "$dir/$name"
if [[ -n "${BACKUP_REMOTE:-}" ]]; then
  rclone copy --immutable "$dir/$name" "$BACKUP_REMOTE/$name"
  rclone check --one-way "$dir/$name" "$BACKUP_REMOTE/$name"
fi
# Solo se rota después del éxito y solo en el directorio local administrado.
find "$dir" -regextype posix-extended -mindepth 1 -maxdepth 1 -type d \
  -regex '.*/brytech-[0-9]{8}T[0-9]{6}Z' -mtime +13 -exec rm -rf -- {} +
echo "Copia completada: $name"
