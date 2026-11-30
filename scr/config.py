from pathlib import Path
import os
from typing import Any

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parents[1]
CHROMA_DIR = BASE_DIR / "chroma_db"
LOGS_DIR = BASE_DIR / "logs"
OUTPUT_DIR = BASE_DIR / "outputs"

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
MODELO_LLM = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
MODELO_EMBEDDINGS = os.getenv("GEMINI_EMBEDDING_MODEL", "models/gemini-embedding-001")

LLM_TIMEOUT_SEGUNDOS = int(os.getenv("LLM_TIMEOUT_SEGUNDOS", "30"))
LLM_MAX_REINTENTOS = int(os.getenv("LLM_MAX_REINTENTOS", "3"))

TARIFA_ENTRADA_X1M = float(os.getenv("TARIFA_ENTRADA_X1M", "0.30"))
TARIFA_SALIDA_X1M = float(os.getenv("TARIFA_SALIDA_X1M", "2.50"))


def extraer_texto_contenido(content: Any) -> str:
    """Normaliza la salida de ChatGoogleGenerativeAI a texto plano."""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        partes = [
            bloque.get("text", "")
            for bloque in content
            if isinstance(bloque, dict) and bloque.get("type") == "text"
        ]
        return "\n".join(p for p in partes if p).strip()
    return str(content).strip()