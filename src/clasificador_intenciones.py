from pathlib import Path

import pandas as pd
from pydantic import BaseModel, Field
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

from src.nlp_espanol import analizar_texto_es

CLASES_INTENCION: tuple[str, ...] = (
    "AUDITORIA",
    "CONFIGURAR",
    "CONSULTAR",
    "CREACION",
    "ESTRICTO",
    "RECUPERAR_MEMORIA",
    "REVISION",
)


class ReporteClasificacionIntenciones(BaseModel):
    total_muestras: int
    muestras_train: int
    muestras_test: int
    clases: list[str]
    accuracy: float
    precision_macro: float
    recall_macro: float
    f1_macro: float
    matriz_confusion: list[list[int]] = Field(default_factory=list)


def _tokenizar_para_tfidf(texto: str) -> list[str]:
    """Usa la capa NLP en espanol conservando negaciones y aplicando stemming."""
    return analizar_texto_es(
        texto,
        quitar_stopwords=True,
        preservar_negaciones=True,
    ).stems


def cargar_dataset_intenciones(ruta_csv: str | Path) -> pd.DataFrame:
    """Carga y valida contrato basico del dataset etiquetado de intenciones."""
    ruta = Path(ruta_csv)
    if not ruta.exists():
        raise FileNotFoundError(f"Dataset de intenciones no encontrado: {ruta}")

    df = pd.read_csv(ruta, encoding="utf-8")
    columnas_requeridas = {"texto", "clase"}
    if not columnas_requeridas.issubset(df.columns):
        raise ValueError(f"El CSV debe incluir las columnas {columnas_requeridas}")

    if df["texto"].isna().any() or df["clase"].isna().any():
        raise ValueError("El dataset contiene valores nulos en 'texto' o 'clase'.")

    df["texto"] = df["texto"].astype(str).str.strip()
    df["clase"] = df["clase"].astype(str).str.strip()

    clases_invalidas = set(df["clase"].unique()) - set(CLASES_INTENCION)
    if clases_invalidas:
        raise ValueError(f"Clases no permitidas en dataset: {sorted(clases_invalidas)}")

    return df


def construir_pipeline_intenciones(random_state: int = 42) -> Pipeline:
    return Pipeline(
        steps=[
            (
                "tfidf",
                TfidfVectorizer(
                    tokenizer=_tokenizar_para_tfidf,
                    token_pattern=None,
                    ngram_range=(1, 2),
                    sublinear_tf=True,
                ),
            ),
            (
                "clf",
                LogisticRegression(
                    max_iter=1000,
                    class_weight="balanced",
                    random_state=random_state,
                ),
            ),
        ]
    )


def entrenar_y_evaluar_intenciones(
    ruta_csv: str | Path,
    test_size: float = 0.3,
    random_state: int = 42,
) -> tuple[Pipeline, ReporteClasificacionIntenciones]:
    """Entrena solo en train (split estratificado) y evalua metricas macro en test."""
    df = cargar_dataset_intenciones(ruta_csv)

    X_train, X_test, y_train, y_test = train_test_split(
        df["texto"],
        df["clase"],
        test_size=test_size,
        stratify=df["clase"],
        random_state=random_state,
    )

    pipeline = construir_pipeline_intenciones(random_state=random_state)
    pipeline.fit(X_train, y_train)
    y_pred = pipeline.predict(X_test)

    clases_ordenadas = list(CLASES_INTENCION)
    cm = confusion_matrix(y_test, y_pred, labels=clases_ordenadas)

    reporte = ReporteClasificacionIntenciones(
        total_muestras=len(df),
        muestras_train=len(X_train),
        muestras_test=len(X_test),
        clases=clases_ordenadas,
        accuracy=round(float(accuracy_score(y_test, y_pred)), 4),
        precision_macro=round(
            float(precision_score(y_test, y_pred, average="macro", zero_division=0)), 4
        ),
        recall_macro=round(
            float(recall_score(y_test, y_pred, average="macro", zero_division=0)), 4
        ),
        f1_macro=round(
            float(f1_score(y_test, y_pred, average="macro", zero_division=0)), 4
        ),
        matriz_confusion=cm.tolist(),
    )

    return pipeline, reporte