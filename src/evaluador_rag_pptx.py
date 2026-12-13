from datetime import date
from pathlib import Path

from src.evaluacion_nltk import calcular_f1_texto_es, tokenizar_y_normalizar_es


def precision_at_k(fuentes_recuperadas: list[str], fuentes_relevantes: set[str]) -> float:
    if not fuentes_recuperadas:
        return 0.0
    aciertos = [f for f in fuentes_recuperadas if f in fuentes_relevantes]
    return round(len(aciertos) / len(fuentes_recuperadas), 4)


def recall_at_k(fuentes_recuperadas: list[str], fuentes_relevantes: set[str]) -> float | None:
    if not fuentes_relevantes:
        return None
    unicas_recuperadas = set(fuentes_recuperadas)
    aciertos = unicas_recuperadas & fuentes_relevantes
    return round(len(aciertos) / len(fuentes_relevantes), 4)


def f1_recuperacion(precision: float, recall: float | None) -> float:
    if recall is None or (precision + recall) == 0:
        return 0.0
    return round(2 * precision * recall / (precision + recall), 4)


def mrr_at_k(fuentes_recuperadas: list[str], fuentes_relevantes: set[str]) -> float:
    """Calcula el Reciprocal Rank (1 / posicion del primer documento relevante)."""
    if not fuentes_recuperadas or not fuentes_relevantes:
        return 0.0
    for idx, fuente in enumerate(fuentes_recuperadas, start=1):
        if fuente in fuentes_relevantes:
            return round(1.0 / idx, 4)
    return 0.0


def calcular_groundedness_determinista(respuesta: str, evidencias: list[str]) -> float:
    """
    Mide que proporcion de los stems de contenido de la respuesta estan respaldados
    por el conjunto de evidencias recuperadas (sin llamadas adicionales al LLM).
    """
    stems_resp = tokenizar_y_normalizar_es(respuesta)
    if not stems_resp or not evidencias:
        return 0.0

    stems_evidencias: set[str] = set()
    for ev in evidencias:
        stems_evidencias.update(tokenizar_y_normalizar_es(ev))

    respaldados = sum(1 for s in stems_resp if s in stems_evidencias)
    return round(respaldados / len(stems_resp), 4)


def evaluar_caso_rag(
    pregunta: str,
    fuentes_recuperadas: list[str],
    fuentes_relevantes: set[str],
    referencia_texto: str = "",
    respuesta_texto: str = "",
    evidencias_texto: list[str] | None = None,
) -> dict:
    p = precision_at_k(fuentes_recuperadas, fuentes_relevantes)
    r = recall_at_k(fuentes_recuperadas, fuentes_relevantes)
    f1_rec = f1_recuperacion(p, r)
    mrr = mrr_at_k(fuentes_recuperadas, fuentes_relevantes)

    metricas_texto = (
        calcular_f1_texto_es(referencia_texto, respuesta_texto)
        if referencia_texto and respuesta_texto
        else {"precision": 0.0, "cobertura": 0.0, "f1": 0.0}
    )

    groundedness = (
        calcular_groundedness_determinista(respuesta_texto, evidencias_texto)
        if respuesta_texto and evidencias_texto
        else 0.0
    )

    return {
        "pregunta": pregunta,
        "precision_recuperacion": p,
        "recall_recuperacion": r,
        "f1_recuperacion": f1_rec,
        "mrr": mrr,
        "f1_texto_nltk": metricas_texto["f1"],
        "groundedness": groundedness,
        "fuentes_recuperadas": fuentes_recuperadas,
    }


def guardar_reporte_evaluacion(ruta_salida: str | Path, resultados: list[dict], k: int = 5) -> Path:
    destino = Path(ruta_salida)
    destino.parent.mkdir(parents=True, exist_ok=True)
    with destino.open("w", encoding="utf-8") as f:
        f.write(f"Fecha: {date.today()}\n")
        f.write(f"Configuracion: k={k} | Normalizacion: NLTK SnowballStemmer (spanish)\n\n")
        for r in resultados:
            rec_txt = "n/a" if r["recall_recuperacion"] is None else f"{r['recall_recuperacion']:.2f}"
            f.write(
                f"P_rec={r['precision_recuperacion']:.2f} | "
                f"R_rec={rec_txt} | "
                f"F1_rec={r['f1_recuperacion']:.2f} | "
                f"MRR={r['mrr']:.2f} | "
                f"F1_nltk={r['f1_texto_nltk']:.2f} | "
                f"Ground={r['groundedness']:.2f} | "
                f"{r['pregunta']}\n"
            )
    return destino


def evaluar_recuperacion_evidencias(
    evidencias_recuperadas: list[str],
    evidencias_relevantes: set[str],
    relevantes_por_diapositiva: dict[int, set[str]],
    k: int = 5,
) -> dict:
    """Evalua un ranking de evidencias padre contra referencias anotadas."""
    if type(k) is not int or k < 1:
        raise ValueError("k debe ser un entero positivo.")

    if not evidencias_relevantes:
        raise ValueError("El caso debe tener evidencias relevantes.")

    for slide_idx, referencias in relevantes_por_diapositiva.items():
        if type(slide_idx) is not int or slide_idx < 0:
            raise ValueError("Indice de diapositiva invalido.")

        if not referencias.issubset(evidencias_relevantes):
            raise ValueError(
                "Las referencias de la diapositiva deben pertenecer "
                "al conjunto de evidencias relevantes."
            )

    unicas = list(dict.fromkeys(evidencias_recuperadas))
    ranking = unicas[:k]
    recuperadas = set(ranking)
    aciertos = recuperadas & evidencias_relevantes

    precision = precision_at_k(ranking, evidencias_relevantes)
    recall = recall_at_k(ranking, evidencias_relevantes)

    detalle = {}
    sin_referencia = []

    for slide_idx, referencias in sorted(
        relevantes_por_diapositiva.items()
    ):
        if not referencias:
            sin_referencia.append(slide_idx)
            continue

        encontradas = referencias & recuperadas

        detalle[slide_idx] = {
            "relevantes": len(referencias),
            "recuperadas": len(encontradas),
            "recall": round(len(encontradas) / len(referencias), 4),
            "completa": referencias.issubset(recuperadas),
            "faltantes": sorted(referencias - recuperadas),
        }

    n_diapositivas = len(detalle)
    con_evidencia = sum(d["recuperadas"] > 0 for d in detalle.values())
    completas = sum(d["completa"] for d in detalle.values())

    return {
        "k": k,
        "k_efectivo": len(ranking),
        "duplicados": len(evidencias_recuperadas) - len(unicas),
        "evidencias_recuperadas": ranking,
        "evidencias_faltantes": sorted(evidencias_relevantes - recuperadas),
        "precision_recuperacion": precision,
        "precision_at_k_fijo": round(len(aciertos) / k, 4),
        "recall_recuperacion": recall,
        "f1_recuperacion": f1_recuperacion(precision, recall),
        "reciprocal_rank": mrr_at_k(ranking, evidencias_relevantes),
        "diapositivas_evaluadas": n_diapositivas,
        "diapositivas_sin_referencia": sin_referencia,
        "cobertura_parcial": (
            round(con_evidencia / n_diapositivas, 4)
            if n_diapositivas else None
        ),
        "cobertura_completa": (
            round(completas / n_diapositivas, 4)
            if n_diapositivas else None
        ),
        "recall_medio_diapositivas": (
            round(
                sum(d["recuperadas"] / d["relevantes"] for d in detalle.values())
                / n_diapositivas, 4
            )
            if n_diapositivas else None
        ),
        "detalle_diapositivas": detalle,
    }