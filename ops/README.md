# Copias y recuperación de BryTech

Para un servidor Linux con Docker Engine, Compose v2, systemd, Bash, GNU coreutils, flock, Git y GnuPG. El despliegue del README usa el proyecto brytechprod en /opt/brytech. Los comandos siguientes corresponden al futuro servidor. El repositorio y el archivo de configuración deben quedar bajo control del operador de confianza, sin permiso de escritura de la aplicación. El servicio de respaldo tiene acceso al motor Docker.

## Preparación

1. En una máquina de confianza crea una clave GPG de cifrado con contraseña y conserva una copia de recuperación fuera del servidor. Comprueba que puedes descifrar. Importa **solo la clave pública** en el llavero GPG del usuario que ejecutará el respaldo (root en esta unidad). Comprueba su huella completa por un canal independiente.
2. Prepara un destino de backup externo con credenciales restringidas. Para rclone usa un remoto con versión o retención inmutable y un prefijo exclusivo. Comprueba espacio y lectura. Si se omite BACKUP_REMOTE solo quedará la copia local, insuficiente ante pérdida del servidor.
3. Crea /etc/brytech/backup.conf con permisos 600. Sustituye los valores de ejemplo. Configura rclone para el usuario del servicio.

```ini
BACKUP_DIR=/var/backups/brytech
BACKUP_RECIPIENT=HUELLA_COMPLETA_DE_LA_CLAVE_PUBLICA
BACKUP_REMOTE=remoto:brytech/diarias
COMPOSE_PROJECT_NAME=brytechprod
```

El servicio espera que Compose lea su .env privado en /opt/brytech. Guarda las credenciales del despliegue por separado en un gestor de secretos. No guardes la clave privada, la configuración de rclone ni los respaldos en Git.

## Activación en el servidor

```sh
cd /opt/brytech
sudo install -m 644 ops/brytech-backup.{service,timer} /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl start brytech-backup.service
sudo journalctl -u brytech-backup.service -n 30
sudo systemctl enable --now brytech-backup.timer
systemctl list-timers brytech-backup.timer
```

La tarea se ejecuta diariamente a las 03:00 de Bogotá con hasta cinco minutos de demora. Si el servidor estaba apagado se recupera la ejecución pendiente al arrancar. Se generan dos archivos cifrados, datos SQL y fotos, con revisión de Alembic, commit y sumas SHA-256. Se excluyen sesiones, intentos fallidos y tokens de invitación. Se conservan copias locales durante al menos 14 días y la rotación solo ocurre tras un respaldo correcto. Configura la retención externa por separado. No ejecutes migraciones mientras se genera la copia.

Activa una alerta externa si la última copia verificada supera 26 horas o el disco se llena. Un respaldo diario puede perder hasta un día de cambios. Comprueba el historial del servicio y realiza un ensayo de restauración mensual y antes de actualizar el esquema.

## Ensayo de restauración

Usa una máquina de confianza aislada con la clave privada y una copia de origen confiable. Comprueba el commit indicado, recupera esa versión del código y prepara un .env independiente con contraseñas nuevas y DOMAIN=localhost. No uses la base activa. El proyecto de recuperación solo arranca MySQL y tareas puntuales, sin publicar puertos.

```sh
docker compose build web
export RECOVERY_PROJECT=recuperacion-$(date +%s)
bash ops/restore.sh /ruta/a/brytech-AAAAMMDDTHHMMSSZ
docker compose -p "$RECOVERY_PROJECT" stop db
```

El script exige volúmenes nuevos, valida las sumas y la revisión de Alembic, crea las tablas sin datos iniciales e importa las filas y las imágenes. Usa únicamente archivos de una fuente verificada. Las sumas detectan daños accidentales y no acreditan autoría. En caso de error, conserva los registros y vuelve a empezar con otro proyecto nuevo. Revisa cantidades, costos, ventas, gastos, fotos y acceso administrativo antes de decidir una recuperación real. Los volúmenes del ensayo contienen información privada y deben protegerse hasta su eliminación controlada.
