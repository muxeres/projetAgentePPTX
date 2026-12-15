# Agente Ensamblador PPTX con RAG (Modo ESTRICTO)

Servicio modular de IA que ensambla presentaciones corporativas `.pptx` a partir de fuentes heterogéneas (`.md`, `.txt`, `.xlsx`) preservando el diseño, geometría y estilos originales de la plantilla. Integra recuperación con citación en ChromaDB (índice persistido e incremental), filtro anti-inyección de prompt, observabilidad estructurada con `trace_id` sin contenido crudo, versionado de prompts con huella SHA-256 y supervisión humana (HITL) mediante LangGraph (`interrupt()` / `Command`).

---

## 1. Arquitectura del Proyecto

```text
projetAgentePPTX/
├── data/
│   └── dataset_intenciones.csv              # Dataset etiquetado para clasificador baseline TF-IDF (7 clases)
├── docs/
│   └── matriz_riesgos_y_personalizacion.md  # Matriz de riesgos (HITL) + matriz ponderada RAG vs FT vs PEFT
├── scripts/
│   ├── probar_agente_real.py                # Corrida end-to-end real (Gemini + ChromaDB + auditoría PPTX)
│   └── generar_reporte_nlp.py               # Reportes offline: similitud coseno, coocurrencia y mapas de calor
├── src/
│   ├── auditor_pptx.py                      # Auditoría determinista PASS/FAIL sobre el .pptx generado
│   ├── clasificador_intenciones.py          # Pipeline TF-IDF + evaluación estratificada
│   ├── config.py                            # Configuración de modelos, rutas, timeouts y reintentos
│   ├── esquemas_pptx.py                     # Esquemas Pydantic (InventarioPPTX, PlanMapeoStrict, ReporteAuditoriaPPTX)
│   ├── evaluador_rag_pptx.py                # Métricas Precision@K, Recall@K, MRR y Groundedness
│   ├── grafo_ensamblador.py                 # Grafo LangGraph, RAG incremental, HITL y trazabilidad de tokens/costo
│   ├── ingesta_documentos.py                # Ingesta multiformato (.md, .txt, .xlsx) con filtro anti-inyección
│   ├── nlp_espanol.py                       # Preprocesamiento NLTK en español preservando negaciones
│   ├── observabilidad_rag.py                # HandlerDeTrazabilidad (trace_id), latencia por etapa y cálculo USD
│   ├── pptx_inspector.py                    # Inspección determinista de slots y placeholders
│   ├── pptx_writer.py                       # Escritura estricta a nivel de run preservando estilos
│   ├── prevencion_prompt_inyection.py       # Detector determinista de patrones de prompt injection
│   └── prompts/banco.py                     # Banco de prompts versionados
├── tests/
│   ├── test_gate2.py                        # Validación directa de los 4 criterios no compensables de Gate 2
│   └── ...                                  # Suite completa de pruebas automatizadas
├── verificar_entorno.py                     # Comprobación de Python, librerías, GEMINI_API_KEY e índice chroma_db/
└── requirements.txt                         # Dependencias del proyecto
2. Requisitos e Instalación Limpia
Python 3.10 o superior (validado en Python 3.13.5).

Clave de API de Google Gemini (GEMINI_API_KEY).

Paso a paso (Windows 
)



# 1. Crear y activar el entorno virtual

python -m venv venv
.\venv\Scripts\Activate.ps1

# 2. Instalar dependencias
pip install -r requirements.txt

# 3. Descargar recursos de NLTK para español (solo la primera vez)
python -m nltk.downloader punkt punkt_tab stopwords
Configuración de variables de entorno
Crea un archivo .env en la raíz del proyecto (ignorado en .gitignore, nunca debe subirse a Git):

Fragmento de código
GEMINI_API_KEY=tu_clave_de_gemini_aqui
3. Verificación del Entorno
Antes de ejecutar el flujo completo, valida dependencias, variable de entorno e índice persistido:



python verificar_entorno.py

Si chroma_db/ ya existe y tiene contenido, verás: Entorno listo para la corrida final.

Si es una instalación limpia desde cero, ejecuta primero la sección 4 para crear el índice persistido en chroma_db/ y vuelve a correr python verificar_entorno.py.

4. Indexación Incremental y Corrida End-to-End
Ejecuta el pipeline completo (inspección .pptx → ingesta segura + filtro anti-inyección → indexación incremental en chroma_db/ → mapeo estructurado con Gemini → escritura estricta → auditoría determinista):



python -m scripts.probar_agente_real

Qué verificar en la salida
Logs JSON estructurados con trace_id: solo registran longitudes, hashes SHA-256 y conteos (sin texto crudo sensible).

Persistencia incremental: en la primera corrida crea el índice (indice_creado); en corridas posteriores reutiliza los embeddings existentes (indice_reutilizado) o agrega únicamente documentos nuevos (indice_actualizado).

Trazabilidad de fuentes y prompts: imprime Prompt version con su huella SHA-256 y la lista de Fuentes citadas verificadas.

Consumo y latencia: reporta input_tokens, output_tokens, Costo estimado USD, tiempos por etapa en milisegundos y guarda la métrica sin texto crudo en logs/registro_latencia_costo.jsonl.

Artefacto final: genera outputs/presentacion_ensamblada.pptx con estado APROBABLE.

5. Pruebas Automatizadas (Gate 2 y Suite Completa)
Validar los 4 criterios no compensables de Gate 2


pytest tests/test_gate2.py -v

Verifica en un solo comando:

Supervisión humana real con LangGraph (interrupt() pausa el flujo y Command(resume=False) bloquea la escritura).

Versionado de prompts con huella SHA-256.

Filtro anti-inyección sobre documentos reales y preservación de metadatos de citación.

Logs JSONL sin contenido crudo sensible (idea_central no se guarda en texto plano).

Ejecutar la suite completa


pytest -v

6. Documentación de Gobernanza y Evaluación
docs/matriz_riesgos_y_personalizacion.md: matriz de riesgos propia (7 riesgos conectados a puntos concretos de supervisión), evidencia de corrida real y matriz de puntaje ponderado justificando RAG + Prompts Versionados frente a Fine-Tuning y PEFT.

Reportes NLP offline: ejecuta python -m scripts.generar_reporte_nlp para regenerar métricas del clasificador de intenciones, matriz de similitud coseno y mapa de coocurrencia léxica en outputs/evaluacion/.


## Decisiones tecnicas

Detalle completo: [Decisiones de arquitectura](docs/decisiones.md).

- D-01: Recuperacion hibrida RAG.
- D-02: Ensamblaje determinista PPTX.
- D-03: Seguridad mediante controles en capas.
- D-04: Supervision humana con LangGraph.
- D-05: Contratos y autorizacion FastAPI.
- D-06: Procesamiento linguistico bilingue.
- D-07: Observabilidad y control del contexto.

## Limitaciones conocidas

Detalle completo: [Registro de limitaciones](docs/limitaciones.md).

- LIM-01: Cobertura limitada del detector de prompt injection.
- LIM-02: Fidelidad visual no garantizada absolutamente.
- LIM-03: Veracidad semantica no certificada.
- LIM-04: Presupuesto monetario no garantizado.
- LIM-05: Ambiguedades linguisticas.
- LIM-06: Generalizacion limitada del clasificador.
- LIM-07: Sin aislamiento multiusuario ni antivirus.
- LIM-08: Relaciones semanticas invertidas.

La [matriz de riesgos](docs/matriz_riesgos.md) vincula
las limitaciones con sus controles y evidencias ejecutables.