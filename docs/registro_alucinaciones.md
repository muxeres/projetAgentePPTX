# Registro de alucinaciones - Store Template Pilot

## Controles evaluados

| ID | Caso | Resultado | Riesgo asociado |
|---|---|---|---|
| H-01 | Afirmacion respaldada: eficiencia global de 92.4% | Groundedness 1.0 | R-03 |
| H-02 | Afirmacion sin respaldo: ingresos triplicados en Marte | Groundedness 0.0 | R-03 |
| H-03 | Evidencia ajena al corpus activo | Rechazo verificado | R-08 |

## Evidencias ejecutables

- tests/test_matrices_y_rag.py::test_groundedness_determinista
- tests/test_indexacion_rag.py::test_contexto_rag_rechaza_evidencia_ajena

## Limitaciones declaradas

- La coincidencia lexica no garantiza veracidad semantica.
- Una cita existente no garantiza que respalde una afirmacion.
- Los casos evaluados son deterministicos y no representan
  todas las posibles respuestas del modelo generativo.
- No se certifica la ausencia de alucinaciones.

## Supervision humana

Responsable: usuario responsable de la presentacion.
Frecuencia: antes de utilizar cada documento generado.
Objeto: cifras, afirmaciones y correspondencia con las fuentes.

## Decision

El riesgo R-03 permanece parcialmente mitigado.
Se conserva la revision humana como control residual.

## Reproduccion

python verificar_mitigaciones.py
python verificar_riesgos.py