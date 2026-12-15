from contextlib import asynccontextmanager
import logging
import os
from pathlib import Path
import re
import secrets
from threading import Lock
import uuid
from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from src.prevencion_prompt_inyection import IntentoDeInyeccionError
from api.archivos import TrabajoArchivos, crear_trabajo, obtener_trabajo
from api.errores import registrar
from api.esquemas import (
    RespuestaCargaArchivos,
    RespuestaClasificacion,
    RespuestaEnsamblaje,
    SolicitudClasificacion,
    SolicitudEnsamblaje,
    SolicitudEnsamblajeTrabajo,
    SolicitudSupervision,
)
from src.clasificador_intenciones import entrenar_y_evaluar_intenciones
from src.grafo_ensamblador import (
    construir_grafo_ensamblador,
    reanudar_supervision_por_thread,
)
from src.observabilidad_rag import trace_id_var, logger_rag
from src.prevencion_prompt_inyection import IntentoDeInyeccionError

RUTA_DATASET_INTENCIONES = Path("data/dataset_intenciones.csv")


def _formatear_resultado_grafo(
    resultado: dict,
    thread_id: str,
    trace_id: str,
) -> RespuestaEnsamblaje:
    raw_int = resultado.get("__interrupt__")

    if raw_int:
        detalle = (
            raw_int[0].value
            if isinstance(raw_int, (list, tuple))
            else raw_int
        )

        return RespuestaEnsamblaje(
            estado="PENDIENTE_SUPERVISION",
            thread_id=thread_id,
            trace_id=trace_id,
            descartados_seguridad=len(
                resultado.get("descartados_seguridad", [])
            ),
            uso_tokens=resultado.get("uso_tokens", {}),
            costo_usd=float(resultado.get("costo_usd", 0.0) or 0.0),
            tiempos_ms=resultado.get("tiempos_ms", {}),
            interrupcion=(
                detalle
                if isinstance(detalle, dict)
                else {"detalle": str(detalle)}
            ),
        )

    reporte = resultado.get("reporte_auditoria") or {}
    estado_auditoria = reporte.get("estado_final", "BLOQUEADO")

    if estado_auditoria == "APROBABLE":
        estado_api = "COMPLETADO"
    elif estado_auditoria == "BORRADOR":
        estado_api = "BORRADOR"
    else:
        estado_api = "BLOQUEADO"

    return RespuestaEnsamblaje(
        estado=estado_api,
        thread_id=thread_id,
        trace_id=trace_id,
        cobertura_pct=float(reporte.get("cobertura_pct", 0.0) or 0.0),
        descartados_seguridad=len(
            resultado.get("descartados_seguridad", [])
        ),
        uso_tokens=resultado.get("uso_tokens", {}),
        costo_usd=float(resultado.get("costo_usd", 0.0) or 0.0),
        tiempos_ms=resultado.get("tiempos_ms", {}),
        reporte_auditoria=reporte,
    )


logger = logging.getLogger(__name__)
bearer = HTTPBearer(auto_error=False)


def _autorizar_api(
    credenciales: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> None:
    clave = os.getenv("TEMPLATE_PILOT_API_KEY", "")

    if len(clave) < 32:
        raise HTTPException(
            503, "Clave de acceso API no configurada."
        )

    if credenciales is None or not secrets.compare_digest(
        credenciales.credentials.encode("utf-8"),
        clave.encode("utf-8"),
    ):
        raise HTTPException(
            401,
            "Credenciales invalidas.",
            headers={"WWW-Authenticate": "Bearer"},
        )


def _permitir_rutas_locales() -> None:
    if (
        os.getenv("TEMPLATE_PILOT_RUTAS_LOCALES") != "1"
        or os.getenv("TEMPLATE_PILOT_API_KEY")
    ):
        raise HTTPException(
            403, "Acceso mediante rutas locales deshabilitado."
        )


def _transicionar_trabajo(
    request: Request,
    id_trabajo: str,
    esperado: str,
    nuevo: str,
) -> None:
    with request.app.state.lock_trabajos:
        trabajos = request.app.state.trabajos

        if id_trabajo not in trabajos:
            raise HTTPException(
                404, "Trabajo no encontrado."
            )

        if trabajos[id_trabajo] != esperado:
            raise HTTPException(
                409, "Estado del trabajo incompatible."
            )

        trabajos[id_trabajo] = nuevo


def _guardar_estado_trabajo(
    request: Request,
    id_trabajo: str,
    estado: str,
) -> None:
    with request.app.state.lock_trabajos:
        request.app.state.trabajos[id_trabajo] = estado


def _procesar_trabajo(
    request: Request,
    trabajo: TrabajoArchivos,
    ejecutar,
) -> RespuestaEnsamblaje:
    trace_id = f"trace-{uuid.uuid4().hex[:8]}"
    token = trace_id_var.set(trace_id)

    try:
        resultado = ejecutar()

        respuesta = _formatear_resultado_grafo(
            resultado,
            thread_id=trabajo.id_trabajo,
            trace_id=trace_id,
        )

        if respuesta.estado in {"COMPLETADO", "BORRADOR"}:
            if not trabajo.salida.is_file():
                raise RuntimeError(
                    "La presentacion resultante no existe."
                )

        if respuesta.reporte_auditoria is not None:
            reporte = dict(respuesta.reporte_auditoria)
            reporte.pop("ruta_salida", None)

            respuesta = respuesta.model_copy(
                update={"reporte_auditoria": reporte}
            )

        _guardar_estado_trabajo(
            request,
            trabajo.id_trabajo,
            respuesta.estado,
        )

        logger_rag.info(
            "resultado_ensamblaje",
            extra={
                "extra_data": {
                    "id_trabajo": trabajo.id_trabajo,
                    "estado": respuesta.estado,
                    "cobertura_pct": respuesta.cobertura_pct,
                    "descartados_seguridad": respuesta.descartados_seguridad,
                    "http_status": 200,
                }
            },
        )

        return respuesta

    except IntentoDeInyeccionError as exc:
        _guardar_estado_trabajo(
            request, trabajo.id_trabajo, "ERROR"
        )

        logger_rag.warning(
            "prompt_injection_bloqueada",
            extra={
                "extra_data": {
                    "id_trabajo": trabajo.id_trabajo,
                    "estado": "BLOQUEADO",
                    "http_status": 400,
                }
            },
        )

        raise HTTPException(
            status_code=400,
            detail=(
                "Solicitud no permitida. Se ha detectado una posible "
                "inyeccion de prompt. El ensamblaje ha sido detenido."
            ),
        ) from exc

    except ValueError as exc:
        _guardar_estado_trabajo(
            request, trabajo.id_trabajo, "ERROR"
        )

        logger.exception("Error de procesamiento documental.")

        raise HTTPException(
            422, "No fue posible procesar los documentos."
        ) from exc

    except Exception as exc:
        _guardar_estado_trabajo(
            request, trabajo.id_trabajo, "ERROR"
        )

        logger.exception("Error de ensamblaje.")

        raise HTTPException(
            500, "Error interno de ensamblaje."
        ) from exc

    finally:
        trace_id_var.reset(token)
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

    app.state.trabajos = {}
    app.state.lock_trabajos = Lock()

    yield


app = FastAPI(
    title="Agente Ensamblador PPTX API",
    version="0.1.0",
    lifespan=lifespan,
)

registrar(app)


@app.get("/salud")
def salud(request: Request) -> dict[str, object]:
    return {
        "estado": "ok",
        "grafo_listo": (
            getattr(request.app.state, "grafo", None)
            is not None
        ),
        "clasificador_listo": (
            getattr(request.app.state, "clasificador", None)
            is not None
        ),
    }


@app.post(
    "/ensamblar",
    response_model=RespuestaEnsamblaje,
)
def ensamblar(
    solicitud: SolicitudEnsamblaje,
    request: Request,
) -> RespuestaEnsamblaje:
    _permitir_rutas_locales()

    plantilla = Path(solicitud.ruta_plantilla)

    if not plantilla.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Plantilla no encontrada: {plantilla}",
        )

    for fuente in solicitud.rutas_fuentes:
        if not Path(fuente).exists():
            raise HTTPException(
                status_code=404,
                detail=f"Fuente no encontrada: {fuente}",
            )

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
            config={
                "configurable": {
                    "thread_id": thread_id,
                }
            },
        )

        return _formatear_resultado_grafo(
            resultado,
            thread_id=thread_id,
            trace_id=trace_id,
        )

    finally:
        trace_id_var.reset(token)


@app.post(
    "/supervision/{thread_id}",
    response_model=RespuestaEnsamblaje,
)
def supervision(
    thread_id: str,
    decision: SolicitudSupervision,
    request: Request,
    credenciales: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> RespuestaEnsamblaje:
    if re.fullmatch(r"[0-9a-f]{32}", thread_id):
        _autorizar_api(credenciales)

        trabajo = obtener_trabajo(thread_id)

        _transicionar_trabajo(
            request,
            thread_id,
            "PENDIENTE_SUPERVISION",
            "PROCESANDO",
        )

        return _procesar_trabajo(
            request,
            trabajo,
            lambda: reanudar_supervision_por_thread(
                request.app.state.grafo,
                thread_id=thread_id,
                aprobar=decision.aprobar,
            ),
        )

    _permitir_rutas_locales()

    trace_id = f"trace-{uuid.uuid4().hex[:8]}"
    token = trace_id_var.set(trace_id)

    try:
        resultado = reanudar_supervision_por_thread(
            request.app.state.grafo,
            thread_id=thread_id,
            aprobar=decision.aprobar,
        )

        return _formatear_resultado_grafo(
            resultado,
            thread_id=thread_id,
            trace_id=trace_id,
        )

    except ValueError as exc:
        raise HTTPException(
            400, "Decision de supervision invalida."
        ) from exc

    finally:
        trace_id_var.reset(token)


@app.post(
    "/clasificar-intencion",
    response_model=RespuestaClasificacion,
)
def clasificar_intencion(
    solicitud: SolicitudClasificacion,
    request: Request,
) -> RespuestaClasificacion:
    modelo = getattr(
        request.app.state,
        "clasificador",
        None,
    )

    if modelo is None:
        raise HTTPException(
            status_code=503,
            detail=(
                "Clasificador de intenciones no disponible "
                "(dataset no encontrado)."
            ),
        )

    pred = str(modelo.predict([solicitud.texto])[0])
    probabilidad: float | None = None

    if hasattr(modelo, "predict_proba"):
        probs = modelo.predict_proba([solicitud.texto])[0]
        probabilidad = round(float(max(probs)), 4)

    return RespuestaClasificacion(
        clase_predicha=pred,
        probabilidad=probabilidad,
    )


@app.post(
    "/archivos",
    response_model=RespuestaCargaArchivos,
    status_code=201,
    dependencies=[Depends(_autorizar_api)],
)
def cargar_archivos(
    request: Request,
    plantilla: UploadFile = File(...),
    fuentes: list[UploadFile] = File(...),
) -> RespuestaCargaArchivos:
    trabajo = crear_trabajo(plantilla, fuentes)

    _guardar_estado_trabajo(
        request,
        trabajo.id_trabajo,
        "CARGADO",
    )

    return RespuestaCargaArchivos(
        id_trabajo=trabajo.id_trabajo,
        plantilla=plantilla.filename,
        fuentes=[
            fuente.name for fuente in trabajo.fuentes
        ],
    )


@app.post(
    "/ensamblar-trabajo",
    response_model=RespuestaEnsamblaje,
    dependencies=[Depends(_autorizar_api)],
)
def ensamblar_trabajo(
    solicitud: SolicitudEnsamblajeTrabajo,
    request: Request,
) -> RespuestaEnsamblaje:
    trabajo = obtener_trabajo(solicitud.id_trabajo)

    _transicionar_trabajo(
        request,
        trabajo.id_trabajo,
        "CARGADO",
        "PROCESANDO",
    )

    return _procesar_trabajo(
        request,
        trabajo,
        lambda: request.app.state.grafo.invoke(
            {
                "idea_central": solicitud.idea_central,
                "ruta_plantilla": str(trabajo.plantilla),
                "rutas_fuentes": [
                    str(fuente)
                    for fuente in trabajo.fuentes
                ],
                "ruta_salida": str(trabajo.salida),
                "coleccion": f"web-{trabajo.id_trabajo}",
            },
            config={
                "configurable": {
                    "thread_id": trabajo.id_trabajo,
                }
            },
        ),
    )


@app.get(
    "/descargar/{thread_id}",
    dependencies=[Depends(_autorizar_api)],
)
def descargar(
    thread_id: str,
    request: Request,
) -> FileResponse:
    trabajo = obtener_trabajo(thread_id)

    with request.app.state.lock_trabajos:
        estado = request.app.state.trabajos.get(thread_id)

    if estado is None:
        raise HTTPException(
            404, "Trabajo no encontrado."
        )

    if estado not in {"COMPLETADO", "BORRADOR"}:
        raise HTTPException(
            409, "La presentacion no esta disponible."
        )

    if not trabajo.salida.is_file():
        raise HTTPException(
            404, "Presentacion no encontrada."
        )

    nombre = (
        "presentacion_borrador.pptx"
        if estado == "BORRADOR"
        else "presentacion.pptx"
    )

    return FileResponse(
        path=trabajo.salida,
        filename=nombre,
        media_type=(
            "application/vnd.openxmlformats-officedocument"
            ".presentationml.presentation"
        ),
    )