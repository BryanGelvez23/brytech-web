function escapeHTML(value) {
  const node = document.createElement("span");
  node.textContent = value;
  return node.innerHTML.replaceAll('"', "&quot;").replaceAll("'", "&#39;");
}
function menuCategorias() {
  return (
    '<div class="categories"><button type="button" aria-expanded="false">Categorías ▾</button><div hidden>' +
    BryTechData.CATEGORIAS.map(
      (c) =>
        '<a href="catalogo.html?categoria=' +
        encodeURIComponent(c.id) +
        '">' +
        escapeHTML(c.nombre) +
        "</a>",
    ).join("") +
    "</div></div>"
  );
}
function activarCategorias() {
  document.querySelectorAll(".categories").forEach((menu) => {
    const [btn, list] = menu.children;
    function show(open) {
      list.hidden = !open;
      btn.setAttribute("aria-expanded", String(open));
    }
    btn.onclick = () => show(list.hidden);
    menu.onpointerenter = (e) => {
      if (e.pointerType === "mouse" && menu.closest(".nav")) show(true);
    };
    menu.onpointerleave = () => {
      if (!menu.contains(document.activeElement)) show(false);
    };
    menu.onfocusout = (e) => {
      if (!menu.contains(e.relatedTarget)) show(false);
    };
    document.addEventListener("click", (e) => {
      if (!menu.contains(e.target) || e.target.closest("a")) show(false);
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !list.hidden) {
        show(false);
        btn.focus();
      }
    });
  });
}
