from collections import defaultdict
from datetime import date, datetime, time
from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import Field, model_validator
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError

from .catalog import Amount, Input, Name, Slug
from .models import (
    Expense,
    Movement,
    Order,
    OrderLine,
    Product,
    Purchase,
    PurchaseLine,
    Sale,
    SaleLine,
    Variant,
    db,
)
from .security import audit, digest, session

router = APIRouter(prefix="/api/admin", dependencies=[Depends(session)])
Channel = Literal["WhatsApp", "Marketplace", "Instagram", "Web", "Presencial"]


class Item(Input):
    variante: Slug
    cantidad: int = Field(gt=0, le=99, strict=True)
    precio: Amount


class Basket(Input):
    items: list[Item] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def unique(self):
        if len({x.variante for x in self.items}) != len(self.items):
            raise ValueError("Variante repetida")
        return self


class Checkout(Basket):
    nombre: str = Field(min_length=3, max_length=100)
    telefono: str = Field(pattern=r"^\+?[0-9]{7,15}$")
    ciudad: str = Field(min_length=1, max_length=80)
    entrega: Literal["Envío", "Recogida"]
    direccion: str = Field(max_length=200, default="")
    observaciones: str = Field(max_length=400, default="")

    @model_validator(mode="after")
    def address(self):
        if self.entrega == "Envío" and not self.direccion:
            raise ValueError("Falta dirección")
        return self


def variant(s, id):
    v = s.get(Variant, id, with_for_update=True, populate_existing=True)
    if not v:
        raise HTTPException(409, "Variante no disponible")
    return v


def validate(s, items, frozen=False):
    result = []
    for i in sorted(items, key=lambda i: i.variante):
        v = variant(s, i.variante)
        p = s.get(Product, v.producto, with_for_update=True)
        if v.pendiente_conteo or not v.activo or not p.activo or v.stock < i.cantidad:
            raise HTTPException(
                409, "Stock insuficiente o producto no disponible. Revisa el carrito."
            )
        if not frozen and v.neto != i.precio:
            raise HTTPException(
                409, "Cambió el precio. Actualiza el carrito antes de continuar."
            )
        result.append((i, v, p))
    return result


def details(s, o):
    return s.scalars(
        select(OrderLine).filter_by(pedido=o.id).order_by(OrderLine.id)
    ).all()


def receipt(s, o, hash_value):
    if not o or o.huella != hash_value:
        raise HTTPException(409, "La solicitud ya fue utilizada o cerrada.")
    if o.estado != "pendiente":
        return JSONResponse(
            {
                "cerrado": True,
                "detail": "El ticket anterior está cerrado. Si deseas una nueva compra, pulsa de nuevo.",
            },
            409,
        )
    lines = [f"{x.cantidad} × {x.nombre} a COP {x.precio}" for x in details(s, o)]
    msg = "\n".join(
        [
            f"Hola BryTech, pedido {o.ticket}",
            *lines,
            f"Subtotal COP {o.total}",
            f"{o.nombre} · {o.telefono}",
            f"{o.entrega} · {o.ciudad} · {o.direccion}",
            o.observaciones,
        ]
    )
    return dict(ticket=o.ticket, mensaje=msg)


def checkout(data: Checkout, idempotency_key: UUID = Header(), s=Depends(db)):
    key = digest(str(idempotency_key))
    h = digest(data.model_dump_json())
    lookup = select(Order).filter_by(clave=key)
    existing = s.scalar(lookup)
    if existing:
        return receipt(s, existing, h)
    o = Order(
        clave=key, huella=h, total=Decimal(0), **data.model_dump(exclude={"items"})
    )
    s.add(o)
    try:
        s.flush()
    except IntegrityError:
        s.rollback()
        return receipt(s, s.scalar(lookup), h)
    for i, v, p in validate(s, data.items):
        s.add(
            OrderLine(
                pedido=o.id,
                variante=v.id,
                nombre=f"{p.nombre} ({v.color})",
                cantidad=i.cantidad,
                precio=v.neto,
            )
        )
        o.total += i.cantidad * v.neto
    result = receipt(s, o, h)
    s.commit()
    return result


@router.get("/pedidos")
def orders(
    q: str = "",
    estado: str = "",
    desde: date | None = None,
    hasta: date | None = None,
    s=Depends(db),
):
    stmt = select(Order)
    if estado:
        stmt = stmt.filter_by(estado=estado)
    if q:
        number = q.upper().removeprefix("BRY-")
        stmt = stmt.where(
            or_(
                Order.nombre.contains(q, autoescape=True),
                Order.telefono.contains(q, autoescape=True),
                Order.id
                == (
                    int(number)
                    if number.isascii() and number.isdigit() and len(number) <= 10
                    else -1
                ),
            )
        )
    if desde:
        stmt = stmt.where(Order.fecha >= desde)
    if hasta:
        stmt = stmt.where(Order.fecha <= datetime.combine(hasta, time.max))
    orders = s.scalars(stmt.order_by(Order.id.desc())).all()
    lines = defaultdict(list)
    if orders:
        for line in s.scalars(
            select(OrderLine)
            .where(OrderLine.pedido.in_([o.id for o in orders]))
            .order_by(OrderLine.id)
        ):
            lines[line.pedido].append(line)
    return [
        dict(
            id=o.id,
            ticket=o.ticket,
            fecha=o.fecha,
            estado=o.estado,
            nombre=o.nombre,
            telefono=o.telefono,
            ciudad=o.ciudad,
            entrega=o.entrega,
            direccion=o.direccion,
            observaciones=o.observaciones,
            total=o.total,
            items=[
                dict(nombre=i.nombre, cantidad=i.cantidad, precio=i.precio)
                for i in lines[o.id]
            ],
        )
        for o in orders
    ]


def move(s, user, v, qty, kind, cost, reason, **links):
    if v.stock + qty < 0 or v.stock + qty > 2_000_000_000:
        raise HTTPException(409, "Saldo de inventario inválido")
    if qty > 0:
        v.costo = ((v.costo * v.stock + cost * qty) / (v.stock + qty)).quantize(
            Decimal(".000001")
        )
    v.stock += qty
    s.add(
        Movement(
            variante=v.id,
            tipo=kind,
            cantidad=qty,
            costo=cost,
            saldo=v.stock,
            motivo=reason,
            admin=user.admin,
            **links,
        )
    )
    audit(s, user.admin, f"{kind} {v.id} {qty} {reason}")


def sell(s, user, items, channel, order=None, discount=Decimal(0)):
    entries = validate(s, items, order is not None)
    sale = Sale(pedido=order.id if order else None, canal=channel, total=Decimal(0))
    s.add(sale)
    s.flush()
    for i, v, p in entries:
        if discount >= i.precio:
            raise HTTPException(422, "El descuento unitario debe ser menor al precio")
        price = i.precio - discount
        sale.total += price * i.cantidad
        s.add(
            SaleLine(
                venta=sale.id,
                variante=v.id,
                producto=p.id,
                categoria=p.categoria,
                nombre=i.nombre if order else f"{p.nombre} ({v.color})",
                cantidad=i.cantidad,
                precio=price,
                descuento=discount,
                costo=v.costo,
            )
        )
        move(
            s,
            user,
            v,
            -i.cantidad,
            "venta",
            v.costo,
            order.ticket if order else channel,
            venta=sale.id,
        )
    if order:
        order.estado = "vendido"
    s.commit()
    return {"venta": sale.id, "total": sale.total}


@router.post("/pedidos/{id}/{accion}")
def resolve(
    id: int, accion: Literal["vender", "cancelar"], user=Depends(session), s=Depends(db)
):
    o = s.get(Order, id, with_for_update=True)
    if not o or o.estado != "pendiente":
        raise HTTPException(409, "El ticket no existe o ya está cerrado")
    if accion == "vender":
        return sell(s, user, details(s, o), "WhatsApp", o)
    o.estado = "cancelado"
    audit(s, user.admin, "Cancelar " + o.ticket)
    s.commit()
    return {"estado": o.estado}


class Manual(Basket):
    canal: Channel
    descuento: Amount = Decimal(0)


@router.post("/ventas")
def manual(data: Manual, user=Depends(session), s=Depends(db)):
    return sell(s, user, data.items, data.canal, discount=data.descuento)


class Entry(Input):
    variante: Slug
    cantidad: int = Field(ge=-1000000, le=1000000, strict=True)
    tipo: Literal["compra", "ajuste", "devolución", "merma"]
    costo: Amount | None = None
    motivo: Name


@router.post("/movimientos")
def inventory(data: Entry, user=Depends(session), s=Depends(db)):
    v = variant(s, data.variante)
    if v.pendiente_conteo:
        raise HTTPException(
            409, "Registra el conteo inicial antes de mover esta referencia"
        )
    qty = data.cantidad
    if (
        not qty
        or (qty > 0 and (data.tipo == "merma" or data.costo is None))
        or (qty < 0 and data.tipo not in ("ajuste", "merma"))
    ):
        raise HTTPException(
            422, "Indica costo para entradas y cantidad negativa para salidas"
        )
    cost = data.costo if qty > 0 else v.costo
    purchase = None
    if data.tipo == "compra":
        purchase = Purchase(total=cost * qty)
        s.add(purchase)
        s.flush()
        s.add(PurchaseLine(compra=purchase.id, variante=v.id, cantidad=qty, costo=cost))
    move(
        s,
        user,
        v,
        qty,
        data.tipo,
        cost,
        data.motivo,
        compra=purchase.id if purchase else None,
    )
    s.commit()
    return {"stock": v.stock}


class Operating(Input):
    categoria: Name
    concepto: Name
    total: Amount = Field(gt=0)


@router.post("/gastos")
def expense(data: Operating, user=Depends(session), s=Depends(db)):
    obj = Expense(**data.model_dump())
    s.add(obj)
    s.flush()
    audit(s, user.admin, f"Gasto {obj.id} COP {obj.total}")
    s.commit()
    return {"gasto": obj.id}


class Opening(Input):
    variante: Slug
    cantidad: int = Field(strict=True, ge=0, le=1000000)


@router.post("/conteo")
def count_opening(data: Opening, user=Depends(session), s=Depends(db)):
    v = variant(s, data.variante)
    if not v.pendiente_conteo or v.stock != 0:
        raise HTTPException(
            409, "El saldo ya se registró. Usa un ajuste para corregirlo."
        )
    move(s, user, v, data.cantidad, "saldo inicial", v.costo, "Conteo físico inicial")
    v.pendiente_conteo = False
    s.commit()
    return {"stock": v.stock}
