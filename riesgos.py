import argparse
import hashlib
import json

from dataclasses import asdict, dataclass
from pathlib import Path


REGISTRO = Path(__file__).resolve().parent / "docs" / "matriz_riesgos.md"


@dataclass(frozen=True, slots=True)
class Riesgo:
    id: str
    riesgo: str
    inherente: tuple[int, int]
    mitigacion: str
    residual: tuple[int, int]
    estado: str
    evidencia: tuple[str, ...]
    limites: tuple[str, ...]
    supervision: tuple[str, str, str]
    nota: str


LIMITACIONES = {
    "L-01": "El filtro regex no detecta todas las variantes de prompt injection.",
    "L-02": "La auditoria PPTX no garantiza fidelidad visual absoluta.",
    "L-03": "La evaluacion lexica no garantiza veracidad semantica.",
    "L-04": "La medicion de tokens no garantiza un limite absoluto de costo.",
    "L-05": "La normalizacion linguistica no comprende todas las ambiguedades.",
    "L-06": "La evaluacion del clasificador no garantiza generalizacion.",
    "L-07": "La API no dispone de aislamiento multiusuario ni analisis antivirus.",
    "L-08": "La metrica lexica no distingue relaciones semanticas invertidas.",
}


def pruebas(modulo: str, *nombres: str) -> tuple[str, ...]:
    return tuple(
        f"tests/{modulo}.py::{nombre}"
        for nombre in nombres
    )


RIESGOS = (
    Riesgo(
        id="R-01",
        riesgo="Prompt injection directo e indirecto",
        inherente=(4, 5),
        mitigacion="Filtrado previo a indexacion y ejecucion.",
        residual=(3, 5),
        estado="parcial",
        evidencia=(
            *pruebas(
                "test_gate2",
                "test_gate2_filtro_inyeccion_y_citacion_fuentes",
            ),
            *pruebas(
                "test_ensamblador_pptx",
                "test_bloqueo_idea_central_con_inyeccion",
            ),
        ),
        limites=("L-01",),
        supervision=(
            "Responsable de seguridad",
            "Cada cambio de prompts o filtros",
            "Ataques detectados y documentos descartados",
        ),
        nota="El filtrado reduce ataques conocidos, no todos los ataques.",
    ),
    Riesgo(
        id="R-02",
        riesgo="Alteracion de la plantilla PPTX",
        inherente=(4, 4),
        mitigacion="Escritura restringida y auditoria determinista.",
        residual=(2, 4),
        estado="parcial",
        evidencia=pruebas(
            "test_ensamblador_pptx",
            "test_escritura_estricta_y_auditoria_aprobable",
            "test_proteger_plantilla_original",
        ),
        limites=("L-02",),
        supervision=(
            "Usuario responsable",
            "Cada presentacion generada",
            "Integridad visual y documental",
        ),
        nota="Se protege la plantilla original, sin garantizar todo el renderizado.",
    ),
    Riesgo(
        id="R-03",
        riesgo="Alucinaciones y afirmaciones sin respaldo",
        inherente=(4, 5),
        mitigacion="Recuperacion de evidencias y evaluacion de grounding.",
        residual=(3, 5),
        estado="parcial",
        evidencia=(
            *pruebas(
                "test_matrices_y_rag",
                "test_groundedness_determinista",
            ),
            *pruebas(
                "test_indexacion_rag",
                "test_contexto_rag_rechaza_evidencia_ajena",
            ),
        ),
        limites=("L-03", "L-08"),
        supervision=(
            "Usuario responsable",
            "Antes de utilizar cada presentacion",
            "Cifras, afirmaciones y fuentes citadas",
        ),
        nota="Las evidencias reducen el riesgo, pero no certifican cada afirmacion.",
    ),
    Riesgo(
        id="R-04",
        riesgo="Omitir supervision ante bloqueos declarados",
        inherente=(3, 4),
        mitigacion="Interrupcion HITL y decisiones booleanas estrictas.",
        residual=(2, 4),
        estado="verificado",
        evidencia=pruebas(
            "test_gate2",
            "test_gate2_supervision_humana_interrupt_y_command_rechazo",
            "test_gate2_supervision_obligatoria",
            "test_gate2_rechazar_aprobaciones_invalidas",
        ),
        limites=(),
        supervision=(
            "Usuario responsable",
            "Cada interrupcion HITL",
            "Asignaciones bloqueadas y decisiones",
        ),
        nota="El alcance se limita a bloqueos identificados por el sistema.",
    ),
    Riesgo(
        id="R-05",
        riesgo="Falta de trazabilidad del consumo de recursos",
        inherente=(3, 3),
        mitigacion="Registro de metricas de contexto y tokens.",
        residual=(2, 3),
        estado="parcial",
        evidencia=pruebas(
            "test_metricas_contexto",
            "test_disponibilidad_tokens_reportados",
            "test_persistencia_metricas_contexto",
        ),
        limites=("L-04",),
        supervision=(
            "Responsable tecnico",
            "Cada ejecucion",
            "Consumo, latencia y costo registrado",
        ),
        nota="La observabilidad permite detectar desviaciones de consumo.",
    ),
    Riesgo(
        id="R-06",
        riesgo="Perdida de negaciones y restricciones linguisticas",
        inherente=(4, 3),
        mitigacion="Normalizacion NLP con preservacion de modificadores.",
        residual=(2, 3),
        estado="parcial",
        evidencia=pruebas(
            "test_nlp_espanol",
            "test_doble_representacion_y_preservacion_de_negaciones",
            "test_normalizacion_preserva_restricciones_y_acronimos",
            "test_normalizacion_morfologica_bilingue",
        ),
        limites=("L-05",),
        supervision=(
            "Responsable tecnico",
            "Cada cambio del procesamiento NLP",
            "Restricciones, negaciones y terminos tecnicos",
        ),
        nota="Se preservan restricciones explicitas contempladas en las pruebas.",
    ),
    Riesgo(
        id="R-07",
        riesgo="Sobreajuste del clasificador de intenciones",
        inherente=(3, 3),
        mitigacion="Evaluacion estratificada y control del dataset.",
        residual=(2, 3),
        estado="parcial",
        evidencia=pruebas(
            "test_clasificador_intenciones",
            "test_dataset_intenciones_esquema_y_balance",
            "test_entrenamiento_estratificado_y_metricas",
        ),
        limites=("L-06",),
        supervision=(
            "Responsable ML",
            "Cada reentrenamiento",
            "Distribucion de clases y metricas",
        ),
        nota="La evaluacion reduce incertidumbre sobre el clasificador.",
    ),
    Riesgo(
        id="R-08",
        riesgo="Recuperacion de evidencias ajenas al corpus activo",
        inherente=(4, 4),
        mitigacion="Filtrado de evidencias activas y control de versiones.",
        residual=(2, 4),
        estado="verificado",
        evidencia=(
            *pruebas(
                "test_indexacion_rag",
                "test_rag_no_recupera_version_anterior_de_fuente",
            ),
            *pruebas(
                "test_recuperacion_hibrida",
                "test_inventario_rechaza_fragmento_ajeno",
            ),
        ),
        limites=(),
        supervision=(
            "Responsable RAG",
            "Cada cambio de indexacion",
            "Versiones y pertenencia de evidencias",
        ),
        nota="El alcance se limita a la pertenencia al corpus activo.",
    ),
    Riesgo(
        id="R-09",
        riesgo="Acceso no autorizado y carga de archivos invalidos",
        inherente=(4, 5),
        mitigacion="Autorizacion, validacion documental y limites de carga.",
        residual=(3, 5),
        estado="parcial",
        evidencia=pruebas(
            "test_api",
            "test_web_requiere_autorizacion",
            "test_web_rechaza_carga_invalida",
            "test_web_limites_y_limpieza",
            "test_web_bloquea_rutas_locales",
        ),
        limites=("L-07",),
        supervision=(
            "Responsable de seguridad",
            "Cada despliegue",
            "Autorizacion, archivos y almacenamiento",
        ),
        nota="Los controles actuales corresponden al entorno local del agente.",
    ),
)


def puntaje(valores: tuple[int, int]) -> int:
    probabilidad, impacto = valores
    return probabilidad * impacto


def nivel(valor: int) -> str:
    if valor >= 17:
        return "CRITICO"
    if valor >= 10:
        return "ALTO"
    if valor >= 5:
        return "MEDIO"
    return "BAJO"


def huella() -> str:
    contenido = json.dumps(
        {
            "riesgos": [asdict(r) for r in RIESGOS],
            "limitaciones": LIMITACIONES,
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(contenido.encode("utf-8")).hexdigest()[:12]


def renderizar() -> str:
    lineas = [
        "# Matriz de riesgos - Store Template Pilot",
        "",
        f"Huella: `{huella()}`",
        "",
        "Escala: probabilidad e impacto entre 1 y 5.",
        "Las puntuaciones son estimaciones tecnicas.",
        "Los estados declarados requieren verificacion ejecutable.",
        "",
        "| ID | Riesgo | Inherente | Residual | Nivel residual | Estado |",
        "|---|---|---:|---:|---|---|",
    ]

    for r in RIESGOS:
        residual = puntaje(r.residual)
        lineas.append(
            f"| {r.id} | {r.riesgo} | {puntaje(r.inherente)} | "
            f"{residual} | {nivel(residual)} | {r.estado} |"
        )

    for r in RIESGOS:
        responsable, frecuencia, objeto = r.supervision

        lineas.extend([
            "",
            f"## {r.id} - {r.riesgo}",
            "",
            f"- Inherente (P, I): {r.inherente}",
            f"- Residual (P, I): {r.residual}",
            f"- Mitigacion: {r.mitigacion}",
            f"- Justificacion: {r.nota}",
            f"- Responsable: {responsable}",
            f"- Frecuencia: {frecuencia}",
            f"- Objeto de supervision: {objeto}",
            "- Evidencias:",
        ])

        lineas.extend(
            f"  - `{evidencia}`"
            for evidencia in r.evidencia
        )

        lineas.extend(
            f"- {limite}: {LIMITACIONES[limite]}"
            for limite in r.limites
        )

    return "\n".join(lineas) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--escribir", action="store_true")
    args = parser.parse_args()

    if args.escribir:
        REGISTRO.parent.mkdir(parents=True, exist_ok=True)
        REGISTRO.write_text(renderizar(), encoding="utf-8")

        print(f"Registro: {REGISTRO}")
        print(f"Riesgos: {len(RIESGOS)}")
        print(f"Limitaciones: {len(LIMITACIONES)}")
        print(f"Evidencias: {sum(len(r.evidencia) for r in RIESGOS)}")
        print(f"Huella: {huella()}")
    else:
        print(renderizar(), end="")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())