# Revisión local de BryTech

Usa una copia privada. Incluye código y fotos, sin datos comerciales, contraseñas ni la base de datos. Requisitos: Bash en Linux, macOS o WSL2, Docker con contenedores Linux, Python 3.12 con venv y OpenSSL. En Windows habilita la integración de Docker Desktop con WSL2 y extrae el ZIP en tu carpeta personal de Linux.

1. Abre la terminal en la carpeta de demo.sh y ejecuta `bash demo.sh admin bryan`. Elige una contraseña única de 12 a 256 caracteres y repítela. No se verá mientras escribes. Solo necesitas crear la cuenta una vez por instalación.
2. Ejecuta `bash demo.sh`. Mantén la terminal abierta y visita http://127.0.0.1:3000/ y http://127.0.0.1:3000/admin desde el navegador de ese equipo. La instalación inicial descarga MySQL y dependencias. No expongas el servidor de desarrollo en redes abiertas.
3. Prueba la compra con datos ficticios, por ejemplo Cliente de prueba, 0000000000, Cúcuta y Recogida. El enlace dirige al WhatsApp real de BryTech. Cierra la ventana sin enviar el mensaje. El ticket ya está guardado en la demo. Localízalo en Pedidos, confirma la venta y comprueba stock y finanzas. Hay tres tickets preparados para probar sin abrir WhatsApp.
4. Detén Uvicorn con Ctrl+C. Si quieres detener también la base ejecuta `docker stop brytech-demo`. Tras reiniciar, inicia Docker y vuelve a ejecutar `bash demo.sh` en la misma carpeta. No se duplican los ejemplos. Preserva el archivo privado .env.demo y el volumen brytech_demo_mysql. No compartas la carpeta instalada.
5. El puerto 3319 se reserva para MySQL de prueba en loopback. Esta copia no comparte datos ni usuarios con la instalación de la nube. Para operación real usa otra base, otro administrador y los pasos de README.md. No uses este script para producción.
