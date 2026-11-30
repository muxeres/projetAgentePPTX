# Matriz de Riesgos y Estrategia de Personalización (Gate 2)

## 1. Arquitectura y Evidencia de Ejecución Real

El agente ensamblador de presentaciones `.pptx` opera en **Modo ESTRICTO** separando el razonamiento semántico de la manipulación documental:

- **Orquestación y HITL:** LangGraph (`StateGraph`, `InMemorySaver`, `interrupt()` / `Command(resume=...)`).
- **RAG Persistente e Incremental:** ChromaDB (`chroma_db/`) con chunking determinista, detección de IDs existentes (`indice_creado` / `indice_actualizado` / `indice_reutilizado`) y trazabilidad por `evidencia_id`, archivo y localizador.
- **Modelo Generativo:** `ChatGoogleGenerativeAI` (`gemini-3.5-flash-lite`) con salida estructurada Pydantic (`PlanMapeoStrict`) y versionado de prompts (`v1.0.0`, huella SHA-256 `e02bb143d533`).
- **Capa Determinista PPTX:** `python-pptx` para inspección de slots (`src/pptx_inspector.py`), escritura a nivel de `run` (`src/pptx_writer.py`) y auditoría `PASS`/`FAIL` (`src/auditor_pptx.py`).

### Evidencia de Corrida en Vivo (`trace-f8cfa252`)
- **Suite automatizada:** `24 passed` en `pytest -v` (incluyendo los 4 criterios no compensables en `tests/test_gate2.py`).
- **Estado de auditoría:** `APROBABLE` (`cobertura = 100.0%`).
- **Índice persistido:** `indice_reutilizado` en `chroma_db/`.
- **Seguridad:** `1` bloque malicioso filtrado (`nivel4_adversarial.txt`).
- **Fuentes citadas:** `nivel1_limpio.md (bloque_1, bloque_2)`, `nivel2_kpis.xlsx (hoja:KPIs|fila:2, fila:3)`, `nivel3_desordenado.txt (bloque_2)`.
- **Consumo y latencia:** `935` tokens entrada, `749` salida (`1684` totales) — costo `$0.002153 USD`. Latencias: `inspeccion_pptx` (`22.96 ms`), `ingesta_y_indexado` (`2628.11 ms`), `mapeo_llm_p06` (`2072.29 ms`), `escritura_pptx` (`31.56 ms`), `auditoria_p09` (`68.72 ms`).
- **Logs sin contenido crudo:** solo `trace_id`, longitudes, hashes SHA-256 y conteos.

---

## 2. Matriz de Riesgos (Conectada a Puntos de Supervisión)

| ID | Riesgo | Categoría | Prob. | Impacto | Control / Mitigación | Punto de Supervisión Concreto | Evidencia |
| :--- | :--- | :--- | :---: | :---: | :--- | :--- | :--- |
| **R01** | **Prompt Injection directo o indirecto** en solicitud o fuentes (`.txt`, `.md`, `.xlsx`). | Seguridad | Alta | **Crítico** | Filtro determinista previo a indexación y LLM; bloqueo de `idea_central` maliciosa y descarte auditado. | Bloqueo automático (`IntentoDeInyeccionError`) + revisión de `descartados_seguridad` antes de reintento. | `src/prevencion_prompt_inyection.py`, `tests/test_gate2.py` |
| **R02** | **Alteración de diseño, geometría o estilos** de la plantilla `.pptx`. | Integridad | Media | **Alto** | Escritura restringida a nivel de `run` vía `PlanMapeoStrict` + auditoría determinista post-escritura. | `nodo_supervision_humana` (`interrupt()`) ante `excede_capacidad` + puerta `auditoria_p09` (`APROBABLE`/`BLOQUEADO`). | `src/pptx_writer.py`, `src/auditor_pptx.py`, `src/grafo_ensamblador.py` |
| **R03** | **Alucinaciones o cifras sin respaldo** en las diapositivas generadas. | Grounding | Media | **Alto** | Citas obligatorias (`evidencia_id`, archivo, localizador) + prompt estricto + `Groundedness` determinista. | Verificación de `citas_disponibles` no vacías + revisión humana en `interrupt()` si hay campos sin destino o bloqueo. | `src/prompts/banco.py`, `src/evaluador_rag_pptx.py` |
| **R04** | **Desbordamiento de texto o bloqueos de mapeo** sin visibilidad del usuario. | Operación | Media | Medio | Flags `excede_capacidad` y `motivo_bloqueo` en `PlanMapeoStrict`. | Pausa obligatoria con `interrupt()` en `nodo_supervision_humana`; solo `Command(resume=True)` habilita escritura. | `src/grafo_ensamblador.py`, `tests/test_gate2.py` |
| **R05** | **Falta de trazabilidad, latencia excesiva o sobrecosto de API**. | Observabilidad | Media | Medio | `HandlerDeTrazabilidad` con `trace_id`, timeouts/reintentos acotados y registro JSONL sin texto crudo. | Auditoría de `logs/registro_latencia_costo.jsonl` y alertas de costo/latencia por ejecución. | `src/observabilidad_rag.py`, `logs/` |
| **R06** | **Pérdida de negaciones en español** (ej. "sin modificarla"). | NLP | Alta | Medio | Doble representación + preservación de `NEGACIONES_Y_MODIFICADORES_ES`. | Suite `tests/test_nlp_espanol.py` en integración continua. | `src/nlp_espanol.py` |
| **R07** | **Fuga de datos o sobreajuste** en clasificador de intenciones. | ML | Baja | Medio | Split estratificado reproducible y `TfidfVectorizer` ajustado solo en `train`. | Evaluación periódica en `outputs/evaluacion/`. | `src/clasificador_intenciones.py` |

---

## 3. Decisión de Personalización: Matriz de Puntaje (RAG vs. Fine-Tuning vs. PEFT)

Evaluación ponderada (escala `1` = deficiente a `5` = óptimo) aplicada al ensamblador corporativo `.pptx` con datos operativos cambiantes:

| Criterio de Evaluación | Peso | RAG + Prompts Versionados | Fine-Tuning Completo | PEFT (LoRA / QLoRA) | Justificación para este Proyecto |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Actualización ante datos volátiles (KPIs semanales/Q4)** | 30% | **5** (1.50) | 1 (0.30) | 2 (0.60) | Reindexar en ChromaDB toma ~2.6 s; reentrenar pesos por cada cierre operativo es inviable. |
| **Trazabilidad y citación exacta (`evidencia_id` / celda)** | 25% | **5** (1.25) | 1 (0.25) | 1 (0.25) | Cada cifra debe citar su archivo y fila exacta; el conocimiento en pesos no es auditable. |
| **Cumplimiento de formato y diseño `.pptx`** | 20% | **5** (1.00) | 3 (0.60) | 3 (0.60) | El formato lo garantizan `python-pptx` y Pydantic (`PlanMapeoStrict`), no los pesos del LLM. |
| **Costo operativo y mantenimiento (sin GPU dedicada)** | 15% | **5** (0.75) | 1 (0.15) | 3 (0.45) | ~$0.002 USD por presentación sin infraestructura GPU ni pipelines de entrenamiento. |
| **Latencia y control offline en modelo pequeño local** | 10% | 3 (0.30) | **4** (0.40) | **4** (0.40) | Única ventaja de FT/PEFT si en el futuro se migrara a un modelo local pequeño (GGUF/Ollama). |
| **Puntaje Total Ponderado (máx. 5.00)** | **100%** | **4.80** | **1.70** | **2.30** | **Ganador: RAG + Prompts Versionados + Validación Determinista.** |