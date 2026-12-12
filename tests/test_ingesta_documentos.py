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