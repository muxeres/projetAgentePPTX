import hashlib
import json
from pathlib import Path
from langchain_core.documents import Document
from openpyxl import load_workbook
from src.prevencion_prompt_inyection import detectar_inyeccion
import re
from contextlib import ExitStack
from decimal import Decimal
from openpyxl.utils import get_column_letter
import pdfplumber
from pdfplumber.utils.exceptions import PdfminerException

def _hash_texto(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:12]

def _leer_texto_plano(ruta: Path) -> list[tuple[str, str]]:
    contenido = ruta.read_text(encoding="utf-8-sig")

    bloques: list[tuple[str, str]] = []
    lineas: list[str] = []
    inicio = 0

    for numero, linea in enumerate(
        contenido.split("\n"), start=1
    ):
        if linea.strip():
            if not lineas:
                inicio = numero

            lineas.append(linea)

        elif lineas:
            bloques.append(
                (
                    f"lineas:{inicio}-{numero - 1}",
                    "\n".join(lineas),
                )
            )

            lineas = []

    if lineas:
        fin = inicio + len(lineas) - 1

        bloques.append(
            (
                f"lineas:{inicio}-{fin}",
                "\n".join(lineas),
            )
        )

    return bloques

def _leer_markdown(ruta: Path) -> list[tuple[str, str]]:
    contenido = ruta.read_text(encoding="utf-8-sig")
    lineas = contenido.splitlines()

    resultados: list[tuple[str, str]] = []
    encabezados: list[tuple[int, int, str]] = []

    inicio = 0
    cerca: tuple[str, int] | None = None

    def guardar_bloque(fin: int) -> None:
        texto = "\n".join(lineas[inicio:fin])

        if not texto.strip():
            return

        localizador = f"lineas:{inicio + 1}-{fin}"

        padres = encabezados[:-1]

        if padres:
            localizador += "|encabezados:" + ",".join(
                str(numero)
                for _, numero, _ in padres
            )

            contexto = "\n".join(
                f"Linea {numero}: {titulo}"
                for _, numero, titulo in padres
            )

            texto = (
                f"Contexto de encabezados anteriores:\n"
                f"{contexto}\n\n"
                f"Contenido de la seccion:\n{texto}"
            )

        resultados.append((localizador, texto))

    for indice, linea in enumerate(lineas):
        delimitador = re.match(
            r"^ {0,3}(`{3,}|~{3,})(.*)$",
            linea,
        )

        if cerca is not None:
            if delimitador:
                marca, resto = delimitador.groups()

                if (
                    marca[0] == cerca[0]
                    and len(marca) >= cerca[1]
                    and not resto.strip()
                ):
                    cerca = None

            continue

        if delimitador:
            marca, resto = delimitador.groups()

            if marca[0] != "`" or "`" not in resto:
                cerca = (marca[0], len(marca))
                continue

        encabezado = re.match(
            r"^ {0,3}(#{1,6})(?:[ \t]+|$)",
            linea,
        )

        if encabezado is None:
            continue

        guardar_bloque(indice)

        nivel = len(encabezado.group(1))

        while encabezados and encabezados[-1][0] >= nivel:
            encabezados.pop()

        encabezados.append(
            (nivel, indice + 1, linea)
        )

        inicio = indice

    guardar_bloque(len(lineas))

    return resultados

def _leer_excel(ruta: Path) -> list[tuple[str, str]]:
    resultados: list[tuple[str, str]] = []

    with ExitStack() as stack:
        wb = load_workbook(
            filename=str(ruta),
            data_only=True,
            read_only=True,
            keep_links=False,
        )
        stack.callback(wb.close)

        wb_formulas = load_workbook(
            filename=str(ruta),
            data_only=False,
            read_only=True,
            keep_links=False,
        )
        stack.callback(wb_formulas.close)

        for nombre_hoja in wb.sheetnames:
            ws = wb[nombre_hoja]
            ws_formulas = wb_formulas[nombre_hoja]

            referencias_columnas: dict[int, str] = {}
            referencia_evaluada = False
            fila_referencia = None

            filas = zip(
                ws.iter_rows(),
                ws_formulas.iter_rows(),
                strict=True,
            )

            for idx_fila, (fila, fila_formulas) in enumerate(
                filas, start=1
            ):
                celdas = []

                for idx_col, (celda, celda_formula) in enumerate(
                    zip(fila, fila_formulas, strict=True),
                    start=1,
                ):
                    valor = celda.value
                    es_formula = celda_formula.data_type == "f"

                    if not es_formula and (
                        valor is None
                        or (
                            isinstance(valor, str)
                            and not valor.strip()
                        )
                    ):
                        continue

                    celdas.append(
                        (idx_col, celda, celda_formula)
                    )

                if not celdas:
                    continue

                if not referencia_evaluada and len(celdas) >= 2:
                    referencia_evaluada = True

                    if all(
                        isinstance(celda.value, str)
                        and original.data_type not in {"f", "e"}
                        for _, celda, original in celdas
                    ):
                        nombres = [
                            celda.value.strip()
                            for _, celda, _ in celdas
                        ]

                        if len(set(n.casefold() for n in nombres)) == len(nombres):
                            referencias_columnas = {
                                idx: celda.value.strip()
                                for idx, celda, _ in celdas
                            }
                            fila_referencia = idx_fila

                pares: list[str] = []

                for idx_col, celda, celda_formula in celdas:
                    columna = get_column_letter(idx_col)
                    coordenada = f"{columna}{idx_fila}"

                    valor = celda.value
                    formato = getattr(
                        celda_formula,
                        "number_format",
                        None,
                    )

                    partes = [f"Celda {coordenada}"]

                    referencia = referencias_columnas.get(idx_col)

                    if referencia and idx_fila != fila_referencia:
                        partes.append(
                            f"Referencia inicial no confirmada: {referencia}"
                        )

                    if celda_formula.data_type == "f":
                        partes.append("Origen: formula")

                    if valor is None:
                        partes.append(
                            "Resultado de formula no disponible"
                        )

                    elif celda.data_type == "e":
                        partes.append(f"Error de Excel: {valor}")

                    else:
                        partes.append(f"Valor: {valor}")

                        if (
                            isinstance(valor, (int, float))
                            and not isinstance(valor, bool)
                            and formato
                            and re.fullmatch(
                                r"0(?:\.0+)?%", formato
                            )
                        ):
                            porcentaje = Decimal(str(valor)) * 100

                            partes.append(
                                f"Equivalencia porcentual: {porcentaje:f}%"
                            )

                    if formato and formato != "General":
                        partes.append(
                            f"Formato Excel: {formato}"
                        )

                    pares.append(" | ".join(partes))

                resultados.append(
                    (
                        f"hoja:{nombre_hoja}|fila:{idx_fila}",
                        "\n".join(pares),
                    )
                )

    return resultados

def _leer_pdf(ruta: Path) -> list[tuple[str, str]]:
    resultados: list[tuple[str, str]] = []
    paginas_sin_texto: list[int] = []

    try:
        with ruta.open("rb") as archivo:
            with pdfplumber.open(archivo) as pdf:

                for pagina in pdf.pages:
                    numero = pagina.page_number

                    try:
                        texto = pagina.extract_text() or ""

                        if not texto.strip():
                            paginas_sin_texto.append(numero)
                            continue

                        resultados.append(
                            (
                                f"pagina:{numero}|texto",
                                texto,
                            )
                        )

                        tablas = sorted(
                            pagina.find_tables(),
                            key=lambda tabla: (
                                tabla.bbox[1],
                                tabla.bbox[0],
                            ),
                        )

                        for idx_tabla, tabla in enumerate(
                            tablas, start=1
                        ):
                            filas = tabla.extract()

                            tiene_contenido = any(
                                celda is not None
                                and celda.strip()
                                for fila in filas
                                for celda in fila
                            )

                            if not tiene_contenido:
                                continue

                            texto_tabla = "\n".join(
                                f"Fila {idx_fila}: "
                                f"{json.dumps(fila, ensure_ascii=False)}"
                                for idx_fila, fila in enumerate(
                                    filas, start=1
                                )
                            )

                            resultados.append(
                                (
                                    f"pagina:{numero}|tabla:{idx_tabla}",
                                    texto_tabla,
                                )
                            )

                    finally:
                        pagina.close()

    except PdfminerException as exc:
        raise ValueError(
            f"No se pudo procesar el PDF '{ruta.name}'. "
            "El documento puede estar dañado, protegido "
            "o tener una estructura incompatible."
        ) from exc

    if paginas_sin_texto:
        numeros = ", ".join(
            str(numero)
            for numero in paginas_sin_texto
        )

        raise ValueError(
            f"El PDF '{ruta.name}' contiene paginas "
            f"sin texto extraible: {numeros}. "
            "Requiere OCR o revision visual."
        )

    if not resultados:
        raise ValueError(
            f"El PDF '{ruta.name}' no contiene "
            "evidencias textuales extraibles."
        )

    return resultados


def cargar_fuentes_seguras(
    rutas: list[str | Path],
) -> tuple[list[Document], list[dict]]:
    """Carga evidencias documentales con identidad y procedencia verificables."""
    documentos_seguros: list[Document] = []
    descartados: list[dict] = []
    rutas_vistas: set[Path] = set()

    for ruta_raw in rutas:
        ruta = Path(ruta_raw).resolve()

        if not ruta.exists():
            raise FileNotFoundError(
                f"Fuente no encontrada: {ruta}"
            )

        if not ruta.is_file():
            raise ValueError(
                f"La fuente no es un archivo: {ruta}"
            )

        if ruta in rutas_vistas:
            continue

        rutas_vistas.add(ruta)

        fuente_id = hashlib.sha256(
            str(ruta).encode("utf-8")
        ).hexdigest()

        ext = ruta.suffix.lower()

        if ext == ".txt":
            bloques = _leer_texto_plano(ruta)

        elif ext == ".md":
            bloques = _leer_markdown(ruta)

        elif ext == ".xlsx":
            bloques = _leer_excel(ruta)

        elif ext == ".pdf":
            bloques = _leer_pdf(ruta)

        else:
            raise ValueError(
                f"Formato no soportado para ingesta: {ext}"
            )
        for localizador, texto in bloques:
            if not texto.strip():
                continue

            contenido_validacion = "\n".join(
                (ruta.name, localizador, texto)
            )

            patrones = detectar_inyeccion(
                contenido_validacion
            )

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

            identidad = json.dumps(
                [fuente_id, localizador, texto],
                ensure_ascii=False,
                separators=(",", ":"),
            )

            evidencia_id = "ev_" + hashlib.sha256(
                identidad.encode("utf-8")
            ).hexdigest()

            documentos_seguros.append(
                Document(
                    page_content=texto,
                    metadata={
                        "evidencia_id": evidencia_id,
                        "fuente_id": fuente_id,
                        "fuente": ruta.name,
                        "localizador": localizador,
                        "hash_contenido": h,
                    },
                )
            )

    return documentos_seguros, descartados