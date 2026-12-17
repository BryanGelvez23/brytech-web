(() => {
  let token = location.hash.slice(1);
  history.replaceState(null, "", location.pathname);
  const form = document.querySelector("form");
  const status = document.querySelector("[role=alert]");
  const button = form.querySelector("button");
  if (!window.isSecureContext || !/^[a-zA-Z0-9_-]{43}$/.test(token)) {
    status.textContent = "Abre el enlace privado completo en una conexión segura.";
    return;
  }
  form.hidden = false;
  form.onsubmit = async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(form));
    if (data.password !== data.confirmar) {
      status.textContent = "Las contraseñas no coinciden.";
      return;
    }
    button.disabled = true;
    status.textContent = "Creando tu cuenta…";
    try {
      const response = await fetch("/api/configurar", {
        method: "POST",
        headers: {"Content-Type":"application/json"},
        body: JSON.stringify({...data,token}),
        redirect: "error"
      });
      if (response.status === 201) {
        token = "";
        form.reset();
        location.replace("/login");
        return;
      }
      if (response.status === 410) {
        token = "";
        form.reset();
        form.hidden = true;
      }
      status.textContent = (await response.json()).detail;
    } catch {
      status.textContent = "No se pudo confirmar la creación. Comprueba el inicio de sesión antes de reintentar.";
    } finally {
      button.disabled = false;
    }
  };
})();
