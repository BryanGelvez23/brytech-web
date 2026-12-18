"""Panel opcional de revisión. No ofrece tienda, registro, checkout ni login propios."""

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from . import catalog, commerce, photos, reports, security
from .models import Admin, Session, db, url


def create_review(database, owner, pin):
    if database == url or owner <= 0:
        raise RuntimeError("La revisión requiere una base separada y un responsable")
    factory = sessionmaker(
        create_engine(database, pool_pre_ping=True, hide_parameters=True),
        expire_on_commit=False,
    )
    app = FastAPI(openapi_url=None)

    def private_db():
        with factory() as s:
            yield s

    def authorize(request: Request):
        with Session() as auth:
            user = security.session(request, auth)
            if user.admin != owner or not security.compare_digest(
                pin, security.digest(auth.get(Admin, owner).password)
            ):
                raise HTTPException(403, "Revisión privada")
            return user

    @app.get("/admin")
    def panel(request: Request):
        try:
            authorize(request)
        except HTTPException as exc:
            if exc.status_code == 401:
                return RedirectResponse("/login?revision=1", 303)
            raise
        return FileResponse("admin.html")

    app.dependency_overrides[db] = private_db
    app.dependency_overrides[security.session] = authorize
    for module in (catalog, commerce, reports, photos):
        app.include_router(module.router)
    return app
