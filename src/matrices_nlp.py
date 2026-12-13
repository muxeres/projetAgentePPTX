from collections import Counter
from pathlib import Path
import re

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from src.nlp_espanol import (
    analizar_texto_es,
    cargar_prompts_desde_markdown,
    normalizar_para_recuperacion,
    tokenizar_terminos_rag,
)


def _stems_para_vectorizador(texto: str) -> list[str]:
    return analizar_texto_es(
        texto,
        quitar_stopwords=True,
        preservar_negaciones=True,
    ).stems


def matriz_similitud_coseno_prompts(
    ruta_md: str | Path,
) -> pd.DataFrame:
    """Calcula la matriz de similitud coseno TF-IDF entre los prompts."""
    prompts = cargar_prompts_desde_markdown(ruta_md)

    if not prompts:
        raise ValueError(
            f"No se encontraron prompts P01..P15 en {ruta_md}"
        )

    etiquetas = list(prompts.keys())

    cuerpos = [
        re.sub(r"\{\{.*?\}\}", "", cuerpo)
        for _, cuerpo in prompts.values()
    ]

    vectorizador = TfidfVectorizer(
        tokenizer=_stems_para_vectorizador,
        token_pattern=None,
        ngram_range=(1, 2),
    )

    matriz_tfidf = vectorizador.fit_transform(cuerpos)

    similitud = np.round(
        cosine_similarity(matriz_tfidf),
        4,
    )

    return pd.DataFrame(
        similitud,
        index=etiquetas,
        columns=etiquetas,
    )


def matriz_coocurrencia_lexica(
    textos: list[str],
    ventana: int = 2,
    top_n: int = 15,
) -> pd.DataFrame:
    """Construye la matriz simetrica de coocurrencia lexica."""
    secuencias = [
        analizar_texto_es(
            t,
            quitar_stopwords=True,
            preservar_negaciones=True,
        ).tokens_filtrados
        for t in textos
    ]

    conteo_global = Counter(
        tok
        for seq in secuencias
        for tok in seq
    )

    vocabulario = [
        tok
        for tok, _ in conteo_global.most_common(top_n)
    ]

    indice = {
        tok: i
        for i, tok in enumerate(vocabulario)
    }

    matriz = np.zeros(
        (len(vocabulario), len(vocabulario)),
        dtype=int,
    )

    for seq in secuencias:
        for pos, tok in enumerate(seq):
            if tok not in indice:
                continue

            i = indice[tok]
            fin = min(len(seq), pos + ventana + 1)

            for vecino_pos in range(pos + 1, fin):
                vecino = seq[vecino_pos]

                if vecino in indice and vecino != tok:
                    j = indice[vecino]

                    matriz[i, j] += 1
                    matriz[j, i] += 1

    return pd.DataFrame(
        matriz,
        index=vocabulario,
        columns=vocabulario,
    )


def recuperar_lexicamente(
    consulta: str,
    documentos: dict[str, str],
    k: int = 5,
) -> list[tuple[str, float]]:
    """Ordena documentos autorizados mediante TF-IDF y similitud coseno."""
    if not isinstance(consulta, str):
        raise TypeError("La consulta debe ser una cadena.")

    if type(k) is not int or k < 1:
        raise ValueError("k debe ser un entero positivo.")

    if not documentos or not tokenizar_terminos_rag(consulta):
        return []

    identificadores = [
        identificador
        for identificador in sorted(documentos)
        if tokenizar_terminos_rag(documentos[identificador])
    ]

    if not identificadores:
        return []

    textos = [
        documentos[identificador]
        for identificador in identificadores
    ]

    vectorizador = TfidfVectorizer(
        analyzer=normalizar_para_recuperacion,
        lowercase=False,
        dtype=np.float64,
    )

    matriz_documentos = vectorizador.fit_transform(textos)
    matriz_consulta = vectorizador.transform([consulta])

    if matriz_consulta.nnz == 0:
        return []

    puntuaciones = cosine_similarity(
        matriz_consulta,
        matriz_documentos,
    ).ravel()

    resultados = [
        (identificador, float(puntuacion))
        for identificador, puntuacion in zip(
            identificadores,
            puntuaciones,
            strict=True,
        )
        if puntuacion > 0.0
    ]

    resultados.sort(
        key=lambda resultado: (
            -resultado[1],
            resultado[0],
        )
    )

    return resultados[:k]

def fusionar_rankings_rrf(
    ranking_vectorial: list[str],
    ranking_lexico: list[str],
    k: int = 5,
    constante_rrf: int = 60,
) -> list[tuple[str, float]]:
    """Combina rankings mediante Reciprocal Rank Fusion."""
    if type(k) is not int or k < 1:
        raise ValueError("k debe ser un entero positivo.")

    if type(constante_rrf) is not int or constante_rrf < 1:
        raise ValueError(
            "constante_rrf debe ser un entero positivo."
        )

    puntuaciones: dict[str, float] = {}

    for ranking in (ranking_vectorial, ranking_lexico):
        if len(ranking) != len(set(ranking)):
            raise ValueError(
                "El ranking contiene identificadores duplicados."
            )

        for posicion, identificador in enumerate(ranking, start=1):
            puntuaciones[identificador] = (
                puntuaciones.get(identificador, 0.0)
                + 1.0 / (constante_rrf + posicion)
            )

    resultados = sorted(
        puntuaciones.items(),
        key=lambda resultado: (
            -resultado[1],
            resultado[0],
        ),
    )

    return resultados[:k]