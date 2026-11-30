from contextlib import asynccontextmanager
from pathlib import Path
import uuid

from fastapi import FastAPI, HTTPException, Request

from api.esquemas import (
    RespuestaClasificacion,
    RespuestaEnsamblaje,
    SolicitudClasificacion,
    SolicitudEnsamblaje,
    SolicitudSupervision,
)
from src.clasificador_intenciones import entrenar_y_evaluar_intenciones
from src.grafo_ensamblador import (
    construir_grafo_ensamblador,
    reanudar_supervision_por_thread,
)
from src.observabilidad_rag import trace_id_var
from src.prevencion_prompt_inyection import IntentoDeInyeccionError

RUTA_DATASET_INTENCIONES = Path("data/dataset_intenciones.csv")


def _formatear_resultado_grafo(
    resultado: dict,
    thread_id: str,
    trace_id: str,
) -> RespuestaEnsamblaje:
    if "__interrupt__" in resultado:
        raw_int = resultado["__interrupt__"]
        detalle = raw_int[0].value if isinstance(raw_int, (list, tuple)) and raw_int else raw_int
        return RespuestaEnsamblaje(
            estado="PENDIENTE_SUPERVISION",
            thread_id=thread_id,
            trace_id=trace_id,
            descartados_seguridad=len(resultado.get("descartados_seguridad", [])),
            uso_tokens=resultado.get("uso_tokens", {}),
            costo_usd=float(resultado.get("costo_usd", 0.0) or 0.0),
            tiempos_ms=resultado.get("tiempos_ms", {}),
            interrupcion=detalle if isinstance(detalle, dict) else {"detalle": str(detalle)},
        )

    reporte = resultado.get("reporte_auditoria") or {}
    estado_auditoria = reporte.get("estado_final", "BLOQUEADO")
    estado_api = "BLOQUEADO" if estado_auditoria == "BLOQUEADO" else "COMPLETADO"

    return RespuestaEnsamblaje(
        estado=estado_api,
        thread_id=thread_id,
        trace_id=trace_id,
        cobertura_pct=float(reporte.get("cobertura_pct", 0.0) or 0.0),
        descartados_seguridad=len(resultado.get("descartados_seguridad", [])),
        uso_tokens=resultado.get("uso_tokens", {}),
        costo_usd=float(resultado.get("costo_usd", 0.0) or 0.0),
        tiempos_ms=resultado.get("tiempos_ms", {}),
        reporte_auditoria=reporte,
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.grafo = construir_grafo_ensamblador()
    app.state.clasificador = None
    if RUTA_DATASET_INTENCIONES.exists():
        pipeline, _ = entrenar_y_evaluar_intenciones(
            RUTA_DATASET_INTENCIONES,
            test_size=0.3,
            random_state=42,
        )
        app.state.clasificador = pipeline
    yield


app = FastAPI(
    title="Agente Ensamblador PPTX API",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/salud")
def salud(request: Request) -> dict[str, object]:
    return {
        "estado": "ok",
        "grafo_listo": getattr(request.app.state, "grafo", None) is not None,
        "clasificador_listo": getattr(request.app.state, "clasificador", None) is not None,
    }


@app.post("/ensamblar", response_model=RespuestaEnsamblaje)
def ensamblar(solicitud: SolicitudEnsamblaje, request: Request) -> RespuestaEnsamblaje:
    plantilla = Path(solicitud.ruta_plantilla)
    if not plantilla.exists():
        raise HTTPException(status_code=404, detail=f"Plantilla no encontrada: {plantilla}")

    for fuente in solicitud.rutas_fuentes:
        if not Path(fuente).exists():
            raise HTTPException(status_code=404, detail=f"Fuente no encontrada: {fuente}")

    thread_id = solicitud.thread_id or f"pptx-{uuid.uuid4().hex[:8]}"
    trace_id = f"trace-{uuid.uuid4().hex[:8]}"
    token = trace_id_var.set(trace_id)

    try:
        resultado = request.app.state.grafo.invoke(
            {
                "idea_central": solicitud.idea_central,
                "ruta_plantilla": str(plantilla),
                "rutas_fuentes": solicitud.rutas_fuentes,
                "ruta_salida": solicitud.ruta_salida,
            },
            config={"configurable": {"thread_id": thread_id}},
        )
        return _formatear_resultado_grafo(resultado, thread_id=thread_id, trace_id=trace_id)
    except IntentoDeInyeccionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Error al ejecutar ensamblaje: {exc}") from exc
    finally:
        trace_id_var.reset(token)


@app.post("/supervision/{thread_id}", response_model=RespuestaEnsamblaje)
def supervision(
    thread_id: str,
    decision: SolicitudSupervision,
    request: Request,
) -> RespuestaEnsamblaje:
    trace_id = f"trace-{uuid.uuid4().hex[:8]}"
    token = trace_id_var.set(trace_id)
    try:
        resultado = reanudar_supervision_por_thread(
            request.app.state.grafo,
            thread_id=thread_id,
            aprobar=decision.aprobar,
        )
        return _formatear_resultado_grafo(resultado, thread_id=thread_id, trace_id=trace_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Error al reanudar supervision en thread '{thread_id}': {exc}",
        ) from exc
    finally:
        trace_id_var.reset(token)


@app.post("/clasificar-intencion", response_model=RespuestaClasificacion)
def clasificar_intencion(
    solicitud: SolicitudClasificacion,
    request: Request,
) -> RespuestaClasificacion:
    modelo = getattr(request.app.state, "clasificador", None)
    if modelo is None:
        raise HTTPException(
            status_code=503,
            detail="Clasificador de intenciones no disponible (dataset no encontrado).",
        )

    pred = str(modelo.predict([solicitud.texto])[0])
    probabilidad: float | None = None
    if hasattr(modelo, "predict_proba"):
        probs = modelo.predict_proba([solicitud.texto])[0]
        probabilidad = round(float(max(probs)), 4)

    return RespuestaClasificacion(clase_predicha=pred, probabilidad=probabilidad)