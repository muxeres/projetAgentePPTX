import json
from pathlib import Path
from typing import TypedDict
import uuid

from langchain_chroma import Chroma
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_google_genai import ChatGoogleGenerativeAI, GoogleGenerativeAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from src.auditor_pptx import auditar_pptx_generado
from src.config import (
    CHROMA_DIR,
    LLM_MAX_REINTENTOS,
    LLM_TIMEOUT_SEGUNDOS,
    MODELO_EMBEDDINGS,
    MODELO_LLM,
)
from src.esquemas_pptx import InventarioPPTX, PlanMapeoStrict, ReporteAuditoriaPPTX
from src.ingesta_documentos import cargar_fuentes_seguras
from src.observabilidad_rag import (
    HandlerDeTrazabilidad,
    calcular_costo_usd,
    guardar_metrica_ejecucion,
    medir_etapa,
    trace_id_var,
)
from src.pptx_inspector import inspeccionar_plantilla
from src.pptx_writer import aplicar_plan_estricto
from src.prevencion_prompt_inyection import IntentoDeInyeccionError, detectar_inyeccion
from src.prompts.banco import PROMPT_P06_MAPEO_ESTRICTO, PROMPT_SISTEMA_ESTRICTO


class EstadoEnsamblaje(TypedDict, total=False):
    idea_central: str
    ruta_plantilla: str
    rutas_fuentes: list[str]
    ruta_salida: str
    coleccion: str
    k_rag: int
    inventario: dict
    descartados_seguridad: list[dict]
    contexto_rag: str
    citas_disponibles: dict[str, str]
    plan_mapeo: dict
    aprobado_humano: bool
    reporte_auditoria: dict
    tiempos_ms: dict[str, float]
    uso_tokens: dict[str, int]
    costo_usd: float


def _extraer_uso_tokens(raw_msg: object) -> dict[str, int]:
    """Extrae contadores de tokens desde AIMessage.usage_metadata de forma segura."""
    usage = getattr(raw_msg, "usage_metadata", None) or {}
    detalles_entrada = usage.get("input_token_details") or {}
    input_tokens = int(usage.get("input_tokens", 0) or 0)
    output_tokens = int(usage.get("output_tokens", 0) or 0)
    cached_tokens = int(detalles_entrada.get("cache_read", 0) or 0)
    total_tokens = int(usage.get("total_tokens", input_tokens + output_tokens) or 0)

    return {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cached_input_tokens": cached_tokens,
        "total_tokens": total_tokens,
    }


def nodo_ingesta_e_inventario(estado: EstadoEnsamblaje) -> EstadoEnsamblaje:
    if detectar_inyeccion(estado["idea_central"]):
        raise IntentoDeInyeccionError("Idea central bloqueada por patron de prompt injection.")

    tiempos = dict(estado.get("tiempos_ms", {}))
    with medir_etapa(tiempos, "inspeccion_pptx"):
        inventario: InventarioPPTX = inspeccionar_plantilla(estado["ruta_plantilla"])

    with medir_etapa(tiempos, "ingesta_y_indexado"):
        docs, descartados = cargar_fuentes_seguras(estado["rutas_fuentes"])
        splitter = RecursiveCharacterTextSplitter(chunk_size=400, chunk_overlap=50)
        chunks = splitter.split_documents(docs)
        ids = [f"{c.metadata['evidencia_id']}_{i}" for i, c in enumerate(chunks)]
        embeddings = GoogleGenerativeAIEmbeddings(model=MODELO_EMBEDDINGS)
        vs = Chroma(
            collection_name=estado.get("coleccion", "pptx_rag"),
            embedding_function=embeddings,
            persist_directory=str(CHROMA_DIR),
        )
        if chunks:
            vs.add_documents(documents=chunks, ids=ids)

        retriever = vs.as_retriever(search_kwargs={"k": estado.get("k_rag", 5)})
        recuperados = retriever.invoke(
            estado["idea_central"],
            config={"callbacks": [HandlerDeTrazabilidad()]},
        )

    lineas: list[str] = []
    citas: dict[str, str] = {}
    for doc in recuperados:
        ev_id = doc.metadata.get("evidencia_id", "sin_id")
        fuente = doc.metadata.get("fuente", "desconocida")
        loc = doc.metadata.get("localizador", "")
        lineas.append(f"[{ev_id}] ({fuente} | {loc}): {doc.page_content}")
        citas[ev_id] = f"{fuente} ({loc})"

    return {
        "inventario": inventario.model_dump(),
        "descartados_seguridad": descartados,
        "contexto_rag": "\n\n".join(lineas),
        "citas_disponibles": citas,
        "tiempos_ms": tiempos,
    }


def nodo_mapear_p06(estado: EstadoEnsamblaje) -> EstadoEnsamblaje:
    tiempos = dict(estado.get("tiempos_ms", {}))
    modelo = ChatGoogleGenerativeAI(
        model=MODELO_LLM,
        temperature=0,
        timeout=LLM_TIMEOUT_SEGUNDOS,
        max_retries=LLM_MAX_REINTENTOS,
    ).with_structured_output(PlanMapeoStrict, include_raw=True)

    mensajes = [
        SystemMessage(content=PROMPT_SISTEMA_ESTRICTO),
        HumanMessage(
            content=PROMPT_P06_MAPEO_ESTRICTO.format(
                idea_central=estado["idea_central"],
                inventario_json=json.dumps(estado["inventario"], ensure_ascii=False),
                contexto_rag=estado.get("contexto_rag", ""),
            )
        ),
    ]

    with medir_etapa(tiempos, "mapeo_llm_p06"):
        respuesta_cruda = modelo.invoke(
            mensajes,
            config={"callbacks": [HandlerDeTrazabilidad()]},
        )

    if respuesta_cruda.get("parsing_error") is not None:
        raise ValueError(
            f"Error al parsear PlanMapeoStrict: {respuesta_cruda['parsing_error']}"
        )

    plan: PlanMapeoStrict = respuesta_cruda["parsed"]
    uso_tokens = _extraer_uso_tokens(respuesta_cruda.get("raw"))
    costo_usd = calcular_costo_usd(
        tokens_entrada=uso_tokens["input_tokens"],
        tokens_salida=uso_tokens["output_tokens"],
    )

    return {
        "plan_mapeo": plan.model_dump(),
        "tiempos_ms": tiempos,
        "uso_tokens": uso_tokens,
        "costo_usd": costo_usd,
    }


def nodo_supervision_humana(estado: EstadoEnsamblaje) -> EstadoEnsamblaje:
    plan = PlanMapeoStrict.model_validate(estado["plan_mapeo"])
    if not plan.requiere_aprobacion_humana:
        return {"aprobado_humano": True}

    decision = interrupt(
        {
            "motivo": "Se detectaron bloqueos o desbordamientos en el mapeo P06.",
            "asignaciones_con_bloqueo": [
                a.model_dump() for a in plan.asignaciones if a.motivo_bloqueo or a.excede_capacidad
            ],
        }
    )
    return {"aprobado_humano": bool(decision)}


def nodo_escribir_y_auditar(estado: EstadoEnsamblaje) -> EstadoEnsamblaje:
    if not estado.get("aprobado_humano", False):
        reporte_rechazo = ReporteAuditoriaPPTX(
            ruta_salida=estado["ruta_salida"],
            estado_final="BLOQUEADO",
            cobertura_pct=0.0,
            errores=["Ejecucion detenida por rechazo humano en supervision."],
        )
        return {"reporte_auditoria": reporte_rechazo.model_dump()}

    tiempos = dict(estado.get("tiempos_ms", {}))
    plan = PlanMapeoStrict.model_validate(estado["plan_mapeo"])

    with medir_etapa(tiempos, "escritura_pptx"):
        aplicar_plan_estricto(estado["ruta_plantilla"], estado["ruta_salida"], plan)

    with medir_etapa(tiempos, "auditoria_p09"):
        reporte = auditar_pptx_generado(estado["ruta_plantilla"], estado["ruta_salida"], plan)

    guardar_metrica_ejecucion(
        {
            "idea_central": estado["idea_central"],
            "ruta_salida": estado["ruta_salida"],
            "estado_final": reporte.estado_final,
            "cobertura_pct": reporte.cobertura_pct,
            "tiempos_ms": tiempos,
            "uso_tokens": estado.get("uso_tokens", {}),
            "costo_usd": estado.get("costo_usd", 0.0),
            "descartados_seguridad": len(estado.get("descartados_seguridad", [])),
        }
    )

    return {
        "reporte_auditoria": reporte.model_dump(),
        "tiempos_ms": tiempos,
    }


def construir_grafo_ensamblador():
    grafo = StateGraph(EstadoEnsamblaje)
    grafo.add_node("ingesta_e_inventario", nodo_ingesta_e_inventario)
    grafo.add_node("mapear_p06", nodo_mapear_p06)
    grafo.add_node("supervision_humana", nodo_supervision_humana)
    grafo.add_node("escribir_y_auditar", nodo_escribir_y_auditar)

    grafo.add_edge(START, "ingesta_e_inventario")
    grafo.add_edge("ingesta_e_inventario", "mapear_p06")
    grafo.add_edge("mapear_p06", "supervision_humana")
    grafo.add_edge("supervision_humana", "escribir_y_auditar")
    grafo.add_edge("escribir_y_auditar", END)

    return grafo.compile(checkpointer=InMemorySaver())


def ejecutar_ensamblaje(
    idea_central: str,
    ruta_plantilla: str | Path,
    rutas_fuentes: list[str | Path],
    ruta_salida: str | Path,
    thread_id: str | None = None,
):
    token = trace_id_var.set(f"trace-{uuid.uuid4().hex[:8]}")
    try:
        app = construir_grafo_ensamblador()
        config = {"configurable": {"thread_id": thread_id or f"pptx-{uuid.uuid4().hex[:8]}"}}
        resultado = app.invoke(
            {
                "idea_central": idea_central,
                "ruta_plantilla": str(ruta_plantilla),
                "rutas_fuentes": [str(r) for r in rutas_fuentes],
                "ruta_salida": str(ruta_salida),
            },
            config=config,
        )
        return app, config, resultado
    finally:
        trace_id_var.reset(token)


def reanudar_supervision(app, config: dict, aprobar: bool):
    return app.invoke(Command(resume=aprobar), config=config)