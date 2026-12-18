import csv
import io
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from sqlalchemy import select

from .models import Category, Image, Product, Variant, db
from .security import audit, session

router = APIRouter(prefix="/api/admin", dependencies=[Depends(session)])
Slug = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$")]
Name = Annotated[str, Field(min_length=1, max_length=160)]
Amount = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CategoryData(Input):
    id: Slug
    nombre: Name
    lema: str = Field(default="", max_length=160)


class ProductData(Input):
    id: Slug
    categoria: Slug
    nombre: Name
    descripcion: str = Field(max_length=3000, default="")
    activo: bool = False
    destacado: bool = False


class VariantData(Input):
    id: Slug
    producto: Slug
    color: Name
    hex: str = Field(pattern="^#[0-9A-Fa-f]{6}$", default="#17191c")
    sku: str = Field(min_length=1, max_length=64)
    precio: Amount
    descuento: Amount = Decimal(0)
    tipo: Literal["fijo", "porcentaje"] = "fijo"
    umbral: int = Field(ge=0, le=1000000, default=0)
    activo: bool = False
    imagenes: list[str] = Field(max_length=15)

    @model_validator(mode="after")
    def check(self):
        if self.activo and not self.imagenes:
            raise ValueError("La variante activa necesita foto")
        if (self.precio or self.activo or self.descuento) and (
            self.descuento >= (100 if self.tipo == "porcentaje" else self.precio)
            or self.precio <= 0
        ):
            raise ValueError("Revisa precio y descuento")
        for path in self.imagenes:
            file = Path(path)
            if (
                len(path) > 512
                or not path.startswith("assets/")
                or ".." in file.parts
                or not file.resolve().is_relative_to(Path("assets").resolve())
                or file.suffix.lower()
                not in {".jpg", ".jpeg", ".png", ".webp", ".avif"}
                or not file.is_file()
            ):
                raise ValueError("Imagen local inexistente o inválida")
        return self


def rows(s, model):
    return s.scalars(select(model).order_by(model.id)).all()


def catalog(s, private=False):
    cats = s.scalars(select(Category).order_by(Category.orden, Category.id)).all()
    images = {}
    for i in rows(s, Image):
        images.setdefault(i.variante, []).append(i.ruta)
    variants = {}
    for v in rows(s, Variant):
        if not private and (not v.activo or v.pendiente_conteo):
            continue
        data = dict(
            id=v.id,
            color=v.color,
            hex=v.hex,
            imagenes=images.get(v.id, []),
            precio=str(v.neto),
            disponible=v.stock > 0,
        )
        if private:
            data.update(
                producto=v.producto,
                stock=None if v.pendiente_conteo else v.stock,
                pendiente_conteo=v.pendiente_conteo,
                costo=v.costo,
                umbral=v.umbral,
                sku=v.sku,
                activo=v.activo,
                precio=v.precio,
                descuento=v.descuento,
                tipo=v.tipo,
                neto=v.neto,
            )
        variants.setdefault(v.producto, []).append(data)
    products = []
    for p in rows(s, Product):
        vs = variants.get(p.id, [])
        if not private and (not p.activo or not vs):
            continue
        vs.sort(key=lambda v: (not v["disponible"], v["precio"]))
        data = dict(
            id=p.id,
            categoria=p.categoria,
            nombre=p.nombre,
            descripcion=p.descripcion,
            destacado=p.destacado,
            variantes=vs,
            caracteristicas=p.caracteristicas,
            precio=vs[0]["precio"] if vs else None,
        )
        if private:
            data["activo"] = p.activo
        products.append(data)
    return {
        "categorias": [dict(id=c.id, nombre=c.nombre, lema=c.lema) for c in cats],
        "productos": products,
    }


def save(s, user, data, create_only=False):
    model = {CategoryData: Category, ProductData: Product, VariantData: Variant}[
        type(data)
    ]
    obj = s.get(model, data.id, with_for_update=True)
    if obj and create_only:
        raise HTTPException(409, "Ya existe la variante " + data.id)
    if isinstance(data, ProductData) and not s.get(Category, data.categoria):
        raise HTTPException(422, "Categoría inexistente")
    if isinstance(data, VariantData):
        if not s.get(Product, data.producto) or (obj and obj.producto != data.producto):
            raise HTTPException(
                422, "Producto inválido. No se puede trasladar una variante"
            )
        if obj and obj.pendiente_conteo and data.activo:
            raise HTTPException(
                409, "Completa el conteo inicial antes de activar la variante"
            )
        if obj:
            s.query(Image).filter_by(variante=data.id).delete()
    if not obj:
        obj = model()
        s.add(obj)
    for k, v in data.model_dump(exclude={"imagenes"}).items():
        setattr(obj, k, v)
    s.flush()
    if isinstance(data, VariantData):
        if obj.activo and obj.neto <= 0:
            raise HTTPException(422, "Precio neto inválido")
        for path in data.imagenes:
            s.add(Image(variante=data.id, ruta=path))
    audit(s, user.admin, "Guardar " + model.__tablename__ + " " + data.id)


@router.put("/catalogo")
def edit(
    data: VariantData | ProductData | CategoryData, user=Depends(session), s=Depends(db)
):
    save(s, user, data)
    s.commit()
    return {"ok": True}


class Import(Input):
    csv: str = Field(max_length=500000)


@router.post("/importar")
def load(data: Import, user=Depends(session), s=Depends(db)):
    count = 0
    n = 1
    try:
        for n, row in enumerate(
            csv.DictReader(io.StringIO(data.csv.lstrip("\ufeff"))), 2
        ):
            row["imagenes"] = row.pop("imagen").split("|")
            save(s, user, VariantData(**row), True)
            count += 1
    except (
        ValueError,
        TypeError,
        ValidationError,
        KeyError,
        AttributeError,
        csv.Error,
    ):
        raise HTTPException(422, f"Revisa las columnas y los datos de la fila {n}")
    if not count:
        raise HTTPException(422, "CSV vacío")
    s.commit()
    return {"importadas": count}


@router.get("/catalogo")
def private_catalog(user=Depends(session), s=Depends(db)):
    from .models import LegacyRecord

    return dict(
        **catalog(s, True),
        csrf=user.csrf,
        historico=s.scalar(select(LegacyRecord.id).limit(1)) is not None,
    )
