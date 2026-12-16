# Desarrollo de BryTech

Trabaja en la rama de la tarea y conserva los cambios del usuario. Lee README.md y el registro FASES.md. Ejecuta comandos desde la raíz.

- Mantén el monolito FastAPI y HTML/CSS/JavaScript sin frameworks. Usa Uvicorn. Servir el directorio completo expondría archivos privados.
- Conserva el logo original, las fotos y las variables de marca de styles.css. Los banners de Figma son ilustrativos. QKZ AK6 pertenece a audífonos de cable aunque sus fotos estén en mandos.
- La base MySQL es la autoridad. backend/catalogo.json solo inicializa fichas inactivas. No inventes precios, costos, SKU, existencias, garantías ni fechas de entrega.
- Mantén identificadores estables. El carrito usa productoId::varianteId. Valida precios y cantidades en servidor. Solo commerce.move modifica existencias, con bloqueo de fila y movimiento en la misma transacción. Conserva el costo histórico y usa Decimal.
- Todo endpoint administrativo requiere security.session. Mantén la lista explícita de campos públicos y usa textContent o escape contextual en vistas. Nunca registres secretos, cuerpos de checkout ni datos personales en logs o en Git.
- Genera y revisa una migración Alembic para cada cambio de esquema. Ejecuta python -m pytest y valida las carreras en MySQL desechable. Las pruebas con TEST_DATABASE_URL limpian sus tablas. Nunca uses datos comerciales para probar.
- Documenta cada fase, pruebas, resultados y limitaciones. Prueba el checkout interceptando el enlace de WhatsApp sin contactar al negocio.
