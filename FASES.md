# Registro de implementación y pruebas

Rama local `feature/brytech-tienda`, basada en el commit `40275fc` de main. Se revisaron el inventario de archivos, README, AGENTS, páginas, estilos, datos y scripts. Se mantuvo el frontend existente. Para probar el checkout se implementaron conjuntamente las transacciones y las rutas de las fases 2 a 4. Los resultados siguientes corresponden al código integrado.

## 1. Tienda

- Archivos modificados en la portada, catálogo, producto, carrito, styles.css y js/app.js, js/navigation.js, js/data.js y js/cart.js. Se retiraron cuenta.html y pedido.html, que solo simulaban acceso o consultas locales. Las consultas reales se atienden por WhatsApp. Las fotografías y el logo permanecen intactos.
- Pasaron las comprobaciones de sintaxis y Chromium. Se verificaron hover, clic fuera, Escape, selección móvil, posiciones de scroll 110, 55 y 10 px con altura estable, ancho de 900 y 375 px, texto con etiquetas HTML e incremento, persistencia, decremento, eliminación y vaciado del carrito.
- Pendiente validar en dispositivos físicos y con lectores de pantalla. Los banners continúan siendo ilustrativos.

## 2. Tickets y ventas

- checkout.html, js/checkout.js, js/cart.js y backend/commerce.py conectan el formulario con tickets y ventas. La clave UUID se reutiliza por huella del formulario dentro de la sesión de pestaña.
- Pasaron reintento ante HTTP 503, validación de precios, dirección y cantidades, cancelación, clave repetida y carrito conservado. El navegador interceptó la navegación a wa.me y comparó el ticket y subtotal con el registro administrativo. El panel marcó el ticket vendido.
- La entrega de un mensaje real requiere intervención del cliente y queda fuera de las pruebas.

## 3. Base de datos

- backend/models.py, backend/catalog.py, backend/commerce.py, backend/cli.py, backend/catalogo.json, alembic.ini y migrations implementan esquema, datos iniciales y operaciones. La venta bloquea ticket y variantes ordenadas por ID, registra detalles, costo y movimientos en un solo commit. La base exige una única venta por pedido y saldos no negativos.
- Pasaron migración, alembic check, carga repetida, promedio ponderado, costo histórico, compra, merma, ajuste, devolución y venta manual. En MySQL 8.4 se verificaron solicitudes simultáneas con la misma clave, dobles confirmaciones, competencia por el saldo final y rechazo completo de una venta con varias líneas.
- Pendiente la carga de información comercial verificada y conciliación de saldos iniciales.

## 4. Seguridad

- backend/security.py, backend/main.py, login.html, js/login.js, .env.example y .gitignore cubren sesiones, validación, cabeceras y exclusión de archivos privados.
- Pasaron control de acceso, cookies, expiración, revocación, intentos fallidos, CSRF, restricción de rutas privadas, validación de imágenes y separación del catálogo público. Se comprobó la redirección desde /admin.
- Quedan pendientes configuración de infraestructura HTTPS, credenciales operativas, respaldo y revisión de seguridad antes de exposición pública.

## 5. Panel y reportes

- admin.html, admin.css, js/admin.js, js/vendor y backend/reports.py implementan administración, gráficos Chart.js locales, informes, CSV y estilos de impresión.
- Pasaron navegación móvil entre módulos, edición de variante, gasto, búsqueda de pedido, filtros de API, resultados históricos, utilidad y caja, proyección, importación atómica y descarga CSV. La prueba inicial del historial sin gastos se amplió para crear un gasto y comprobar el resultado.
- Pendiente confirmar la correspondencia de columnas con una exportación real de Treinta y revisar la impresión en el dispositivo de uso. Los reportes cargan el periodo solicitado en memoria.

## 6. Entrega

- README.md, AGENTS.md, FASES.md, requirements.txt, requirements-browser.txt y tests incluyen instrucciones y pruebas reproducibles.
- En un entorno Python 3.12 recién instalado, pip check y alembic check pasaron. Con MySQL 8.4 y Chromium pasaron 13 pruebas. Con SQLite temporal pasaron 11 y se omitieron explícitamente la prueba de concurrencia MySQL y la de navegador.
- La puesta en producción y el envío de mensajes reales no forman parte de esta validación.

## Configuración inicial privada

Se añadieron configurar.html, js/configurar.js, backend/setup.py, la migración fb02e56feebf y pruebas de alta. Se ajustaron modelos, rutas, CLI, seguridad y el actor de la demo. El historial de 46 movimientos se conservó. En MySQL y Chromium pasaron 17 pruebas, incluidas caducidad, reemisión, uso único, doble envío, confirmación y acceso posterior. En SQLite pasaron 13 y se omitieron cuatro de concurrencia y navegador. El titular debe completar el alta en su propio navegador.

## Fotos por variante y preparación de despliegue

backend/photos.py, backend/main.py, js/admin.js y admin.css incorporan carga autenticada con verificación CSRF, validación y recodificación de imágenes. Dockerfile, compose.yaml, Caddyfile y .dockerignore separan la base y las fotos persistentes de los datos de desarrollo. Se excluyeron documentos financieros y archivos privados del repositorio. Se conservan demo.sh, tools/demo.py y REVISION.md para reproducir la revisión por separado.

Pasaron 19 pruebas con MySQL y Chromium, incluyendo las tres fotos por color del X11. Se validó Caddy y se verificaron en contenedores el arranque de MySQL y FastAPI, Alembic, el permiso de escritura del volumen y la ausencia de ventas de prueba. Se usó la CA del entorno como secreto de BuildKit para descargar paquetes. Quedan pendientes el hosting, el dominio, la verificación HTTPS pública, las copias externas y la conciliación antes de importar operaciones reales.

## Validación previa a producción y respaldos

Se añadieron scripts de copia y restauración, un servicio y temporizador de systemd y una guía de recuperación en ops/. Compose excluye el tráfico interno de Caddy a FastAPI del proxy HTTP del entorno. Se comprobó redirección HTTP 308 y HTTPS 200 con la CA privada de Caddy en puertos de loopback, sin DNS público.

Pasaron las 19 pruebas de API y navegador. Se generaron dos respaldos GPG en el entorno de validación y se restauraron en proyectos independientes con volúmenes nuevos. Se comprobaron el archivo de imagen byte a byte, ventas, movimientos, saldo y costo histórico. Se revisaron sintaxis y calendario de las unidades. El temporizador no se instaló aquí. Quedan para el servidor futuro la activación en systemd, la clave de recuperación del propietario, la réplica remota y su supervisión. Los documentos financieros y los datos de revisión se mantuvieron fuera del repositorio.

## Importación y conteo privado

Migración Alembic 1e04380e21d7 y cambios en backend/legacy.py, review.py, models.py, cli.py, catalog.py, commerce.py, reports.py, security.py y main.py. Pantalla de conteo y conciliación en js/admin.js, js/login.js y admin.css. Arranque separado mediante revision.sh. Las fuentes, las credenciales y el lote conciliado permanecen fuera de Git.

Se verificaron las dos bases con Alembic y se contrastaron catálogo, saldo conocido y cifras históricas con los archivos de origen. Las 25 pruebas con MySQL y Chromium pasaron, incluyendo aislamiento, sesión y CSRF, apertura de saldo positivo y cero, rechazo de duplicados, reversión ante error y persistencia del conteo tras recargar. La revisión real sigue pendiente de conteo físico, validación de fotos y conciliación de diferencias. El despliegue comercial continúa deshabilitado.
