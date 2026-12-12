from functools import lru_cache

from langchain_google_genai import (
    ChatGoogleGenerativeAI,
    GoogleGenerativeAIEmbeddings,
)

from src.config import (
    MODELO_LLM,
    MODELO_EMBEDDINGS,
    LLM_TIMEOUT_SEGUNDOS,
    LLM_MAX_REINTENTOS,
)


@lru_cache(maxsize=1)
def obtener_modelo_chat() -> ChatGoogleGenerativeAI:
    return ChatGoogleGenerativeAI(
        model=MODELO_LLM,
        timeout=LLM_TIMEOUT_SEGUNDOS,
        max_retries=LLM_MAX_REINTENTOS,
    )


@lru_cache(maxsize=1)
def obtener_embeddings() -> GoogleGenerativeAIEmbeddings:
    return GoogleGenerativeAIEmbeddings(
        model=MODELO_EMBEDDINGS,
    )