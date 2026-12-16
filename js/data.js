(function (global) {
  "use strict";
  const CATEGORIAS = [],
    PRODUCTOS = [];
  async function cargar() {
    const response = await fetch("/api/catalogo");
    if (!response.ok) throw Error("Catálogo no disponible");
    const datos = await response.json();
    CATEGORIAS.push(...datos.categorias);
    PRODUCTOS.push(...datos.productos);
  }
  function encodeRuta(ruta) {
    return ruta.split("/").map(encodeURIComponent).join("/");
  }

  function obtenerProducto(id) {
    for (var i = 0; i < PRODUCTOS.length; i += 1) {
      if (PRODUCTOS[i].id === id) {
        return PRODUCTOS[i];
      }
    }
    return null;
  }

  function obtenerVariante(producto, varianteId) {
    if (!producto || !producto.variantes) {
      return null;
    }
    for (var i = 0; i < producto.variantes.length; i += 1) {
      if (producto.variantes[i].id === varianteId) {
        return producto.variantes[i];
      }
    }
    return null;
  }

  function obtenerCategoria(id) {
    for (var i = 0; i < CATEGORIAS.length; i += 1) {
      if (CATEGORIAS[i].id === id) {
        return CATEGORIAS[i];
      }
    }
    return null;
  }

  function formatearCOP(valor) {
    return new Intl.NumberFormat("es-CO", {
      style: "currency",
      currency: "COP",
      minimumFractionDigits: 0,
      maximumFractionDigits: 2,
    }).format(valor);
  }

  function imagenPrincipal(producto, variante) {
    if (variante && variante.imagenes && variante.imagenes.length) {
      return encodeRuta(variante.imagenes[0]);
    }
    if (producto && producto.imagenes && producto.imagenes.length) {
      return encodeRuta(producto.imagenes[0]);
    }
    return "";
  }

  function productosDestacados() {
    var lista = [];
    for (var i = 0; i < PRODUCTOS.length; i += 1) {
      if (PRODUCTOS[i].destacado) {
        lista.push(PRODUCTOS[i]);
      }
    }
    return lista;
  }

  function filtrarProductos(filtros) {
    var texto = (filtros.q || "").trim().toLowerCase();
    var categoria = filtros.categoria || "todos";
    var min =
      filtros.min === "" || filtros.min === undefined
        ? null
        : Number(filtros.min);
    var max =
      filtros.max === "" || filtros.max === undefined
        ? null
        : Number(filtros.max);
    var orden = filtros.orden || "relevancia";
    var resultados = [];

    for (var i = 0; i < PRODUCTOS.length; i += 1) {
      var p = PRODUCTOS[i];
      if (categoria !== "todos" && p.categoria !== categoria) {
        continue;
      }
      if (texto) {
        var hay =
          p.nombre.toLowerCase().indexOf(texto) !== -1 ||
          p.descripcion.toLowerCase().indexOf(texto) !== -1;
        if (!hay) {
          continue;
        }
      }
      if (min !== null && !isNaN(min) && p.precio < min) {
        continue;
      }
      if (max !== null && !isNaN(max) && p.precio > max) {
        continue;
      }
      resultados.push(p);
    }

    resultados.sort(function (a, b) {
      if (orden === "precio-asc") {
        return a.precio - b.precio;
      }
      if (orden === "precio-desc") {
        return b.precio - a.precio;
      }
      if (orden === "nombre") {
        return a.nombre.localeCompare(b.nombre, "es");
      }
      return (b.destacado ? 1 : 0) - (a.destacado ? 1 : 0);
    });

    return resultados;
  }

  global.BryTechData = {
    CATEGORIAS: CATEGORIAS,
    PRODUCTOS: PRODUCTOS,
    cargar,
    encodeRuta: encodeRuta,
    obtenerProducto: obtenerProducto,
    obtenerVariante: obtenerVariante,
    obtenerCategoria: obtenerCategoria,
    formatearCOP: formatearCOP,
    imagenPrincipal: imagenPrincipal,
    productosDestacados: productosDestacados,
    filtrarProductos: filtrarProductos,
  };
})(window);
