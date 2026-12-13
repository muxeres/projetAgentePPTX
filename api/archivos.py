from dataclasses import dataclass
from pathlib import Path
import re
import shutil
import unicodedata
import uuid
from zipfile import BadZipFile, ZipFile

from fastapi import HTTPException, UploadFile

from src.config import OUTPUT_DIR


RAIZ_TRABAJOS = OUTPUT_DIR / "trabajos_api"

EXTENSIONES_FUENTES = {
    ".txt", ".md", ".xlsx", ".pdf",
    ".csv", ".json", ".docx", ".pptx",
}

MAX_FUENTES = 10
MAX_BYTES_ARCHIVO = 20 * 1024 * 1024
MAX_BYTES_TRABAJO = 80 * 1024 * 1024
MAX_BYTES_DESCOMPRIMIDOS = 200 * 1024 * 1024
MAX_ENTRADAS_ZIP = 5000
TAMANO_BLOQUE = 1024 * 1024

PARTES_OFFICE = {
    ".pptx": "ppt/presentation.xml",
    ".docx": "word/document.xml",
    ".xlsx": "xl/workbook.xml",
}

NOMBRES_RESERVADOS = {"CON", "PRN", "AUX", "NUL"} | {
    f"{prefijo}{numero}"
    for prefijo in ("COM", "LPT")
    for numero in "123456789\u00b9\u00b2\u00b3"
}


@dataclass(frozen=True)
class TrabajoArchivos:
    id_trabajo: str
    plantilla: Path
    fuentes: tuple[Path, ...]
    salida: Path


def _nombre_seguro(
    nombre: str | None,
    extensiones: set[str],
) -> str:
    if (
        not nombre
        or len(nombre) > 150
        or nombre != nombre.strip()
        or nombre.endswith(".")
        or any(
            c in '<>:"/\\|?*'
            or unicodedata.category(c).startswith("C")
            for c in nombre
        )
        or nombre.split(".", 1)[0].rstrip().upper()
        in NOMBRES_RESERVADOS
    ):
        raise HTTPException(
            400, "Nombre de archivo invalido."
        )

    if Path(nombre).suffix.lower() not in extensiones:
        raise HTTPException(
            415, "Formato de archivo no permitido."
        )

    return nombre


def _validar_contenedor(ruta: Path) -> None:
    extension = ruta.suffix.lower()

    if extension == ".pdf":
        with ruta.open("rb") as archivo:
            if archivo.read(5) != b"%PDF-":
                raise HTTPException(
                    422, "Cabecera PDF invalida."
                )

    elif extension in PARTES_OFFICE:
        try:
            with ZipFile(ruta) as paquete:
                entradas = paquete.infolist()
                nombres = {
                    entrada.filename
                    for entrada in entradas
                }

                if (
                    len(entradas) > MAX_ENTRADAS_ZIP
                    or sum(e.file_size for e in entradas)
                    > MAX_BYTES_DESCOMPRIMIDOS
                ):
                    raise HTTPException(
                        413, "Documento Office demasiado grande."
                    )

                if (
                    len(nombres) != len(entradas)
                    or "[Content_Types].xml" not in nombres
                    or PARTES_OFFICE[extension] not in nombres
                    or any(e.flag_bits & 1 for e in entradas)
                    or any(
                        n.lower().endswith("vbaproject.bin")
                        for n in nombres
                    )
                ):
                    raise HTTPException(
                        422, "Contenedor Office no permitido."
                    )

        except BadZipFile as exc:
            raise HTTPException(
                422, "Documento Office invalido."
            ) from exc


def _guardar_archivo(
    archivo: UploadFile,
    destino: Path,
    restante: int,
) -> int:
    limite = min(MAX_BYTES_ARCHIVO, restante)
    total = 0

    archivo.file.seek(0)

    with destino.open("xb") as salida:
        while bloque := archivo.file.read(TAMANO_BLOQUE):
            total += len(bloque)

            if total > limite:
                raise HTTPException(
                    413, "Limite de carga excedido."
                )

            salida.write(bloque)

    if total == 0:
        raise HTTPException(422, "Archivo vacio.")

    _validar_contenedor(destino)

    return total


def obtener_trabajo(
    id_trabajo: str,
    raiz: Path | None = None,
) -> TrabajoArchivos:
    if not re.fullmatch(r"[0-9a-f]{32}", id_trabajo):
        raise HTTPException(404, "Trabajo no encontrado.")

    base = (
        raiz if raiz is not None else RAIZ_TRABAJOS
    ).resolve()

    directorio = base / id_trabajo
    plantilla = directorio / "plantilla.pptx"
    carpeta_fuentes = directorio / "fuentes"
    salida = directorio / "salida" / "presentacion.pptx"

    if (
        directorio.resolve() != directorio
        or not plantilla.is_file()
        or plantilla.resolve() != plantilla
        or not carpeta_fuentes.is_dir()
        or carpeta_fuentes.resolve() != carpeta_fuentes
        or not salida.parent.is_dir()
        or salida.resolve() != salida
    ):
        raise HTTPException(404, "Trabajo no encontrado.")

    fuentes = []

    for carpeta in sorted(carpeta_fuentes.iterdir()):
        if (
            not carpeta.is_dir()
            or carpeta.resolve() != carpeta
        ):
            raise HTTPException(409, "Trabajo incompleto.")

        archivos = list(carpeta.iterdir())

        if (
            len(archivos) != 1
            or not archivos[0].is_file()
            or archivos[0].resolve() != archivos[0]
        ):
            raise HTTPException(409, "Trabajo incompleto.")

        fuentes.append(archivos[0])

    if not 1 <= len(fuentes) <= MAX_FUENTES:
        raise HTTPException(409, "Trabajo incompleto.")

    return TrabajoArchivos(
        id_trabajo,
        plantilla,
        tuple(fuentes),
        salida,
    )


def crear_trabajo(
    plantilla: UploadFile,
    fuentes: list[UploadFile],
    raiz: Path | None = None,
) -> TrabajoArchivos:
    if not 1 <= len(fuentes) <= MAX_FUENTES:
        raise HTTPException(
            400,
            f"Debe cargar entre 1 y {MAX_FUENTES} fuentes.",
        )

    _nombre_seguro(plantilla.filename, {".pptx"})

    nombres = [
        _nombre_seguro(f.filename, EXTENSIONES_FUENTES)
        for f in fuentes
    ]

    base = (
        raiz if raiz is not None else RAIZ_TRABAJOS
    ).resolve()

    base.mkdir(parents=True, exist_ok=True)

    id_trabajo = uuid.uuid4().hex
    temporal = base / f".{id_trabajo}.tmp"

    temporal.mkdir()

    try:
        (temporal / "fuentes").mkdir()
        (temporal / "salida").mkdir()

        total = _guardar_archivo(
            plantilla,
            temporal / "plantilla.pptx",
            MAX_BYTES_TRABAJO,
        )

        for indice, (fuente, nombre) in enumerate(
            zip(fuentes, nombres, strict=True), 1
        ):
            carpeta = (
                temporal / "fuentes" / f"{indice:03d}"
            )

            carpeta.mkdir()

            total += _guardar_archivo(
                fuente,
                carpeta / nombre,
                MAX_BYTES_TRABAJO - total,
            )

        temporal.rename(base / id_trabajo)

    except Exception:
        shutil.rmtree(temporal, ignore_errors=True)
        raise

    return obtener_trabajo(id_trabajo, raiz=base)