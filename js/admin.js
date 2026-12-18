"use strict";
const $ = (s) => document.querySelector(s),
  area = $("#workspace"),
  filters = $("#filters"),
  notice = $("#notice");
const reviewing = location.pathname === "/revision/admin";
const loginPath = reviewing ? "/login?revision=1" : "/login";
if (reviewing) {
  $("header small").textContent = "REVISIÓN PRIVADA · DATOS IMPORTADOS";
  document.title = "Revisión privada · BryTech";
}
const modules = [
  "Resumen",
  "Productos",
  "Pedidos",
  "Inventario",
  "Conteo",
  "Treinta",
  "Ventas",
  "Gastos",
  "Finanzas",
  "Reportes",
  "Auditoría",
];
const channels = ["WhatsApp", "Marketplace", "Instagram", "Web", "Presencial"];
const money = (n) =>
  new Intl.NumberFormat("es-CO", {
    style: "currency",
    currency: "COP",
    minimumFractionDigits: 0,
  }).format(n);
let catalog,
  variants,
  chart,
  page,
  revision = 0;
function node(tag, text, parent = area, cls = "") {
  const el = document.createElement(tag);
  if (text != null) el.textContent = String(text);
  if (cls) el.className = cls;
  parent.append(el);
  return el;
}
function button(label, parent, fn) {
  const b = node("button", label, parent);
  b.type = "button";
  b.onclick = fn;
  return b;
}
function options(select, values, placeholder) {
  const old = select.value;
  select.replaceChildren();
  if (placeholder) select.add(new Option(placeholder, ""));
  for (const v of values)
    select.add(
      typeof v === "string" ? new Option(v, v) : new Option(v.nombre, v.id),
    );
  if ([...select.options].some((o) => o.value === old)) select.value = old;
}
async function api(path, body, method = "POST") {
  const root =
    reviewing && path.startsWith("admin/") ? "/revision/api/" : "/api/";
  const response = await fetch(root + path, {
    method: body ? method : "GET",
    headers: {
      "Content-Type":
        body instanceof File ? "application/octet-stream" : "application/json",
      "X-CSRF": catalog?.csrf || "",
    },
    body: body instanceof File ? body : body ? JSON.stringify(body) : undefined,
  });
  if (response.status === 401) location.replace(loginPath);
  if (!response.ok)
    throw Error(
      (await response.json().catch(() => ({}))).detail ||
        "Error de servidor. Verifica el estado antes de reintentar.",
    );
  return response.json();
}
async function mutate(trigger, path, data, method) {
  if (trigger.disabled) return;
  trigger.disabled = true;
  try {
    const result = await api(path, data, method);
    await refresh(
      result.importadas
        ? "Variantes importadas: " + result.importadas
        : "Cambios guardados.",
    );
  } catch (e) {
    notice.textContent = e.message;
    trigger.disabled = false;
  }
}
function csv(title, data) {
  const cell = (v) => {
    let str = String(v ?? "");
    if (typeof v === "string" && /^[\s]*[=+@-]/.test(str)) str = "'" + str;
    return '"' + str.replaceAll('"', '""') + '"';
  };
  const a = document.createElement("a");
  const rows = [Object.keys(data[0]), ...data.map((row) => Object.values(row))];
  a.href = URL.createObjectURL(
    new Blob(["\uFEFF" + rows.map((r) => r.map(cell).join(",")).join("\r\n")], {
      type: "text/csv;charset=utf-8",
    }),
  );
  a.download = title + ".csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}
function table(title, data) {
  node("h2", title);
  if (!data.length) {
    node("p", "Sin registros.");
    return;
  }
  const bar = node("div", null, area, "actions");
  button("Exportar CSV", bar, () => csv(title, data));
  button("Imprimir / PDF", bar, () => print());
  const t = node("table", null, node("div", null, area, "scroll"));
  const row = t.createTHead().insertRow();
  const keys = Object.keys(data[0]);
  for (const key of keys) node("th", key.replaceAll("_", " "), row);
  const body = t.createTBody();
  for (const item of data) {
    const tr = body.insertRow();
    for (const key of keys) {
      let v = item[key];
      if (typeof v === "boolean") v = v ? "Sí" : "No";
      if (key === "fecha") v = v.replace("T", " ").slice(0, 19);
      node("td", v ?? "—", tr);
    }
  }
}
function field(form, key, label, type, value) {
  const wrapper = node("label", label, form);
  const el = node(
    Array.isArray(type) ? "select" : type === "textarea" ? "textarea" : "input",
    null,
    wrapper,
  );
  el.name = key;
  if (Array.isArray(type)) options(el, type);
  else if (type !== "textarea") el.type = type;
  if (type === "checkbox") el.checked = !!value;
  else if (value != null) el.value = value;
  if (type === "number") el.step = "0.01";
  el.required = !["checkbox", "textarea"].includes(type);
  return el;
}
const fields = {
  categorias: { id: "Identificador", nombre: "Nombre", lema: "Lema" },
  productos: {
    id: "Identificador",
    nombre: "Nombre",
    categoria: "Categoría",
    descripcion: "Descripción",
    activo: "Activo",
    destacado: "Destacado",
  },
  variantes: {
    id: "Identificador",
    producto: "Producto",
    sku: "SKU",
    color: "Acabado",
    hex: "Color",
    precio: "Precio COP",
    tipo: "Tipo de descuento",
    descuento: "Descuento",
    umbral: "Umbral de alerta",
    imagenes: "Fotos de esta variante",
    activo: "Activa",
  },
};
function photoEditor(form, el) {
  el.hidden = true;
  const box = el.parentElement;
  const input = node("input", null, box);
  input.type = "file";
  input.multiple = true;
  input.accept = "image/jpeg,image/png,image/webp";
  node(
    "span",
    "Hasta 15 fotos públicas, 8 MB cada una. La primera es la portada. Guarda la variante al finalizar.",
    box,
  );
  const list = node("div", null, form, "admin-photos");
  const paths = el.value.split("\n").filter(Boolean);
  function draw() {
    el.value = paths.join("\n");
    input.required = false;
    list.replaceChildren();
    paths.forEach((path, i) => {
      const card = node("div", null, list);
      const image = node("img", null, card);
      image.alt = "Foto " + (i + 1);
      image.src = "/" + path.split("/").map(encodeURIComponent).join("/");
      if (i)
        button("Usar de portada", card, () => {
          paths.unshift(...paths.splice(i, 1));
          draw();
        });
      else node("strong", "Portada", card);
      button("Quitar", card, () => {
        paths.splice(i, 1);
        draw();
      });
    });
  }
  draw();
  input.onchange = async () => {
    const save = form.querySelector("button:not([type=button])");
    save.disabled = input.disabled = true;
    try {
      const files = Array.from(input.files);
      if (paths.length + files.length > 15)
        throw Error("Máximo 15 fotos por variante.");
      for (const file of files) {
        if (file.size > 8388608) throw Error("Máximo 8 MB por foto.");
        const photo = await api("admin/fotos", file);
        paths.push(photo.ruta);
        draw();
      }
      notice.textContent =
        "Fotos cargadas. Guarda la variante para asociarlas.";
    } catch (e) {
      notice.textContent = e.message;
    } finally {
      input.value = "";
      save.disabled = input.disabled = false;
    }
  };
}
function editor(label, key, rows) {
  const panel = node("details");
  node("summary", label, panel);
  const pick = node("select", null, panel);
  pick.setAttribute("aria-label", label);
  options(pick, rows, "Crear nuevo registro");
  const form = node("form", null, panel, "fields");
  const types = {
    categoria: catalog.categorias,
    producto: catalog.productos,
    activo: "checkbox",
    destacado: "checkbox",
    precio: "number",
    tipo: ["fijo", "porcentaje"],
    hex: "color",
    descuento: "number",
    umbral: "number",
    imagenes: "textarea",
    descripcion: "textarea",
  };
  pick.onchange = () => {
    form.replaceChildren();
    const item = rows.find((x) => x.id === pick.value);
    for (const [name, title] of Object.entries(fields[key])) {
      const value =
        name === "imagenes" ? item?.imagenes.join("\n") : item?.[name];
      const el = field(
        form,
        name,
        title,
        types[name] || "text",
        value ?? (["descuento", "umbral"].includes(name) ? 0 : undefined),
      );
      if (name === "id") {
        el.readOnly = !!item;
        el.pattern = "[a-z0-9][a-z0-9_\\-]{0,63}";
        el.title = "Letras minúsculas sin tildes, dígitos, guion o guion bajo";
      }
      if (name === "lema") el.required = false;
      if (name === "imagenes") photoEditor(form, el);
    }
    node("button", "Guardar", form);
  };
  pick.onchange();
  form.onsubmit = (e) => {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(form));
    for (const el of form.querySelectorAll("[type=checkbox]"))
      data[el.name] = el.checked;
    if (data.imagenes)
      data.imagenes = data.imagenes
        .split("\n")
        .map((x) => x.trim())
        .filter(Boolean);
    mutate(e.submitter, "admin/catalogo", data, "PUT");
  };
}
function products() {
  editor("Categorías", "categorias", catalog.categorias);
  editor("Productos", "productos", catalog.productos);
  editor("Variantes, precios e imágenes", "variantes", variants);
  const box = node("details");
  node("summary", "Importar variantes desde CSV", box);
  node(
    "p",
    "Solo variantes nuevas. Crea primero los productos y carga las imágenes en assets. Columnas separadas por coma.",
    box,
  );
  node("code", "id,producto,sku,color,precio,imagen", box);
  const file = node("input", null, box);
  file.type = "file";
  file.accept = ".csv";
  file.setAttribute("aria-label", "Archivo CSV");
  button("Importar", box, async (e) => {
    const b = e.currentTarget;
    if (file.files.length)
      await mutate(b, "admin/importar", { csv: await file.files[0].text() });
  });
  table(
    "Catálogo",
    variants.map((v) => ({
      nombre: v.nombre,
      id: v.id,
      sku: v.sku,
      precio: v.precio,
      neto: v.neto,
      costo: v.costo,
      stock: v.pendiente_conteo ? "Por contar" : v.stock,
      fotos: v.imagenes.length,
      activa: v.activo,
    })),
  );
}
function entry(kind) {
  const form = node("form", null, area, "fields");
  if (kind === "gastos") {
    field(form, "categoria", "Categoría", "text");
    field(form, "concepto", "Concepto", "text");
    field(form, "total", "Total COP", "number");
  } else {
    field(form, "variante", "Variante", variants);
    field(form, "cantidad", "Cantidad", "number", 1).step = 1;
    if (kind === "movimientos") {
      const type = field(form, "tipo", "Movimiento", [
        "compra",
        "ajuste",
        "devolución",
        "merma",
      ]);
      const cost = field(form, "costo", "Costo unitario de entrada", "number");
      field(form, "motivo", "Motivo o referencia", "text");
      function sync() {
        const out = Number(form.cantidad.value) < 0;
        cost.required = !out;
        cost.disabled = out;
      }
      type.onchange = () => {
        form.cantidad.value = type.value === "merma" ? -1 : 1;
        sync();
      };
      form.cantidad.oninput = sync;
    } else {
      field(form, "canal", "Canal", channels);
      field(form, "descuento", "Descuento adicional por unidad", "number", 0);
    }
  }
  node(
    "button",
    {
      gastos: "Registrar gasto",
      ventas: "Registrar venta manual",
      movimientos: "Registrar movimiento",
    }[kind],
    form,
  );
  form.onsubmit = (e) => {
    e.preventDefault();
    let data = Object.fromEntries(new FormData(form));
    if (data.cantidad) data.cantidad = Number(data.cantidad);
    if (kind === "ventas") {
      const v = variants.find((v) => v.id === data.variante);
      if (!v) return;
      data = {
        items: [{ variante: v.id, cantidad: data.cantidad, precio: v.neto }],
        descuento: data.descuento,
        canal: data.canal,
      };
    }
    if (confirm("¿Confirmas el registro?"))
      mutate(e.submitter, "admin/" + kind, data);
  };
}
function orders(rows) {
  if (!rows.length) node("p", "Sin pedidos para estos filtros.");
  for (const o of rows) {
    const box = node("article", null, area, "card");
    node("h2", o.ticket + " · " + o.estado + " · " + money(o.total), box);
    node(
      "p",
      [
        o.fecha.slice(0, 16).replace("T", " "),
        o.nombre,
        o.telefono,
        o.entrega,
        o.ciudad,
        o.direccion,
        o.observaciones,
      ]
        .filter(Boolean)
        .join(" · "),
      box,
    );
    for (const i of o.items)
      node("p", i.cantidad + " × " + i.nombre + " · " + money(i.precio), box);
    if (o.estado === "pendiente") {
      const actions = node("div", null, box, "actions");
      for (const [k, label] of [
        ["vender", "Marcar como vendido"],
        ["cancelar", "Cancelar pedido"],
      ]) {
        button(label, actions, (e) => {
          if (confirm(label + " " + o.ticket + "?"))
            mutate(e.currentTarget, "admin/pedidos/" + o.id + "/" + k, {});
        });
      }
    }
  }
}
const labels = {
  ingresos: "Ingresos",
  bruta: "Utilidad bruta",
  operativa: "Utilidad operativa",
  caja: "Flujo de caja neto",
  ventas: "Ventas",
  pendientes: "Pedidos pendientes",
  alertas: "Stock bajo",
  costo: "Costo de mercancía vendida",
  compras: "Compras de inventario",
  gastos: "Gastos operativos",
  margen: "Margen bruto",
  rentabilidad: "Rentabilidad sobre costo",
  unidades: "Unidades vendidas",
  inventario: "Inventario a costo",
  valor_venta: "Inventario a precio de venta",
  potencial: "Utilidad bruta potencial",
  estimado: "Gastos estimados",
  potencial_neta: "Utilidad neta potencial",
};
function countStock() {
  const pending = variants.filter((v) => v.pendiente_conteo);
  node("h2", pending.length + " referencias por contar");
  node(
    "p",
    "Escribe las unidades físicas de cada acabado. Guarda 0 solo si comprobaste que no hay existencias. Puedes salir y continuar después.",
  );
  if (!pending.length) return;
  const search = field(
    area,
    "buscar",
    "Filtrar por producto, color o referencia",
    "search",
  );
  const list = node("div", null, area, "count-list");
  for (const v of pending) {
    const row = node("form", null, list, "count-item");
    const title = node("div", null, row);
    node("strong", v.nombre, title);
    node("p", "Costo unitario " + money(v.costo), title);
    const input = field(row, "cantidad", "Unidades", "number");
    input.step = 1;
    input.min = 0;
    input.max = 1000000;
    const save = node("button", "Registrar conteo", row);
    row.onsubmit = async (e) => {
      e.preventDefault();
      if (
        !confirm("¿Registrar " + input.value + " unidades de " + v.nombre + "?")
      )
        return;
      save.disabled = true;
      try {
        await api("admin/conteo", {
          variante: v.id,
          cantidad: Number(input.value),
        });
        v.pendiente_conteo = false;
        row.remove();
        area.querySelector("h2").textContent =
          variants.filter((x) => x.pendiente_conteo).length +
          " referencias por contar";
        notice.textContent = "Conteo guardado · " + v.nombre;
      } catch (err) {
        save.disabled = false;
        notice.textContent = err.message;
      }
    };
  }
  search.oninput = () => {
    for (const row of list.children)
      row.hidden = !row.textContent
        .toLowerCase()
        .includes(search.value.trim().toLowerCase());
  };
}
function legacy(r) {
  node(
    "p",
    "Las ventas se calculan por el detalle después de descuentos. Los egresos históricos no vuelven a mover inventario. Las compras afectan la caja y solo los gastos operativos se descuentan de la utilidad bruta.",
  );
  const out = r.historico.filter((x) => x.clasificacion !== "venta");
  if (out.length) {
    const f = node("form", null, area, "fields");
    const pick = field(
      f,
      "id",
      "Egreso",
      out.map((x) => ({
        id: x.consecutivo,
        nombre:
          "#" + x.consecutivo + " · " + money(x.original) + " · " + x.concepto,
      })),
    );
    const kind = field(f, "clasificacion", "Clasificar como", [
      "mercancía",
      "operativo",
      "pendiente",
    ]);
    pick.onchange = () =>
      (kind.value = out.find(
        (x) => x.consecutivo === pick.value,
      ).clasificacion);
    pick.onchange();
    node("button", "Guardar clasificación", f);
    f.onsubmit = (e) => {
      e.preventDefault();
      if (confirm("¿Actualizar este egreso histórico?"))
        mutate(e.submitter, "admin/historico/" + pick.value, {
          clasificacion: kind.value,
        });
    };
  }
  table(
    "Diferencias para revisar",
    r.historico.filter((x) => x.diferencia || x.clasificacion === "pendiente"),
  );
  table("Operaciones importadas", r.historico);
}
function finance(r) {
  if (r.por_contar)
    node(
      "p",
      "Inventario parcial. Faltan " + r.por_contar + " referencias en Conteo.",
    );
  if (r.egresos_pendientes)
    node(
      "p",
      "Revisa " +
        money(r.egresos_pendientes) +
        " en Treinta para calcular la utilidad operativa.",
    );
  if (r.historico.some((x) => x.diferencia))
    node(
      "p",
      "Resultados provisionales. Hay diferencias entre el resumen y el detalle de Treinta.",
    );
  const s = r.resumen;
  let cards;
  for (const [key, label] of Object.entries(labels)) {
    if (key === "ingresos" || key === "inventario") {
      node(
        "h2",
        key === "ingresos"
          ? "Resultados del periodo"
          : "Inventario actual y proyección",
      );
      cards = node("div", null, area, "cards");
    }
    const value = s[key];
    const text =
      value == null
        ? "—"
        : ["ventas", "unidades", "pendientes", "alertas"].includes(key)
          ? value
          : ["margen", "rentabilidad"].includes(key)
            ? value + " %"
            : money(value);
    node("strong", text, node("div", label, cards, "card"));
  }
  node(
    "p",
    "Pendientes y alertas son actuales. Los gastos operativos son globales. Caja y utilidad operativa requieren todas las categorías, productos y canales.",
  );
  if (Object.keys(r.dias).length) {
    const canvas = node("canvas", null, node("div", null, area, "chart"));
    chart = new Chart(canvas, {
      type: "line",
      data: {
        labels: Object.keys(r.dias),
        datasets: ["ingresos", "bruta"].map((key, i) => ({
          label: labels[key],
          data: Object.values(r.dias).map((x) => x[key]),
          borderColor: i ? "#15835e" : "#1555f5",
        })),
      },
      options: { maintainAspectRatio: false },
    });
  }
}
function dateRange() {
  const f = filters.elements;
  if (f.periodo.value === "Personalizado") return;
  const parts = new Intl.DateTimeFormat("sv-SE", {
    timeZone: "America/Bogota",
  }).format(new Date());
  f.hasta.value = parts;
  const d = new Date(parts + "T00:00:00Z");
  switch (f.periodo.value) {
    case "Desde el inicio":
      f.desde.value = "";
      return;
    case "Semana":
      d.setUTCDate(d.getUTCDate() - ((d.getUTCDay() + 6) % 7));
      break;
    case "Mes":
      d.setUTCDate(1);
      break;
    case "Año":
      d.setUTCMonth(0, 1);
      break;
  }
  f.desde.value = d.toISOString().slice(0, 10);
}
async function refresh(message = "") {
  const id = ++revision;
  page =
    modules.find((x) => encodeURIComponent(x) === location.hash.slice(1)) ||
    modules[0];
  $("h1").textContent = page;
  document.querySelectorAll("nav a").forEach((a) => {
    if (a.textContent === page) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  notice.textContent = "Cargando…";
  chart?.destroy();
  area.replaceChildren();
  try {
    const data = await api("admin/catalogo");
    if (id !== revision) return;
    catalog = data;
    variants = catalog.productos.flatMap((p) =>
      p.variantes.map((v) => ({
        ...v,
        nombre: p.nombre + " · " + v.color + " · " + (v.sku || v.id),
      })),
    );
    const f = filters.elements;
    options(f.categoria, catalog.categorias, "Todas");
    options(f.producto, catalog.productos, "Todos");
    options(
      f.canal,
      catalog.historico ? [...channels, "Treinta"] : channels,
      "Todos",
    );
    for (const link of document.querySelectorAll("nav a")) {
      if (["Treinta", "Conteo"].includes(link.textContent))
        link.hidden = !catalog.historico;
    }
    filters.hidden = ["Productos", "Conteo", "Auditoría"].includes(page);
    const keys = [
      "periodo",
      "desde",
      "hasta",
      ...({
        Pedidos: ["q", "estado"],
        Gastos: [],
        Treinta: [],
        Inventario: ["categoria", "producto", "tipo", "canal"],
        Ventas: ["categoria", "producto", "canal"],
      }[page] || [
        "categoria",
        "producto",
        "canal",
        "estimado",
        ...(page === "Reportes" ? ["tipo"] : []),
      ]),
    ];
    for (const el of filters.querySelectorAll("[name]"))
      el.parentElement.hidden = !keys.includes(el.name);
    dateRange();
    const params = new URLSearchParams(
      keys
        .filter((k) => k !== "periodo" && f[k].value)
        .map((k) => [k, f[k].value]),
    );
    if (page === "Conteo") countStock();
    else if (page === "Productos") products();
    else if (page === "Pedidos" || page === "Auditoría") {
      const data = await api(
        page === "Pedidos" ? "admin/pedidos?" + params : "admin/auditoria",
      );
      if (id !== revision) return;
      if (page === "Pedidos") orders(data);
      else table("Últimas acciones", data);
    } else {
      const r = await api("admin/reportes?" + params);
      if (id !== revision) return;
      node(
        "p",
        [
          f.desde.value || "Inicio",
          f.hasta.value || "Hoy",
          ...["categoria", "producto", "canal", "tipo"]
            .filter((k) => keys.includes(k) && f[k].value)
            .map((k) => f[k].selectedOptions[0].text),
        ].join(" · "),
      );
      if (["Resumen", "Finanzas", "Reportes"].includes(page)) finance(r);
      if (page === "Resumen")
        table(
          "Alertas de stock",
          r.inventario.filter((v) => v.activo && v.bajo),
        );
      if (page === "Inventario") {
        node("p", "Usa cantidades negativas para mermas y ajustes de salida.");
        entry("movimientos");
      }
      if (page === "Treinta") legacy(r);
      if (page === "Ventas") entry("ventas");
      if (page === "Gastos") {
        entry("gastos");
        node("strong", "Total " + money(r.resumen.gastos));
      }
      if (["Reportes", "Finanzas"].includes(page)) {
        table("Resumen financiero", [r.resumen]);
        for (const k of ["productos", "variantes", "dias"])
          table(
            "Resultados por " + k,
            Object.entries(r[k]).map(([id, v]) => ({ id, ...v })),
          );
      }
      for (const [title, key] of Object.entries({
        Ventas: "ventas",
        Inventario: "inventario",
        Movimientos: "movimientos",
        Gastos: "gastos",
      })) {
        if (
          page === "Reportes" ||
          page === title ||
          (page === "Inventario" && title === "Movimientos")
        )
          table(title, r[key]);
      }
    }
    notice.textContent = message;
  } catch (e) {
    notice.textContent = e.message;
  }
}
for (const name of modules) node("a", name, $("nav")).href = "#" + name;
filters.onsubmit = (e) => {
  e.preventDefault();
  refresh();
};
filters.periodo.onchange = dateRange;
filters.desde.onchange = filters.hasta.onchange = () =>
  (filters.periodo.value = "Personalizado");
$("#reset").onclick = () => {
  filters.reset();
  refresh();
};
$("#refresh").onclick = () => refresh();
$("#salir").onclick = async () => {
  try {
    await api("logout", {});
    location.replace(loginPath);
  } catch (e) {
    notice.textContent = e.message;
  }
};
window.onhashchange = () => refresh();
refresh();
