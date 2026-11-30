# Matriz de Riesgos y Estrategia de Personalización (Gate 2)

## 1. Arquitectura y Alcance Verificado

El agente ensamblador de presentaciones `.pptx` opera en **Modo ESTRICTO** sobre una arquitectura híbrida que separa el razonamiento semántico de la manipulación documental:

- **Orquestación:** LangGraph (`StateGraph`, `InMemorySaver`, `interrupt()` para supervisión humana HITL).
- **RAG y Persistencia:** ChromaDB (`chroma_db/`) con chunking determinista y trazabilidad por `evidencia_id`, archivo y localizador.
- **Modelo Generativo:** `ChatGoogleGenerativeAI` (`gemini-3.5-flash-lite`) con salida estructurada validada mediante Pydantic (`PlanMapeoStrict`).
- **Capa Determinista PPTX:** `python-pptx` para inspección de slots (`src/pptx_inspector.py`), escritura preservando formato a nivel de `run` (`src/pptx_writer.py`) y auditoría `PASS`/`FAIL` (`src/auditor_pptx.py`).
- **Capa NLP y Evaluación (Español):** NLTK (`sent_tokenize`, `word_tokenize`, `SnowballStemmer("spanish")`, preservación explícita de negaciones/modificadores), clasificador baseline TF-IDF de intenciones (7 clases), `Precision@K`, `Recall@K`, `MRR`, `Groundedness` determinista, matriz de similitud coseno (P01–P15) y matriz de coocurrencia léxica.

### Evidencia de Ejecución Real (Gate 2)
- **Suite de pruebas automatizadas:** `17 passed` en `pytest -v`.
- **Ejecución End-to-End (`scripts/probar_agente_real.py`):**
  - Estado de auditoría: `APROBABLE` (cobertura `100.0%`).
  - Seguridad: `1` bloque malicioso filtrado (`nivel4_adversarial.txt`).
  - Consumo LLM: `935` tokens de entrada, `710` de salida (`1645` totales) — costo estimado `$0.002056 USD`.
  - Latencia por etapa: `inspeccion_pptx` (`18.2 ms`), `ingesta_y_indexado` (`2677.49 ms`), `mapeo_llm_p06` (`2255.52 ms`), `escritura_pptx` (`29.36 ms`), `auditoria_p09` (`55.26 ms`).
  - Baseline NLP de intenciones (70 muestras, split estratificado 70/30): `Accuracy = 0.5714`, `F1 macro = 0.5832` (línea base inicial para iterar con más datos en Gate 3).

---

## 2. Matriz de Riesgos

| ID | Riesgo | Categoría | Probabilidad | Impacto | Control / Mitigación Implementada | Evidencia en Código |
| :--- | :--- | :--- | :---: | :---: | :--- | :--- |
| **R01** | **Prompt Injection directo o indirecto** en la solicitud o en documentos fuente (`.txt`, `.md`, `.xlsx`). | Seguridad | Alta | Crítico | Filtro determinista previo a la indexación y al llamado LLM; bloqueo inmediato de `idea_central` maliciosa y descarte auditado de bloques sospechosos. | `src/prevencion_prompt_inyection.py`, `src/ingesta_documentos.py`, `tests/test_ensamblador_pptx.py` |
| **R02** | **Alteración de diseño, geometría o estilos** de la plantilla corporativa `.pptx`. | Integridad Documental | Media | Alto | El LLM nunca escribe ni edita el `.pptx` directamente; solo propone un `PlanMapeoStrict`. La escritura modifica texto a nivel de `run` y `auditoria_p09` verifica geometría y cobertura. | `src/pptx_writer.py`, `src/auditor_pptx.py`, `src/esquemas_pptx.py` |
| **R03** | **Alucinaciones o datos sin respaldo** en los indicadores transferidos a las diapositivas. | Calidad / Grounding | Media | Alto | Recuperación con citas obligatorias (`evidencia_id`, fuente y localizador), prompt de sistema estricto y métrica `Groundedness` determinista contra evidencias. | `src/prompts/banco.py`, `src/evaluador_rag_pptx.py` |
| **R04** | **Desbordamiento de texto o bloqueos de mapeo** sin visibilidad del usuario. | Operación | Media | Medio | Detección explícita en `PlanMapeoStrict` (`excede_capacidad`, `motivo_bloqueo`) que dispara `interrupt()` en LangGraph para aprobación humana antes de escribir. | `src/grafo_ensamblador.py` (`nodo_supervision_humana`) |
| **R05** | **Falta de trazabilidad, latencia no controlada o sobrecosto de API**. | Observabilidad / Costo | Media | Medio | `HandlerDeTrazabilidad` con `trace_id`, timeouts y reintentos acotados, medición de latencia por etapa y captura de `usage_metadata` + `costo_usd` en JSONL. | `src/observabilidad_rag.py`, `src/grafo_ensamblador.py`, `logs/` |
| **R06** | **Pérdida de negaciones en análisis NLP en español** (ej. "sin modificarla", "no uses emojis"). | NLP / Clasificación | Alta | Medio | Doble representación (texto original intacto + vista tokenizada) y exclusión explícita de `NEGACIONES_Y_MODIFICADORES_ES` del conjunto de *stopwords*. | `src/nlp_espanol.py`, `tests/test_nlp_espanol.py` |
| **R07** | **Fuga de datos o sobreajuste** en la evaluación del clasificador de intenciones. | ML / Evaluación | Baja | Medio | Split estratificado reproducible (`random_state=42`), `TfidfVectorizer` ajustado solo sobre `train` dentro de `Pipeline`, y reporte honesto de baseline (`F1 macro = 0.5832`). | `src/clasificador_intenciones.py`, `data/dataset_intenciones.csv` |

---

## 3. Justificación de Personalización: Por qué RAG frente a Fine-Tuning / PEFT

Para este caso de uso se seleccionó **RAG + Prompts Versionados + Validación Determinista** y se descartó **Fine-Tuning / PEFT (LoRA/QLoRA)** por cinco razones técnicas y operativas:

1. **Volatilidad de los datos fuente:** Los KPIs, reportes operativos y plantillas cambian en cada periodo (semanal/trimestral). Con RAG basta reindexar en ChromaDB en segundos (`2.6 s`); con Fine-Tuning habría que reentrenar y versionar pesos ante cada actualización de cifras.
2. **Trazabilidad y auditabilidad estricta:** En presentaciones corporativas cada cifra debe rastrearse hasta su archivo y celda/sección exacta (`evidencia_id`). RAG expone la fuente verificable en tiempo de ejecución; el conocimiento internalizado en pesos de un modelo fine-tuneado no es auditable ni citable de forma determinista.
3. **Separación de responsabilidades (estilo vs. datos):** El formato visual ya está garantizado por la plantilla `.pptx` y `python-pptx`, y el contrato de salida por Pydantic (`PlanMapeoStrict`). No se requiere modificar la distribución lingüística del modelo base para cumplir el formato.
4. **Costo y mantenimiento:** Una ejecución completa cuesta ~$0.002 USD y no requiere infraestructura GPU ni pipelines de entrenamiento continuo.
5. **Cuándo sí evaluar PEFT a futuro:** Únicamente si en producción se acumularan miles de pares validados de mapeo complejo y se buscara migrar a un modelo local pequeño (ej. GGUF en Ollama) para reducir latencia o dependencia de API externa.