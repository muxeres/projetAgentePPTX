import hashlib
import json
from pathlib import Path
from langchain_core.documents import Document
from openpyxl import load_workbook
from src.prevencion_prompt_inyection import detectar_inyeccion
import csv
import json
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

def _formatear_fila(
    fila: list[str],
    primera: list[str] | None = None,
) -> str:
    actual = json.dumps(
        fila,
        ensure_ascii=False,
        separators=(",", ":"),
    )

    if primera is None:
        return f"Fila: {actual}"

    referencia = json.dumps(
        primera,
        ensure_ascii=False,
        separators=(",", ":"),
    )

    return f"Primera fila: {referencia}\nFila: {actual}"


def _leer_csv(ruta: Path) -> list[tuple[str, str]]:
    with ruta.open(
        "r", encoding="utf-8-sig", newline=""
    ) as archivo:

        def leer_filas(delimitador):
            archivo.seek(0)

            lector = csv.reader(
                archivo,
                delimiter=delimitador,
                quotechar='"',
                doublequote=True,
                strict=True,
                skipinitialspace=False,
            )

            while True:
                inicio = lector.line_num + 1

                try:
                    fila = next(lector)
                except StopIteration:
                    break

                if fila and any(
                    celda.strip() for celda in fila
                ):
                    yield inicio, lector.line_num, fila

        candidatos = []
        hay_conflicto = False
        unicolumna = []

        for delimitador in (",", ";", "\t", "|"):
            ancho = None

            try:
                for _, _, fila in leer_filas(delimitador):
                    columnas = len(fila)

                    if columnas > 1:
                        hay_conflicto = True

                    if ancho is None:
                        ancho = columnas

                    elif columnas != ancho:
                        hay_conflicto = True
                        break

                else:
                    if ancho is not None and ancho > 1:
                        candidatos.append(delimitador)

                    elif ancho == 1:
                        unicolumna.append(delimitador)

            except csv.Error:
                hay_conflicto = True

        if len(candidatos) > 1 or (
            not candidatos and hay_conflicto
        ):
            raise ValueError(
                f"CSV ambiguo o irregular: {ruta.name}"
            )

        if not candidatos and not unicolumna:
            return []

        delimitador = (
            candidatos[0]
            if candidatos
            else unicolumna[0]
        )

        resultados = []
        primera = None

        for inicio, fin, fila in leer_filas(delimitador):
            resultados.append(
                (
                    f"lineas:{inicio}-{fin}",
                    _formatear_fila(fila, primera),
                )
            )

            if primera is None:
                primera = fila

        return resultados


def _leer_json(ruta: Path) -> list[tuple[str, str]]:
    class NumeroJSON(str):
        pass

    def pares_unicos(pares):
        objeto = {}

        for clave, valor in pares:
            if clave in objeto:
                raise ValueError(
                    f"Clave JSON duplicada: {clave}"
                )

            objeto[clave] = valor

        return objeto

    def constante_invalida(valor):
        raise ValueError(
            f"Constante JSON invalida: {valor}"
        )

    def serializar(valor):
        if isinstance(valor, NumeroJSON):
            return str(valor)

        if isinstance(valor, dict):
            return "{" + ",".join(
                json.dumps(clave, ensure_ascii=False)
                + ":"
                + serializar(dato)
                for clave, dato in valor.items()
            ) + "}"

        if isinstance(valor, list):
            return "[" + ",".join(
                serializar(dato) for dato in valor
            ) + "]"

        return json.dumps(
            valor,
            ensure_ascii=False,
            allow_nan=False,
        )

    def contiene_registros(valor):
        if isinstance(valor, list):
            return any(
                isinstance(dato, (dict, list))
                for dato in valor
            )

        if isinstance(valor, dict):
            return any(
                contiene_registros(dato)
                for dato in valor.values()
            )

        return False

    raiz = json.loads(
        ruta.read_text(encoding="utf-8-sig"),
        parse_int=NumeroJSON,
        parse_float=NumeroJSON,
        parse_constant=constante_invalida,
        object_pairs_hook=pares_unicos,
    )

    resultados = []

    def recorrer(
        valor,
        puntero: str,
        contexto: tuple[str, ...] = (),
    ):
        localizador = f"json:${puntero}"

        if isinstance(valor, dict) and contiene_registros(valor):
            campos = {
                clave: dato
                for clave, dato in valor.items()
                if not contiene_registros(dato)
            }

            if campos:
                texto = serializar(campos)

                resultados.append(
                    (localizador, "\n".join((*contexto, texto)))
                )

                contexto = (
                    *contexto,
                    f"Contexto {localizador}: {texto}",
                )

            for clave, dato in valor.items():
                if contiene_registros(dato):
                    segmento = clave.replace(
                        "~", "~0"
                    ).replace("/", "~1")

                    recorrer(
                        dato,
                        f"{puntero}/{segmento}",
                        contexto,
                    )

        elif isinstance(valor, list) and contiene_registros(valor):
            for indice, dato in enumerate(valor):
                recorrer(
                    dato,
                    f"{puntero}/{indice}",
                    contexto,
                )

        else:
            resultados.append(
                (
                    localizador,
                    "\n".join((*contexto, serializar(valor))),
                )
            )

    recorrer(raiz, "")

    return resultados


def _leer_docx(ruta: Path) -> list[tuple[str, str]]:
    from docx import Document as abrir_docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    resultados = []
    documento = abrir_docx(str(ruta))
    seccion = ""

    def leer_tabla(tabla, localizador):
        primera = None

        for numero, fila in enumerate(tabla.rows, start=1):
            celdas = list(fila.cells)
            valores = [celda.text for celda in celdas]

            lugar = f"{localizador}|fila:{numero}"

            if any(valor.strip() for valor in valores):
                contexto = (
                    f"Seccion: {seccion}\n" if seccion else ""
                )

                resultados.append(
                    (
                        lugar,
                        contexto + _formatear_fila(valores, primera),
                    )
                )

                if primera is None:
                    primera = valores

            for columna, celda in enumerate(celdas, start=1):
                for indice, anidada in enumerate(
                    celda.tables, start=1
                ):
                    leer_tabla(
                        anidada,
                        f"{lugar}|columna:{columna}|tabla:{indice}",
                    )

    for numero, bloque in enumerate(
        documento.iter_inner_content(), start=1
    ):
        localizador = f"bloque:{numero}"

        if isinstance(bloque, Paragraph):
            texto = bloque.text

            if not texto.strip():
                continue

            if (
                bloque.style
                and (bloque.style.name or "").startswith("Heading ")
            ):
                seccion = texto

            lugar = (
                f"{localizador}|seccion:{seccion}"
                if seccion else localizador
            )

            contexto = (
                f"Seccion: {seccion}\n"
                if seccion and seccion != texto else ""
            )

            resultados.append((lugar, contexto + texto))

        elif isinstance(bloque, Table):
            lugar = (
                f"{localizador}|seccion:{seccion}"
                if seccion else localizador
            )

            leer_tabla(bloque, f"{lugar}|tabla")

    return resultados


def _leer_pptx(ruta: Path) -> list[tuple[str, str]]:
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    resultados = []
    presentacion = Presentation(str(ruta))

    def recorrer(shapes, localizador, titulo_texto):
        for shape in shapes:
            lugar = f"{localizador}|shape:{shape.shape_id}"

            if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
                recorrer(
                    shape.shapes,
                    lugar,
                    titulo_texto,
                )

            elif shape.has_table:
                primera = None

                for numero, fila in enumerate(
                    shape.table.rows, start=1
                ):
                    valores = [
                        celda.text for celda in fila.cells
                    ]

                    if any(valor.strip() for valor in valores):
                        contexto = (
                            f"Titulo: {titulo_texto}\n"
                            if titulo_texto else ""
                        )

                        resultados.append(
                            (
                                f"{lugar}|fila:{numero}",
                                contexto + _formatear_fila(
                                    valores, primera
                                ),
                            )
                        )

                        if primera is None:
                            primera = valores

            elif shape.has_text_frame:
                texto = shape.text_frame.text

                if texto.strip():
                    contexto = (
                        f"Titulo: {titulo_texto}\n"
                        if titulo_texto and titulo_texto != texto
                        else ""
                    )

                    resultados.append(
                        (lugar, contexto + texto)
                    )

    for numero, slide in enumerate(
        presentacion.slides, start=1
    ):
        lugar = f"diapositiva:{numero}"

        titulo = slide.shapes.title
        titulo_texto = titulo.text if titulo is not None else ""

        if titulo_texto.strip():
            lugar += f"|titulo:{titulo_texto}"

        recorrer(
            slide.shapes,
            lugar,
            titulo_texto,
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
        
        elif ext == ".csv":
            bloques = _leer_csv(ruta)
        elif ext == ".json":
            bloques = _leer_json(ruta)
        elif ext == ".docx":
            bloques = _leer_docx(ruta)
        elif ext == ".pptx":
            bloques = _leer_pptx(ruta)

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