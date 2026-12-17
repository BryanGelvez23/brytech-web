from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

import pytest
from conftest import good, image, stock, variant

from backend.cli import seed
from backend.models import Login, Session, Variant, engine, now

payload = dict(
    nombre="Cliente prueba",
    telefono="0000000000",
    ciudad="Cúcuta",
    direccion="Prueba",
    entrega="Envío",
    items=[dict(variante="negro", cantidad=2, precio="90.00")],
)


def ticket(c, key=None, **updates):
    return c.post(
        "/api/pedidos",
        headers={"Idempotency-Key": str(key or uuid4())},
        json={**payload, **updates},
    )


def order(c):
    return good(c.get("/api/admin/pedidos"))[0]


def report(c, params=""):
    return good(c.get("/api/admin/reportes" + params))


def close(c, id, action="vender"):
    return c.post(f"/api/admin/pedidos/{id}/{action}", json={})


def test_access(client, credentials):
    assert client.get("/admin", follow_redirects=False).status_code == 303
    for path in ["admin.html", ".env", "backend/catalogo.json", "README.md"]:
        assert client.get("/" + path).status_code == 404
    for path in ["pedidos", "catalogo", "reportes", "auditoria"]:
        assert client.get("/api/admin/" + path).status_code == 401
    r = client.post("/api/login", json=credentials)
    assert (
        "HttpOnly" in r.headers["set-cookie"]
        and "SameSite=strict" in r.headers["set-cookie"]
    )
    assert client.post("/api/logout", json={}).status_code == 403
    token = good(client.get("/api/admin/catalogo"))["csrf"]
    good(client.post("/api/logout", json={}, headers={"X-CSRF": token}))
    assert client.get("/api/admin/catalogo").status_code == 401
    assert (
        client.post(
            "/api/login", json=credentials, headers={"Sec-Fetch-Site": "cross-site"}
        ).status_code
        == 403
    )


def test_expired(admin):
    with Session.begin() as s:
        s.query(Login).update({Login.expira: now() - timedelta(seconds=10)})
    assert admin.get("/api/admin/reportes").status_code == 401


def test_limit(client):
    for i in range(6):
        assert client.post(
            "/api/login", json={"usuario": "test", "password": "err"}
        ).status_code == (401 if i < 5 else 429)


def test_seed(admin):
    with Session.begin() as s:
        seed(s)
        seed(s)
        assert s.query(Variant).count() == 32
    assert not good(admin.get("/api/catalogo"))["productos"]


def test_checkout(shop):
    data = shop.get("/api/catalogo").text
    for x in ("costo", "stock", "sku", "telefono", "csrf"):
        assert x not in data
    for change in [
        dict(precio=1),
        dict(cantidad=0),
        dict(cantidad=5),
        dict(variante="no"),
    ]:
        assert ticket(shop, items=[{**payload["items"][0], **change}]).status_code in (
            409,
            422,
        )
    assert ticket(shop, items=payload["items"] * 2).status_code == 422
    assert ticket(shop, direccion="").status_code == 422
    assert good(shop.get("/api/admin/pedidos")) == []
    key = uuid4()
    r = good(ticket(shop, key))
    assert good(ticket(shop, key)) == r
    assert ticket(shop, key, nombre="Otro").status_code == 409
    o = order(shop)
    assert (
        o["ticket"] == r["ticket"]
        and o["ticket"] in r["mensaje"]
        and "180.00" in r["mensaje"]
    )
    assert good(shop.get("/api/admin/pedidos?q=" + r["ticket"])) == [o]
    assert (
        report(shop)["resumen"]["ventas"] == 0
        and report(shop)["inventario"][0]["stock"] == 4
    )
    good(close(shop, o["id"], "cancelar"))
    assert close(shop, o["id"]).status_code == 409


def test_sale(shop):
    good(stock(shop, 4, "60"))
    good(ticket(shop))
    o = order(shop)
    good(shop.put("/api/admin/catalogo", json={**variant, "precio": 120}))
    good(close(shop, o["id"]))
    assert close(shop, o["id"]).status_code == 409
    good(stock(shop, 2, "90"))
    good(
        shop.post(
            "/api/admin/gastos",
            json=dict(categoria="Otros", concepto="Prueba", total="10.50"),
        )
    )
    r = report(shop)
    assert r["ventas"][0]["costo_unitario"] == 50 and r["inventario"][0]["costo"] == 60
    assert r["resumen"] == dict(
        ingresos=180,
        costo=100,
        bruta=80,
        unidades=2,
        ventas=1,
        compras=580,
        gastos=10.5,
        operativa=69.5,
        caja=-410.5,
        margen=44.44,
        rentabilidad=80,
        inventario=480,
        valor_venta=864,
        potencial=384,
        estimado=0,
        potencial_neta=384,
        pendientes=0,
        alertas=0,
    )
    assert report(shop, "?canal=Web")["ventas"] == []
    assert report(shop, "?tipo=venta")["movimientos"][0]["cantidad"] == -2
    assert report(shop, "?desde=2000-01-01&hasta=2000-01-02")["resumen"]["ventas"] == 0
    assert report(shop, "?estimado=40")["resumen"]["potencial_neta"] == 344


def test_manual_and_stock(shop):
    good(ticket(shop))
    good(
        shop.post(
            "/api/admin/ventas",
            json=dict(canal="Presencial", items=payload["items"], descuento="5.00"),
        )
    )
    good(stock(shop, -1, None, "merma"))
    assert stock(shop, -2, None, "ajuste").status_code == 409
    assert close(shop, order(shop)["id"]).status_code == 409
    assert report(shop)["resumen"]["ingresos"] == 170
    good(stock(shop, 1, 40, "devolución"))
    good(close(shop, order(shop)["id"]))
    assert report(shop)["inventario"][0]["stock"] == 0


def test_csv(shop):
    csv = "id,producto,sku,color,precio,imagen\nblanco,p,OTRO,Blanco,45," + image
    assert (
        shop.post("/api/admin/importar", json={"csv": csv + "\nmal"}).status_code == 422
    )
    assert good(shop.post("/api/admin/importar", json={"csv": csv}))["importadas"] == 1
    assert shop.post("/api/admin/importar", json={"csv": csv}).status_code == 409


@pytest.mark.skipif(
    engine.dialect.name != "mysql", reason="Requiere bloqueo de filas MySQL"
)
def test_race(shop):
    key = uuid4()
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: good(ticket(shop, key)), range(2)))
        assert results[0] == results[1]
        id = order(shop)["id"]
        assert sorted(pool.map(lambda _: close(shop, id).status_code, range(2))) == [
            200,
            409,
        ]
        assert report(shop)["inventario"][0]["stock"] == 2
        good(ticket(shop))
        good(ticket(shop))
        ids = [o["id"] for o in good(shop.get("/api/admin/pedidos?estado=pendiente"))]
        assert sorted(pool.map(lambda i: close(shop, i).status_code, ids)) == [200, 409]
        assert report(shop)["inventario"][0]["stock"] == 0


def test_commit_all_or_nothing(shop):
    good(
        shop.put(
            "/api/admin/catalogo",
            json={**variant, "id": "rojo", "sku": "NUEVO", "color": "Rojo"},
        )
    )
    good(
        shop.post(
            "/api/admin/movimientos",
            json=dict(
                variante="rojo",
                cantidad=1,
                costo="15.30",
                motivo="Inicial",
                tipo="ajuste",
            ),
        )
    )
    good(
        ticket(
            shop,
            items=[
                *payload["items"],
                {"variante": "rojo", "cantidad": 1, "precio": 90},
            ],
        )
    )
    good(
        shop.post(
            "/api/admin/movimientos",
            json=dict(variante="rojo", cantidad=-1, motivo="Prueba", tipo="merma"),
        )
    )
    assert close(shop, order(shop)["id"]).status_code == 409
    assert order(shop)["estado"] == "pendiente"
    assert report(shop)["ventas"] == []
    assert (
        next(x for x in report(shop)["inventario"] if x["variante"] == "negro")["stock"]
        == 4
    )


def test_secure_cookie(client, credentials, monkeypatch):
    import backend.security as auth

    monkeypatch.setattr(auth, "production", True)
    assert "Secure" in client.post("/api/login", json=credentials).headers["set-cookie"]


def test_validation(shop):
    for changes in (
        {"imagenes": ["../.env"]},
        {"descuento": "100"},
        {"stock": 10},
        {"color": ""},
        {"hex": "url(x)"},
        {"precio": -5},
    ):
        assert (
            shop.put("/api/admin/catalogo", json={**variant, **changes}).status_code
            == 422
        )
    good(
        shop.put(
            "/api/admin/catalogo",
            json={**variant, "precio": "12.34", "tipo": "fijo", "descuento": "1.10"},
        )
    )
    assert good(shop.get("/api/catalogo"))["productos"][0]["precio"] == "11.24"


def test_upload(admin, monkeypatch, tmp_path):
    from pathlib import Path
    from PIL import Image
    from backend import photos

    monkeypatch.setattr(photos, "UPLOAD", tmp_path)

    def send(data, token):
        return admin.post(
            "/api/admin/fotos",
            content=data,
            headers={"content-type": "application/octet-stream", "X-CSRF": token},
        )

    token = admin.headers["X-CSRF"]
    assert send(b"bad", "").status_code == 403
    assert send(b"bad", token).status_code == 422
    path = Path(good(send(Path(image).read_bytes(), token))["ruta"])
    assert path.parent == tmp_path
    with Image.open(path) as im:
        assert im.format == "WEBP" and not im.getexif()
