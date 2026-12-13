from pathlib import Path
from typing import Literal
from pydantic import BaseModel, Field, StrictBool, field_validator
from pydantic import ConfigDict

class SolicitudEnsamblaje(BaseModel):
    idea_central: str = Field(..., min_length=3, max_length=1500)
    ruta_plantilla: str = Field(..., min_length=1)
    rutas_fuentes: list[str] = Field(..., min_length=1)
    ruta_salida: str = Field(default="outputs/presentacion_api.pptx", min_length=1)
    thread_id: str | None = Field(default=None, max_length=120)

    @field_validator("ruta_plantilla", "ruta_salida")
    @classmethod
    def validar_ruta_no_vacia(cls, valor: str) -> str:
        limpia = valor.strip()
        if not limpia:
            raise ValueError("La ruta no puede estar vacia.")
        return limpia

    @field_validator("rutas_fuentes")
    @classmethod
    def validar_fuentes(cls, rutas: list[str]) -> list[str]:
        limpias = [r.strip() for r in rutas if r and r.strip()]
        if not limpias:
            raise ValueError("Debe indicar al menos una ruta de fuente valida.")
        return limpias


class SolicitudSupervision(BaseModel):
    aprobar: StrictBool


class RespuestaEnsamblaje(BaseModel):
    estado: Literal["COMPLETADO", "PENDIENTE_SUPERVISION", "BLOQUEADO", "BORRADOR"]
    thread_id: str
    trace_id: str
    cobertura_pct: float = 0.0
    descartados_seguridad: int = 0
    uso_tokens: dict[str, int] = Field(default_factory=dict)
    costo_usd: float = 0.0
    tiempos_ms: dict[str, float] = Field(default_factory=dict)
    interrupcion: dict | None = None
    reporte_auditoria: dict | None = None


class SolicitudClasificacion(BaseModel):
    texto: str = Field(..., min_length=1, max_length=2000)


class RespuestaClasificacion(BaseModel):
    clase_predicha: str
    probabilidad: float | None = None

class SolicitudEnsamblajeTrabajo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id_trabajo: str = Field(
        strict=True,
        min_length=32,
        max_length=32,
        pattern=r"^[0-9a-f]{32}$",
    )

    idea_central: str = Field(
        strict=True,
        min_length=3,
        max_length=1500,
    )

    @field_validator("idea_central", mode="before")
    @classmethod
    def limpiar_idea(cls, valor):
        return valor.strip() if isinstance(valor, str) else valor


class RespuestaCargaArchivos(BaseModel):
    id_trabajo: str = Field(
        min_length=32,
        max_length=32,
        pattern=r"^[0-9a-f]{32}$",
    )

    plantilla: str
    fuentes: list[str] = Field(min_length=1)