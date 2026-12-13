import hashlib
import json
from pathlib import Path
from typing import TypedDict
import uuid
from langchain_core.documents import Document
from langchain_chroma import Chroma
from langchain_core.messages import SystemMessage
from langchain_core.prompts import ChatPromptTemplate #refactor
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from src.auditor_pptx import auditar_pptx_generado
from src.config import CHROMA_DIR, MODELO_EMBEDDINGS
from src.llm import obtener_modelo_chat, obtener_embeddings
from src.esquemas_pptx import InventarioPPTX, PlanMapeoStrict, ReporteAuditoriaPPTX
from src.ingesta_documentos import cargar_fuentes_seguras
from src.observabilidad_rag import (
    HandlerDeTrazabilidad,
    calcular_costo_usd,
    guardar_metrica_ejecucion,
    medir_etapa,
    trace_id_var,
)
from src.matrices_nlp import (
    recuperar_lexicamente,
    recuperar_lexicamente_multiple,
    fusionar_rankings_rrf,
)
from src.pptx_inspector import inspeccionar_plantilla
from src.pptx_writer import aplicar_plan_estricto
from src.prevencion_prompt_inyection import IntentoDeInyeccionError, detectar_inyeccion
from src.prompts.banco import PROMPT_P06_MAPEO_ESTRICTO, PROMPT_SISTEMA_ESTRICTO

VERSION_PROMPT_P06 = "v1.0.0"
HUELLA_PROMPT_P06 = hashlib.sha256(
    (PROMPT_SISTEMA_ESTRICTO + "\n---\n" + PROMPT_P06_MAPEO_ESTRICTO).encode("utf-8")
).hexdigest()[:12]
PLANTILLA_PROMPT_P06 = ChatPromptTemplate.from_messages(
    [
        SystemMessage(content=PROMPT_SISTEMA_ESTRICTO),
        ("human", PROMPT_P06_MAPEO_ESTRICTO),
    ]
)
VERSION_INDICE_RAG = "v2"
CHUNK_SIZE = 400
CHUNK_OVERLAP = 50
TAMANO_LOTE_INDICE = 100
MAX_CONTEXTO_RAG_CARACTERES = 24_000

class EstadoEnsamblaje(TypedDict, total=False):
    idea_central: str
    ruta_plantilla: str
    rutas_fuentes: list[str]
    ruta_salida: str
    coleccion: str
    k_rag: int
    usar_inventario_rag: bool
    estado_indice: str
    prompt_version: str
    prompt_huella: str
    inventario: dict
    descartados_seguridad: list[dict]
    contexto_rag: str
    metricas_contexto: dict[str, int | bool]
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

def _preparar_chunks(
    documentos: list[Document],
) -> list[Document]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
    )

    chunks: list[Document] = []

    for documento in documentos:
        evidencia_id = documento.metadata["evidencia_id"]

        fragmentos = splitter.split_documents(
            [documento]
        )

        for numero, fragmento in enumerate(
            fragmentos, start=1
        ):
            identidad = json.dumps(
                [
                    evidencia_id,
                    numero,
                    fragmento.page_content,
                ],
                ensure_ascii=False,
                separators=(",", ":"),
            )

            chunk_id = "ck_" + hashlib.sha256(
                identidad.encode("utf-8")
            ).hexdigest()

            fragmento.metadata["chunk_id"] = chunk_id
            fragmento.metadata["chunk_numero"] = numero

            chunks.append(fragmento)

    return chunks


def _nombre_coleccion_rag(coleccion_base: str) -> str:
    configuracion = json.dumps(
        [
            coleccion_base,
            VERSION_INDICE_RAG,
            MODELO_EMBEDDINGS,
            CHUNK_SIZE,
            CHUNK_OVERLAP,
        ],
        ensure_ascii=False,
        separators=(",", ":"),
    )

    huella = hashlib.sha256(
        configuracion.encode("utf-8")
    ).hexdigest()[:32]

    return f"pptx_rag_{VERSION_INDICE_RAG}_{huella}"


def _planificar_consultas_inventario(
    idea_central: str,
    inventario: InventarioPPTX,
) -> dict[str, list[int]]:
    """Agrupa consultas lexicas por diapositiva y conserva la consulta global."""
    consulta_global_normalizada = " ".join(idea_central.split())

    if not consulta_global_normalizada:
        raise ValueError("La idea central no puede estar vacia.")

    textos_por_diapositiva: dict[int, list[str]] = {}

    for slot in inventario.slots:
        texto = " ".join(slot.texto_actual.split())

        if texto:
            textos_por_diapositiva.setdefault(
                slot.slide_idx, []
            ).append(texto)

    consultas: dict[str, list[int]] = {idea_central: []}

    for slide_idx in range(inventario.total_diapositivas):
        textos = dict.fromkeys(
            textos_por_diapositiva.get(slide_idx, [])
        )

        consulta = "\n".join(textos)

        if (
            not consulta
            or " ".join(consulta.split()) == consulta_global_normalizada
        ):
            consulta = idea_central

        consultas.setdefault(consulta, []).append(slide_idx)

    return consultas

def _seleccionar_evidencias_por_cobertura(
    ranking_global: list[str],
    rankings_locales: dict[str, list[str]],
    chunks_por_id: dict[str, Document],
    k: int,
) -> list[Document]:
    """Selecciona evidencias padre sin repetirlas y con cupo global."""
    if type(k) is not int or k < 1:
        raise ValueError("k debe ser un entero positivo.")

    for ranking in (ranking_global, *rankings_locales.values()):
        if any(cid not in chunks_por_id for cid in ranking):
            raise RuntimeError(
                "Fragmento fuera del alcance documental."
            )

    seleccionados: list[Document] = []
    padres_seleccionados: set[str] = set()

    def agregar(cid: str) -> None:
        documento = chunks_por_id[cid]
        padre = documento.metadata["evidencia_id"]

        if padre in padres_seleccionados or len(seleccionados) >= k:
            return

        seleccionados.append(documento)
        padres_seleccionados.add(padre)

    cupo_global = (k + 1) // 2

    for cid in ranking_global:
        agregar(cid)

        if len(seleccionados) >= cupo_global:
            break

    for ranking in rankings_locales.values():
        if len(seleccionados) >= k:
            break

        if ranking:
            agregar(ranking[0])

    for cid in ranking_global:
        if len(seleccionados) >= k:
            break

        agregar(cid)

    return seleccionados

def _construir_contexto_rag(
    documentos: list[Document],
    recuperados: list[Document],
) -> tuple[str, dict[str, str]]:
    evidencias_por_id = {
        documento.metadata["evidencia_id"]: documento
        for documento in documentos
    }

    lineas: list[str] = []
    citas: dict[str, str] = {}

    caracteres = 0

    for fragmento in recuperados:
        evidencia_id = fragmento.metadata["evidencia_id"]

        if evidencia_id in citas:
            continue

        evidencia = evidencias_por_id.get(evidencia_id)

        if evidencia is None:
            raise RuntimeError(
                "La evidencia recuperada no pertenece "
                "a las fuentes de la ejecucion actual."
            )

        fuente = evidencia.metadata["fuente"]
        localizador = evidencia.metadata["localizador"]

        bloque = (
            f"[{evidencia_id}] "
            f"({fuente} | {localizador}):\n"
            f"{evidencia.page_content}"
        )

        caracteres += len(bloque)

        if lineas:
            caracteres += 2

        if caracteres > MAX_CONTEXTO_RAG_CARACTERES:
            raise ValueError(
                "El contexto documental supera el limite "
                "permitido. Se requiere una seleccion "
                "mas especifica de evidencias."
            )

        lineas.append(bloque)

        citas[evidencia_id] = (
            f"{fuente} ({localizador})"
        )

    return "\n\n".join(lineas), citas


def nodo_ingesta_e_inventario(estado: EstadoEnsamblaje) -> EstadoEnsamblaje:
    if detectar_inyeccion(estado["idea_central"]):
        raise IntentoDeInyeccionError("Idea central bloqueada por patron de prompt injection.")
    usar_inventario_rag = estado.get("usar_inventario_rag", False)
    if type(usar_inventario_rag) is not bool:
        raise ValueError("usar_inventario_rag debe ser un booleano.")
    
    tiempos = dict(estado.get("tiempos_ms", {}))
    with medir_etapa(tiempos, "inspeccion_pptx"):
        inventario: InventarioPPTX = inspeccionar_plantilla(estado["ruta_plantilla"])

    estado_indice = "indice_reutilizado"

    with medir_etapa(tiempos, "ingesta_y_indexado"):
        docs, descartados = cargar_fuentes_seguras(
            estado["rutas_fuentes"]
        )

        chunks = _preparar_chunks(docs)

        if not chunks:
            raise ValueError(
                "No existen evidencias documentales validas "
                "para realizar el ensamblaje."
            )

        chunks_por_id = {
            chunk.metadata["chunk_id"]: chunk
            for chunk in chunks
        }

        ids = list(chunks_por_id)
        ids_activos = set(ids)

        k = estado.get("k_rag", 5)

        if type(k) is not int or k < 1:
            raise ValueError(
                "k_rag debe ser un entero positivo."
            )

        vs = Chroma(
            collection_name=_nombre_coleccion_rag(
                estado.get("coleccion", "pptx_rag")
            ),
            embedding_function=obtener_embeddings(),
            persist_directory=str(CHROMA_DIR),
        )

        ids_existentes: set[str] = set()

        for inicio in range(
            0, len(ids), TAMANO_LOTE_INDICE
        ):
            lote = ids[
                inicio:inicio + TAMANO_LOTE_INDICE
            ]

            resultado = vs.get(
                ids=lote,
                include=[],
            )

            ids_existentes.update(
                resultado.get("ids", [])
            )

        ids_nuevos = [
            cid for cid in ids
            if cid not in ids_existentes
        ]

        for inicio in range(
            0, len(ids_nuevos), TAMANO_LOTE_INDICE
        ):
            lote = ids_nuevos[
                inicio:inicio + TAMANO_LOTE_INDICE
            ]

            vs.add_documents(
                documents=[
                    chunks_por_id[cid]
                    for cid in lote
                ],
                ids=lote,
            )

        if ids_nuevos:
            estado_indice = (
                "indice_creado"
                if not ids_existentes
                else "indice_actualizado"
            )

    k_candidatos = min(k, len(ids))

    with medir_etapa(tiempos, "recuperacion_vectorial"):
        retriever = vs.as_retriever(
            search_kwargs={
                "k": k_candidatos,
                "filter": {
                    "chunk_id": {
                        "$in": ids,
                    },
                },
            }
        )

        documentos_vectoriales = retriever.invoke(
            estado["idea_central"],
            config={
                "callbacks": [HandlerDeTrazabilidad()],
            },
        )

        ranking_vectorial: list[str] = []

        for documento in documentos_vectoriales:
            cid = documento.metadata.get("chunk_id")

            if cid not in chunks_por_id:
                raise RuntimeError(
                    "Fragmento vectorial fuera del alcance documental."
                )

            original = chunks_por_id[cid]

            if documento.page_content != original.page_content:
                raise RuntimeError(
                    "Inconsistencia en la integridad del fragmento."
                )

            ranking_vectorial.append(cid)

    with medir_etapa(tiempos, "recuperacion_lexica"):
        corpus_lexico = {
            cid: documento.page_content
            for cid, documento in chunks_por_id.items()
        }

        rankings_locales: dict[str, list[str]] = {}

        if usar_inventario_rag:
            consultas = _planificar_consultas_inventario(
                estado["idea_central"],
                inventario,
            )

            resultados_por_consulta = recuperar_lexicamente_multiple(
                consultas=list(consultas),
                documentos=corpus_lexico,
                k=k_candidatos,
            )

            resultados_lexicos = resultados_por_consulta[
                estado["idea_central"]
            ]

            rankings_locales = {
                consulta: [cid for cid, _ in resultados]
                for consulta, resultados in resultados_por_consulta.items()
                if consulta != estado["idea_central"]
            }
        else:
            resultados_lexicos = recuperar_lexicamente(
                consulta=estado["idea_central"],
                documentos=corpus_lexico,
                k=k_candidatos,
            )

        ranking_lexico = [cid for cid, _ in resultados_lexicos]

        if any(
            cid not in chunks_por_id
            for ranking in (ranking_lexico, *rankings_locales.values())
            for cid in ranking
        ):
            raise RuntimeError(
                "Fragmento lexico fuera del alcance documental."
            )

    with medir_etapa(tiempos, "fusion_rrf"):
        ranking_fusionado = fusionar_rankings_rrf(
            ranking_vectorial=ranking_vectorial,
            ranking_lexico=ranking_lexico,
            k=2 * k_candidatos if usar_inventario_rag else k,
            constante_rrf=60,
        )

    with medir_etapa(tiempos, "seleccion_evidencias"):
        if usar_inventario_rag:
            recuperados = _seleccionar_evidencias_por_cobertura(
                ranking_global=[cid for cid, _ in ranking_fusionado],
                rankings_locales=rankings_locales,
                chunks_por_id=chunks_por_id,
                k=k,
            )
        else:
            recuperados = [
                chunks_por_id[cid]
                for cid, _ in ranking_fusionado
            ]

        if not recuperados:
            raise ValueError(
                "No se recuperaron evidencias documentales validas."
            )

    with medir_etapa(tiempos, "reconstruccion_contexto_rag"):
        contexto_rag, citas = _construir_contexto_rag(
            documentos=docs,
            recuperados=recuperados,
        )

    return {
        "estado_indice": estado_indice,
        "prompt_version": VERSION_PROMPT_P06,
        "prompt_huella": HUELLA_PROMPT_P06,
        "inventario": inventario.model_dump(),
        "descartados_seguridad": descartados,
        "contexto_rag": contexto_rag,
        "citas_disponibles": citas,
        "tiempos_ms": tiempos,
    }


def nodo_mapear_p06(estado: EstadoEnsamblaje) -> EstadoEnsamblaje:
    tiempos = dict(estado.get("tiempos_ms", {}))
    modelo = obtener_modelo_chat().with_structured_output(
        PlanMapeoStrict,
        include_raw=True,
    )

    inventario_json = json.dumps(
        estado["inventario"],
        ensure_ascii=False,
        separators=(",", ":"),
    )

    contexto_rag = estado.get("contexto_rag", "")

    mensajes = PLANTILLA_PROMPT_P06.format_messages(
        idea_central=estado["idea_central"],
        inventario_json=inventario_json,
        contexto_rag=contexto_rag,
    )

    metricas_contexto: dict[str, int | bool] = {
        "caracteres_inventario": len(inventario_json),
        "caracteres_contexto_rag": len(contexto_rag),
        "caracteres_texto_mensajes": sum(
            len(mensaje.content)
            for mensaje in mensajes
            if isinstance(mensaje.content, str)
        ),
        "evidencias_disponibles": len(
            estado.get("citas_disponibles", {})
        ),
    }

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
    mensaje_crudo = respuesta_cruda.get("raw")

    uso_tokens = _extraer_uso_tokens(mensaje_crudo)

    metadatos_uso = getattr(
        mensaje_crudo,
        "usage_metadata",
        None,
    ) or {}

    metricas_contexto["tokens_entrada_reportados"] = (
        metadatos_uso.get("input_tokens") is not None
    )
    costo_usd = calcular_costo_usd(
        tokens_entrada=uso_tokens["input_tokens"],
        tokens_salida=uso_tokens["output_tokens"],
    )

    return {
        "plan_mapeo": plan.model_dump(),
        "metricas_contexto": metricas_contexto,
        "tiempos_ms": tiempos,
        "uso_tokens": uso_tokens,
        "costo_usd": costo_usd,
    }


def nodo_supervision_humana(estado: EstadoEnsamblaje) -> EstadoEnsamblaje:  # impedir aprobaciones humanas involuntarias
    plan = PlanMapeoStrict.model_validate(estado["plan_mapeo"])

    asignaciones_con_bloqueo = [
        a.model_dump()
        for a in plan.asignaciones
        if a.motivo_bloqueo or a.excede_capacidad
    ]

    if not plan.requiere_aprobacion_humana and not asignaciones_con_bloqueo:
        return {"aprobado_humano": True}

    decision = interrupt(
        {
            "motivo": "El mapeo P06 requiere supervision humana.",
            "asignaciones_con_bloqueo": asignaciones_con_bloqueo,
        }
    )

    if not isinstance(decision, bool):
        raise ValueError("La decision debe ser un booleano.")

    return {"aprobado_humano": decision}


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
            "trace_id": trace_id_var.get(),
            "idea_central_len": len(estado.get("idea_central", "")),
            "estado_indice": estado.get("estado_indice", "desconocido"),
            "prompt_version": estado.get("prompt_version", VERSION_PROMPT_P06),
            "prompt_huella": estado.get("prompt_huella", HUELLA_PROMPT_P06),
            "ruta_salida": estado["ruta_salida"],
            "estado_final": reporte.estado_final,
            "cobertura_pct": reporte.cobertura_pct,
            "n_fuentes_citadas": len(estado.get("citas_disponibles", {})),
            "modo_recuperacion": (
                "inventario"
                if estado.get("usar_inventario_rag", False)
                else "global"
            ),
            "metricas_contexto": estado.get(
                "metricas_contexto", {}
            ),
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
    if not isinstance(aprobar, bool):
        raise ValueError("La aprobacion debe ser un booleano.")

    return app.invoke(Command(resume=aprobar), config=config)


def reanudar_supervision_por_thread(app, thread_id: str, aprobar: bool):
    if not thread_id or not thread_id.strip():
        raise ValueError("thread_id no puede estar vacio.")

    config = {"configurable": {"thread_id": thread_id.strip()}}

    return reanudar_supervision(app, config, aprobar)   
"""Comportamiento esperado
Decisión recibida	Antes	Después
True	Aprobado	Aprobado
False	Rechazado	Rechazado
'False' Aprobado	Error
'No'	Aprobado	Error
1	    Aprobado	Error
None	Rechazado	Error"""