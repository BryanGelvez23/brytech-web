function initCheckout() {
  const form = document.querySelector("#compra"),
    status = document.querySelector("#resultado");
  const { lineas, subtotal } = BryTechCart.enriquecer();
  const items = lineas.map((l) => ({
    variante: l.variante.id,
    cantidad: l.cantidad,
    precio: l.precio,
  }));
  const summary = document.querySelector("#resumen");
  if (!items.length || items.length !== BryTechCart.leer().length) {
    summary.textContent =
      "Carrito vacío o productos retirados. Revisa tu carrito antes de continuar.";
    return;
  }
  summary.textContent =
    lineas
      .map(
        (l) =>
          l.cantidad +
          " × " +
          l.producto.nombre +
          " (" +
          l.variante.color +
          ")",
      )
      .join(" · ") +
    " — Subtotal " +
    BryTechData.formatearCOP(subtotal);
  form.hidden = false;
  form.entrega.onchange = () => {
    const send = form.entrega.value === "Envío";
    form.direccion.required = send;
    form.direccion.parentElement.hidden = !send;
    if (!send) form.direccion.value = "";
  };
  form.onsubmit = async (e) => {
    e.preventDefault();
    const btn = form.querySelector("button");
    btn.disabled = true;
    status.textContent = "Validando tu pedido…";
    try {
      const data = { ...Object.fromEntries(new FormData(form)), items };
      const hash = await crypto.subtle.digest(
        "SHA-256",
        new TextEncoder().encode(JSON.stringify(data)),
      );
      const key = "bry-ticket-" + Array.from(new Uint8Array(hash)).join("-");
      let id = sessionStorage.getItem(key) || crypto.randomUUID();
      sessionStorage.setItem(key, id);
      const r = await fetch("/api/pedidos", {
        method: "POST",
        headers: { "Content-Type": "application/json", "Idempotency-Key": id },
        body: JSON.stringify(data),
        signal: AbortSignal.timeout(15000),
      });
      const result = await r.json();
      if (!r.ok) {
        if (result.cerrado) sessionStorage.removeItem(key);
        status.textContent =
          typeof result.detail === "string"
            ? result.detail
            : "Revisa los datos e intenta nuevamente.";
        return;
      }
      const a = document.createElement("a");
      a.href =
        "https://wa.me/573178385428?text=" + encodeURIComponent(result.mensaje);
      a.textContent = "Abrir WhatsApp";
      status.replaceChildren("Ticket " + result.ticket + " registrado. ", a);
      location.assign(a.href);
    } catch {
      status.textContent =
        "No pudimos confirmar el registro. Reintenta con los mismos datos.";
    } finally {
      btn.disabled = false;
    }
  };
}
