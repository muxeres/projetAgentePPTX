### Hito 1: Base limpia y contratos
0. venv, .env.example
1. requirements.txt
2. config.py Centraliza el modelo, tarifas, rutas y corrige la extracción de texto cuando Gemini devuelve bloques estructurados en lugar de str.
3. esquemas_pptx.py
Contratos Pydantic estrictos para el inventario de la plantilla, las evidencias RAG, el mapeo P06 y la auditoría P09.

### Hito 2: Módulos deterministas de PPTX e Ingesta
En este hito la idea basal es que todos los módulos sean 100% deterministas, verificables y preserven el formato original de la plantilla.

1. src/pptx_inspector.py Inspecciona la plantilla .pptx en modo solo lectura y devuelve InventarioPPTX con slide_idx, shape_id, placeholder_idx y capacidad estimada.
### Hito 3: Prompts versionados, observabilidad y orquestador LangGraph
1. src/prompts/banco.py
Centraliza el prompt central interactivo, los nodos del MVP (P01, P06, P15) y el versionado inmutable por huella SHA-256

### Hito 4: Módulo de auditoría y pruebas unitarias
1. scripts/generar_datos_prueba.py
Genera una plantilla .pptx limpia (2 diapositivas con placeholders reales) y los 4 niveles de fuentes en tests/fixtures
2. tests/test_ensamblador_pptx.py
    Valida de punta a punta la capa determinista y el bloqueo de seguridad.
3. 

### Hito 5: Integración y pruebas de sistema
1. 

### Hito 6: Evaluación RAG + Tokenización/Stemming en español (NLTK)
1. Agregar nltk a requirements.txt
2.  src/evaluacion_nltk.py
Tokenizar, eliminar stopwords en español, aplicar SnowballStemmer("spanish") y calcular precisión, cobertura (recall) y F1 sobre texto.
3. src/evaluador_rag_pptx.py
Mide precisión@k, exhaustividad@k (recall), F1 de recuperación y F1 de texto con NLTK sobre tu corpus de pruebas, guardando el reporte verificable para el Requisito 3 de Gate 2

4. Dataset de intenciones (7 clases) y clasificador baseline TF-IDF. Crea data/dataset_intenciones.csv
Dataset balanceado con 70 ejemplos (10 por cada una de las 7 clases), incluyendo negaciones y variaciones reales en español. Se crea la carpeta data/ en la raíz del proyecto y guardamos este archivo csv allí. El dataset debe tener las siguientes columnas: "texto" e "intencion"(clase).


HITO 7: Clasificador de intenciones (TF-IDF + SVM) y pruebas unitarias
1. Agregar scikit-learn a requirements.txt
3. Creamos src/clasificador_intenciones.py
Valida el esquema del CSV, aplica train_test_split estratificado (sin fuga de datos: el vectorizador TF-IDF se ajusta solo sobre train), reutiliza analizar_texto_es (conservando negaciones y stemming en español) y calcula Accuracy, Precision, Recall, F1 macro y la matriz de confusión(armonizacion visual).
4. Luego creamos tests/test_clasificador_intenciones.py 


### MRR, Groundedness determinista y matrices NLP (similitud coseno y coocurrencia)
1. Actualizar src/evaluador_rag_pptx.py
Mantiene intactas las firmas anteriores (para no romper los tests existentes) y agrega mrr_at_k y calcular_groundedness_determinista.
2. Creamos src/matrices_nlp.py
Genera la matriz de similitud coseno entre los 15 prompts (P01..P15) y la matriz de coocurrencia léxica sobre cualquier lista de textos en español.
3. y creamos el test también tests/test_matrices_y_rag.py

Final: 
Fix de observabilidad: actualizar nodo_mapear_p06 con include_raw=True para extraer usage_metadata, calcular costo_usd y guardarlo en logs/registro_latencia_costo.jsonl, y luego ejecutar python -m scripts.probar_agente_real para generar evidencia real (chroma_db/, .pptx y logs/).

Documentación Gate 2: crear docs/matriz_riesgos_y_personalizacion.md (matriz de riesgos propia + justificación RAG vs. Fine-Tuning/PEFT).