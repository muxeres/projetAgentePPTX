from pathlib import Path
import re
from unicodedata import normalize

import nltk
from nltk.corpus import stopwords
from nltk.probability import FreqDist
from nltk.stem import SnowballStemmer
from nltk.tokenize import sent_tokenize, word_tokenize
from nltk.util import bigrams, trigrams
from pydantic import BaseModel, Field


STOPWORDS_FALLBACK_ES: frozenset[str] = frozenset(
    {
        "a", "al", "algo", "algunas", "algunos", "ante", "antes", "como", "con",
        "cual", "cuando", "de", "del", "desde", "donde", "durante", "e", "el",
        "ella", "ellas", "ellos", "en", "entre", "era", "es", "esa", "esas",
        "ese", "eso", "esos", "esta", "estas", "este", "esto", "estos", "fue",
        "ha", "hacia", "hasta", "la", "las", "le", "les", "lo", "los", "me",
        "mi", "nos", "o", "para", "pero", "por", "porque", "que", "se", "sobre",
        "su", "sus", "tambien", "te", "ti", "tiene", "un", "una", "unas", "uno",
        "unos", "y", "ya",
    }
)


NEGACIONES_Y_MODIFICADORES_ES: frozenset[str] = frozenset(
    {
        "no", "sin", "nunca", "ni", "nada", "jamas", "jamás", "tampoco",
        "solo", "sólo", "solamente", "unicamente", "únicamente",
        "exclusivamente", "contra", "excepto", "salvo", "muy", "mas", "más",
        "menos",
    }
)


_PATRON_PALABRA = re.compile(
    r"^[a-zA-ZáéíóúüñÁÉÍÓÚÜÑ0-9]+$"
)

_PATRON_SECCION_PROMPT = re.compile(
    r"^##\s+(P\d{2})\s+[—-]\s+(.+?)\s*$\n```text\n(.*?)\n```",
    re.MULTILINE | re.DOTALL,
)

_STEMMER_ES = SnowballStemmer("spanish")
_STEMMER_PT = SnowballStemmer("portuguese")

_PATRON_TERMINO_RAG = re.compile(
    r"\d{4}-\d{2}-\d{2}"
    r"|\d{1,2}/\d{1,2}/\d{2,4}(?!\d)"
    r"|[+\-−]?\d+(?:[.,]\d+)*(?:[ \t]?(?:%|°[CFcf]))?"
    r"|[^\W\d_]\w*(?:[./-]\w+)*"
)


class AnalisisTextoES(BaseModel):
    """Conserva el literal fuente y expone el analisis NLP."""

    texto_original: str
    oraciones: list[str] = Field(default_factory=list)
    tokens: list[str] = Field(default_factory=list)
    tokens_filtrados: list[str] = Field(default_factory=list)
    stems: list[str] = Field(default_factory=list)
    top_frecuencias: list[tuple[str, int]] = Field(default_factory=list)
    bigramas: list[tuple[str, str]] = Field(default_factory=list)
    trigramas: list[tuple[str, str, str]] = Field(default_factory=list)


class AnalisisPromptNodo(BaseModel):
    nodo_id: str
    titulo: str
    total_oraciones: int
    total_tokens: int
    total_tokens_filtrados: int
    top_frecuencias: list[tuple[str, int]] = Field(default_factory=list)
    top_bigramas: list[tuple[tuple[str, str], int]] = Field(
        default_factory=list
    )


def asegurar_recursos_nltk() -> None:
    """Descarga recursos Punkt y stopwords si no estan disponibles."""
    recursos = (
        ("tokenizers/punkt_tab/spanish", "punkt_tab"),
        ("corpora/stopwords", "stopwords"),
    )

    for ruta_recurso, nombre_paquete in recursos:
        try:
            nltk.data.find(ruta_recurso)

        except LookupError:
            try:
                nltk.download(nombre_paquete, quiet=True)

            except OSError:
                continue


def obtener_stopwords_es(
    preservar_negaciones: bool = True,
) -> set[str]:
    """Devuelve stopwords preservando negaciones y modificadores."""
    try:
        base = set(stopwords.words("spanish"))

    except LookupError:
        asegurar_recursos_nltk()

        try:
            base = set(stopwords.words("spanish"))

        except (LookupError, OSError):
            base = set(STOPWORDS_FALLBACK_ES)

    if preservar_negaciones:
        base -= NEGACIONES_Y_MODIFICADORES_ES

    return base


def segmentar_oraciones_es(texto: str) -> list[str]:
    if not isinstance(texto, str):
        raise TypeError(
            f"Se esperaba str, recibido {type(texto).__name__}"
        )

    texto_limpio = texto.strip()

    if not texto_limpio:
        return []

    try:
        return sent_tokenize(
            texto_limpio,
            language="spanish",
        )

    except LookupError:
        asegurar_recursos_nltk()

        try:
            return sent_tokenize(
                texto_limpio,
                language="spanish",
            )

        except (LookupError, OSError):
            return [
                s.strip()
                for s in re.split(
                    r"(?<=[.!?])\s+",
                    texto_limpio,
                )
                if s.strip()
            ]


def tokenizar_palabras_es(texto: str) -> list[str]:
    if not isinstance(texto, str):
        raise TypeError(
            f"Se esperaba str, recibido {type(texto).__name__}"
        )

    if not texto.strip():
        return []

    try:
        crudos = word_tokenize(
            texto.lower(),
            language="spanish",
        )

    except LookupError:
        asegurar_recursos_nltk()

        try:
            crudos = word_tokenize(
                texto.lower(),
                language="spanish",
            )

        except (LookupError, OSError):
            crudos = re.findall(
                r"[a-zA-ZáéíóúüñÁÉÍÓÚÜÑ0-9]+",
                texto.lower(),
            )

    return [
        tok
        for tok in crudos
        if _PATRON_PALABRA.match(tok)
    ]


def tokenizar_terminos_rag(texto: str) -> list[str]:
    """Extrae terminos linguisticos y tecnicos para recuperacion."""
    if not isinstance(texto, str):
        raise TypeError(
            f"Se esperaba str, recibido {type(texto).__name__}"
        )

    return _PATRON_TERMINO_RAG.findall(
        normalize("NFC", texto)
    )


def normalizar_para_recuperacion(texto: str) -> list[str]:
    """Genera caracteristicas lexicas y stems en espanol y portugues."""
    caracteristicas: list[str] = []

    for termino in tokenizar_terminos_rag(texto):
        termino = re.sub(r"[ \t]+", "", termino)
        normalizado = termino.casefold()

        caracteristicas.append(
            f"lex:{normalizado}"
        )

        es_palabra_natural = (
            termino.isalpha()
            and len(termino) > 2
            and (
                termino.islower()
                or termino.istitle()
            )
        )

        if es_palabra_natural:
            caracteristicas.append(
                f"es:{_STEMMER_ES.stem(normalizado)}"
            )

            caracteristicas.append(
                f"pt:{_STEMMER_PT.stem(normalizado)}"
            )

        elif termino != normalizado:
            caracteristicas.append(
                f"exacto:{termino}"
            )

    return caracteristicas


def analizar_texto_es(
    texto: str,
    quitar_stopwords: bool = True,
    preservar_negaciones: bool = True,
    top_n: int = 10,
) -> AnalisisTextoES:
    """
    Genera la doble representacion del texto en espanol:
    - texto_original intacto para ejecucion y trazabilidad documental.
    - oraciones, tokens, stems, frecuencias y n-gramas para analisis.
    """
    oraciones = segmentar_oraciones_es(texto)
    tokens = tokenizar_palabras_es(texto)

    if quitar_stopwords:
        sw = obtener_stopwords_es(
            preservar_negaciones=preservar_negaciones
        )

        tokens_filtrados = [
            t for t in tokens
            if t not in sw
        ]

    else:
        tokens_filtrados = list(tokens)

    stems = [
        _STEMMER_ES.stem(t)
        for t in tokens_filtrados
    ]

    fdist = FreqDist(tokens_filtrados)

    return AnalisisTextoES(
        texto_original=texto,
        oraciones=oraciones,
        tokens=tokens,
        tokens_filtrados=tokens_filtrados,
        stems=stems,
        top_frecuencias=fdist.most_common(top_n),
        bigramas=list(bigrams(tokens_filtrados)),
        trigramas=list(trigrams(tokens_filtrados)),
    )


def cargar_prompts_desde_markdown(
    ruta_md: str | Path,
) -> dict[str, tuple[str, str]]:
    """Extrae los bloques P01..P15 del banco de prompts."""
    ruta = Path(ruta_md)

    if not ruta.exists():
        raise FileNotFoundError(
            f"Archivo de banco de prompts no encontrado: {ruta}"
        )

    contenido = ruta.read_text(encoding="utf-8")

    prompts: dict[str, tuple[str, str]] = {}

    for match in _PATRON_SECCION_PROMPT.finditer(contenido):
        nodo_id = match.group(1).strip()
        titulo = match.group(2).strip()
        cuerpo = match.group(3).strip()

        prompts[nodo_id] = (titulo, cuerpo)

    return prompts


def analizar_banco_prompts(
    ruta_md: str | Path,
    top_n: int = 5,
) -> tuple[list[AnalisisPromptNodo], FreqDist]:
    """Analiza los prompts y devuelve frecuencias por nodo y globales."""
    prompts = cargar_prompts_desde_markdown(ruta_md)

    reportes: list[AnalisisPromptNodo] = []
    tokens_globales: list[str] = []

    for nodo_id, (titulo, cuerpo) in prompts.items():
        cuerpo_sin_vars = re.sub(
            r"\{\{.*?\}\}",
            "",
            cuerpo,
        )

        analisis = analizar_texto_es(
            cuerpo_sin_vars,
            top_n=top_n,
        )

        tokens_globales.extend(
            analisis.tokens_filtrados
        )

        freq_bi = FreqDist(analisis.bigramas)

        reportes.append(
            AnalisisPromptNodo(
                nodo_id=nodo_id,
                titulo=titulo,
                total_oraciones=len(analisis.oraciones),
                total_tokens=len(analisis.tokens),
                total_tokens_filtrados=len(
                    analisis.tokens_filtrados
                ),
                top_frecuencias=analisis.top_frecuencias,
                top_bigramas=freq_bi.most_common(top_n),
            )
        )

    return reportes, FreqDist(tokens_globales)