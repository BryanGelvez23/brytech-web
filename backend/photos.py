"""Fotografías de catálogo. Almacena únicamente imágenes recodificadas."""

from io import BytesIO
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from PIL import Image, ImageOps
from starlette.concurrency import run_in_threadpool

from .models import db
from .security import audit, session

router = APIRouter()
UPLOAD = Path("assets/uploads")
LIMIT = 8 * 1024 * 1024


def normalize(raw):
    try:
        with Image.open(BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as img:
            if img.width * img.height > 24_000_000 or getattr(
                img, "is_animated", False
            ):
                raise ValueError
            img.draft("RGB", (2000, 2000))
            img.thumbnail((2000, 2000))
            result = ImageOps.exif_transpose(img).convert("RGBA")
            result.info.clear()
            buf = BytesIO()
            result.save(buf, "WEBP", quality=88)
            return buf.getvalue()
    except (
        Image.DecompressionBombError,
        OSError,
        ValueError,
        SyntaxError,
        OverflowError,
    ):
        raise HTTPException(
            422, "Usa JPG, PNG o WebP estático válido de hasta 24 megapíxeles."
        )


@router.post("/api/admin/fotos", status_code=201)
async def upload(request: Request, user=Depends(session), s=Depends(db)):
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > LIMIT:
            raise HTTPException(413, "Máximo 8 MB por foto.")
        raw.extend(chunk)
    content = await run_in_threadpool(normalize, raw)
    UPLOAD.mkdir(parents=True, exist_ok=True)
    path = UPLOAD / (uuid4().hex + ".webp")
    with path.open("xb") as output:
        output.write(content)
    audit(s, user.admin, "Subir foto " + path.name)
    s.commit()
    return {"ruta": path.as_posix()}
