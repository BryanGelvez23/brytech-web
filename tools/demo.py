"""Datos sintéticos exclusivos para el entorno local de revisión."""

from datetime import timedelta
from decimal import Decimal
from secrets import token_urlsafe
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy import select

from backend.cli import seed
from backend.commerce import (
    Checkout,
    Entry,
    Item,
    Operating,
    checkout,
    expense,
    inventory,
    sell,
)
from backend.models import (
    Admin,
    Expense,
    Movement,
    Product,
    Purchase,
    Sale,
    Session,
    Variant,
    engine,
    now,
)
from backend.security import hasher


def populate(s):
    if s.scalar(select(Admin.id).limit(1)):
        return
    if s.scalar(select(Product.id).limit(1)):
        raise RuntimeError("La base de demostración ya contiene productos")
    seed(s)
    actor = Admin(usuario="sistema-demo", es_admin=False, password=hasher.hash(token_urlsafe(48)))
    s.add(actor)
    s.flush()
    user = SimpleNamespace(admin=actor.id)
    for p in s.scalars(select(Product)):
        p.activo = True
    variants = s.scalars(select(Variant).order_by(Variant.id)).all()
    for n, v in enumerate(variants):
        v.sku = f"DEMO-{n + 1:03}"
        v.activo = True
        v.umbral = 3
        v.precio = Decimal(65000 + (n % 8) * 15000)
        if n % 4 == 0:
            v.descuento = Decimal(10)
            v.tipo = "porcentaje"
        s.flush()
        inventory(
            Entry(
                variante=v.id,
                tipo="compra",
                cantidad=2 if n in (18, 25) else 12,
                costo=v.precio * Decimal("0.55"),
                motivo="Compra simulada",
            ),
            user,
            s,
        )
    for model in (Movement, Purchase):
        s.query(model).update({model.fecha: now() - timedelta(days=14)})
    for i in range(14):
        v = variants[i]
        item = Item(variante=v.id, precio=v.neto, cantidad=1 + i % 3)
        result = sell(
            s,
            user,
            [item],
            ["Instagram", "WhatsApp", "Presencial", "Marketplace", "Web"][i % 5],
        )
        when = now() - timedelta(days=13 - i)
        s.get(Sale, result["venta"]).fecha = when
        s.query(Movement).filter_by(venta=result["venta"]).update(
            {Movement.fecha: when}
        )
    for i, (name, total) in enumerate(
        [("Envíos", 45000), ("Publicidad", 68000), ("Empaque", 32000)]
    ):
        r = expense(
            Operating(categoria=name, concepto="Simulación " + name, total=total),
            user,
            s,
        )
        s.get(Expense, r["gasto"]).fecha = now() - timedelta(days=i * 3)
    for i in range(3):
        lines = [
            Item(variante=v.id, precio=v.neto, cantidad=1)
            for v in variants[2 * i : 2 * i + 2]
        ]
        checkout(
            Checkout(
                nombre=f"Cliente de prueba {i + 1}",
                telefono="0000000000",
                ciudad="Cúcuta",
                entrega="Recogida",
                observaciones="DEMO · No contactar",
                items=lines,
            ),
            uuid4(),
            s,
        )


if __name__ == "__main__":
    if (engine.url.host, engine.url.port, engine.url.database, engine.url.username) != (
        "127.0.0.1",
        3319,
        "brytech_demo",
        "demo",
    ):
        raise SystemExit("Se requiere la instancia aislada de demo.sh")
    with engine.begin() as connection:
        with Session(bind=connection, join_transaction_mode="create_savepoint") as s:
            populate(s)
            s.commit()
