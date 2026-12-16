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
2. En **Productos**, revisa ficha, categoría y descripción. Los identificadores se escriben en minúsculas sin espacios ni tildes. En cada variante introduce SKU único, precio y umbral reales. El descuento puede ser fijo en COP o porcentual. Para las imágenes coloca archivos en assets y registra una ruta relativa por línea. La primera es la portada. Las rutas de las fotos originales ya están cargadas. Los banners son ilustrativos.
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

backend/main.py delimita rutas. models.py define las tablas. catalog.py separa vistas públicas y privadas. commerce.py centraliza tickets, ventas, compras y movimientos. reports.py calcula resultados. security.py verifica sesiones de ocho horas con cookie HttpOnly, SameSite Strict y Secure en producción. Tras cinco fallos por IP en quince minutos se limita el acceso. Para escrituras administrativas usa JSON y la cabecera X-CSRF obtenida del catálogo privado. El cierre revoca la sesión en base de datos. Las credenciales nunca van en los archivos servidos.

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
