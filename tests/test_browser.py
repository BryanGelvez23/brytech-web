from contextlib import contextmanager
import os
import shutil
import threading
import time
from urllib.parse import parse_qs, urlparse

import pytest
import uvicorn

from backend.main import app


@contextmanager
def live_server():
    server = uvicorn.Server(
        uvicorn.Config(app, port=0, host="127.0.0.1", log_level="warning")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(0.05)
        port = server.servers[0].sockets[0].getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        yield url
    finally:
        server.should_exit = True
        thread.join(5)


@pytest.mark.skipif(not os.getenv("BROWSER_TEST"), reason="Activar con BROWSER_TEST=1")
def test_store_browser(shop, credentials):
    from playwright.sync_api import expect, sync_playwright

    with live_server() as url:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=shutil.which("chromium"))
            page = browser.new_page(reduced_motion="reduce")
            page.set_default_timeout(4000)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.route("https://**/*", lambda r: r.fulfill(body=""))
            page.goto(url)
            page.hover(".nav .categories button")
            expect(page.locator(".nav .categories a")).to_be_visible()
            page.click("main h1")
            expect(page.locator(".nav .categories a")).to_be_hidden()
            page.hover(".nav .categories button")
            page.keyboard.press("Escape")
            expect(page.locator(".nav .categories a")).to_be_hidden()
            height = page.locator("main").bounding_box()["y"]
            for offset, compact in [(110, True), (55, True), (10, False)]:
                page.evaluate("n=>scrollTo(0,n)", offset)
                page.wait_for_timeout(280)
                assert (
                    "is-compact" in page.locator(".site-header").get_attribute("class")
                ) == compact
                assert (
                    abs(page.locator("main").bounding_box()["y"] + offset - height) < 1
                )
            for width in (900, 375):
                page.set_viewport_size({"width": width, "height": 780})
                assert page.evaluate(
                    "document.documentElement.scrollWidth<=innerWidth"
                ), width
            page.click(".nav-toggle")
            page.click(".mobile-nav .categories button")
            page.click(".mobile-nav .categories a")
            page.click(".product-card h3 a")
            expect(page.locator("h1")).to_contain_text("<img")
            assert not page.locator("h1 img").count()
            page.click("#form-agregar button")
            page.click(".cart-link")
            page.click("[data-mas]")
            page.reload()
            expect(page.locator("[data-qty]")).to_have_value("2")
            page.click("[data-menos]")
            page.click('a[href="checkout.html"]')
            for field, value in dict(
                nombre="Cliente de prueba",
                telefono="0000000000",
                ciudad="Cúcuta",
                direccion="Ejemplo",
            ).items():
                page.fill(f"#compra [name={field}]", value)
            page.route(
                "**/api/pedidos", lambda r: r.fulfill(status=503, body=""), times=1
            )
            page.click("#compra button")
            expect(page.locator("#resultado")).to_contain_text("Reintenta")
            with page.expect_request("https://wa.me/**") as wa:
                page.click("#compra button")
            msg = parse_qs(urlparse(wa.value.url).query)["text"][0]
            order = shop.get("/api/admin/pedidos").json()[0]
            assert order["ticket"] in msg and "90.00" in msg
            page.goto(url + "/carrito.html")
            expect(page.locator("[data-qty]")).to_have_value("1")
            page.click("[data-eliminar]")
            expect(page.locator("main h1")).to_contain_text("vacío")
            page.goto(url + "/catalogo.html")
            page.click("[data-add]")
            page.click(".cart-link")
            page.click("#vaciar-carrito")
            expect(page.locator("main h1")).to_contain_text("vacío")
            page.goto(url + "/admin")
            for key, value in credentials.items():
                page.fill(f"[name={key}]", value)
            page.click("form button")
            page.wait_for_selector(".cards")
            page.click("nav a[href='#Pedidos']")
            page.on("dialog", lambda dialog: dialog.accept())
            page.get_by_text("Marcar como vendido").click()
            expect(page.locator("article h2")).to_contain_text("vendido")
            page.click("nav a[href='#Reportes']")
            page.wait_for_selector("canvas")
            with page.expect_download() as saved:
                page.get_by_text("Exportar CSV").first.click()
            assert "ingresos" in saved.value.path().read_text()
            for title in [
                "Productos",
                "Inventario",
                "Ventas",
                "Gastos",
                "Finanzas",
                "Auditoría",
            ]:
                page.locator("nav a", has_text=title).click()
                expect(page.locator("h1")).to_have_text(title)
                expect(page.locator("#notice")).to_have_text("")
                if title == "Productos":
                    page.get_by_text(
                        "Variantes, precios e imágenes", exact=True
                    ).click()
                    page.get_by_label(
                        "Variantes, precios e imágenes", exact=True
                    ).select_option("negro")
                    page.fill("[name=umbral]", "3")
                    page.locator("details[open]").get_by_text(
                        "Guardar", exact=True
                    ).click()
                    expect(page.locator("#notice")).to_have_text("Cambios guardados.")
                    assert (
                        shop.get("/api/admin/catalogo").json()["productos"][0][
                            "variantes"
                        ][0]["umbral"]
                        == 3
                    )
                if title == "Gastos":
                    page.fill("#workspace [name=categoria]", "Prueba")
                    page.fill("#workspace [name=concepto]", "Prueba")
                    page.fill("#workspace [name=total]", "1.35")
                    page.get_by_text("Registrar gasto").click()
                page.wait_for_selector("#workspace table")
                assert page.evaluate(
                    "document.documentElement.scrollWidth<=innerWidth"
                ), title
            page.click("#salir")
            page.wait_for_url(url + "/login")
            assert not errors, errors
            browser.close()


@pytest.mark.skipif(not os.getenv("BROWSER_TEST"), reason="Activar con BROWSER_TEST=1")
def test_x11(admin):
    from backend.cli import seed
    from backend.models import Session, Product, Variant
    from playwright.sync_api import sync_playwright, expect

    with Session.begin() as s:
        seed(s)
        s.get(Product, "attack-shark-x11").activo = True
        for v in s.query(Variant).filter_by(producto="attack-shark-x11"):
            v.activo = True
            v.precio = 1
    with live_server() as url, sync_playwright() as p:
        browser = p.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.route("https://**/*", lambda r: r.fulfill(body=""))
        page.goto(url + "/producto.html?id=attack-shark-x11")
        for color in ["Rojo", "Negro", "Blanco"]:
            page.locator('[data-variante="x11-' + color.lower() + '"]').click()
            page.wait_for_function(
                "color=>{const i=document.getElementById('foto-principal');return i.src.endsWith(color+'.jpg') && i.naturalWidth>0}",
                arg=color,
                timeout=5000,
            )
        browser.close()
