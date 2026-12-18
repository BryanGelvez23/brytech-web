import os
import shutil

import pytest
from conftest import good
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session as RawSession
from starlette.routing import Mount

from backend.legacy import Batch, import_batch
from backend.main import app
from backend.models import Admin, Base, Movement, Product, Session, Variant, now
from backend.review import create_review
from backend.security import digest


def example():
    return Batch.model_validate(
        dict(
            categorias={"audio": "Audio"},
            productos=[
                dict(
                    id="test",
                    categoria="audio",
                    nombre="Artículo",
                    descripcion="Prueba",
                )
            ],
            variantes=[
                dict(
                    id=f"v{i}",
                    sku=f"sku{i}",
                    producto="test",
                    color="Prueba",
                    costo=20,
                    precio=50,
                    cantidad=count,
                    imagenes=[],
                )
                for i, count in enumerate([None, 0, 4])
            ],
            registros=[
                dict(
                    id="1",
                    fecha=now(),
                    pago="Tarjeta",
                    concepto="Venta",
                    valor=60,
                    clasificacion="venta",
                    lineas=[
                        dict(
                            nombre="Original",
                            producto="test",
                            precio=50,
                            costo_original=0,
                            costo=24,
                            cantidad=1,
                            descuento=10,
                        )
                    ],
                ),
                dict(
                    id="2",
                    fecha=now(),
                    pago="Tarjeta",
                    concepto="Compra",
                    valor=35,
                    clasificacion="mercancía",
                ),
                dict(
                    id="3",
                    fecha=now(),
                    pago="Tarjeta",
                    concepto="Egreso",
                    valor=5,
                    clasificacion="pendiente",
                ),
            ],
        )
    )


@pytest.fixture
def imported(admin):
    with Session.begin() as s:
        owner = s.query(Admin.id).scalar()
        import_batch(s, example(), owner)
    return admin


def test_history(imported):
    c = imported
    r = good(c.get("/api/admin/reportes"))
    assert r["por_contar"] == 1 and len(r["movimientos"]) == 2
    assert r["resumen"]["ingresos"] == 50 and r["resumen"]["costo"] == 24
    assert r["resumen"]["bruta"] == 26 and r["resumen"]["caja"] == 10
    assert r["resumen"]["operativa"] is None and r["resumen"]["inventario"] == 80
    assert r["historico"][0]["diferencia"] == 10
    assert (
        c.post(
            "/api/admin/historico/1", json={"clasificacion": "operativo"}
        ).status_code
        == 404
    )
    good(c.post("/api/admin/historico/3", json={"clasificacion": "operativo"}))
    assert good(c.get("/api/admin/reportes"))["resumen"]["operativa"] == 21
    assert not good(c.get("/api/catalogo"))["productos"]
    with pytest.raises(ValueError), Session.begin() as s:
        import_batch(s, example(), s.query(Admin.id).scalar())


@pytest.mark.parametrize("count", [0, 6])
def test_count_once(imported, count):
    c = imported
    payload = dict(cantidad=count, variante="v0")
    assert (
        c.post("/api/admin/conteo", json={**payload, "cantidad": -1}).status_code == 422
    )
    assert (
        c.post(
            "/api/admin/movimientos",
            json=dict(
                variante="v0", tipo="compra", motivo="Prueba", cantidad=2, costo=1
            ),
        ).status_code
        == 409
    )
    good(c.post("/api/admin/conteo", json=payload))
    assert c.post("/api/admin/conteo", json=payload).status_code == 409
    with Session() as s:
        v = s.get(Variant, "v0")
        assert v.stock == count and not v.pendiente_conteo and v.costo == 20
        assert s.query(Movement).filter_by(variante="v0").one().cantidad == count


def test_rollback(admin):
    batch = example()
    batch.registros[0].lineas[0].producto = "ausente"
    with pytest.raises(ValueError), Session.begin() as s:
        import_batch(s, batch, s.query(Admin.id).scalar())
    with Session() as s:
        assert s.query(Product).count() == s.query(Movement).count() == 0


@pytest.fixture
def private(admin, tmp_path):
    db_url = "sqlite:///" + str(tmp_path / "review.db")
    e = create_engine(db_url)
    Base.metadata.create_all(e)
    with Session() as s:
        owner = s.query(Admin.id).scalar()
        pin = digest(s.get(Admin, owner).password)
    with RawSession(e) as s:
        s.add(Admin(id=owner, password="disabled", usuario="actor", es_admin=False))
        s.flush()
        import_batch(s, example(), owner)
        s.commit()
    return create_review(db_url, owner, pin), admin, db_url, owner


def test_private(private):
    review, admin, url, owner = private
    with TestClient(review) as c:
        assert c.get("/api/admin/catalogo").status_code == 401
        c.cookies.update(admin.cookies)
        assert good(c.get("/api/admin/reportes"))["por_contar"] == 1
        assert (
            c.post(
                "/api/admin/conteo", json=dict(cantidad=1, variante="v0")
            ).status_code
            == 403
        )
        assert c.get("/api/catalogo").status_code == 404
        assert not good(admin.get("/api/admin/catalogo"))["productos"]
    with TestClient(create_review(url, owner + 1, "invalid")) as c:
        c.cookies.update(admin.cookies)
        assert c.get("/api/admin/reportes").status_code == 403


@pytest.mark.skipif(not os.getenv("BROWSER_TEST"), reason="BROWSER_TEST=1")
def test_count_in_browser(private, credentials):
    from playwright.sync_api import expect, sync_playwright
    from test_browser import live_server

    app.router.routes.insert(0, Mount("/revision", app=private[0]))
    try:
        with live_server() as url, sync_playwright() as p:
            browser = p.chromium.launch(executable_path=shutil.which("chromium"))
            page = browser.new_page()
            page.set_default_timeout(5000)
            page.goto(url + "/revision/admin")
            for key, value in credentials.items():
                page.fill(f"[name={key}]", value)
            page.click("form button")
            page.click('nav a[href="#Conteo"]')
            page.fill(".count-item input", "2")
            page.on("dialog", lambda d: d.accept())
            page.click(".count-item button")
            expect(page.locator("#workspace h2")).to_contain_text("0 referencias")
            page.reload()
            expect(page.locator("#workspace h2")).to_contain_text("0 referencias")
            page.click('nav a[href="#Treinta"]')
            page.wait_for_selector("#workspace table")
            browser.close()
    finally:
        app.router.routes.pop(0)
