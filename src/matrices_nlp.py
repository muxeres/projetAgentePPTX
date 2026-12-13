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


def recuperar_lexicamente_multiple(
    consultas: list[str],
    documentos: dict[str, str],
    k: int = 5,
) -> dict[str, list[tuple[str, float]]]:
    """Recupera multiples consultas reutilizando una matriz TF-IDF."""
    if not isinstance(consultas, list) or any(
        not isinstance(consulta, str)
        for consulta in consultas
    ):
        raise TypeError(
            "Las consultas deben ser una lista de cadenas."
        )

    if type(k) is not int or k < 1:
        raise ValueError("k debe ser un entero positivo.")

    resultados_por_consulta: dict[
        str, list[tuple[str, float]]
    ] = {
        consulta: []
        for consulta in consultas
    }

    if not documentos or not resultados_por_consulta:
        return resultados_por_consulta

    consultas_validas = [
        consulta
        for consulta in resultados_por_consulta
        if tokenizar_terminos_rag(consulta)
    ]

    if not consultas_validas:
        return resultados_por_consulta

    identificadores = [
        cid
        for cid in sorted(documentos)
        if tokenizar_terminos_rag(documentos[cid])
    ]

    if not identificadores:
        return resultados_por_consulta

    vectorizador = TfidfVectorizer(
        analyzer=normalizar_para_recuperacion,
        lowercase=False,
        dtype=np.float64,
    )

    matriz_documentos = vectorizador.fit_transform(
        [documentos[cid] for cid in identificadores]
    )

    matriz_consultas = vectorizador.transform(
        consultas_validas
    )

    for indice, consulta in enumerate(consultas_validas):
        vector_consulta = matriz_consultas[indice:indice + 1]

        if vector_consulta.nnz == 0:
            continue

        similitudes = cosine_similarity(
            vector_consulta,
            matriz_documentos,
            dense_output=False,
        ).tocoo()

        ranking = [
            (identificadores[columna], float(puntuacion))
            for columna, puntuacion in zip(
                similitudes.col,
                similitudes.data,
                strict=True,
            )
            if puntuacion > 0.0
        ]

        ranking.sort(
            key=lambda resultado: (
                -resultado[1],
                resultado[0],
            )
        )

        resultados_por_consulta[consulta] = ranking[:k]

    return resultados_por_consulta


def recuperar_lexicamente(
    consulta: str,
    documentos: dict[str, str],
    k: int = 5,
) -> list[tuple[str, float]]:
    """Mantiene el contrato original de recuperacion individual."""
    if not isinstance(consulta, str):
        raise TypeError("La consulta debe ser una cadena.")

    return recuperar_lexicamente_multiple(
        consultas=[consulta],
        documentos=documentos,
        k=k,
    )[consulta]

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