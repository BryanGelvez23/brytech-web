"""Carga atómica, solo desde consola, de un lote privado previamente conciliado."""

import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

from pydantic import Field
from sqlalchemy import select

from .catalog import Amount, Input, Name, Slug, VariantData
from .commerce import move
from .models import (
    Admin,
    Category,
    Expense,
    Image,
    LegacyLine,
    LegacyRecord,
    Movement,
    Order,
    Product,
    Sale,
    Session,
    Variant,
)
from .security import audit


class Article(VariantData):
    cantidad: int | None = Field(ge=0, le=1000000, strict=True)
    costo: Amount


class Model(Input):
    id: Slug
    nombre: Name
    categoria: Slug
    descripcion: str = Field(max_length=3000)
    destacado: bool = False


class Detail(Input):
    nombre: Name
    producto: Slug | None = None
    variante: Slug | None = None
    cantidad: int = Field(gt=0, le=1000000, strict=True)
    precio: Amount
    descuento: Amount
    costo: Amount
    costo_original: Amount


class Record(Input):
    id: Slug
    fecha: datetime
    pago: Name
    concepto: Name
    valor: Amount
    clasificacion: str = Field(pattern="^(venta|mercancía|pendiente|operativo)$")
    lineas: list[Detail] = Field(default_factory=list)


class Batch(Input):
    categorias: dict[Slug, Name]
    productos: list[Model] = Field(min_length=1)
    variantes: list[Article] = Field(min_length=1)
    registros: list[Record]


def import_batch(s, batch, actor_id):
    actor = s.get(Admin, actor_id, with_for_update=True)
    if not actor:
        raise ValueError("Falta el responsable de la carga")
    for table in (LegacyRecord, Product, Category, Sale, Movement, Order, Expense):
        if s.scalar(select(table.id).limit(1)) is not None:
            raise ValueError(
                "La carga inicial requiere una base sin catálogo ni operaciones"
            )
    for n, (key, label) in enumerate(batch.categorias.items()):
        s.add(Category(id=key, nombre=label, orden=n))
    s.flush()
    for p in batch.productos:
        if p.categoria not in batch.categorias:
            raise ValueError("Categoría desconocida")
        s.add(Product(**p.model_dump(), activo=False))
    s.flush()
    user = SimpleNamespace(admin=actor_id)
    for item in batch.variantes:
        if item.activo or not s.get(Product, item.producto):
            raise ValueError("Revisa el producto y el estado inicial")
        v = Variant(
            **item.model_dump(exclude={"cantidad", "imagenes"}),
            pendiente_conteo=item.cantidad is None,
        )
        s.add(v)
        s.flush()
        for path in item.imagenes:
            s.add(Image(variante=v.id, ruta=path))
        if item.cantidad is not None:
            move(
                s,
                user,
                v,
                item.cantidad,
                "saldo inicial",
                item.costo,
                "Importación inicial del catálogo",
            )
    for r in batch.registros:
        record = LegacyRecord(**r.model_dump(exclude={"lineas"}))
        if bool(r.lineas) != (r.clasificacion == "venta"):
            raise ValueError("Detalle incompleto")
        if r.lineas:
            sale = Sale(canal="Treinta", fecha=r.fecha, total=Decimal(0))
            s.add(sale)
            s.flush()
            record.venta = sale.id
            for line in r.lineas:
                p = s.get(Product, line.producto) if line.producto else None
                v = s.get(Variant, line.variante) if line.variante else None
                if (line.producto and not p) or (
                    line.variante and (not v or not p or v.producto != p.id)
                ):
                    raise ValueError("Vínculo de producto inválido")
                sale.total += line.precio * line.cantidad
                s.add(
                    LegacyLine(
                        **line.model_dump(),
                        venta=sale.id,
                        categoria=p.categoria if p else None,
                    )
                )
        s.add(record)
    audit(s, actor_id, "Carga inicial conciliada de inventario y Treinta")
    s.flush()


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("python -m backend.legacy LOTE_PRIVADO ID_RESPONSABLE")
    from pydantic import ValidationError

    try:
        data = Batch.model_validate_json(Path(sys.argv[1]).read_bytes())
    except ValidationError as e:
        raise SystemExit(
            str(e.errors(include_input=False, include_context=False, include_url=False))
        )
    with Session.begin() as s:
        import_batch(s, data, int(sys.argv[2]))
    print(
        "Carga completada",
        len(data.productos),
        len(data.variantes),
        len(data.registros),
    )
