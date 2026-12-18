import os
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    create_engine,
)
from sqlalchemy.orm import declarative_base, sessionmaker

Base = declarative_base()
url = os.environ["DATABASE_URL"]
production = os.getenv("APP_ENV", "production") != "development"
if production and not url.startswith("mysql+pymysql://"):
    raise RuntimeError("Producción requiere MySQL")
engine = create_engine(
    url,
    pool_pre_ping=True,
    hide_parameters=True,
    **({"isolation_level": "READ COMMITTED"} if url.startswith("mysql") else {}),
)
Session = sessionmaker(engine, expire_on_commit=False)


def db():
    with Session() as session:
        yield session


def now():
    return datetime.now(ZoneInfo("America/Bogota")).replace(tzinfo=None)


def money(n):
    return Decimal(n).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def pk():
    return Column(Integer, primary_key=True)


def key():
    return Column(String(64), primary_key=True)


def ref(name):
    return Column(ForeignKey(name + ".id"), nullable=False, index=True)


def value():
    return Column(Numeric(20, 2), nullable=False, default=0)


def date_column():
    return Column(DateTime, default=now, nullable=False, index=True)


def label():
    return Column(String(160), nullable=False)


class Admin(Base):
    __tablename__ = "admins"
    id = pk()
    usuario = Column(String(60), unique=True, nullable=False)
    password = label()
    es_admin = Column(Boolean, nullable=False, default=True, server_default="1")


class Setup(Base):
    __tablename__ = "configuracion_inicial"
    id = pk()
    huella = Column(String(64), nullable=False)
    expira = Column(DateTime, nullable=False)
    usado = Column(Boolean, nullable=False, default=False)


class Login(Base):
    __tablename__ = "sesiones"
    id = key()
    admin = ref("admins")
    csrf = label()
    expira = date_column()


class Failure(Base):
    __tablename__ = "fallos"
    id = pk()
    ip = label()
    fecha = date_column()


class Audit(Base):
    __tablename__ = "auditoria"
    id = pk()
    admin = ref("admins")
    accion = Column(Text, nullable=False)
    fecha = date_column()


class Category(Base):
    __tablename__ = "categorias"
    id = key()
    nombre = label()
    lema = Column(String(160), default="")
    orden = Column(Integer, default=99)


class Product(Base):
    __tablename__ = "productos"
    id = key()
    categoria = ref("categorias")
    nombre = label()
    descripcion = Column(Text, default="")
    caracteristicas = Column(JSON, default=list)
    activo = Column(Boolean, default=False, nullable=False)
    destacado = Column(Boolean, default=False)


class Variant(Base):
    __tablename__ = "variantes"
    __table_args__ = (CheckConstraint("stock >= 0 AND costo >= 0 AND precio >= 0"),)
    id = key()
    producto = ref("productos")
    color = label()
    hex = Column(String(7), default="#17191c")
    sku = Column(String(64), unique=True)
    activo = Column(Boolean, default=False, nullable=False)
    precio = value()
    descuento = value()
    tipo = Column(String(12), default="fijo")
    costo = Column(Numeric(20, 6), default=0, nullable=False)
    stock = Column(Integer, default=0, nullable=False)
    pendiente_conteo = Column(
        Boolean, nullable=False, default=False, server_default="0"
    )
    umbral = Column(Integer, default=0, nullable=False)

    @property
    def neto(self):
        return money(
            self.precio
            - (
                self.descuento
                if self.tipo == "fijo"
                else self.precio * self.descuento / 100
            )
        )


class Image(Base):
    __tablename__ = "imagenes"
    id = pk()
    variante = ref("variantes")
    ruta = Column(String(512), nullable=False)


class Order(Base):
    __tablename__ = "pedidos"
    id = pk()
    clave = Column(String(64), unique=True, nullable=False)
    huella = label()
    fecha = date_column()
    estado = Column(String(16), default="pendiente", nullable=False)
    nombre = label()
    telefono = label()
    ciudad = label()
    entrega = label()
    direccion = Column(Text)
    observaciones = Column(Text)
    total = value()

    @property
    def ticket(self):
        return f"BRY-{self.id:06d}"


class OrderLine(Base):
    __tablename__ = "detalle_pedidos"
    id = pk()
    pedido = ref("pedidos")
    variante = ref("variantes")
    nombre = Column(String(340), nullable=False)
    cantidad = Column(Integer, nullable=False)
    precio = value()


class Sale(Base):
    __tablename__ = "ventas"
    id = pk()
    pedido = Column(ForeignKey("pedidos.id"), unique=True)
    fecha = date_column()
    canal = label()
    total = value()


class SaleLine(Base):
    __tablename__ = "detalle_ventas"
    id = pk()
    venta = ref("ventas")
    variante = ref("variantes")
    producto = ref("productos")
    categoria = ref("categorias")
    nombre = Column(String(340), nullable=False)
    cantidad = Column(Integer, nullable=False)
    precio = value()
    descuento = value()
    costo = Column(Numeric(20, 6), nullable=False)


class Purchase(Base):
    __tablename__ = "compras"
    id = pk()
    fecha = date_column()
    total = value()


class PurchaseLine(Base):
    __tablename__ = "detalle_compras"
    id = pk()
    compra = ref("compras")
    variante = ref("variantes")
    cantidad = Column(Integer, nullable=False)
    costo = value()


class Movement(Base):
    __tablename__ = "movimientos"
    id = pk()
    fecha = date_column()
    variante = ref("variantes")
    tipo = label()
    cantidad = Column(Integer, nullable=False)
    costo = Column(Numeric(20, 6), nullable=False)
    saldo = Column(Integer, nullable=False)
    motivo = Column(String(256), nullable=False)
    admin = ref("admins")
    compra = Column(ForeignKey("compras.id"))
    venta = Column(ForeignKey("ventas.id"))


class Expense(Base):
    __tablename__ = "gastos"
    id = pk()
    fecha = date_column()
    categoria = label()
    concepto = label()
    total = value()


class LegacyRecord(Base):
    """Conserva el importe original de Treinta para conciliarlo con el detalle."""

    __tablename__ = "treinta"
    id = key()
    fecha = date_column()
    pago = label()
    concepto = label()
    valor = value()
    venta = Column(ForeignKey("ventas.id"), unique=True)
    clasificacion = Column(String(32), nullable=False)


class LegacyLine(Base):
    """El histórico no permite deducir una variante a partir del modelo."""

    __tablename__ = "detalle_treinta"
    id = pk()
    venta = ref("ventas")
    nombre = label()
    producto = Column(ForeignKey("productos.id"))
    variante = Column(ForeignKey("variantes.id"))
    categoria = Column(ForeignKey("categorias.id"))
    cantidad = Column(Integer, nullable=False)
    precio = value()
    descuento = value()
    costo = value()
    costo_original = value()
