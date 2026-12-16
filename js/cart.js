/**
 * Carrito.
 * Se guarda en localStorage del navegador. No es una base de datos,
 * no reserva inventario y no registra pedidos en un servidor.
 */
(function (global) {
  "use strict";

  var CLAVE = "brytech_carrito_demo";
  var MAX_UNIDADES = 99;

  function leer() {
    try {
      var crudo = localStorage.getItem(CLAVE);
      var datos = crudo ? JSON.parse(crudo) : [];
      return Array.isArray(datos)
        ? datos.filter(
            (x) =>
              x &&
              typeof x.productoId === "string" &&
              typeof x.varianteId === "string" &&
              x.id === claveLinea(x.productoId, x.varianteId) &&
              Number.isInteger(x.cantidad) &&
              x.cantidad > 0 &&
              x.cantidad <= 99,
          )
        : [];
    } catch (error) {
      return [];
    }
  }

  function guardar(items) {
    localStorage.setItem(CLAVE, JSON.stringify(items));
    actualizarContador();
  }

  function claveLinea(productoId, varianteId) {
    return productoId + "::" + varianteId;
  }

  function normalizarCantidad(valor) {
    var n = parseInt(valor, 10);
    if (isNaN(n) || n < 1) {
      return 1;
    }
    if (n > MAX_UNIDADES) {
      return MAX_UNIDADES;
    }
    return n;
  }

  function agregar(productoId, varianteId, cantidad) {
    var producto = BryTechData.obtenerProducto(productoId);
    if (!producto) {
      return { ok: false, mensaje: "El producto no existe en el catálogo." };
    }
    var variante = BryTechData.obtenerVariante(producto, varianteId);
    if (!variante || !variante.disponible) {
      return {
        ok: false,
        mensaje: "La variante seleccionada no está disponible.",
      };
    }
    var qty = normalizarCantidad(cantidad || 1);
    var items = leer();
    var id = claveLinea(producto.id, variante.id);
    var encontrado = false;
    for (var i = 0; i < items.length; i += 1) {
      if (items[i].id === id) {
        items[i].cantidad = normalizarCantidad(items[i].cantidad + qty);
        encontrado = true;
        break;
      }
    }
    if (!encontrado) {
      items.push({
        id: id,
        productoId: producto.id,
        varianteId: variante.id,
        cantidad: qty,
      });
    }
    guardar(items);
    return {
      ok: true,
      mensaje:
        producto.nombre + " (" + variante.color + ") se agregó al carrito.",
    };
  }

  function actualizarCantidad(idLinea, cantidad) {
    var items = leer();
    for (var i = 0; i < items.length; i += 1) {
      if (items[i].id === idLinea) {
        items[i].cantidad = normalizarCantidad(cantidad);
        guardar(items);
        return true;
      }
    }
    return false;
  }

  function eliminar(idLinea) {
    var items = leer().filter(function (item) {
      return item.id !== idLinea;
    });
    guardar(items);
  }

  function vaciar() {
    guardar([]);
  }

  // Importes en centavos enteros hasta la presentación.
  function centavos(precio) {
    const [cop, parte = ""] = String(precio).split(".");
    return BigInt(cop) * 100n + BigInt(parte.padEnd(2, "0"));
  }
  function pesos(valor) {
    return String(valor / 100n) + "." + String(valor % 100n).padStart(2, "0");
  }
  function enriquecer() {
    var items = leer();
    var lineas = [];
    var unidades = 0;
    var subtotal = 0n;
    for (var i = 0; i < items.length; i += 1) {
      var item = items[i];
      var producto = BryTechData.obtenerProducto(item.productoId);
      if (!producto) {
        continue;
      }
      var variante = BryTechData.obtenerVariante(producto, item.varianteId);
      var cantidad = normalizarCantidad(item.cantidad);
      if (!variante) continue;
      var precio = variante.precio;
      var importe = centavos(precio) * BigInt(cantidad);
      unidades += cantidad;
      subtotal += importe;
      lineas.push({
        id: item.id,
        producto: producto,
        variante: variante,
        cantidad: cantidad,
        precio: precio,
        importe: pesos(importe),
      });
    }
    return { lineas: lineas, unidades: unidades, subtotal: pesos(subtotal) };
  }

  function actualizarContador() {
    var resumen = enriquecer();
    var nodos = document.querySelectorAll("[data-cart-count]");
    for (var i = 0; i < nodos.length; i += 1) {
      nodos[i].textContent = String(resumen.unidades);
      nodos[i].hidden = resumen.unidades === 0;
    }
  }

  global.BryTechCart = {
    MAX_UNIDADES: MAX_UNIDADES,
    leer: leer,
    agregar: agregar,
    actualizarCantidad: actualizarCantidad,
    eliminar: eliminar,
    vaciar: vaciar,
    enriquecer: enriquecer,
    actualizarContador,
  };
})(window);
