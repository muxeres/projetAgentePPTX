from pathlib import Path
from pptx import Presentation

from src.esquemas_pptx import (
    PlanMapeoStrict,
    ReporteAuditoriaPPTX,
    ResultadoPruebaAuditoria,
)


def auditar_pptx_generado(
    ruta_plantilla: str | Path,
    ruta_salida: str | Path,
    plan: PlanMapeoStrict,
) -> ReporteAuditoriaPPTX:
    """Audita de forma determinista el artefacto generado frente a la plantilla original."""
    origen = Path(ruta_plantilla)
    destino = Path(ruta_salida)
    pruebas: list[ResultadoPruebaAuditoria] = []
    errores: list[str] = []

    if not destino.exists():
        return ReporteAuditoriaPPTX(
            ruta_salida=str(destino),
            estado_final="BLOQUEADO",
            cobertura_pct=0.0,
            pruebas=[
                ResultadoPruebaAuditoria(
                    nombre="reapertura_archivo",
                    estado="FAIL",
                    detalle=f"El archivo de salida no existe: {destino}",
                )
            ],
            errores=[f"Archivo inexistente: {destino}"],
        )

    prs_orig = Presentation(str(origen))
    prs_out = Presentation(str(destino))

    pruebas.append(
        ResultadoPruebaAuditoria(
            nombre="reapertura_archivo",
            estado="PASS",
            detalle="Archivo reabierto correctamente con python-pptx.",
        )
    )

    mismo_slides = len(prs_orig.slides) == len(prs_out.slides)
    pruebas.append(
        ResultadoPruebaAuditoria(
            nombre="conteo_diapositivas",
            estado="PASS" if mismo_slides else "FAIL",
            detalle=f"Original: {len(prs_orig.slides)} | Salida: {len(prs_out.slides)}",
        )
    )
    if not mismo_slides:
        errores.append("El numero de diapositivas fue alterado.")

    geometria_ok = True
    for s_orig, s_out in zip(prs_orig.slides, prs_out.slides):
        if len(s_orig.shapes) != len(s_out.shapes):
            geometria_ok = False
            errores.append("Se agregaron o eliminaron shapes en una diapositiva.")
            break
        for sh_o, sh_n in zip(s_orig.shapes, s_out.shapes):
            if (sh_o.left, sh_o.top, sh_o.width, sh_o.height) != (
                sh_n.left,
                sh_n.top,
                sh_n.width,
                sh_n.height,
            ):
                geometria_ok = False
                errores.append(f"Geometria alterada en shape_id={sh_o.shape_id}.")
                break

    pruebas.append(
        ResultadoPruebaAuditoria(
            nombre="geometria_protegida",
            estado="PASS" if geometria_ok else "FAIL",
            detalle="Geometria y conteo de shapes intactos." if geometria_ok else "Se detectaron cambios geometricos.",
        )
    )

    esperadas = [a for a in plan.asignaciones if not a.motivo_bloqueo and a.texto_propuesto.strip()]
    insertadas = 0
    for asig in esperadas:
        slide = prs_out.slides[asig.slide_idx]
        for shape in slide.shapes:
            if shape.shape_id == asig.shape_id and shape.has_text_frame:
                if asig.texto_propuesto.strip() in shape.text_frame.text:
                    insertadas += 1
                break

    cobertura = round((insertadas / len(esperadas)) * 100.0, 2) if esperadas else 100.0
    pruebas.append(
        ResultadoPruebaAuditoria(
            nombre="cobertura_asignaciones",
            estado="PASS" if cobertura == 100.0 else "FAIL",
            detalle=f"Insertadas {insertadas}/{len(esperadas)} asignaciones ({cobertura}%).",
        )
    )

    if errores or any(p.estado == "FAIL" for p in pruebas):
        estado_final = "BLOQUEADO" if errores else "BORRADOR"
    else:
        estado_final = "APROBABLE"

    return ReporteAuditoriaPPTX(
        ruta_salida=str(destino),
        estado_final=estado_final,
        cobertura_pct=cobertura,
        pruebas=pruebas,
        errores=errores,
    )