from pathlib import Path

import pytest
from langchain_core.embeddings import Embeddings

from scripts.generar_datos_prueba import crear_plantilla_pptx
from src import grafo_ensamblador as grafo
from src.matrices_nlp import fusionar_rankings_rrf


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