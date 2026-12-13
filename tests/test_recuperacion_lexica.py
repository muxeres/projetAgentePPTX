import pytest

from src.matrices_nlp import recuperar_lexicamente


@pytest.mark.parametrize(
    "consulta, texto_correcto, texto_incorrecto",
    [
        ("BR-03", "Indicadores BR-03", "Indicadores BR-04"),
        ("92,4%", "Eficiencia 92,4%", "Eficiencia 92,5%"),
        ("-5,2", "Temperatura -5,2", "Temperatura 5,2"),
    ],
)
def test_recuperacion_terminos_tecnicos(
    consulta,
    texto_correcto,
    texto_incorrecto,
):
    documentos = {
        "ev_1": texto_correcto,
        "ev_2": texto_incorrecto,
    }

    originales = documentos.copy()

    resultados = recuperar_lexicamente(
        consulta,
        documentos,
    )

    assert [identificador for identificador, _ in resultados] == [
        "ev_1"
    ]

    assert 0.0 < resultados[0][1] <= 1.0
    assert documentos == originales


@pytest.mark.parametrize(
    "consulta, variante",
    [
        ("operación", "operaciones"),
        ("operação", "operações"),
    ],
)
def test_recuperacion_variantes_morfologicas(
    consulta,
    variante,
):
    documentos = {
        "ev_1": variante,
        "ev_2": "BR-04",
    }

    resultados = recuperar_lexicamente(
        consulta,
        documentos,
    )

    assert [identificador for identificador, _ in resultados] == [
        "ev_1"
    ]


def test_orden_determinista_y_limite():
    documentos = {
        "ev_b": "BR-03",
        "ev_a": "BR-03",
        "ev_c": "BR-04",
    }

    resultados = recuperar_lexicamente(
        "BR-03",
        documentos,
        k=2,
    )

    assert [identificador for identificador, _ in resultados] == [
        "ev_a",
        "ev_b",
    ]

    resultado_limitado = recuperar_lexicamente(
        "BR-03",
        documentos,
        k=1,
    )

    assert len(resultado_limitado) == 1
    assert resultado_limitado[0][0] == "ev_a"


@pytest.mark.parametrize(
    "consulta, documentos",
    [
        ("BR-03", {}),
        ("", {"ev_1": "BR-03"}),
        (" ... ", {"ev_1": "BR-03"}),
        ("BR-03", {"ev_1": "", "ev_2": "..."}),
        ("BR-03", {"ev_1": "BR-04"}),
    ],
)
def test_recuperacion_sin_coincidencias(
    consulta,
    documentos,
):
    assert recuperar_lexicamente(
        consulta,
        documentos,
    ) == []


@pytest.mark.parametrize("k", [0, -1, True, 1.5])
def test_rechaza_k_invalido(k):
    with pytest.raises(ValueError):
        recuperar_lexicamente(
            "BR-03",
            {"ev_1": "BR-03"},
            k=k,
        )


def test_rechaza_consulta_no_textual():
    with pytest.raises(TypeError):
        recuperar_lexicamente(
            None,
            {"ev_1": "BR-03"},
        )