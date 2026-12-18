from collections import defaultdict
from datetime import date, datetime, time
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select

from .catalog import Input
from .models import (
    Audit,
    Expense,
    LegacyLine,
    LegacyRecord,
    Movement,
    Order,
    Product,
    Sale,
    SaleLine,
    Variant,
    db,
    money,
)
from .security import audit, session

router = APIRouter(prefix="/api/admin", dependencies=[Depends(session)])


def totals():
    return dict(ingresos=Decimal(0), costo=Decimal(0), bruta=Decimal(0), unidades=0)


@router.get("/reportes")
def report(
    desde: date = date.min.replace(year=1000),
    hasta: date = date.max,
    categoria: str = "",
    producto: str = "",
    tipo: str = "",
    canal: str = "",
    estimado: Decimal = Decimal(0),
    s=Depends(db),
):
    if desde > hasta or not estimado.is_finite() or not 0 <= estimado <= 10**15:
        raise HTTPException(422, "Revisa el rango y los gastos estimados")

    def period(model):
        return model.fecha.between(
            datetime.combine(desde, time.min), datetime.combine(hasta, time.max)
        )

    def matches(obj):
        return (not categoria or categoria == obj.categoria) and (
            not producto or producto == obj.producto
        )

    stats = totals()
    days = defaultdict(totals)
    variants = defaultdict(totals)
    products = defaultdict(totals)
    sales = []
    ids = set()
    lines = []
    records = s.scalars(
        select(LegacyRecord).where(period(LegacyRecord)).order_by(LegacyRecord.fecha)
    ).all()
    origin = {r.venta: r for r in records if r.venta is not None}
    for model in (SaleLine, LegacyLine):
        lines.extend(s.execute(select(Sale, model).join(model).where(period(Sale))))
    for sale, line in sorted(lines, key=lambda pair: (pair[0].fecha, pair[0].id)):
        if not matches(line) or (canal and sale.canal != canal):
            continue
        revenue = line.precio * line.cantidad
        cost = money(line.costo * line.cantidad)
        ids.add(sale.id)
        for row in (
            stats,
            days[sale.fecha.date().isoformat()],
            variants[line.variante or "Sin variante · " + line.nombre],
            products[line.producto or line.nombre],
        ):
            row["ingresos"] += revenue
            row["costo"] += cost
            row["bruta"] += revenue - cost
            row["unidades"] += line.cantidad
        sales.append(
            dict(
                venta=sale.id,
                consecutivo=origin[sale.id].id if sale.id in origin else None,
                pago=origin[sale.id].pago if sale.id in origin else None,
                fecha=sale.fecha,
                canal=sale.canal,
                nombre=line.nombre,
                variante=line.variante,
                cantidad=line.cantidad,
                precio=line.precio,
                descuento=line.descuento,
                costo_unitario=line.costo,
                ingresos=revenue,
                bruta=revenue - cost,
            )
        )
    movements = []
    purchases = Decimal(0)
    stmt = (
        select(Movement, Variant, Product)
        .join(Variant, Movement.variante == Variant.id)
        .join(Product, Variant.producto == Product.id)
        .where(period(Movement))
        .order_by(Movement.id.desc())
    )
    for m, v, p in s.execute(stmt):
        if categoria and p.categoria != categoria or producto and p.id != producto:
            continue
        if m.tipo == "compra":
            purchases += m.costo * m.cantidad
        if tipo and tipo != m.tipo:
            continue
        if canal and m.venta not in ids:
            continue
        movements.append(
            dict(
                fecha=m.fecha,
                tipo=m.tipo,
                producto=p.nombre,
                variante=m.variante,
                cantidad=m.cantidad,
                costo=m.costo,
                saldo=m.saldo,
                motivo=m.motivo,
                admin=m.admin,
                venta=m.venta,
                compra=m.compra,
            )
        )
    expenses = [
        dict(fecha=e.fecha, categoria=e.categoria, concepto=e.concepto, total=e.total)
        for e in s.scalars(
            select(Expense).where(period(Expense)).order_by(Expense.id.desc())
        )
    ]
    spent = sum((e["total"] for e in expenses), Decimal(0))
    legacy = []
    unclassified = Decimal(0)
    historic_purchases = Decimal(0)
    for record in records:
        if record.venta is not None:
            if record.venta not in ids:
                continue
            net = s.get(Sale, record.venta).total
        else:
            if categoria or producto or canal:
                continue
            net = record.valor
            if record.clasificacion == "mercancía":
                historic_purchases += net
            elif record.clasificacion == "operativo":
                spent += net
            else:
                unclassified += net
        legacy.append(
            dict(
                fecha=record.fecha,
                consecutivo=record.id,
                concepto=record.concepto,
                clasificacion=record.clasificacion,
                pago=record.pago,
                original=record.valor,
                aplicado=net,
                diferencia=record.valor - net,
            )
        )
    purchases += historic_purchases
    inventory = []
    cost_value = retail = Decimal(0)
    for v, p in s.execute(select(Variant, Product).join(Product)):
        if categoria and p.categoria != categoria or producto and producto != p.id:
            continue
        if not v.pendiente_conteo:
            cost_value += v.costo * v.stock
            retail += v.neto * v.stock
        inventory.append(
            dict(
                producto=p.nombre,
                variante=v.id,
                sku=v.sku,
                stock="Por contar" if v.pendiente_conteo else v.stock,
                acabado=v.color,
                costo=v.costo,
                precio=v.neto,
                bajo=not v.pendiente_conteo and v.stock <= v.umbral,
                activo=v.activo and p.activo,
            )
        )

    def ratio(den):
        return money(stats["bruta"] * 100 / den) if den else None

    partial = bool(categoria or producto or canal)
    stats.update(
        ventas=len(ids),
        compras=money(purchases) if not canal else None,
        gastos=spent,
        operativa=None if partial or unclassified else stats["bruta"] - spent,
        caja=None
        if partial
        else money(stats["ingresos"] - purchases - spent - unclassified),
        margen=ratio(stats["ingresos"]),
        rentabilidad=ratio(stats["costo"]),
        inventario=money(cost_value),
        valor_venta=retail,
        potencial=money(retail - cost_value),
        estimado=money(estimado),
        potencial_neta=money(retail - cost_value - estimado),
        pendientes=s.scalar(
            select(func.count()).select_from(Order).filter_by(estado="pendiente")
        ),
        alertas=sum(i["bajo"] and i["activo"] for i in inventory),
    )
    return dict(
        resumen=stats,
        historico=legacy,
        egresos_pendientes=unclassified,
        por_contar=sum(i["stock"] == "Por contar" for i in inventory),
        ventas=sales[::-1],
        dias=days,
        variantes=variants,
        productos=products,
        movimientos=movements,
        gastos=expenses,
        inventario=inventory,
    )


@router.get("/auditoria")
def history(s=Depends(db)):
    return [
        dict(fecha=a.fecha, admin=a.admin, accion=a.accion)
        for a in s.scalars(select(Audit).order_by(Audit.id.desc()).limit(200))
    ]


class Classification(Input):
    clasificacion: Literal["mercancía", "operativo", "pendiente"]


@router.post("/historico/{key}")
def classify(key: str, data: Classification, user=Depends(session), s=Depends(db)):
    record = s.get(LegacyRecord, key, with_for_update=True)
    if not record or record.venta is not None:
        raise HTTPException(404, "Egreso inexistente")
    audit(
        s,
        user.admin,
        f"Egreso Treinta {key}: {record.clasificacion} → {data.clasificacion}",
    )
    record.clasificacion = data.clasificacion
    s.commit()
    return {"ok": True}
