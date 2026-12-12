import hashlib
from pathlib import Path

import pytest
from PIL import Image

from src import ingesta_imagenes as ingesta


def _crear_imagen(
    ruta: Path,
    formato: str = "PNG",
    dimensiones: tuple[int, int] = (120, 80),
    color: str = "blue",
) -> Path:
    with Image.new("RGB", dimensiones, color) as imagen:
        imagen.save(ruta, format=formato)

    return ruta


@pytest.mark.parametrize(
    "extension, formato",
    [
        (".png", "PNG"),
        (".jpg", "JPEG"),
        (".jpeg", "JPEG"),
    ],
)
def test_imagen_conserva_integridad_y_metadatos(
    tmp_path,
    extension,
    formato,
):
    ruta = _crear_imagen(
        tmp_path / f"recurso{extension}",
        formato=formato,
    )

    contenido_original = ruta.read_bytes()

    recursos = ingesta.cargar_imagenes_seguras([ruta])

    assert len(recursos) == 1

    recurso = recursos[0]

    assert recurso.recurso_id.startswith("img_")
    assert recurso.fuente == ruta.name
    assert recurso.ruta == str(ruta.resolve())
    assert recurso.formato == formato
    assert recurso.ancho_px == 120
    assert recurso.alto_px == 80
    assert recurso.tamano_bytes == len(contenido_original)

    assert recurso.hash_contenido == hashlib.sha256(
        contenido_original
    ).hexdigest()

    assert ruta.read_bytes() == contenido_original


def test_imagen_identidad_estable_y_sin_duplicados(tmp_path):
    ruta = _crear_imagen(tmp_path / "recurso.png")

    primera = ingesta.cargar_imagenes_seguras([ruta, ruta])
    segunda = ingesta.cargar_imagenes_seguras([ruta])

    assert len(primera) == 1
    assert len(segunda) == 1
    assert primera[0] == segunda[0]


def test_imagen_modificada_genera_nueva_identidad(tmp_path):
    ruta = _crear_imagen(tmp_path / "recurso.png")

    anterior = ingesta.cargar_imagenes_seguras([ruta])[0]

    _crear_imagen(ruta, color="red")

    actual = ingesta.cargar_imagenes_seguras([ruta])[0]

    assert anterior.recurso_id != actual.recurso_id
    assert anterior.hash_contenido != actual.hash_contenido


def test_imagenes_identicas_en_rutas_distintas(tmp_path):
    ruta_a = _crear_imagen(tmp_path / "recurso_a.png")
    ruta_b = tmp_path / "recurso_b.png"

    ruta_b.write_bytes(ruta_a.read_bytes())

    recursos = ingesta.cargar_imagenes_seguras(
        [ruta_a, ruta_b]
    )

    assert len(recursos) == 2

    assert (
        recursos[0].hash_contenido
        == recursos[1].hash_contenido
    )

    assert recursos[0].recurso_id != recursos[1].recurso_id


def test_imagen_conserva_orientacion_exif(tmp_path):
    ruta = tmp_path / "orientacion.jpg"

    exif = Image.Exif()
    exif[274] = 6

    with Image.new("RGB", (120, 80), "blue") as imagen:
        imagen.save(ruta, format="JPEG", exif=exif)

    recurso = ingesta.cargar_imagenes_seguras([ruta])[0]

    assert recurso.orientacion_exif == 6
    assert recurso.ancho_px == 120
    assert recurso.alto_px == 80


def test_imagen_rechaza_extension_falsa(tmp_path):
    ruta = _crear_imagen(
        tmp_path / "recurso.jpg",
        formato="PNG",
    )

    with pytest.raises(
        ValueError,
        match="extension no coincide",
    ):
        ingesta.cargar_imagenes_seguras([ruta])


def test_imagen_rechaza_formato_no_admitido(tmp_path):
    ruta = _crear_imagen(
        tmp_path / "recurso.bmp",
        formato="BMP",
    )

    with pytest.raises(
        ValueError,
        match="Formato de imagen no admitido",
    ):
        ingesta.cargar_imagenes_seguras([ruta])


def test_imagen_rechaza_archivo_corrupto(tmp_path):
    ruta = tmp_path / "corrupto.png"

    ruta.write_bytes(b"Contenido invalido")

    with pytest.raises(ValueError, match="Imagen danada"):
        ingesta.cargar_imagenes_seguras([ruta])


def test_imagen_rechaza_archivo_vacio(tmp_path):
    ruta = tmp_path / "vacio.png"
    ruta.write_bytes(b"")

    with pytest.raises(ValueError, match="imagen esta vacia"):
        ingesta.cargar_imagenes_seguras([ruta])


def test_imagen_controla_limite_bytes(tmp_path, monkeypatch):
    ruta = _crear_imagen(tmp_path / "recurso.png")

    monkeypatch.setattr(
        ingesta,
        "MAX_BYTES_IMAGEN",
        ruta.stat().st_size - 1,
    )

    with pytest.raises(ValueError, match="almacenamiento"):
        ingesta.cargar_imagenes_seguras([ruta])


def test_imagen_controla_limite_pixeles(tmp_path, monkeypatch):
    ruta = _crear_imagen(
        tmp_path / "recurso.png",
        dimensiones=(120, 80),
    )

    monkeypatch.setattr(
        ingesta,
        "MAX_PIXELES_IMAGEN",
        1000,
    )

    with pytest.raises(ValueError, match="limite de pixeles"):
        ingesta.cargar_imagenes_seguras([ruta])


def test_imagen_rechaza_multiples_fotogramas(tmp_path):
    ruta = tmp_path / "animacion.png"

    with Image.new("RGB", (120, 80), "blue") as primera:
        with Image.new("RGB", (120, 80), "red") as segunda:
            primera.save(
                ruta,
                format="PNG",
                save_all=True,
                append_images=[segunda],
                duration=100,
                loop=0,
            )

    with pytest.raises(
        ValueError,
        match="multiples fotogramas",
    ):
        ingesta.cargar_imagenes_seguras([ruta])


def test_imagen_rechaza_archivo_inexistente(tmp_path):
    ruta = tmp_path / "inexistente.png"

    with pytest.raises(FileNotFoundError):
        ingesta.cargar_imagenes_seguras([ruta])


def test_imagen_rechaza_directorio(tmp_path):
    ruta = tmp_path / "directorio.png"
    ruta.mkdir()

    with pytest.raises(ValueError, match="no es un archivo"):
        ingesta.cargar_imagenes_seguras([ruta])