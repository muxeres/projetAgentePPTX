import hashlib
import json
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from PIL import Image

from src.prevencion_prompt_inyection import detectar_inyeccion


FORMATOS_ADMITIDOS = {
    ".png": "PNG",
    ".jpg": "JPEG",
    ".jpeg": "JPEG",
}

MAX_BYTES_IMAGEN = 20 * 1024 * 1024
MAX_PIXELES_IMAGEN = 25_000_000


@dataclass(frozen=True, slots=True)
class RecursoImagen:
    recurso_id: str
    fuente: str
    ruta: str
    formato: str
    ancho_px: int
    alto_px: int
    tamano_bytes: int
    hash_contenido: str
    orientacion_exif: int


def _validar_imagen(ruta: Path) -> RecursoImagen:
    formato_esperado = FORMATOS_ADMITIDOS.get(
        ruta.suffix.lower()
    )

    if formato_esperado is None:
        raise ValueError(
            f"Formato de imagen no admitido: {ruta.suffix}"
        )

    if detectar_inyeccion(ruta.name):
        raise ValueError(
            "Nombre de imagen bloqueado por seguridad."
        )

    with ruta.open("rb") as archivo:
        contenido = archivo.read(MAX_BYTES_IMAGEN + 1)

    if not contenido:
        raise ValueError("La imagen esta vacia.")

    if len(contenido) > MAX_BYTES_IMAGEN:
        raise ValueError(
            "La imagen supera el limite de almacenamiento."
        )

    try:
        with Image.open(
            BytesIO(contenido),
            formats=["PNG", "JPEG"],
        ) as imagen:

            formato = imagen.format
            ancho, alto = imagen.size

            if formato != formato_esperado:
                raise ValueError(
                    "La extension no coincide con "
                    "el formato real de la imagen."
                )

            if ancho <= 0 or alto <= 0:
                raise ValueError(
                    "Dimensiones de imagen invalidas."
                )

            if ancho * alto > MAX_PIXELES_IMAGEN:
                raise ValueError(
                    "La imagen supera el limite de pixeles."
                )

            if getattr(imagen, "n_frames", 1) != 1:
                raise ValueError(
                    "No se admiten imagenes animadas "
                    "o con multiples fotogramas."
                )

            imagen.verify()

        with Image.open(
            BytesIO(contenido),
            formats=["PNG", "JPEG"],
        ) as imagen:

            imagen.load()
            orientacion = imagen.getexif().get(274, 1)

            if orientacion not in range(1, 9):
                orientacion = 1

    except (
        OSError,
        SyntaxError,
        EOFError,
        Image.DecompressionBombError,
    ) as exc:
        raise ValueError(
            "Imagen danada, invalida o insegura."
        ) from exc

    hash_contenido = hashlib.sha256(
        contenido
    ).hexdigest()

    identidad = json.dumps(
        [str(ruta), hash_contenido],
        ensure_ascii=False,
        separators=(",", ":"),
    )

    recurso_id = "img_" + hashlib.sha256(
        identidad.encode("utf-8")
    ).hexdigest()

    return RecursoImagen(
        recurso_id=recurso_id,
        fuente=ruta.name,
        ruta=str(ruta),
        formato=formato_esperado,
        ancho_px=ancho,
        alto_px=alto,
        tamano_bytes=len(contenido),
        hash_contenido=hash_contenido,
        orientacion_exif=orientacion,
    )


def cargar_imagenes_seguras(
    rutas: list[str | Path],
) -> list[RecursoImagen]:
    recursos: list[RecursoImagen] = []
    rutas_vistas: set[Path] = set()

    for ruta_raw in rutas:
        ruta = Path(ruta_raw).resolve()

        if not ruta.exists():
            raise FileNotFoundError(
                f"Imagen no encontrada: {ruta}"
            )

        if not ruta.is_file():
            raise ValueError(
                f"El recurso no es un archivo: {ruta}"
            )

        if ruta in rutas_vistas:
            continue

        recurso = _validar_imagen(ruta)

        recursos.append(recurso)
        rutas_vistas.add(ruta)

    return recursos
