from pathlib import Path
from pptx import Presentation

from src.esquemas_pptx import InventarioPPTX, SlotPPTX


def _estimar_max_chars(shape) -> int:
    """Estima capacidad conservadora de caracteres segun dimensiones del shape."""
    ancho_cm = shape.width / 360000
    alto_cm = shape.height / 360000
    area = max(ancho_cm * alto_cm, 1.0)
    return max(30, min(int(area * 12), 1200))


def inspeccionar_plantilla(ruta_pptx: str | Path) -> InventarioPPTX:
    """Extrae el inventario verificable de slots de texto sin modificar la plantilla."""
    ruta = Path(ruta_pptx)
    if not ruta.exists():
        raise FileNotFoundError(f"Plantilla no encontrada: {ruta}")

    prs = Presentation(str(ruta))
    slots: list[SlotPPTX] = []

    for slide_idx, slide in enumerate(prs.slides):
        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue

            es_ph = bool(shape.is_placeholder)
            ph_idx = shape.placeholder_format.idx if es_ph else None
            texto_actual = shape.text_frame.text.strip()

            slots.append(
                SlotPPTX(
                    slide_idx=slide_idx,
                    shape_id=shape.shape_id,
                    nombre_shape=shape.name,
                    es_placeholder=es_ph,
                    placeholder_idx=ph_idx,
                    texto_actual=texto_actual,
                    max_chars_estimado=_estimar_max_chars(shape),
                )
            )

    return InventarioPPTX(
        ruta_plantilla=str(ruta),
        total_diapositivas=len(prs.slides),
        slots=slots,
    )