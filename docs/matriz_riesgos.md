# Matriz de riesgos - Store Template Pilot

Huella: `395a81546a68`

Escala: probabilidad e impacto entre 1 y 5.
Las puntuaciones son estimaciones tecnicas.
Los estados declarados requieren verificacion ejecutable.

| ID | Riesgo | Inherente | Residual | Nivel residual | Estado |
|---|---|---:|---:|---|---|
| R-01 | Prompt injection directo e indirecto | 20 | 15 | ALTO | parcial |
| R-02 | Alteracion de la plantilla PPTX | 16 | 8 | MEDIO | parcial |
| R-03 | Alucinaciones y afirmaciones sin respaldo | 20 | 15 | ALTO | parcial |
| R-04 | Omitir supervision ante bloqueos declarados | 12 | 8 | MEDIO | verificado |
| R-05 | Falta de trazabilidad del consumo de recursos | 9 | 6 | MEDIO | parcial |
| R-06 | Perdida de negaciones y restricciones linguisticas | 12 | 6 | MEDIO | parcial |
| R-07 | Sobreajuste del clasificador de intenciones | 9 | 6 | MEDIO | parcial |
| R-08 | Recuperacion de evidencias ajenas al corpus activo | 16 | 8 | MEDIO | verificado |
| R-09 | Acceso no autorizado y carga de archivos invalidos | 20 | 15 | ALTO | parcial |

## R-01 - Prompt injection directo e indirecto

- Inherente (P, I): (4, 5)
- Residual (P, I): (3, 5)
- Mitigacion: Filtrado previo a indexacion y ejecucion.
- Justificacion: El filtrado reduce ataques conocidos, no todos los ataques.
- Responsable: Responsable de seguridad
- Frecuencia: Cada cambio de prompts o filtros
- Objeto de supervision: Ataques detectados y documentos descartados
- Evidencias:
  - `tests/test_gate2.py::test_gate2_filtro_inyeccion_y_citacion_fuentes`
  - `tests/test_ensamblador_pptx.py::test_bloqueo_idea_central_con_inyeccion`
- L-01: El filtro regex no detecta todas las variantes de prompt injection.

## R-02 - Alteracion de la plantilla PPTX

- Inherente (P, I): (4, 4)
- Residual (P, I): (2, 4)
- Mitigacion: Escritura restringida y auditoria determinista.
- Justificacion: Se protege la plantilla original, sin garantizar todo el renderizado.
- Responsable: Usuario responsable
- Frecuencia: Cada presentacion generada
- Objeto de supervision: Integridad visual y documental
- Evidencias:
  - `tests/test_ensamblador_pptx.py::test_escritura_estricta_y_auditoria_aprobable`
  - `tests/test_ensamblador_pptx.py::test_proteger_plantilla_original`
- L-02: La auditoria PPTX no garantiza fidelidad visual absoluta.

## R-03 - Alucinaciones y afirmaciones sin respaldo

- Inherente (P, I): (4, 5)
- Residual (P, I): (3, 5)
- Mitigacion: Recuperacion de evidencias y evaluacion de grounding.
- Justificacion: Las evidencias reducen el riesgo, pero no certifican cada afirmacion.
- Responsable: Usuario responsable
- Frecuencia: Antes de utilizar cada presentacion
- Objeto de supervision: Cifras, afirmaciones y fuentes citadas
- Evidencias:
  - `tests/test_matrices_y_rag.py::test_groundedness_determinista`
  - `tests/test_indexacion_rag.py::test_contexto_rag_rechaza_evidencia_ajena`
- L-03: La evaluacion lexica no garantiza veracidad semantica.
- L-08: La metrica lexica no distingue relaciones semanticas invertidas.

## R-04 - Omitir supervision ante bloqueos declarados

- Inherente (P, I): (3, 4)
- Residual (P, I): (2, 4)
- Mitigacion: Interrupcion HITL y decisiones booleanas estrictas.
- Justificacion: El alcance se limita a bloqueos identificados por el sistema.
- Responsable: Usuario responsable
- Frecuencia: Cada interrupcion HITL
- Objeto de supervision: Asignaciones bloqueadas y decisiones
- Evidencias:
  - `tests/test_gate2.py::test_gate2_supervision_humana_interrupt_y_command_rechazo`
  - `tests/test_gate2.py::test_gate2_supervision_obligatoria`
  - `tests/test_gate2.py::test_gate2_rechazar_aprobaciones_invalidas`

## R-05 - Falta de trazabilidad del consumo de recursos

- Inherente (P, I): (3, 3)
- Residual (P, I): (2, 3)
- Mitigacion: Registro de metricas de contexto y tokens.
- Justificacion: La observabilidad permite detectar desviaciones de consumo.
- Responsable: Responsable tecnico
- Frecuencia: Cada ejecucion
- Objeto de supervision: Consumo, latencia y costo registrado
- Evidencias:
  - `tests/test_metricas_contexto.py::test_disponibilidad_tokens_reportados`
  - `tests/test_metricas_contexto.py::test_persistencia_metricas_contexto`
- L-04: La medicion de tokens no garantiza un limite absoluto de costo.

## R-06 - Perdida de negaciones y restricciones linguisticas

- Inherente (P, I): (4, 3)
- Residual (P, I): (2, 3)
- Mitigacion: Normalizacion NLP con preservacion de modificadores.
- Justificacion: Se preservan restricciones explicitas contempladas en las pruebas.
- Responsable: Responsable tecnico
- Frecuencia: Cada cambio del procesamiento NLP
- Objeto de supervision: Restricciones, negaciones y terminos tecnicos
- Evidencias:
  - `tests/test_nlp_espanol.py::test_doble_representacion_y_preservacion_de_negaciones`
  - `tests/test_nlp_espanol.py::test_normalizacion_preserva_restricciones_y_acronimos`
  - `tests/test_nlp_espanol.py::test_normalizacion_morfologica_bilingue`
- L-05: La normalizacion linguistica no comprende todas las ambiguedades.

## R-07 - Sobreajuste del clasificador de intenciones

- Inherente (P, I): (3, 3)
- Residual (P, I): (2, 3)
- Mitigacion: Evaluacion estratificada y control del dataset.
- Justificacion: La evaluacion reduce incertidumbre sobre el clasificador.
- Responsable: Responsable ML
- Frecuencia: Cada reentrenamiento
- Objeto de supervision: Distribucion de clases y metricas
- Evidencias:
  - `tests/test_clasificador_intenciones.py::test_dataset_intenciones_esquema_y_balance`
  - `tests/test_clasificador_intenciones.py::test_entrenamiento_estratificado_y_metricas`
- L-06: La evaluacion del clasificador no garantiza generalizacion.

## R-08 - Recuperacion de evidencias ajenas al corpus activo

- Inherente (P, I): (4, 4)
- Residual (P, I): (2, 4)
- Mitigacion: Filtrado de evidencias activas y control de versiones.
- Justificacion: El alcance se limita a la pertenencia al corpus activo.
- Responsable: Responsable RAG
- Frecuencia: Cada cambio de indexacion
- Objeto de supervision: Versiones y pertenencia de evidencias
- Evidencias:
  - `tests/test_indexacion_rag.py::test_rag_no_recupera_version_anterior_de_fuente`
  - `tests/test_recuperacion_hibrida.py::test_inventario_rechaza_fragmento_ajeno`

## R-09 - Acceso no autorizado y carga de archivos invalidos

- Inherente (P, I): (4, 5)
- Residual (P, I): (3, 5)
- Mitigacion: Autorizacion, validacion documental y limites de carga.
- Justificacion: Los controles actuales corresponden al entorno local del agente.
- Responsable: Responsable de seguridad
- Frecuencia: Cada despliegue
- Objeto de supervision: Autorizacion, archivos y almacenamiento
- Evidencias:
  - `tests/test_api.py::test_web_requiere_autorizacion`
  - `tests/test_api.py::test_web_rechaza_carga_invalida`
  - `tests/test_api.py::test_web_limites_y_limpieza`
  - `tests/test_api.py::test_web_bloquea_rutas_locales`
- L-07: La API no dispone de aislamiento multiusuario ni analisis antivirus.
