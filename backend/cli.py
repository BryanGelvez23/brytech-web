import getpass
import json
import sys
from pathlib import Path

from .models import Admin, Category, Image, Product, Session, Variant
from .security import hasher


def seed(s):
    from .models import LegacyRecord

    if s.query(LegacyRecord.id).first():
        return
    data = json.loads(Path(__file__).with_name("catalogo.json").read_text())
    for i, c in enumerate(data["categorias"]):
        if not s.get(Category, c["id"]):
            s.add(Category(id=c["id"], nombre=c["nombre"], lema=c["lema"], orden=i))
    s.flush()
    for p in data["productos"]:
        if s.get(Product, p["id"]):
            continue
        variants = p.pop("variantes")
        s.add(Product(**p))
        s.flush()
        for v in variants:
            paths = v.pop("imagenes")
            s.add(Variant(producto=p["id"], **v))
            s.flush()
            for path in paths:
                if not Path(path).is_file():
                    raise ValueError(path)
                s.add(Image(variante=v["id"], ruta=path))


if __name__ == "__main__":
    with Session.begin() as s:
        match sys.argv[1:]:
            case ["invitar"]:
                from .setup import issue

                try:
                    token = issue(s)
                except ValueError as exc:
                    raise SystemExit(str(exc))
                s.commit()
                print("/configurar#" + token)
            case ["seed"]:
                seed(s)
            case ["admin", name]:
                password = getpass.getpass("Contraseña (12 a 256 caracteres): ")
                if not (
                    1 <= len(name) <= 60
                    and 12 <= len(password) <= 256
                    and password == getpass.getpass("Repetir: ")
                ):
                    raise SystemExit("Comprueba nombre y contraseña")
                if s.query(Admin).filter_by(usuario=name).first():
                    raise SystemExit("El usuario ya existe")
                s.add(Admin(usuario=name, password=hasher.hash(password)))
            case _:
                raise SystemExit("python -m backend.cli seed | admin USUARIO | invitar")
