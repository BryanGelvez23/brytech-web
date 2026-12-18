import os
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import IntegrityError

from . import catalog, commerce, photos, reports, security, setup
from .models import db, production

app = FastAPI(
    title="BryTech",
    version="1.0",
    docs_url=None if production else "/docs",
    redoc_url=None,
)
if os.getenv("REVIEW_DATABASE_URL"):
    from .review import create_review

    app.mount(
        "/revision",
        create_review(
            os.environ["REVIEW_DATABASE_URL"],
            int(os.environ["REVIEW_OWNER_ID"]),
            os.environ["REVIEW_ACCOUNT_PIN"],
        ),
    )
app.include_router(photos.router)
app.include_router(security.router)
app.include_router(setup.router)
app.include_router(catalog.router)
app.include_router(commerce.router)
app.include_router(reports.router)
app.post("/api/pedidos", status_code=201)(commerce.checkout)


@app.middleware("http")
async def protect(request: Request, call_next):
    if request.method not in {"GET", "HEAD", "OPTIONS"} and (
        request.headers.get("content-type", "").split(";")[0]
        != (
            "application/octet-stream"
            if request.url.path in {"/api/admin/fotos", "/revision/api/admin/fotos"}
            else "application/json"
        )
        or request.headers.get("sec-fetch-site") == "cross-site"
    ):
        return JSONResponse({"detail": "Se requiere JSON del mismo origen"}, 403)
    response = await call_next(request)
    if request.url.path.startswith("/assets/"):
        response.headers["Cache-Control"] = "public, max-age=86400"
    if production:
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    if request.url.path.startswith(
        ("/api/", "/admin", "/login", "/configurar", "/revision/")
    ):
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path != "/docs":
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data:"
        )
    return response


@app.exception_handler(IntegrityError)
async def conflict(request, exc):
    return JSONResponse(
        {
            "detail": "Registro duplicado o relación inválida. Revisa SKU e identificadores."
        },
        409,
    )


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    fields = ", ".join(dict.fromkeys(str(e["loc"][-1]) for e in exc.errors()))
    return JSONResponse({"detail": "Datos inválidos. Revisa " + fields[:200]}, 422)


@app.get("/api/catalogo")
def products(s=Depends(db)):
    return catalog.catalog(s)


@app.get("/admin", include_in_schema=False)
def panel(request: Request, s=Depends(db)):
    try:
        security.session(request, s)
    except HTTPException:
        return RedirectResponse("/login", 303)
    return FileResponse("admin.html")


@app.get("/login", include_in_schema=False)
def login():
    return FileResponse("login.html")


@app.get("/", include_in_schema=False)
def home():
    return FileResponse("index.html")


app.mount("/js", StaticFiles(directory="js"))
app.mount("/assets", StaticFiles(directory="assets"))


@app.get("/{page}", include_in_schema=False)
def public(page: str):
    if page not in {
        "styles.css",
        "admin.css",
        "index.html",
        "catalogo.html",
        "producto.html",
        "carrito.html",
        "checkout.html",
    }:
        raise HTTPException(404)
    return FileResponse(Path(page))
