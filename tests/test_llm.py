from unittest.mock import Mock, sentinel

import pytest

from src import llm


@pytest.fixture(autouse=True)
def limpiar_cache_modelos():
    llm.obtener_modelo_chat.cache_clear()
    llm.obtener_embeddings.cache_clear()

    yield

    llm.obtener_modelo_chat.cache_clear()
    llm.obtener_embeddings.cache_clear()


def test_obtener_modelo_chat_reutiliza_instancia(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    constructor = Mock(return_value=sentinel.modelo_chat)

    monkeypatch.setattr(
        llm,
        "ChatGoogleGenerativeAI",
        constructor,
    )

    primero = llm.obtener_modelo_chat()
    segundo = llm.obtener_modelo_chat()

    assert primero is segundo
    assert primero is sentinel.modelo_chat

    constructor.assert_called_once_with(
        model=llm.MODELO_LLM,
        timeout=llm.LLM_TIMEOUT_SEGUNDOS,
        max_retries=llm.LLM_MAX_REINTENTOS,
    )


def test_obtener_embeddings_reutiliza_instancia(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    constructor = Mock(return_value=sentinel.embeddings)

    monkeypatch.setattr(
        llm,
        "GoogleGenerativeAIEmbeddings",
        constructor,
    )

    primero = llm.obtener_embeddings()
    segundo = llm.obtener_embeddings()

    assert primero is segundo
    assert primero is sentinel.embeddings

    constructor.assert_called_once_with(
        model=llm.MODELO_EMBEDDINGS,
    )