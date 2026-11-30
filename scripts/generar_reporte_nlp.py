import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

from src.clasificador_intenciones import (
    cargar_dataset_intenciones,
    entrenar_y_evaluar_intenciones,
)
from src.matrices_nlp import (
    matriz_coocurrencia_lexica,
    matriz_similitud_coseno_prompts,
)
from src.nlp_espanol import analizar_banco_prompts

RUTA_BANCO_PROMPTS = Path("docs/Banco_Prompts_Presentaciones_Interactivo.md")
RUTA_DATASET_INTENCIONES = Path("data/dataset_intenciones.csv")
DIR_SALIDA = Path("outputs/evaluacion")


def _guardar_heatmap(
    df: pd.DataFrame,
    titulo: str,
    ruta_png: Path,
    fmt: str,
    cmap: str = "Blues",
    figsize: tuple[int, int] = (10, 8),
) -> None:
    fig, ax = plt.subplots(figsize=figsize)
    sns.heatmap(
        df,
        annot=True,
        fmt=fmt,
        cmap=cmap,
        linewidths=0.5,
        ax=ax,
    )
    ax.set_title(titulo)
    plt.xticks(rotation=45, ha="right")
    plt.yticks(rotation=0)
    plt.tight_layout()
    fig.savefig(ruta_png, dpi=150)
    plt.close(fig)


def generar_reporte_completo() -> None:
    DIR_SALIDA.mkdir(parents=True, exist_ok=True)

    # 1. Clasificador de intenciones y matriz de confusion
    _, reporte_clf = entrenar_y_evaluar_intenciones(
        RUTA_DATASET_INTENCIONES,
        test_size=0.3,
        random_state=42,
    )
    df_cm = pd.DataFrame(
        reporte_clf.matriz_confusion,
        index=reporte_clf.clases,
        columns=reporte_clf.clases,
    )
    df_cm.to_csv(DIR_SALIDA / "matriz_confusion_intenciones.csv", encoding="utf-8")
    (DIR_SALIDA / "metricas_intenciones.json").write_text(
        json.dumps(reporte_clf.model_dump(), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    _guardar_heatmap(
        df_cm,
        titulo="Matriz de confusion — Clasificador de intenciones (TF-IDF)",
        ruta_png=DIR_SALIDA / "matriz_confusion_intenciones.png",
        fmt="d",
        cmap="Blues",
        figsize=(9, 7),
    )

    # 2. Analisis NLP y matriz de similitud coseno de los 15 prompts
    reportes_prompts, freq_global = analizar_banco_prompts(RUTA_BANCO_PROMPTS, top_n=5)
    resumen_prompts = {
        "total_prompts": len(reportes_prompts),
        "top_20_tokens_globales": freq_global.most_common(20),
        "detalle_por_nodo": [r.model_dump() for r in reportes_prompts],
    }
    (DIR_SALIDA / "resumen_prompts_nltk.json").write_text(
        json.dumps(resumen_prompts, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    df_sim = matriz_similitud_coseno_prompts(RUTA_BANCO_PROMPTS)
    df_sim.to_csv(DIR_SALIDA / "matriz_similitud_prompts.csv", encoding="utf-8")
    _guardar_heatmap(
        df_sim,
        titulo="Similitud coseno TF-IDF — Banco de 15 prompts (P01..P15)",
        ruta_png=DIR_SALIDA / "matriz_similitud_prompts.png",
        fmt=".2f",
        cmap="YlOrRd",
        figsize=(11, 9),
    )

    # 3. Matriz de coocurrencia lexica sobre el corpus de intenciones
    df_intenciones = cargar_dataset_intenciones(RUTA_DATASET_INTENCIONES)
    df_cooc = matriz_coocurrencia_lexica(
        df_intenciones["texto"].tolist(),
        ventana=2,
        top_n=15,
    )
    df_cooc.to_csv(DIR_SALIDA / "matriz_coocurrencia_lexica.csv", encoding="utf-8")
    _guardar_heatmap(
        df_cooc,
        titulo="Matriz de coocurrencia lexica (ventana=2, top 15 tokens)",
        ruta_png=DIR_SALIDA / "matriz_coocurrencia_lexica.png",
        fmt="d",
        cmap="Greens",
        figsize=(10, 8),
    )

    print(f"Artefactos exportados en: {DIR_SALIDA.resolve()}")
    print(
        f"Intenciones -> Accuracy: {reporte_clf.accuracy} | "
        f"F1 macro: {reporte_clf.f1_macro}"
    )


if __name__ == "__main__":
    generar_reporte_completo()