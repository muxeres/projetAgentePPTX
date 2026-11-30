from datetime import date
from pathlib import Path

from src.evaluacion_nltk import calcular_f1_texto_es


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


def evaluar_caso_rag(
    pregunta: str,
    fuentes_recuperadas: list[str],
    fuentes_relevantes: set[str],
    referencia_texto: str = "",
    respuesta_texto: str = "",
) -> dict:
    p = precision_at_k(fuentes_recuperadas, fuentes_relevantes)
    r = recall_at_k(fuentes_recuperadas, fuentes_relevantes)
    f1_rec = f1_recuperacion(p, r)

    metricas_texto = (
        calcular_f1_texto_es(referencia_texto, respuesta_texto)
        if referencia_texto and respuesta_texto
        else {"precision": 0.0, "cobertura": 0.0, "f1": 0.0}
    )

    return {
        "pregunta": pregunta,
        "precision_recuperacion": p,
        "recall_recuperacion": r,
        "f1_recuperacion": f1_rec,
        "f1_texto_nltk": metricas_texto["f1"],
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
                f"F1_nltk={r['f1_texto_nltk']:.2f} | "
                f"{r['pregunta']}\n"
            )
    return destino