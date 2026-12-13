from pathlib import Path

import pytest
from langchain_core.embeddings import Embeddings

from scripts.generar_datos_prueba import crear_plantilla_pptx
from src import grafo_ensamblador as grafo
from src.matrices_nlp import fusionar_rankings_rrf

from langchain_core.documents import Document
from pptx import Presentation
from pptx.util import Inches

from src import matrices_nlp as matrices

class EmbeddingsDeterministas(Embeddings):

    def embed_documents(
        self,
        texts: list[str],
    ) -> list[list[float]]:
        vectores = []

        for texto in texts:
            if "VECTORA" in texto:
                vectores.append([1.0, 0.0, 0.0])
            elif "VECTORB" in texto:
                vectores.append([0.9, 0.1, 0.0])
            else:
                vectores.append([0.0, 1.0, 0.0])

        return vectores

    def embed_query(self, text: str) -> list[float]:
        return [1.0, 0.0, 0.0]


@pytest.fixture
def entorno_hibrido(tmp_path, monkeypatch):
    monkeypatch.setenv("ANONYMIZED_TELEMETRY", "False")

    monkeypatch.setattr(
        grafo,
        "CHROMA_DIR",
        tmp_path / "chroma",
    )

    embeddings = EmbeddingsDeterministas()

    monkeypatch.setattr(
        grafo,
        "obtener_embeddings",
        lambda: embeddings,
    )

    plantilla = tmp_path / "plantilla.pptx"
    crear_plantilla_pptx(plantilla)

    return plantilla


def _crear_fuente(
    carpeta: Path,
    nombre: str,
    contenido: str,
) -> Path:
    ruta = carpeta / nombre
    ruta.write_text(contenido, encoding="utf-8")
    return ruta


def _ejecutar(
    plantilla: Path,
    fuentes: list[Path],
    consulta: str = "BR-03",
    k: int = 2,
) -> dict:
    return grafo.nodo_ingesta_e_inventario(
        {
            "idea_central": consulta,
            "ruta_plantilla": str(plantilla),
            "rutas_fuentes": [
                str(fuente) for fuente in fuentes
            ],
            "ruta_salida": str(
                plantilla.parent / "salida.pptx"
            ),
            "coleccion": "pruebas_hibridas",
            "k_rag": k,
        }
    )


def test_recuperacion_hibrida_complementaria(
    entorno_hibrido,
):
    plantilla = entorno_hibrido
    carpeta = plantilla.parent

    fuentes = [
        _crear_fuente(
            carpeta, "a.txt", "VECTORA BR-01"
        ),
        _crear_fuente(
            carpeta, "b.txt", "VECTORB BR-02"
        ),
        _crear_fuente(
            carpeta, "c.txt", "VECTORC BR-03"
        ),
    ]

    resultado = _ejecutar(plantilla, fuentes)
    contexto = resultado["contexto_rag"]

    assert "VECTORA BR-01" in contexto
    assert "VECTORC BR-03" in contexto
    assert "VECTORB BR-02" not in contexto

    assert len(resultado["citas_disponibles"]) == 2

    etapas = {
        "recuperacion_vectorial",
        "recuperacion_lexica",
        "fusion_rrf",
        "reconstruccion_contexto_rag",
    }

    assert etapas <= resultado["tiempos_ms"].keys()

    assert all(
        resultado["tiempos_ms"][etapa] >= 0
        for etapa in etapas
    )


def test_hibrida_sin_coincidencias_lexicas(
    entorno_hibrido,
):
    plantilla = entorno_hibrido
    carpeta = plantilla.parent

    fuentes = [
        _crear_fuente(
            carpeta, "a.txt", "VECTORA BR-01"
        ),
        _crear_fuente(
            carpeta, "b.txt", "VECTORB BR-02"
        ),
        _crear_fuente(
            carpeta, "c.txt", "VECTORC BR-03"
        ),
    ]

    resultado = _ejecutar(
        plantilla,
        fuentes,
        consulta="ZZ-99",
    )

    contexto = resultado["contexto_rag"]

    assert "VECTORA BR-01" in contexto
    assert "VECTORB BR-02" in contexto
    assert "VECTORC BR-03" not in contexto


def test_hibrida_excluye_fuentes_retiradas(
    entorno_hibrido,
    monkeypatch,
):
    plantilla = entorno_hibrido
    carpeta = plantilla.parent

    retirada = _crear_fuente(
        carpeta,
        "retirada.txt",
        "VECTORA BR-03",
    )

    activa = _crear_fuente(
        carpeta,
        "activa.txt",
        "VECTORB BR-04",
    )

    _ejecutar(
        plantilla,
        [retirada, activa],
    )

    recuperar_original = grafo.recuperar_lexicamente

    def verificar_corpus(consulta, documentos, k):
        assert len(documentos) == 1
        assert list(documentos.values()) == [
            "VECTORB BR-04"
        ]

        return recuperar_original(
            consulta=consulta,
            documentos=documentos,
            k=k,
        )

    monkeypatch.setattr(
        grafo,
        "recuperar_lexicamente",
        verificar_corpus,
    )

    resultado = _ejecutar(
        plantilla,
        [activa],
    )

    contexto = resultado["contexto_rag"]

    assert "VECTORB BR-04" in contexto
    assert "VECTORA BR-03" not in contexto
    assert len(resultado["citas_disponibles"]) == 1


def test_hibrida_rechaza_fragmento_lexico_ajeno(
    entorno_hibrido,
    monkeypatch,
):
    plantilla = entorno_hibrido

    fuente = _crear_fuente(
        plantilla.parent,
        "activa.txt",
        "VECTORA BR-03",
    )

    monkeypatch.setattr(
        grafo,
        "recuperar_lexicamente",
        lambda **kwargs: [
            ("ck_fuera_del_alcance", 1.0)
        ],
    )

    with pytest.raises(
        RuntimeError,
        match="Fragmento lexico fuera del alcance documental",
    ):
        _ejecutar(plantilla, [fuente])


def test_fusion_rrf_puntuaciones_y_orden():
    resultados = fusionar_rankings_rrf(
        ranking_vectorial=["a", "b", "c"],
        ranking_lexico=["b", "d", "a"],
        k=4,
    )

    assert [
        identificador
        for identificador, _ in resultados
    ] == ["b", "a", "d", "c"]

    puntuaciones = dict(resultados)

    assert puntuaciones["b"] == pytest.approx(
        1 / 62 + 1 / 61
    )

    assert puntuaciones["a"] == pytest.approx(
        1 / 61 + 1 / 63
    )

    assert puntuaciones["d"] == pytest.approx(
        1 / 62
    )

    assert puntuaciones["c"] == pytest.approx(
        1 / 63
    )


def test_fusion_rrf_rechaza_duplicados():
    with pytest.raises(ValueError, match="duplicados"):
        fusionar_rankings_rrf(
            ranking_vectorial=["a", "a"],
            ranking_lexico=["b"],
        )

def _configurar_plantilla_inventario(plantilla: Path) -> None:
    prs = Presentation()

    for texto in ("BR-03", "BR-03", "", "BR-01"):
        slide = prs.slides.add_slide(prs.slide_layouts[6])

        if texto:
            shape = slide.shapes.add_textbox(
                Inches(1),
                Inches(1),
                Inches(5),
                Inches(1),
            )
            shape.text = texto

    prs.save(str(plantilla))


def _estado_por_inventario(
    plantilla: Path,
    fuentes: list[Path],
) -> dict:
    return {
        "idea_central": "BR-01",
        "ruta_plantilla": str(plantilla),
        "rutas_fuentes": [
            str(fuente) for fuente in fuentes
        ],
        "ruta_salida": str(
            plantilla.parent / "salida.pptx"
        ),
        "coleccion": "pruebas_hibridas",
        "k_rag": 2,
        "usar_inventario_rag": True,
    }


def test_planificador_agrupa_consultas_inventario(
    entorno_hibrido,
):
    plantilla = entorno_hibrido
    _configurar_plantilla_inventario(plantilla)

    inventario = grafo.inspeccionar_plantilla(plantilla)
    original = inventario.model_dump()

    consultas = grafo._planificar_consultas_inventario(
        "BR-01",
        inventario,
    )

    assert consultas == {
        "BR-01": [2, 3],
        "BR-03": [0, 1],
    }

    assert inventario.model_dump() == original


def test_inventario_mejora_cobertura_sin_llamadas_adicionales(
    entorno_hibrido,
    monkeypatch,
):
    plantilla = entorno_hibrido
    _configurar_plantilla_inventario(plantilla)

    fuentes = [
        _crear_fuente(
            plantilla.parent, "a.txt", "VECTORA BR-01"
        ),
        _crear_fuente(
            plantilla.parent, "b.txt", "VECTORB BR-02"
        ),
        _crear_fuente(
            plantilla.parent, "c.txt", "VECTORC BR-03"
        ),
    ]

    resultado_global = _ejecutar(
        plantilla,
        fuentes,
        consulta="BR-01",
        k=2,
    )

    ajustes_tfidf = []
    consultas_vectoriales = []

    fit_original = matrices.TfidfVectorizer.fit_transform
    embed_original = EmbeddingsDeterministas.embed_query

    def registrar_ajuste(self, *args, **kwargs):
        ajustes_tfidf.append(1)
        return fit_original(self, *args, **kwargs)

    def registrar_consulta(self, texto):
        consultas_vectoriales.append(texto)
        return embed_original(self, texto)

    def bloquear_llm():
        pytest.fail(
            "La recuperacion no debe invocar el modelo generativo."
        )

    monkeypatch.setattr(
        matrices.TfidfVectorizer,
        "fit_transform",
        registrar_ajuste,
    )

    monkeypatch.setattr(
        EmbeddingsDeterministas,
        "embed_query",
        registrar_consulta,
    )

    monkeypatch.setattr(
        grafo,
        "obtener_modelo_chat",
        bloquear_llm,
    )

    resultado = grafo.nodo_ingesta_e_inventario(
        _estado_por_inventario(plantilla, fuentes)
    )

    contexto_global = resultado_global["contexto_rag"]
    contexto_inventario = resultado["contexto_rag"]

    assert "VECTORC BR-03" not in contexto_global

    assert "VECTORA BR-01" in contexto_inventario
    assert "VECTORC BR-03" in contexto_inventario
    assert "VECTORB BR-02" not in contexto_inventario

    assert len(resultado["citas_disponibles"]) == 2
    assert ajustes_tfidf == [1]
    assert consultas_vectoriales == ["BR-01"]
    assert resultado["estado_indice"] == "indice_reutilizado"


def test_inventario_excluye_fuentes_retiradas(
    entorno_hibrido,
    monkeypatch,
):
    plantilla = entorno_hibrido
    _configurar_plantilla_inventario(plantilla)

    activa = _crear_fuente(
        plantilla.parent,
        "activa.txt",
        "VECTORA BR-01",
    )

    retirada = _crear_fuente(
        plantilla.parent,
        "retirada.txt",
        "VECTORC BR-03",
    )

    grafo.nodo_ingesta_e_inventario(
        _estado_por_inventario(
            plantilla, [activa, retirada]
        )
    )

    recuperar_original = grafo.recuperar_lexicamente_multiple

    def verificar_corpus(consultas, documentos, k):
        assert len(documentos) == 1
        assert list(documentos.values()) == [
            "VECTORA BR-01"
        ]

        return recuperar_original(
            consultas=consultas,
            documentos=documentos,
            k=k,
        )

    monkeypatch.setattr(
        grafo,
        "recuperar_lexicamente_multiple",
        verificar_corpus,
    )

    resultado = grafo.nodo_ingesta_e_inventario(
        _estado_por_inventario(plantilla, [activa])
    )

    assert "VECTORA BR-01" in resultado["contexto_rag"]
    assert "VECTORC BR-03" not in resultado["contexto_rag"]
    assert len(resultado["citas_disponibles"]) == 1


def test_inventario_rechaza_fragmento_ajeno(
    entorno_hibrido,
    monkeypatch,
):
    plantilla = entorno_hibrido
    _configurar_plantilla_inventario(plantilla)

    fuente = _crear_fuente(
        plantilla.parent,
        "activa.txt",
        "VECTORA BR-01",
    )

    def recuperar_invalido(consultas, documentos, k):
        return {
            consulta: (
                [("ck_fuera_del_alcance", 1.0)]
                if consulta == "BR-03"
                else []
            )
            for consulta in consultas
        }

    monkeypatch.setattr(
        grafo,
        "recuperar_lexicamente_multiple",
        recuperar_invalido,
    )

    with pytest.raises(
        RuntimeError,
        match="Fragmento lexico fuera del alcance documental",
    ):
        grafo.nodo_ingesta_e_inventario(
            _estado_por_inventario(plantilla, [fuente])
        )


def test_inventario_rechaza_configuracion_no_booleana(
    entorno_hibrido,
):
    estado = _estado_por_inventario(
        entorno_hibrido, []
    )

    estado["usar_inventario_rag"] = "True"

    with pytest.raises(
        ValueError,
        match="usar_inventario_rag debe ser un booleano",
    ):
        grafo.nodo_ingesta_e_inventario(estado)


def test_selector_deduplica_evidencias_padre():
    chunks = {
        cid: Document(
            page_content=cid,
            metadata={
                "chunk_id": cid,
                "evidencia_id": padre,
            },
        )
        for cid, padre in [
            ("a1", "ev_a"),
            ("a2", "ev_a"),
            ("b1", "ev_b"),
            ("c1", "ev_c"),
        ]
    }

    seleccionados = grafo._seleccionar_evidencias_por_cobertura(
        ranking_global=["a1", "a2", "b1"],
        rankings_locales={"BR-03": ["c1"]},
        chunks_por_id=chunks,
        k=3,
    )

    assert [
        doc.metadata["evidencia_id"]
        for doc in seleccionados
    ] == ["ev_a", "ev_b", "ev_c"]


def test_tfidf_multiple_equivale_a_recuperacion_individual():
    documentos = {
        "ev_1": "Indicadores BR-01",
        "ev_2": "Indicadores BR-03",
    }

    consultas = ["BR-01", "BR-03", "BR-01", "", "ZZ-99"]

    resultados = matrices.recuperar_lexicamente_multiple(
        consultas,
        documentos,
    )

    assert list(resultados) == [
        "BR-01", "BR-03", "", "ZZ-99"
    ]

    for consulta in resultados:
        individual = matrices.recuperar_lexicamente(
            consulta,
            documentos,
        )

        assert [
            cid for cid, _ in resultados[consulta]
        ] == [
            cid for cid, _ in individual
        ]

        assert [
            score for _, score in resultados[consulta]
        ] == pytest.approx([
            score for _, score in individual
        ])

    assert resultados[""] == []
    assert resultados["ZZ-99"] == []