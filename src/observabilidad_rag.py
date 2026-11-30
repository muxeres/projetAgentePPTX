from contextlib import contextmanager
import contextvars
from datetime import datetime, timezone
import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import sys
import time
import uuid

from langchain_core.callbacks import BaseCallbackHandler

from src.config import LOGS_DIR, TARIFA_ENTRADA_X1M, TARIFA_SALIDA_X1M
from src.prompts.banco import generar_huella

trace_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("trace_id", default=None)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "msg": record.getMessage(),
            "trace_id": trace_id_var.get(),
        }
        if hasattr(record, "extra_data"):
            payload.update(record.extra_data)
        return json.dumps(payload, ensure_ascii=False)


def configurar_logger(nombre: str = "rag_pptx") -> logging.Logger:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(nombre)
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        consola = logging.StreamHandler(sys.stdout)
        consola.setFormatter(JsonFormatter())
        archivo = RotatingFileHandler(LOGS_DIR / "rag_logs.jsonl", encoding="utf-8")
        archivo.setFormatter(JsonFormatter())
        logger.handlers = [consola, archivo]
    logger.propagate = False
    return logger


logger_rag = configurar_logger()


class HandlerDeTrazabilidad(BaseCallbackHandler):
    def on_chain_start(self, serialized, inputs, *, run_id, parent_run_id=None, **kwargs):
        if parent_run_id is None:
            logger_rag.info("inicio_cadena", extra={"extra_data": {"root_run_id": str(run_id)}})

    def on_retriever_start(self, serialized, query, *, run_id, parent_run_id=None, **kwargs):
        logger_rag.info(
            "retriever_start",
            extra={
                "extra_data": {
                    "run_id": str(run_id),
                    "query_len": len(query),
                    "query_hash": generar_huella(query),
                }
            },
        )

    def on_retriever_end(self, documents, *, run_id, parent_run_id=None, **kwargs):
        logger_rag.info(
            "retriever_end",
            extra={
                "extra_data": {
                    "n_documents": len(documents),
                    "huellas_docs": [generar_huella(d.page_content) for d in documents],
                }
            },
        )

    def on_chat_model_start(self, serialized, messages, *, run_id, parent_run_id=None, **kwargs):
        logger_rag.info(
            "llm_start",
            extra={"extra_data": {"run_id": str(run_id), "n_prompts": len(messages)}},
        )

    def on_llm_end(self, response, *, run_id, parent_run_id=None, **kwargs):
        texto = response.generations[0][0].text if response.generations else ""
        logger_rag.info(
            "llm_end",
            extra={
                "extra_data": {
                    "chars_respuesta": len(texto),
                    "respuesta_hash": generar_huella(texto),
                }
            },
        )


@contextmanager
def medir_etapa(tiempos: dict[str, float], etapa: str):
    inicio = time.perf_counter()
    yield
    tiempos[etapa] = round((time.perf_counter() - inicio) * 1000, 2)


def calcular_costo_usd(tokens_entrada: int, tokens_salida: int) -> float:
    costo_in = (tokens_entrada / 1_000_000) * TARIFA_ENTRADA_X1M
    costo_out = (tokens_salida / 1_000_000) * TARIFA_SALIDA_X1M
    return round(costo_in + costo_out, 6)


def guardar_metrica_ejecucion(registro: dict, ruta: Path | None = None) -> None:
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    destino = ruta or (LOGS_DIR / "registro_latencia_costo.jsonl")
    registro_con_ts = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "trace_id": trace_id_var.get() or f"trace-{uuid.uuid4().hex[:8]}",
        **registro,
    }
    with destino.open("a", encoding="utf-8") as f:
        f.write(json.dumps(registro_con_ts, ensure_ascii=False) + "\n")