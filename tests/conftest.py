import os
import secrets
import tempfile
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

tmp = tempfile.TemporaryDirectory()
os.environ["APP_ENV"] = "development"
os.environ["DATABASE_URL"] = os.getenv(
    "TEST_DATABASE_URL", f"sqlite:///{tmp.name}/test.db"
)
from backend.main import app
from backend.models import Admin, Base, Session, engine
from backend.security import hasher


@pytest.fixture(scope="session", autouse=True)
def schema():
    assert engine.url.database.endswith("_test") or engine.url.database == str(
        Path(tmp.name) / "test.db"
    )
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture
def credentials():
    password = secrets.token_urlsafe()
    with Session.begin() as s:
        for t in reversed(Base.metadata.sorted_tables):
            s.execute(t.delete())
        s.add(Admin(usuario="test", password=hasher.hash(password)))
    return {"usuario": "test", "password": password}


@pytest.fixture
def client(credentials):
    with TestClient(app) as c:
        yield c


@pytest.fixture
def admin(client, credentials):
    assert client.post("/api/login", json=credentials).status_code == 200
    client.headers["X-CSRF"] = client.get("/api/admin/catalogo").json()["csrf"]
    return client


def good(r):
    assert r.is_success, r.text
    return r.json()


image = "assets/logo/Logo_BryTech.jpg"
cat = {"id": "audio", "nombre": "Audio"}
product = {
    "id": "p",
    "nombre": "Audio <img src=x onerror=alert(1)>",
    "categoria": "audio",
    "activo": True,
    "destacado": True,
}
variant = {
    "id": "negro",
    "color": "Negro",
    "producto": "p",
    "precio": "100.00",
    "tipo": "porcentaje",
    "descuento": 10,
    "sku": "TEST",
    "activo": True,
    "imagenes": [image],
    "umbral": 2,
}


def stock(c, n=4, cost="40.00", kind="compra"):
    return c.post(
        "/api/admin/movimientos",
        json=dict(variante="negro", tipo=kind, cantidad=n, costo=cost, motivo="Prueba"),
    )


@pytest.fixture
def shop(admin):
    for data in (cat, product, variant):
        good(admin.put("/api/admin/catalogo", json=data))
    good(stock(admin))
    return admin
