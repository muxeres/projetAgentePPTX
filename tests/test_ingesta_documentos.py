from pathlib import Path

import pytest
from openpyxl import Workbook

from src.ingesta_documentos import cargar_fuentes_seguras


@pytest.fixture
def libro_excel(tmp_path: Path):
    wb = Workbook()
    ws = wb.active
    ws.title = "KPIs"

    ruta = tmp_path / "datos.xlsx"

    try:
        yield wb, ws, ruta
    finally:
        wb.close()


def test_excel_conserva_encabezados_y_porcentajes(libro_excel):
    wb, ws, ruta = libro_excel

    ws.append(["Reporte operacional"])
    ws.append(["Indicador", "Resultado", "Target"])
    ws.append(["Eficiencia", 0.924, 0.95])

    ws["B3"].number_format = "0.0%"
    ws["C3"].number_format = "0.0%"

    wb.save(ruta)

    docs, descartados = cargar_fuentes_seguras([ruta])

    assert not descartados

    evidencias = {
        doc.metadata["localizador"]: doc.page_content
        for doc in docs
    }

    assert "Reporte operacional" in evidencias["hoja:KPIs|fila:1"]

    texto = evidencias["hoja:KPIs|fila:3"]

    assert "Celda B3" in texto
    assert "Referencia inicial no confirmada: Resultado" in texto
    assert "Equivalencia porcentual: 92.400%" in texto
    assert "Equivalencia porcentual: 95.00%" in texto
    assert "Formato Excel: 0.0%" in texto


def test_excel_formula_sin_resultado(libro_excel):
    wb, ws, ruta = libro_excel

    ws.append(["Indicador", "Resultado"])
    ws.append(["Produccion", "=SUM(100,200)"])

    wb.save(ruta)

    docs, descartados = cargar_fuentes_seguras([ruta])

    assert not descartados

    texto = "\n".join(doc.page_content for doc in docs)

    assert "Origen: formula" in texto
    assert "Resultado de formula no disponible" in texto
    assert "=SUM(100,200)" not in texto


def test_excel_conserva_cero_booleanos_y_errores(libro_excel):
    wb, ws, ruta = libro_excel

    ws.append(["Vacio", "Cero", "Booleano", "Error"])
    ws.append([None, 0, False, "#DIV/0!"])

    wb.save(ruta)

    docs, descartados = cargar_fuentes_seguras([ruta])

    assert not descartados

    texto = next(
        doc.page_content
        for doc in docs
        if doc.metadata["localizador"] == "hoja:KPIs|fila:2"
    )

    assert "Celda A2" not in texto
    assert "Valor: 0" in texto
    assert "Valor: False" in texto
    assert "Error de Excel: #DIV/0!" in texto


def test_excel_no_asume_encabezados_duplicados(libro_excel):
    wb, ws, ruta = libro_excel

    ws.append(["Resultado", "Resultado"])
    ws.append([100, 200])

    wb.save(ruta)

    docs, descartados = cargar_fuentes_seguras([ruta])

    assert not descartados

    texto = next(
        doc.page_content
        for doc in docs
        if doc.metadata["localizador"] == "hoja:KPIs|fila:2"
    )

    assert "Referencia inicial no confirmada" not in texto
    assert "Valor: 100" in texto
    assert "Valor: 200" in texto


def test_excel_evidencias_estables_entre_hojas(libro_excel):
    wb, ws, ruta = libro_excel

    ws.append(["Eficiencia", 92.4])

    otra_hoja = wb.create_sheet("Historico")
    otra_hoja.append(["Eficiencia", 92.4])

    wb.save(ruta)

    docs, descartados = cargar_fuentes_seguras([ruta, ruta])
    docs_segunda_carga, _ = cargar_fuentes_seguras([ruta])

    assert not descartados
    assert len(docs) == 2

    ids = {
        doc.metadata["evidencia_id"]
        for doc in docs
    }

    ids_segunda_carga = {
        doc.metadata["evidencia_id"]
        for doc in docs_segunda_carga
    }

    assert len(ids) == 2
    assert ids == ids_segunda_carga

    assert {
        doc.metadata["localizador"]
        for doc in docs
    } == {
        "hoja:KPIs|fila:1",
        "hoja:Historico|fila:1",
    }

    assert len({
        doc.metadata["fuente_id"]
        for doc in docs
    }) == 1

def test_txt_conserva_lineas_indentacion_y_bom(tmp_path):
    ruta = tmp_path / "documento.txt"

    ruta.write_text(
        "  Primera linea\n"
        "Segunda linea\n"
        " \n"
        "\n"
        "Ultima linea\n",
        encoding="utf-8-sig",
    )

    docs, descartados = cargar_fuentes_seguras([ruta])

    assert not descartados
    assert len(docs) == 2

    assert docs[0].metadata["localizador"] == "lineas:1-2"
    assert docs[0].page_content == "  Primera linea\nSegunda linea"

    assert docs[1].metadata["localizador"] == "lineas:5-5"
    assert docs[1].page_content == "Ultima linea"


def test_txt_textos_repetidos_tienen_identidad_propia(tmp_path):
    ruta = tmp_path / "repeticiones.txt"

    ruta.write_text(
        "Indicador operacional\n\n"
        "Indicador operacional\n",
        encoding="utf-8",
    )

    docs, descartados = cargar_fuentes_seguras([ruta])

    assert not descartados
    assert len(docs) == 2

    assert docs[0].page_content == docs[1].page_content

    assert (
        docs[0].metadata["hash_contenido"]
        == docs[1].metadata["hash_contenido"]
    )

    assert (
        docs[0].metadata["evidencia_id"]
        != docs[1].metadata["evidencia_id"]
    )


def test_markdown_conserva_jerarquia_y_tablas(tmp_path):
    ruta = tmp_path / "proyecto.md"

    ruta.write_text(
        "# Proyecto operacional\n"
        "Descripcion general\n"
        "## Medir\n"
        "Evaluacion del proceso\n"
        "### Indicadores\n"
        "| Indicador | Resultado |\n"
        "| --- | --- |\n"
        "| Eficiencia | 92% |\n"
        "## Analizar\n"
        "Evaluacion de causas\n",
        encoding="utf-8",
    )

    docs, descartados = cargar_fuentes_seguras([ruta])

    assert not descartados
    assert len(docs) == 4

    indicadores = next(
        doc for doc in docs
        if doc.metadata["localizador"]
        == "lineas:5-8|encabezados:1,3"
    )

    assert "# Proyecto operacional" in indicadores.page_content
    assert "## Medir" in indicadores.page_content
    assert "### Indicadores" in indicadores.page_content
    assert "| Indicador | Resultado |" in indicadores.page_content
    assert "| Eficiencia | 92% |" in indicadores.page_content

    analizar = next(
        doc for doc in docs
        if doc.metadata["localizador"]
        == "lineas:9-10|encabezados:1"
    )

    assert "## Analizar" in analizar.page_content
    assert "# Proyecto operacional" in analizar.page_content
    assert "## Medir" not in analizar.page_content


@pytest.mark.parametrize("delimitador", ["```", "~~~"])
def test_markdown_no_confunde_codigo_con_encabezados(
    tmp_path,
    delimitador,
):
    ruta = tmp_path / "manual.md"

    ruta.write_text(
        "# Manual\n"
        "\n"
        f"{delimitador}python\n"
        "# Comentario de codigo\n"
        f"{delimitador}\n"
        "\n"
        "## Resultado\n"
        "Contenido final\n",
        encoding="utf-8",
    )

    docs, descartados = cargar_fuentes_seguras([ruta])

    assert not descartados
    assert len(docs) == 2

    assert "# Comentario de codigo" in docs[0].page_content
    assert docs[0].metadata["localizador"] == "lineas:1-6"

    assert docs[1].metadata["localizador"] == (
        "lineas:7-8|encabezados:1"
    )

    assert "# Comentario de codigo" not in docs[1].page_content


@pytest.mark.parametrize("extension", [".txt", ".md"])
def test_documento_vacio_no_genera_evidencias(
    tmp_path,
    extension,
):
    ruta = tmp_path / f"vacio{extension}"

    ruta.write_text(
        "\n  \n\t\n",
        encoding="utf-8",
    )

    docs, descartados = cargar_fuentes_seguras([ruta])

    assert docs == []
    assert descartados == []

def _crear_pdf_prueba(ruta: Path, paginas: list[bytes]) -> None:
    referencias = " ".join(
        f"{5 + i * 2} 0 R"
        for i in range(len(paginas))
    )

    objetos = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        (
            f"<< /Type /Pages /Kids [{referencias}] "
            f"/Count {len(paginas)} >>"
        ).encode("ascii"),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        (
            b"<< /Type /XObject /Subtype /Image "
            b"/Width 1 /Height 1 /ColorSpace /DeviceGray "
            b"/BitsPerComponent 8 /Length 1 >>\n"
            b"stream\n\x80\nendstream"
        ),
    ]

    for indice, contenido in enumerate(paginas):
        stream_id = 6 + indice * 2

        objetos.append(
            (
                "<< /Type /Page /Parent 2 0 R "
                "/MediaBox [0 0 612 792] "
                "/Resources << "
                "/Font << /F1 3 0 R >> "
                "/XObject << /Im0 4 0 R >> "
                f">> /Contents {stream_id} 0 R >>"
            ).encode("ascii")
        )

        objetos.append(
            f"<< /Length {len(contenido)} >>\n".encode("ascii")
            + b"stream\n"
            + contenido
            + b"\nendstream"
        )

    pdf = bytearray(b"%PDF-1.4\n")
    offsets = [0]

    for numero, objeto in enumerate(objetos, start=1):
        offsets.append(len(pdf))

        pdf.extend(
            f"{numero} 0 obj\n".encode("ascii")
            + objeto
            + b"\nendobj\n"
        )

    inicio_xref = len(pdf)

    pdf.extend(
        f"xref\n0 {len(offsets)}\n".encode("ascii")
    )

    pdf.extend(b"0000000000 65535 f \n")

    for offset in offsets[1:]:
        pdf.extend(
            f"{offset:010d} 00000 n \n".encode("ascii")
        )

    pdf.extend(
        (
            f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n"
            f"startxref\n{inicio_xref}\n%%EOF\n"
        ).encode("ascii")
    )

    ruta.write_bytes(pdf)


def test_pdf_extrae_texto_y_localizadores(tmp_path):
    ruta = tmp_path / "documento.pdf"

    _crear_pdf_prueba(
        ruta,
        [
            b"BT /F1 12 Tf 72 720 Td (Indicador operacional) Tj ET",
            b"BT /F1 12 Tf 72 720 Td (Resultado aprobado) Tj ET",
        ],
    )

    docs, descartados = cargar_fuentes_seguras([ruta])

    assert not descartados
    assert len(docs) == 2

    assert docs[0].metadata["localizador"] == "pagina:1|texto"
    assert docs[1].metadata["localizador"] == "pagina:2|texto"

    assert "Indicador operacional" in docs[0].page_content
    assert "Resultado aprobado" in docs[1].page_content


def test_pdf_evidencias_estables_entre_paginas(tmp_path):
    ruta = tmp_path / "repeticiones.pdf"

    contenido = (
        b"BT /F1 12 Tf 72 720 Td (Contenido repetido) Tj ET"
    )

    _crear_pdf_prueba(ruta, [contenido, contenido])

    docs, descartados = cargar_fuentes_seguras([ruta, ruta])
    segunda_carga, _ = cargar_fuentes_seguras([ruta])

    assert not descartados
    assert len(docs) == 2

    ids = {
        doc.metadata["evidencia_id"]
        for doc in docs
    }

    assert len(ids) == 2

    assert ids == {
        doc.metadata["evidencia_id"]
        for doc in segunda_carga
    }

    assert len({
        doc.metadata["fuente_id"]
        for doc in docs
    }) == 1


def test_pdf_conserva_estructura_tabular(tmp_path):
    ruta = tmp_path / "indicadores.pdf"

    contenido = b"""
    0.5 w
    72 700 m 400 700 l S
    72 674 m 400 674 l S
    72 648 m 400 648 l S
    72 622 m 400 622 l S

    72 622 m 72 700 l S
    240 622 m 240 700 l S
    400 622 m 400 700 l S

    BT /F1 12 Tf 80 685 Td (Indicador) Tj ET
    BT /F1 12 Tf 248 685 Td (Resultado) Tj ET

    BT /F1 12 Tf 80 659 Td (Eficiencia) Tj ET
    BT /F1 12 Tf 248 659 Td (92%) Tj ET

    BT /F1 12 Tf 80 633 Td (Produccion) Tj ET
    BT /F1 12 Tf 248 633 Td (1500) Tj ET
    """

    _crear_pdf_prueba(ruta, [contenido])

    docs, descartados = cargar_fuentes_seguras([ruta])

    assert not descartados

    tabla = next(
        doc for doc in docs
        if doc.metadata["localizador"] == "pagina:1|tabla:1"
    )

    assert 'Fila 1: ["Indicador", "Resultado"]' in tabla.page_content
    assert 'Fila 2: ["Eficiencia", "92%"]' in tabla.page_content
    assert 'Fila 3: ["Produccion", "1500"]' in tabla.page_content


@pytest.mark.parametrize(
    "contenido",
    [
        b"",
        b"q 100 0 0 100 72 600 cm /Im0 Do Q",
    ],
    ids=["pagina-vacia", "pagina-solo-imagen"],
)
def test_pdf_sin_texto_requiere_revision(tmp_path, contenido):
    ruta = tmp_path / "sin_texto.pdf"

    _crear_pdf_prueba(ruta, [contenido])

    with pytest.raises(ValueError, match="sin texto extraible"):
        cargar_fuentes_seguras([ruta])


def test_pdf_mixto_no_omite_paginas_silenciosamente(tmp_path):
    ruta = tmp_path / "documento_mixto.pdf"

    _crear_pdf_prueba(
        ruta,
        [
            b"BT /F1 12 Tf 72 720 Td (Contenido valido) Tj ET",
            b"q 100 0 0 100 72 600 cm /Im0 Do Q",
        ],
    )

    with pytest.raises(
        ValueError,
        match="sin texto extraible: 2",
    ):
        cargar_fuentes_seguras([ruta])


def test_pdf_invalido_es_rechazado(tmp_path):
    ruta = tmp_path / "corrupto.pdf"

    ruta.write_bytes(b"Contenido que no corresponde a un PDF")

    with pytest.raises(ValueError):
        cargar_fuentes_seguras([ruta])


