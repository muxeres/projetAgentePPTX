from collections import Counter

from src.nlp_espanol import analizar_texto_es, obtener_stopwords_es


def tokenizar_y_normalizar_es(texto: str, quitar_stopwords: bool = True) -> list[str]:
    """Tokeniza, filtra stopwords preservando negaciones y aplica SnowballStemmer en espanol."""
    analisis = analizar_texto_es(
        texto,
        quitar_stopwords=quitar_stopwords,
        preservar_negaciones=True,
    )
    return analisis.stems


def calcular_f1_texto_es(referencia: str, respuesta: str) -> dict[str, float]:
    """Calcula precision, cobertura y F1 tras tokenizar y aplicar stemming en espanol."""
    tokens_ref = tokenizar_y_normalizar_es(referencia)
    tokens_resp = tokenizar_y_normalizar_es(respuesta)

    if not tokens_ref or not tokens_resp:
        return {"precision": 0.0, "cobertura": 0.0, "f1": 0.0}

    interseccion = Counter(tokens_ref) & Counter(tokens_resp)
    coincidencias = sum(interseccion.values())

    precision = coincidencias / len(tokens_resp)
    cobertura = coincidencias / len(tokens_ref)
    f1 = (2 * precision * cobertura / (precision + cobertura)) if (precision + cobertura) > 0 else 0.0

    return {
        "precision": round(precision, 4),
        "cobertura": round(cobertura, 4),
        "f1": round(f1, 4),
    }


__all__ = [
    "obtener_stopwords_es",
    "tokenizar_y_normalizar_es",
    "calcular_f1_texto_es",
]