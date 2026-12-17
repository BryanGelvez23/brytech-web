"""Alta inicial exclusivamente mediante invitación emitida desde la consola."""

from datetime import timedelta
from secrets import compare_digest, token_urlsafe

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import select, update

from .models import Admin, Setup, db, now
from .security import audit, digest, hasher

router = APIRouter(include_in_schema=False)
CLOSED = "Enlace inválido, vencido o ya utilizado."


def has_admin(s):
    return (
        s.scalar(select(Admin.id).where(Admin.es_admin.is_(True)).limit(1)) is not None
    )


def issue(s):
    invitation = s.get(Setup, 1, with_for_update=True)
    if has_admin(s) or (invitation and invitation.usado):
        raise ValueError("Configuración inicial cerrada")
    if not invitation:
        invitation = Setup(id=1)
        s.add(invitation)
    token = token_urlsafe(32)
    invitation.huella = digest(token)
    invitation.expira = now() + timedelta(hours=1)
    s.flush()
    return token


def pending(s):
    invitation = s.get(Setup, 1)
    if not invitation or invitation.usado or invitation.expira <= now() or has_admin(s):
        raise HTTPException(410, CLOSED)
    return invitation


@router.get("/configurar")
def page(s=Depends(db)):
    pending(s)
    return FileResponse("configurar.html")


class Registration(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: SecretStr = Field(min_length=43, max_length=43)
    usuario: str = Field(pattern=r"^[a-zA-Z0-9._-]{1,60}$")
    password: SecretStr = Field(min_length=12, max_length=256)
    confirmar: SecretStr = Field(min_length=12, max_length=256)


@router.post("/api/configurar", status_code=201)
def register(data: Registration, s=Depends(db)):
    invitation = pending(s)
    fingerprint = digest(data.token.get_secret_value())
    if not compare_digest(invitation.huella, fingerprint):
        raise HTTPException(410, CLOSED)
    password = data.password.get_secret_value()
    if password != data.confirmar.get_secret_value() or not password.strip():
        raise HTTPException(422, "Revisa la contraseña y su confirmación.")
    # El UPDATE condicional serializa dos envíos simultáneos también en SQLite.
    claim = s.execute(
        update(Setup)
        .where(
            Setup.id == 1,
            Setup.huella == fingerprint,
            Setup.usado.is_(False),
            Setup.expira > now(),
        )
        .values(usado=True, huella="")
        .execution_options(synchronize_session=False)
    )
    if claim.rowcount != 1 or has_admin(s):
        raise HTTPException(410, CLOSED)
    admin = Admin(usuario=data.usuario, password=hasher.hash(password))
    s.add(admin)
    s.flush()
    audit(s, admin.id, "Configuración inicial completada")
    s.commit()
    return {"ok": True}
