# BryTech · Cúcuta, Colombia

Tienda de tecnología con carrito local, tickets para WhatsApp y administración de ventas e inventario. El frontend conserva el logo y las fotografías originales. El backend sirve las páginas y la API desde el mismo origen. **Usa Uvicorn. Un servidor de archivos en la raíz expone código y configuración privados.**

## Instalación

Se validó con Python 3.12 y MySQL 8.4, InnoDB y utf8mb4. Desde la raíz, en Bash, prepara el entorno.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp -n .env.example .env
chmod 600 .env
```

Crea una base vacía con privilegios de administración de MySQL. El ejemplo genera una contraseña aleatoria en MySQL. Guárdala en el gestor de secretos y concede permisos solo sobre esta base. Ajusta el host según la conexión.

```sql
CREATE DATABASE brytech CHARACTER SET utf8mb4;
CREATE USER 'brytech'@'localhost' IDENTIFIED BY RANDOM PASSWORD;
GRANT ALL PRIVILEGES ON brytech.* TO 'brytech'@'localhost';
```

Edita .env en privado. La URL debe usar mysql+pymysql, usuario y contraseña codificados para URL y la base creada. Usa APP_ENV=development para HTTP local. En producción usa APP_ENV=production y HTTPS. La aplicación lee el entorno del proceso. En una terminal local carga únicamente tu propio archivo de configuración.

```sh
set -a
source .env
set +a
alembic upgrade head
python -m backend.cli seed
python -m backend.cli admin operador
uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

El último comando de administración pide dos veces una contraseña privada de 12 a 256 caracteres. Se guarda el hash Argon2id. No hay cuenta universal. Para reiniciar basta activar el entorno, cargar las variables y ejecutar Uvicorn. Aplica las migraciones pendientes al actualizar. Comprueba la portada en /, la API pública en /api/catalogo y el acceso en /admin. OpenAPI está en /openapi.json y Swagger UI en /docs durante desarrollo.

## Primeros productos

1. La carga inicial es repetible y conserva los productos existentes. Crea siete categorías, 24 fichas y 32 variantes sin activar. Los ceros iniciales son campos pendientes. No representan valores comerciales. La tienda comienza sin productos publicados.
2. En **Productos**, revisa ficha, categoría y descripción. Los identificadores se escriben en minúsculas sin espacios ni tildes. En cada variante introduce SKU único, precio y umbral reales. El descuento puede ser fijo en COP o porcentual. En cada variante selecciona una o varias fotos JPG, PNG o WebP desde el dispositivo. Cada foto se publica al subirla. Admite 8 MB y 24 megapíxeles por archivo y hasta 15 fotos por variante. Elige Usar de portada y pulsa Guardar. Quitar desvincula la imagen sin borrar el archivo. Las rutas de las fotos originales ya están cargadas. Los banners son ilustrativos.
3. En **Inventario**, registra el saldo inicial como ajuste positivo con costo unitario verificado y motivo. Registra una compra cuando deba contar como salida de caja. Activa la variante y su producto. El costo solo cambia mediante entradas. La tienda muestra agotado cuando se acaba el saldo.
4. Para migrar datos desde Treinta convierte una copia del archivo al formato CSV UTF-8 con comas y encabezado `id,producto,sku,color,precio,imagen`. Usa el ID de un producto existente, decimales con punto y rutas de imágenes separadas por `|`. En Productos selecciona Importar variantes. El lote admite hasta 500 000 caracteres y se revierte completo ante errores. El formato mínimo crea variantes inactivas. No importa historiales ni existencias. Concílialos por separado antes de cambiar de sistema.

## Operación

- El carrito persiste en localStorage. La clave anterior se conserva por compatibilidad. El checkout requiere HTTPS o localhost para la criptografía del navegador. POST /api/pedidos exige Idempotency-Key UUID y comprueba precios, cantidades, disponibilidad y entrega. Reintentar los mismos datos en la misma pestaña reutiliza la clave. El carrito permanece intacto.
- Un ticket pendiente conserva sus precios sin reservar unidades. El cliente debe pulsar Enviar en WhatsApp. La apertura del enlace a 573178385428 no acredita recepción. Busca el ID en Pedidos y confirma el pago antes de marcar vendido. Si falta stock, el pedido sigue pendiente. Cancelar solo cierra pendientes. Verifica el ticket en el panel aunque alguien edite el mensaje.
- Las ventas del checkout se atribuyen a WhatsApp. El formulario manual registra una variante por operación con descuento adicional por unidad. La API admite varias líneas. Revisa el histórico antes de repetir un registro manual ante pérdida de conexión.
- El inventario usa promedio ponderado móvil a seis decimales. Una entrada agrega cantidad por costo al valor previo y divide entre las unidades nuevas totales. Una salida conserva el promedio. Ajustes negativos y mermas usan signo negativo. La devolución positiva requiere costo documentado y registra el reingreso físico. No genera abonos, reembolsos ni reversión contable de la venta.
- Las ventas guardan precio y costo unitario históricos. Los importes se redondean a centavos. Las métricas se derivan de transacciones confirmadas. Utilidad bruta = ingresos menos costo vendido. Operativa = bruta menos gastos. Caja = ingresos menos compras menos gastos, suponiendo cobro y pago inmediatos. Margen y rentabilidad dividen la bruta entre ingresos y costo respectivamente. Sin denominador se muestra un guion.
- Los periodos usan hora de Bogotá, fechas inclusivas y semanas desde el lunes. Categoría y producto filtran ventas y existencias. Canal filtra ventas y sus movimientos. El tipo solo filtra movimientos. Los gastos son globales. Con filtros parciales se omiten caja y utilidad operativa. Inventario y alertas muestran el estado actual. La proyección usa precios tras descuentos menos valor al costo, incluyendo stock inactivo. El estimado de gastos solo afecta a la proyección neta. Cada tabla se exporta a CSV. Usa Imprimir y el destino PDF para el informe de la vista.

## Arquitectura y protección

backend/main.py delimita rutas. models.py define las tablas. catalog.py separa vistas públicas y privadas. commerce.py centraliza tickets, ventas, compras y movimientos. reports.py calcula resultados. security.py verifica sesiones de ocho horas con cookie HttpOnly, SameSite Strict y Secure en producción. Tras cinco fallos por IP en quince minutos se limita el acceso. Para escrituras administrativas usa JSON (application/octet-stream para POST /api/admin/fotos) y la cabecera X-CSRF obtenida del catálogo privado. El cierre revoca la sesión en base de datos. Las credenciales nunca van en los archivos servidos.

Antes de publicar configura TLS, un proxy de confianza que conserve la IP real y limite cuerpos y frecuencia de pedidos, copias de seguridad probadas, permisos de ejecución separados de migraciones, política de tratamiento y retención de datos y registros sin parámetros de búsqueda ni datos personales. Protege también las exportaciones. No hay pasarela de pagos, conciliación bancaria, facturación fiscal ni integración con la API de WhatsApp.

## Pruebas

```sh
python -m pytest -q
python -m pip install -r requirements-browser.txt
# Si no existe Chromium en PATH
python -m playwright install chromium
```

El primer comando usa SQLite temporal y omite concurrencia y navegador. Para la suite completa prepara otra base MySQL vacía cuyo nombre termine en `_test` con un usuario restringido a ella. Exporta TEST_DATABASE_URL con su URL privada. **La suite elimina el contenido de las tablas de esa base.** Ejecuta desde la raíz.

```sh
BROWSER_TEST=1 python -m pytest -q
alembic check
```

Chromium intercepta las conexiones externas. Los datos de prueba son sintéticos. Consulta FASES.md para el registro de validación.

## Primera cuenta desde el navegador

Tras aplicar las migraciones, el operador puede ejecutar `python -m backend.cli invitar` en una consola privada en lugar de crear el primer administrador con la CLI. La ruta devuelta se añade al origen HTTPS de la aplicación. Entrega el enlace solo al destinatario. No lo registres en archivos, tickets ni Git. Dura una hora y una nueva emisión invalida la anterior. Si se recarga la página antes de finalizar, vuelve a abrir la invitación original.

El navegador elimina el fragmento del historial y manda el token en el cuerpo JSON únicamente al enviar el formulario. Se almacena su huella SHA-256. El alta y el consumo son atómicos. Una cuenta administrativa existente cierra el alta web. El actor de datos sintéticos carece de privilegios y no puede iniciar sesión.

## Despliegue independiente con Docker Compose

En un servidor Linux con Docker Compose v2, apunta el dominio al servidor, abre 80 y 443 y mantén MySQL en la red privada. Usa un directorio propio y un proyecto Compose distinto de las pruebas. Antes de iniciar por primera vez, crea un archivo privado .env con DOMAIN (dominio real sin protocolo), MYSQL_PASSWORD y MYSQL_ROOT_PASSWORD. Genera cada clave por separado con `openssl rand -hex 32`. Restringe el archivo a su propietario. Conserva las claves en un gestor seguro. No reutilices el archivo de la demo.

```sh
docker compose -p brytechprod up -d --build --wait
docker compose -p brytechprod exec web python -m backend.cli invitar
```

Caddy termina HTTPS y reenvía a FastAPI. La ruta de invitación se usa una sola vez con el dominio HTTPS. La aplicación ejecuta las migraciones y la carga repetible de fichas. Revisa y activa cada producto y variante después de verificar costo, precio y conteo físico. Las cuentas y los datos de prueba permanecen separados. Los volúmenes mysql_data, fotos y certificados persisten tras reinicios. No uses down -v en producción.

Antes de aceptar pedidos activa las [copias automáticas cifradas de MySQL y fotos](ops/README.md) y configura un destino fuera del servidor. Ensaya su restauración en otro proyecto. Configura límites de tráfico y revisa las políticas de privacidad y conservación. El archivo de Treinta, los respaldos y los informes privados deben permanecer fuera del repositorio.

Para revisar con datos simulados sigue REVISION.md. No uses demo.sh para producción.

## Revisión privada de una migración

El entorno de revisión ya aprovisionado se reanuda con `bash revision.sh`. Requiere el volumen MySQL separado, la cuenta original de la demo, las variables privadas de ambos entornos y acceso HTTPS. No lo ejecutes en producción. La ruta /revision/admin exige sesión y comprueba el identificador y la huella de la cuenta autorizada. Si la credencial cambia, vuelve a verificar la identidad antes de renovar la huella. La revisión no expone API pública de catálogo ni checkout propios. Las imágenes subidas mediante el panel siguen siendo archivos públicos y deben ser aptas para la tienda.

- **Conteo** muestra exclusivamente saldos desconocidos. Registrar cero confirma que no hay unidades. La apertura solo puede hacerse una vez. Corrige saldos conocidos mediante ajustes con motivo. Una referencia pendiente no puede venderse, activarse ni registrar otros movimientos.
- **Treinta** conserva el comprobante, el neto aplicado y la diferencia. El detalle descontado determina el ingreso histórico. Compras e insumos se descuentan de caja, sin deducirlos de nuevo de la utilidad bruta. Clasifica cada egreso como mercancía, operativo o pendiente. Una clasificación pendiente impide presentar utilidad operativa definitiva.
- Las líneas históricas sin modelo o acabado identificable conservan su nombre original. No generan salidas de stock. Los informes por producto o variante pueden ser parciales. La revisión mantiene el catálogo inactivo hasta validarlo.
- El CSV de altas del panel admite nuevas variantes. La carga histórica se hace por separado con un lote JSON privado normalizado y verificado. Cambiar el Excel de consulta no escribe en la base.

En una base nueva, antes del primer arranque automático y de cualquier seed, aplica las migraciones y crea el administrador responsable. Con la base seleccionada en DATABASE_URL, ejecuta `python -m backend.legacy /ruta/privada/lote-privado.json ID_ADMIN` desde la raíz. El modelo Batch de backend/legacy.py define el contrato. Una transacción valida e inserta los datos y rechaza cargas repetidas. El comando seed conserva una migración con historial. No uses el lote inicial para sobrescribir avances posteriores. Para llevar a producción el estado revisado, realiza un respaldo actualizado de la base y fotos, migra la identidad del responsable con una cuenta real del entorno de destino y verifica los saldos en una restauración aislada. El actor de revisión sin permisos no permite iniciar sesión. El temporizador de producción no cubre el entorno privado de prueba.
