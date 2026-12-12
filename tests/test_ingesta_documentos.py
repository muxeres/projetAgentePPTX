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
    