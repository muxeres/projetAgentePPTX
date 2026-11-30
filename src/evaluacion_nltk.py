from collections import Counter
import re

import nltk
from nltk.corpus import stopwords
from nltk.stem import SnowballStemmer

STOPWORDS_FALLBACK_ES = {
    "a", "al", "algo", "algunas", "algunos", "ante", "antes", "como", "con",
    "contra", "cual", "cuando", "de", "del", "desde", "donde", "durante", "e",
    "el", "ella", "ellas", "ellos", "en", "entre", "era", "es", "esa", "esas",
    "ese", "eso", "esos", "esta", "estas", "este", "esto", "estos", "fue",
    "ha", "hacia", "hasta", "la", "las", "le", "les", "lo", "los", "mas", "me",
    "mi", "muy", "ni", "no", "nos", "o", "para", "pero", "por", "porque",
    "que", "se", "sin", "sobre", "su", "sus", "tambien", "te", "ti", "tiene",
    "un", "una", "unas", "uno", "unos", "y", "ya",
}

_STEMMER_ES = SnowballStemmer("spanish")


def obtener_stopwords_es() -> set[str]:
    """Obtiene stopwords en espanol desde NLTK o usa fallback local si no esta descargado."""
    try:
        return set(stopwords.words("spanish"))
    except LookupError:
        try:
            nltk.download("stopwords", quiet=True)
            return set(stopwords.words("spanish"))
        except Exception:
            return STOPWORDS_FALLBACK_ES


def tokenizar_y_normalizar_es(texto: str, quitar_stopwords: bool = True) -> list[str]:
    """Tokeniza, filtra stopwords y aplica SnowballStemmer en espanol."""
    if not isinstance(texto, str):
        raise TypeError(f"Se esperaba str, recibido {type(texto).__name__}")

    tokens = re.findall(r"[a-zA-ZáéíóúüñÁÉÍÓÚÜÑ0-9]+", texto.lower())
    if quitar_stopwords:
        sw = obtener_stopwords_es()
        tokens = [t for t in tokens if t not in sw]

    return [_STEMMER_ES.stem(t) for t in tokens]


def calcular_f1_texto_es(referencia: str, respuesta: str) -> dict[str, float]:
    """Calcula precision, cobertura y F1 tras tokenizar y aplicar stemming en espanol."""
    tokens_ref = tokenizar_y_normalizar_es(referencia)
    tokens_resp = tokenizar_y_normalizar_es(respuesta)

    if not tokens_ref or not tokens_resp:
        return {"precision": 0.0, "cobertura": 0.0, "f1": 0.0}

    interseccion = Counter(tokens_ref) & Counter(tokens_resp)
    coincidencias = sum(interseccion.values())

    precision = coincidencias / len(tokens_resp)
    cobertura = coincidencias / len(tokens_ref)
    f1 = (2 * precision * cobertura / (precision + cobertura)) if (precision + cobertura) > 0 else 0.0

    return {
        "precision": round(precision, 4),
        "cobertura": round(cobertura, 4),
        "f1": round(f1, 4),
    }