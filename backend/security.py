import os
from datetime import timedelta
from hashlib import sha256
from secrets import compare_digest, token_urlsafe

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select

from .models import Admin, Audit, Failure, Login, db, now, production

router = APIRouter()
hasher = PasswordHasher()
dummy = hasher.hash(token_urlsafe())
secure_cookie = production or bool(os.getenv("REVIEW_DATABASE_URL"))
cookie = "__Host-bry" if secure_cookie else "bry"


def digest(value):
    return sha256(value.encode()).hexdigest()


def audit(s, admin, action):
    s.add(Audit(admin=admin, accion=action))


def session(request: Request, s=Depends(db)):
    login = s.get(Login, digest(request.cookies.get(cookie, "")))
    if not login or login.expira <= now() or not s.get(Admin, login.admin).es_admin:
        raise HTTPException(401, "Inicia sesión")
    if request.method != "GET" and not compare_digest(
        request.headers.get("X-CSRF", "").encode(), login.csrf.encode()
    ):
        raise HTTPException(403, "Solicitud no autorizada")
    return login


class Credentials(BaseModel):
    usuario: str = Field(min_length=1, max_length=60)
    password: str = Field(min_length=1, max_length=256)


@router.post("/api/login")
def login(data: Credentials, request: Request, response: Response, s=Depends(db)):
    ip = request.client.host
    s.execute(delete(Failure).where(Failure.fecha < now() - timedelta(minutes=15)))
    if s.scalar(select(func.count()).select_from(Failure).where(Failure.ip == ip)) >= 5:
        raise HTTPException(429, "Espera 15 minutos antes de volver a intentar")
    admin = s.scalar(select(Admin).filter_by(usuario=data.usuario, es_admin=True))
    try:
        hasher.verify(admin.password if admin else dummy, data.password)
    except VerifyMismatchError:
        s.add(Failure(ip=ip))
        s.commit()
        raise HTTPException(401, "Usuario o contraseña incorrectos")
    if not admin:
        raise HTTPException(401)
    token = token_urlsafe(32)
    s.execute(delete(Login).where(Login.expira <= now()))
    s.add(
        Login(
            id=digest(token),
            admin=admin.id,
            csrf=token_urlsafe(),
            expira=now() + timedelta(hours=8),
        )
    )
    audit(s, admin.id, "Inicio de sesión")
    s.commit()
    response.set_cookie(
        cookie,
        token,
        httponly=True,
        samesite="strict",
        secure=production or secure_cookie,
        max_age=28800,
    )
    return {"ok": True}


@router.post("/api/logout")
def logout(response: Response, user=Depends(session), s=Depends(db)):
    audit(s, user.admin, "Cierre de sesión")
    s.delete(user)
    s.commit()
    response.delete_cookie(
        cookie, secure=production or secure_cookie, httponly=True, samesite="strict"
    )
    return {"ok": True}
