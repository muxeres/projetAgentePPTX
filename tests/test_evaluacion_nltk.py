from src.evaluacion_nltk import calcular_f1_texto_es, tokenizar_y_normalizar_es
from src.evaluador_rag_pptx import evaluar_caso_rag, precision_at_k, recall_at_k


def test_stemming_espanol_unifica_plurales_y_quita_stopwords() -> None:
    t1 = tokenizar_y_normalizar_es("La eficiencia de las operaciones")
    t2 = tokenizar_y_normalizar_es("eficiencia en operacion")
    assert t1 == t2


def test_f1_texto_es_con_variacion_morfologica() -> None:
    ref = "Los reportes de las plantas registraron 120 incidentes de seguridad."
    resp = "Reporte planta registraron 120 incidente seguridad"
    metricas = calcular_f1_texto_es(ref, resp)
    assert metricas["f1"] == 1.0


def test_metricas_recuperacion_rag() -> None:
    recuperadas = ["nivel1_limpio.md", "nivel2_kpis.xlsx", "nivel3_desordenado.txt"]
    relevantes = {"nivel1_limpio.md", "nivel2_kpis.xlsx"}

    assert precision_at_k(recuperadas, relevantes) == round(2 / 3, 4)
    assert recall_at_k(recuperadas, relevantes) == 1.0

    res = evaluar_caso_rag(
        pregunta="Cual fue la eficiencia en Q4?",
        fuentes_recuperadas=recuperadas,
        fuentes_relevantes=relevantes,
        referencia_texto="La eficiencia global alcanzo 92.4% en Q4.",
        respuesta_texto="Eficiencia global alcanzo 92.4% en Q4.",
    )
    assert res["f1_texto_nltk"] == 1.0