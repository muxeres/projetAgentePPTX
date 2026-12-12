from pathlib import Path
from pptx import Presentation
from src.esquemas_pptx import PlanMapeoStrict


def _reemplazar_texto_preservando_formato(shape, nuevo_texto: str) -> None:
    """Reemplaza el texto en el primer run para conservar tipografia, color y tamano."""
    tf = shape.text_frame
    if not tf.paragraphs:
        tf.text = nuevo_texto
        return

    primer_parrafo = tf.paragraphs[0]
    if primer_parrafo.runs:
        primer_parrafo.runs[0].text = nuevo_texto
        for run in primer_parrafo.runs[1:]:
            run.text = ""
    else:
        primer_parrafo.text = nuevo_texto

    for parrafo in tf.paragraphs[1:]:
        for run in parrafo.runs:
            run.text = ""


def aplicar_plan_estricto(
    ruta_plantilla: str | Path,
    ruta_salida: str | Path,
    plan: PlanMapeoStrict,
) -> Path:
    """
    Aplica las asignaciones aprobadas sobre una copia de la plantilla sin alterar diseno.
    Omite asignaciones marcadas con motivo_bloqueo o texto vacio.
    """
    origen = Path(ruta_plantilla)
    destino = Path(ruta_salida)

    if not origen.exists():
        raise FileNotFoundError(f"Plantilla no encontrada: {origen}")

    if origen.resolve() == destino.resolve() or (
        destino.exists() and origen.samefile(destino)
    ):
        raise ValueError(
            "La ruta de salida no puede sobrescribir la plantilla original."
        )

    destino.parent.mkdir(parents=True, exist_ok=True)
    prs = Presentation(str(origen))

    mapa_por_slide: dict[int, dict[int, str]] = {}

    for asignacion in plan.asignaciones:
        if (
            asignacion.motivo_bloqueo
            or asignacion.excede_capacidad
            or not asignacion.texto_propuesto.strip()
        ):
            continue

        mapa_por_slide.setdefault(
            asignacion.slide_idx, {}
        )[asignacion.shape_id] = asignacion.texto_propuesto

    for slide_idx, asignaciones_slide in mapa_por_slide.items():
        if slide_idx >= len(prs.slides):
            continue
        slide = prs.slides[slide_idx]
        for shape in slide.shapes:
            if shape.shape_id in asignaciones_slide and shape.has_text_frame:
                _reemplazar_texto_preservando_formato(shape, asignaciones_slide[shape.shape_id])

    prs.save(str(destino))
    return destino