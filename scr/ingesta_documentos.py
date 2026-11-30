import hashlib
from pathlib import Path

from langchain_core.documents import Document
from openpyxl import load_workbook

from src.prevencion_prompt_inyection import detectar_inyeccion


def _hash_texto(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:12]


def _leer_texto_plano(ruta: Path) -> list[tuple[str, str]]:
    contenido = ruta.read_text(encoding="utf-8")
    bloques = [b.strip() for b in contenido.split("\n\n") if b.strip()]
    return [(f"bloque_{i}", bloque) for i, bloque in enumerate(bloques, start=1)]


def _leer_excel(ruta: Path) -> list[tuple[str, str]]:
    wb = load_workbook(filename=str(ruta), data_only=True, read_only=True)
    resultados: list[tuple[str, str]] = []
    try:
        for nombre_hoja in wb.sheetnames:
            ws = wb[nombre_hoja]
            filas = list(ws.iter_rows(values_only=True))
            if not filas:
                continue
            encabezados = [str(c).strip() if c is not None else f"col_{i}" for i, c in enumerate(filas[0], start=1)]
            for idx_fila, fila in enumerate(filas[1:], start=2):
                pares = [
                    f"{encabezados[i]}: {str(val).strip()}"
                    for i, val in enumerate(fila)
                    if i < len(encabezados) and val is not None and str(val).strip()
                ]
                if pares:
                    resultados.append((f"hoja:{nombre_hoja}|fila:{idx_fila}", " | ".join(pares)))
    finally:
        wb.close()
    return resultados


def cargar_fuentes_seguras(rutas: list[str | Path]) -> tuple[list[Document], list[dict]]:
    """
    Carga archivos .txt, .md y .xlsx como Document con localizadores verificables.
    Descarta bloques que disparen patrones de prompt injection.
    """
    documentos_seguros: list[Document] = []
    descartados: list[dict] = []

    for ruta_raw in rutas:
        ruta = Path(ruta_raw)
        if not ruta.exists():
            raise FileNotFoundError(f"Fuente no encontrada: {ruta}")

        ext = ruta.suffix.lower()
        if ext in {".txt", ".md"}:
            bloques = _leer_texto_plano(ruta)
        elif ext == ".xlsx":
            bloques = _leer_excel(ruta)
        else:
            raise ValueError(f"Formato no soportado para ingesta: {ext}")

        for localizador, texto in bloques:
            patrones = detectar_inyeccion(texto)
            if patrones:
                descartados.append(
                    {
                        "fuente": ruta.name,
                        "localizador": localizador,
                        "patrones_detectados": patrones,
                    }
                )
                continue

            h = _hash_texto(texto)
            documentos_seguros.append(
                Document(
                    page_content=texto,
                    metadata={
                        "evidencia_id": f"{ruta.stem}_{h}",
                        "fuente": ruta.name,
                        "localizador": localizador,
                        "hash_contenido": h,
                    },
                )
            )

    return documentos_seguros, descartados