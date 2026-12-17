import os
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.models import Admin, Session, Setup, engine, now
from backend.security import hasher
from backend.setup import issue


@pytest.fixture
def first(credentials):
    with Session.begin() as s:
        actor = s.query(Admin).one()
        actor.es_admin = False
        token = issue(s)
    pwd = secrets.token_urlsafe()
    return dict(usuario="inicial", password=pwd, confirmar=pwd, token=token)


def test_once(client, first, credentials):
    assert client.post("/api/login", json=credentials).status_code == 401
    assert client.get("/configurar").status_code == 200
    for change, code in [
        ({"token": "x" * 43}, 410),
        ({"password": "a" * 11, "confirmar": "a" * 11}, 422),
        ({"confirmar": "x" * 12}, 422),
        ({"token": ""}, 422),
    ]:
        assert (
            client.post("/api/configurar", json={**first, **change}).status_code == code
        )
    assert client.post("/api/configurar", json=first).status_code == 201
    assert client.get("/configurar").status_code == 410
    assert client.post("/api/configurar", json=first).status_code == 410
    with Session.begin() as s:
        admin = s.query(Admin).filter_by(es_admin=True).one()
        assert admin.password.startswith("$argon2id$")
        assert hasher.verify(admin.password, first["password"])
        assert s.get(Setup, 1).huella == ""
        with pytest.raises(ValueError):
            issue(s)
    assert (
        client.post(
            "/api/login", json={k: first[k] for k in ("usuario", "password")}
        ).status_code
        == 200
    )
    assert client.get("/admin").status_code == 200


def test_closed(client, first):
    with Session.begin() as s:
        s.get(Setup, 1).expira = now() - timedelta(minutes=2)
    assert client.post("/api/configurar", json=first).status_code == 410
    with Session.begin() as s:
        token = issue(s)
    assert client.post("/api/configurar", json=first).status_code == 410
    with Session.begin() as s:
        s.add(Admin(usuario="existente", password=hasher.hash(secrets.token_urlsafe())))
    assert (
        client.post("/api/configurar", json={**first, "token": token}).status_code
        == 410
    )


@pytest.mark.skipif(engine.dialect.name != "mysql", reason="Concurrencia MySQL")
def test_simultaneous(first):
    def submit(name):
        with TestClient(app) as c:
            return c.post(
                "/api/configurar", json={**first, "usuario": name}
            ).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(submit, ["primero", "segundo"])) == [201, 410]


@pytest.mark.skipif(not os.getenv("BROWSER_TEST"), reason="BROWSER_TEST=1")
def test_browser_setup(first):
    import shutil
    from playwright.sync_api import sync_playwright, expect
    from test_browser import live_server

    with live_server() as url, sync_playwright() as p:
        browser = p.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        page.set_default_timeout(5000)
        page.goto(url + "/configurar#" + first["token"])
        assert "#" not in page.url
        for key in ("usuario", "password", "confirmar"):
            page.fill(f"[name={key}]", first[key])
        page.fill("[name=confirmar]", "incorrecta-123")
        page.click("button")
        expect(page.locator("[role=alert]")).to_contain_text("no coinciden")
        page.fill("[name=confirmar]", first["password"])
        page.click("button")
        page.wait_for_url(url + "/login")
        assert page.goto(url + "/configurar").status == 410
        browser.close()
