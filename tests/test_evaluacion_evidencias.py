import pytest

from src.evaluador_rag_pptx import evaluar_recuperacion_evidencias


METRICAS_COMPARATIVAS = (
    "precision_recuperacion",
    "recall_recuperacion",
    "f1_recuperacion",
    "reciprocal_rank",
    "cobertura_parcial",
    "cobertura_completa",
    "recall_medio_diapositivas",
)


@pytest.mark.parametrize(
    "relevantes, por_diapositiva, global_, inventario, esperado_global, esperado_inventario",
    [
        pytest.param(
            {"ev_prod", "ev_seg", "ev_cost"},
            {
                0: {"ev_prod"},
                1: {"ev_seg", "ev_cost"},
                2: set(),
            },
            ["ev_prod", "ev_ruido"],
            ["ev_prod", "ev_seg"],
            (0.5, 0.3333, 0.4, 1.0, 0.5, 0.5, 0.5),
            (1.0, 0.6667, 0.8, 1.0, 1.0, 0.5, 0.75),
            id="complementarias",
        ),
        pytest.param(
            {"ev_compartida", "ev_detalle"},
            {
                0: {"ev_compartida"},
                1: {"ev_compartida", "ev_detalle"},
                2: {"ev_detalle"},
            },
            ["ev_ruido", "ev_compartida"],
            ["ev_compartida", "ev_detalle"],
            (0.5, 0.5, 0.5, 0.5, 0.6667, 0.3333, 0.5),
            (1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0),
            id="compartidas",
        ),
        pytest.param(
            {"ev_a", "ev_b"},
            {0: {"ev_a"}, 1: {"ev_b"}},
            ["ev_a", "ev_b"],
            ["ev_a", "ev_ruido"],
            (1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0),
            (0.5, 0.5, 0.5, 1.0, 0.5, 0.5, 0.5),
            id="regresion_inventario",
        ),
    ],
)
def test_golden_comparativo(
    relevantes,
    por_diapositiva,
    global_,
    inventario,
    esperado_global,
    esperado_inventario,
):
    for ranking, esperado in (
        (global_, esperado_global),
        (inventario, esperado_inventario),
    ):
        resultado = evaluar_recuperacion_evidencias(
            ranking,
            relevantes,
            por_diapositiva,
            k=2,
        )

        assert tuple(
            resultado[m] for m in METRICAS_COMPARATIVAS
        ) == pytest.approx(esperado, abs=1e-4)

        assert resultado["k_efectivo"] == 2
        assert resultado["duplicados"] == 0


def test_deduplicacion_orden_y_limite():
    resultado = evaluar_recuperacion_evidencias(
        ["ev_a", "ev_a", "ev_ruido", "ev_b"],
        {"ev_a", "ev_b"},
        {0: {"ev_a", "ev_b"}},
        k=2,
    )

    assert resultado["duplicados"] == 1

    assert resultado["evidencias_recuperadas"] == [
        "ev_a", "ev_ruido"
    ]

    assert resultado["evidencias_faltantes"] == ["ev_b"]

    assert resultado["detalle_diapositivas"][0] == {
        "relevantes": 2,
        "recuperadas": 1,
        "recall": 0.5,
        "completa": False,
        "faltantes": ["ev_b"],
    }


def test_precision_efectiva_y_fija():
    resultado = evaluar_recuperacion_evidencias(
        ["ev_a"],
        {"ev_a", "ev_b"},
        {0: {"ev_a"}},
        k=4,
    )

    assert resultado["k_efectivo"] == 1
    assert resultado["precision_recuperacion"] == 1.0
    assert resultado["precision_at_k_fijo"] == 0.25
    assert resultado["recall_recuperacion"] == 0.5


def test_ranking_vacio():
    resultado = evaluar_recuperacion_evidencias(
        [],
        {"ev_a"},
        {0: {"ev_a"}},
        k=2,
    )

    assert resultado["k_efectivo"] == 0
    assert resultado["evidencias_faltantes"] == ["ev_a"]

    assert all(
        resultado[m] == 0.0
        for m in METRICAS_COMPARATIVAS
    )


def test_diapositivas_sin_referencia():
    resultado = evaluar_recuperacion_evidencias(
        ["ev_a"],
        {"ev_a"},
        {0: set(), 1: set()},
        k=1,
    )

    assert resultado["diapositivas_evaluadas"] == 0
    assert resultado["diapositivas_sin_referencia"] == [0, 1]
    assert resultado["detalle_diapositivas"] == {}
    assert resultado["recall_recuperacion"] == 1.0
    assert resultado["cobertura_parcial"] is None
    assert resultado["cobertura_completa"] is None
    assert resultado["recall_medio_diapositivas"] is None


@pytest.mark.parametrize("k", [0, -1, True, 1.5])
def test_k_invalido(k):
    with pytest.raises(ValueError, match="k debe ser"):
        evaluar_recuperacion_evidencias(
            [],
            {"ev_a"},
            {},
            k=k,
        )


def test_caso_sin_relevantes():
    with pytest.raises(
        ValueError,
        match="evidencias relevantes",
    ):
        evaluar_recuperacion_evidencias([], set(), {})


@pytest.mark.parametrize("slide_idx", [-1, True])
def test_indice_diapositiva_invalido(slide_idx):
    with pytest.raises(
        ValueError,
        match="Indice de diapositiva invalido",
    ):
        evaluar_recuperacion_evidencias(
            ["ev_a"],
            {"ev_a"},
            {slide_idx: {"ev_a"}},
        )


def test_referencia_fuera_del_conjunto():
    with pytest.raises(
        ValueError,
        match="conjunto de evidencias relevantes",
    ):
        evaluar_recuperacion_evidencias(
            ["ev_a"],
            {"ev_a"},
            {0: {"ev_b"}},
        )
        