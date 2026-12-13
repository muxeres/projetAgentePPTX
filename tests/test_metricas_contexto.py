import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src import grafo_ensamblador as grafo


@pytest.fixture
def estado_mapeo():
    return {
        "idea_central": "Informe operacional",
        "ruta_plantilla": "plantilla.pptx",
        "ruta_salida": "salida.pptx",
        "inventario": {
            "ruta_plantilla": "plantilla.pptx",
            "total_diapositivas": 1,
            "slots": [
                {
                    "slide_idx": 0,
                    "shape_id": 4,
                    "nombre_shape": "Indicadores",
                    "es_placeholder": False,
                    "placeholder_idx": None,
                    "texto_actual": "Producción 92,4%\nTemperatura -5,2°C",
                    "max_chars_estimado": 300,
                }
            ],
        },
        "contexto_rag": (
            "[ev_1] (indicadores.txt | lineas:1-2):\n"
            "Producción 92,4%\n"
            "Temperatura -5,2°C"
        ),
        "citas_disponibles": {
            "ev_1": "indicadores.txt (lineas:1-2)"
        },
    }


def _simular_modelo(monkeypatch, estado, metadatos):
    modelo = Mock()

    plan = grafo.PlanMapeoStrict(
        idea_central=estado["idea_central"]
    )

    modelo.with_structured_output.return_value.invoke.return_value = {
        "parsed": plan,
        "parsing_error": None,
        "raw": SimpleNamespace(
            usage_metadata=metadatos
        ),
    }

    monkeypatch.setattr(
        grafo,
        "obtener_modelo_chat",
        lambda: modelo,
    )

    return modelo


def test_compactacion_inventario_sin_perdida(
    estado_mapeo,
    monkeypatch,
):
    original = json.dumps(
        estado_mapeo["inventario"],
        ensure_ascii=False,
    )

    compacto = json.dumps(
        estado_mapeo["inventario"],
        ensure_ascii=False,
        separators=(",", ":"),
    )

    modelo = _simular_modelo(
        monkeypatch,
        estado_mapeo,
        {
            "input_tokens": 120,
            "output_tokens": 30,
            "total_tokens": 150,
        },
    )

    resultado = grafo.nodo_mapear_p06(estado_mapeo)

    invocacion = (
        modelo.with_structured_output.return_value.invoke
    )

    invocacion.assert_called_once()

    mensajes = invocacion.call_args.args[0]

    textos = [
        mensaje.content
        for mensaje in mensajes
        if isinstance(mensaje.content, str)
    ]

    assert json.loads(compacto) == json.loads(original)
    assert len(compacto) < len(original)

    assert any(compacto in texto for texto in textos)

    assert any(
        estado_mapeo["contexto_rag"] in texto
        for texto in textos
    )

    metricas = resultado["metricas_contexto"]

    assert metricas["caracteres_inventario"] == len(compacto)

    assert metricas["caracteres_contexto_rag"] == len(
        estado_mapeo["contexto_rag"]
    )

    assert metricas["caracteres_texto_mensajes"] == sum(
        len(texto) for texto in textos
    )

    assert metricas["evidencias_disponibles"] == 1
    assert metricas["tokens_entrada_reportados"] is True
    assert resultado["uso_tokens"]["input_tokens"] == 120


@pytest.mark.parametrize(
    "metadatos, disponible, tokens_esperados",
    [
        (None, False, 0),
        ({"input_tokens": 0}, True, 0),
        ({"input_tokens": 150}, True, 150),
    ],
)
def test_disponibilidad_tokens_reportados(
    estado_mapeo,
    monkeypatch,
    metadatos,
    disponible,
    tokens_esperados,
):
    _simular_modelo(
        monkeypatch,
        estado_mapeo,
        metadatos,
    )

    resultado = grafo.nodo_mapear_p06(estado_mapeo)

    assert (
        resultado["metricas_contexto"]["tokens_entrada_reportados"]
        is disponible
    )

    assert (
        resultado["uso_tokens"]["input_tokens"]
        == tokens_esperados
    )


@pytest.mark.parametrize(
    "usar_inventario, modo_esperado",
    [
        (False, "global"),
        (True, "inventario"),
    ],
)
def test_persistencia_metricas_contexto(
    estado_mapeo,
    monkeypatch,
    usar_inventario,
    modo_esperado,
):
    metricas = {
        "caracteres_inventario": 300,
        "caracteres_contexto_rag": 100,
        "caracteres_texto_mensajes": 1000,
        "evidencias_disponibles": 1,
        "tokens_entrada_reportados": True,
    }

    estado_mapeo.update(
        {
            "usar_inventario_rag": usar_inventario,
            "aprobado_humano": True,
            "metricas_contexto": metricas,
            "plan_mapeo": grafo.PlanMapeoStrict(
                idea_central=estado_mapeo["idea_central"]
            ).model_dump(),
        }
    )

    monkeypatch.setattr(
        grafo,
        "aplicar_plan_estricto",
        Mock(),
    )

    monkeypatch.setattr(
        grafo,
        "auditar_pptx_generado",
        Mock(
            return_value=grafo.ReporteAuditoriaPPTX(
                ruta_salida=estado_mapeo["ruta_salida"],
                estado_final="APROBABLE",
                cobertura_pct=100.0,
            )
        ),
    )

    guardar = Mock()

    monkeypatch.setattr(
        grafo,
        "guardar_metrica_ejecucion",
        guardar,
    )

    grafo.nodo_escribir_y_auditar(estado_mapeo)

    guardar.assert_called_once()

    registro = guardar.call_args.args[0]

    assert registro["modo_recuperacion"] == modo_esperado
    assert registro["metricas_contexto"] == metricas