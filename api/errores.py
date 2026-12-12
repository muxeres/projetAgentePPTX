import logging
from collections.abc import Mapping

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from src.prevencion_prompt_inyection import IntentoDeInyeccionError


logger = logging.getLogger(__name__)


CODIGOS_HTTP = {
    400: ("solicitud_invalida", "La solicitud no pudo ser procesada."),
    401: ("no_autorizado", "Se requiere autenticacion."),
    403: ("acceso_denegado", "Acceso no permitido."),
    404: ("no_encontrado", "Recurso no encontrado."),
    405: ("metodo_no_permitido", "Metodo HTTP no permitido."),
    409: ("conflicto", "La solicitud presenta un conflicto."),
    422: ("entrada_invalida", "La peticion no cumple el formato esperado."),
    500: ("error_interno", "Ocurrio un error interno inesperado."),
    503: ("servicio_no_disponible", "Servicio temporalmente no disponible."),
}


def error(
    estado: int,
    codigo: str,
    mensaje: str,
    *,
    headers: Mapping[str, str] | None = None,
    **extra,
) -> JSONResponse:
    return JSONResponse(
        status_code=estado,
        content={
            "codigo": codigo,
            "mensaje": mensaje,
            **extra,
        },
        headers=headers,
    )


async def error_http(
    request: Request,
    exc: StarletteHTTPException,
) -> JSONResponse:
    codigo, mensaje = CODIGOS_HTTP.get(
        exc.status_code,
        (
            f"http_{exc.status_code}",
            "No se pudo completar la solicitud.",
        ),
    )

    return error(
        exc.status_code,
        codigo,
        mensaje,
        headers=exc.headers,
    )


async def entrada_invalida(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    campos = []

    for e in exc.errors():
        partes = [str(p) for p in e["loc"][1:]]

        campos.append(
            {
                "campo": ".".join(partes) or "cuerpo",
                "problema": e["type"],
            }
        )

    return error(
        422,
        "entrada_invalida",
        "La peticion no cumple el formato esperado.",
        campos=campos,
    )


async def consulta_bloqueada(
    request: Request,
    exc: IntentoDeInyeccionError,
) -> JSONResponse:
    logger.warning("Consulta bloqueada por seguridad.")

    return error(
        400,
        "consulta_bloqueada",
        "La solicitud fue bloqueada por seguridad.",
    )


async def error_interno(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    logger.error(
        "Error interno. Metodo: %s. Tipo: %s",
        request.method,
        type(exc).__name__,
    )

    return error(
        500,
        "error_interno",
        "Ocurrio un error interno inesperado.",
    )


def registrar(app: FastAPI) -> None:
    app.add_exception_handler(
        StarletteHTTPException, error_http
    )
    app.add_exception_handler(
        RequestValidationError, entrada_invalida
    )
    app.add_exception_handler(
        IntentoDeInyeccionError, consulta_bloqueada
    )
    app.add_exception_handler(
        Exception, error_interno
    )