from pathlib import Path

from src.evaluador_rag_pptx import (
    calcular_groundedness_determinista,
    evaluar_caso_rag,
    mrr_at_k,
)
from src.matrices_nlp import matriz_coocurrencia_lexica, matriz_similitud_coseno_prompts


def test_mrr_at_k_posiciones() -> None:
    relevantes = {"nivel1_limpio.md"}
    assert mrr_at_k(["nivel1_limpio.md", "otro.txt"], relevantes) == 1.0
    assert mrr_at_k(["otro.txt", "nivel1_limpio.md"], relevantes) == 0.5
    assert mrr_at_k(["otro.txt", "ruido.txt"], relevantes) == 0.0


def test_groundedness_determinista() -> None:
    evidencias = ["La eficiencia global alcanzo 92.4% en el cuarto trimestre."]
    assert calcular_groundedness_determinista("Eficiencia global alcanzo 92.4%", evidencias) == 1.0
    assert calcular_groundedness_determinista("Ingresos triplicados en Marte", evidencias) == 0.0

    caso = evaluar_caso_rag(
        pregunta="Eficiencia Q4",
        fuentes_recuperadas=["otro.txt", "nivel1_limpio.md"],
        fuentes_relevantes={"nivel1_limpio.md"},
        referencia_texto="Eficiencia global alcanzo 92.4%",
        respuesta_texto="Eficiencia global alcanzo 92.4%",
        evidencias_texto=evidencias,
    )
    assert caso["mrr"] == 0.5
    assert caso["groundedness"] == 1.0


def test_matriz_similitud_coseno_prompts(tmp_path: Path) -> None:
    banco_md = tmp_path / "banco.md"
    banco_md.write_text(
        "## P01 — Admision\n```text\nRespeta el modo estricto sin alterar geometria.\n```\n\n"
        "## P06 — Mapeo\n```text\nAplica modo estricto sin alterar geometria de la plantilla.\n```\n\n"
        "## P13 — Consulta\n```text\nResponde preguntas usando evidencias verificadas.\n```\n",
        encoding="utf-8",
    )

    df_sim = matriz_similitud_coseno_prompts(banco_md)
    assert list(df_sim.index) == ["P01", "P06", "P13"]
    assert df_sim.loc["P01", "P01"] == 1.0
    assert df_sim.loc["P01", "P06"] > df_sim.loc["P01", "P13"]


def test_matriz_coocurrencia_lexica() -> None:
    textos = [
        "plantilla sin modificar geometria",
        "plantilla sin alterar colores",
    ]
    df_co = matriz_coocurrencia_lexica(textos, ventana=2, top_n=10)
    assert df_co.loc["plantilla", "sin"] == 2
    assert df_co.loc["sin", "plantilla"] == 2