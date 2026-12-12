from typing import Literal
from pydantic import BaseModel, Field, field_validator


class SlotPPTX(BaseModel):
    slide_idx: int = Field(ge=0, description="Indice base 0 de la diapositiva.")
    shape_id: int = Field(description="Identificador unico del shape dentro de la diapositiva.")
    nombre_shape: str = Field(description="Nombre interno del shape en la plantilla.")
    es_placeholder: bool = Field(description="Indica si el shape es un placeholder nativo.")
    placeholder_idx: int | None = Field(default=None, description="Indice del placeholder si aplica.")
    texto_actual: str = Field(default="", description="Texto actual presente en la plantilla.")
    max_chars_estimado: int = Field(gt=0, description="Capacidad estimada de caracteres sin desbordar.")


class InventarioPPTX(BaseModel):
    ruta_plantilla: str
    total_diapositivas: int = Field(ge=0)
    slots: list[SlotPPTX] = Field(default_factory=list)


class EvidenciaFuente(BaseModel):
    evidencia_id: str = Field(description="Identificador unico del chunk indexado.")
    fuente: str = Field(description="Nombre del archivo de origen.")
    localizador: str = Field(description="Hoja/fila, seccion o rango de lineas verificable.")
    texto_literal: str = Field(description="Contenido exacto extraido de la fuente.")
    hash_contenido: str = Field(description="Hash SHA-256 truncado del contenido.")


class AsignacionCampo(BaseModel):
    slide_idx: int = Field(ge=0)
    shape_id: int
    texto_propuesto: str = Field(default="", description="Texto a insertar en el slot.")
    citas_ids: list[str] = Field(default_factory=list, description="IDs de evidencias que respaldan el texto.")
    fuentes: list[str] = Field(default_factory=list, description="Nombres de archivos fuente citados.")
    excede_capacidad: bool = Field(default=False)
    motivo_bloqueo: str | None = Field(default=None)


class PlanMapeoStrict(BaseModel):
    idea_central: str
    asignaciones: list[AsignacionCampo] = Field(default_factory=list)
    campos_sin_destino: list[str] = Field(default_factory=list)
    requiere_aprobacion_humana: bool = Field(default=False)

    @field_validator("asignaciones")
    @classmethod
    def validar_asignaciones_unicas(
        cls,
        asignaciones: list[AsignacionCampo],
    ) -> list[AsignacionCampo]:
        destinos: set[tuple[int, int]] = set()

        for asignacion in asignaciones:
            destino = (asignacion.slide_idx, asignacion.shape_id)

            if destino in destinos:
                raise ValueError(
                    f"Asignacion duplicada: "
                    f"slide_idx={asignacion.slide_idx}, "
                    f"shape_id={asignacion.shape_id}."
                )

            destinos.add(destino)

        return asignaciones


class ResultadoPruebaAuditoria(BaseModel):
    nombre: str
    estado: Literal["PASS", "FAIL", "NOT_RUN"]
    detalle: str


class ReporteAuditoriaPPTX(BaseModel):
    ruta_salida: str
    estado_final: Literal["APROBABLE", "BORRADOR", "BLOQUEADO"]
    cobertura_pct: float = Field(ge=0.0, le=100.0)
    pruebas: list[ResultadoPruebaAuditoria] = Field(default_factory=list)
    errores: list[str] = Field(default_factory=list)