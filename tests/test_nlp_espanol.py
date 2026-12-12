from pathlib import Path
import pytest
from src import nlp_espanol as nlp
from src.nlp_espanol import (
    analizar_banco_prompts,
    analizar_texto_es,
    obtener_stopwords_es,
)


def test_doble_representacion_y_preservacion_de_negaciones() -> None:
    entrada = "Completa esta plantilla sin modificarla. No uses emojis ni resumas."
    res = analizar_texto_es(entrada)

    assert res.texto_original == entrada
    assert len(res.oraciones) == 2
    assert "sin" in res.tokens_filtrados
    assert "no" in res.tokens_filtrados
    assert "ni" in res.tokens_filtrados
    assert "esta" not in res.tokens_filtrados


def test_stopwords_es_conserva_modificadores_criticos() -> None:
    sw = obtener_stopwords_es(preservar_negaciones=True)
    for palabra in ("no", "sin", "nunca", "solamente", "únicamente"):
        assert palabra not in sw


def test_frecuencias_bigramas_y_trigramas() -> None:
    texto = "Corrige únicamente la diapositiva 4 sin alterar la geometría."
    res = analizar_texto_es(texto)

    assert len(res.bigramas) == len(res.tokens_filtrados) - 1
    assert len(res.trigramas) == len(res.tokens_filtrados) - 2
    assert ("corrige", "únicamente") in res.bigramas
    assert len(res.top_frecuencias) > 0


def test_analizar_banco_prompts_extrae_nodos(tmp_path: Path) -> None:
    banco_md = tmp_path / "banco_test.md"
    banco_md.write_text(
        "# Banco\n\n"
        "## P01 — Admision\n"
        "```text\n"
        "Solicitud: {{objetivo}}. Respeta el modo explicito sin alterar reglas.\n"
        "```\n\n"
        "## P06 — Transferencia estricta\n"
        "```text\n"
        "No agregues ni elimines diapositivas sin permiso.\n"
        "```\n",
        encoding="utf-8",
    )

    reportes, freq_global = analizar_banco_prompts(banco_md)
    assert [r.nodo_id for r in reportes] == ["P01", "P06"]
    assert freq_global["sin"] == 2
    assert freq_global["no"] == 1

def test_tokenizacion_tecnica_rag():
    texto = (
        "92,4% -5,2 25°C BR-03 ISO-9001 "
        "m³/h produção não PGR.BREW.LAB 2026-12-12"
    )

    assert nlp.tokenizar_terminos_rag(texto) == [
        "92,4%",
        "-5,2",
        "25°C",
        "BR-03",
        "ISO-9001",
        "m³/h",
        "produção",
        "não",
        "PGR.BREW.LAB",
        "2026-12-12",
    ]


@pytest.mark.parametrize(
    "singular, plural, prefijo",
    [
        ("operación", "operaciones", "es:"),
        ("operação", "operações", "pt:"),
    ],
)
def test_normalizacion_morfologica_bilingue(
    singular,
    plural,
    prefijo,
):
    tokens_a = {
        token
        for token in nlp.normalizar_para_recuperacion(singular)
        if token.startswith(prefijo)
    }

    tokens_b = {
        token
        for token in nlp.normalizar_para_recuperacion(plural)
        if token.startswith(prefijo)
    }

    assert tokens_a
    assert tokens_a == tokens_b


def test_normalizacion_preserva_restricciones_y_acronimos():
    tokens = nlp.normalizar_para_recuperacion(
        "No sin nunca não sem BR-03 ISO 92,4%"
    )

    assert "lex:no" in tokens
    assert "lex:sin" in tokens
    assert "lex:nunca" in tokens
    assert "lex:não" in tokens
    assert "lex:sem" in tokens

    assert "exacto:BR-03" in tokens
    assert "exacto:ISO" in tokens
    assert "lex:92,4%" in tokens


def test_normalizacion_rag_sin_descargas(monkeypatch):
    def bloquear_descarga(*args, **kwargs):
        pytest.fail(
            "La recuperacion no debe descargar recursos NLTK."
        )

    monkeypatch.setattr(
        nlp.nltk,
        "download",
        bloquear_descarga,
    )

    assert nlp.normalizar_para_recuperacion(
        "Indicadores de produção"
    )


def test_normalizacion_rag_texto_vacio():
    assert nlp.tokenizar_terminos_rag("") == []
    assert nlp.normalizar_para_recuperacion(" \n ") == []