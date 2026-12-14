# Decisiones de arquitectura - Store Template Pilot

## D-01 Recuperacion hibrida RAG

- **Estado:** vigente
- **Contexto:** Los documentos contienen informacion cambiante, datos tecnicos y referencias que necesitan trazabilidad.
- **Decisión:** Combinar ChromaDB, embeddings, TF-IDF y fusion RRF, conservando las evidencias originales.
- **Alternativas descartadas:** Fine-tuning por su costo de actualizacion y recuperacion exclusivamente lexica por su alcance limitado.
- **Costo:** Mantener el indice vectorial y asumir que la recuperacion no garantiza veracidad semantica (LIM-03, LIM-08).

## D-02 Ensamblaje determinista de PPTX

- **Estado:** vigente
- **Contexto:** Las presentaciones deben respetar las plantillas proporcionadas por el usuario.
- **Decisión:** Separar el razonamiento del LLM de la escritura mediante python-pptx y PlanMapeoStrict.
- **Alternativas descartadas:** Generacion libre de diapositivas y modificacion directa de la estructura por el modelo.
- **Costo:** Menor libertad creativa y necesidad de verificar visualmente el resultado (LIM-02).

## D-03 Seguridad mediante controles en capas

- **Estado:** vigente
- **Contexto:** Las instrucciones y documentos externos pueden contener prompt injection.
- **Decisión:** Aplicar deteccion determinista, filtrado documental, separacion de instrucciones y datos, y prompts versionados.
- **Alternativas descartadas:** Confiar exclusivamente en instrucciones del prompt o permitir documentos sin filtrado.
- **Costo:** Las expresiones regulares no detectan todas las variantes de ataques (LIM-01).

## D-04 Supervision humana mediante LangGraph

- **Estado:** vigente
- **Contexto:** El agente no debe resolver autonomamente todos los bloqueos documentales.
- **Decisión:** Interrumpir el grafo ante bloqueos declarados y exigir decisiones booleanas estrictas.
- **Alternativas descartadas:** Ejecucion completamente autonoma y aprobaciones implicitas de operaciones bloqueadas.
- **Costo:** Intervencion humana adicional y revision de afirmaciones antes de utilizar los resultados (LIM-03, LIM-08).

## D-05 Contratos y autorizacion en FastAPI

- **Estado:** vigente
- **Contexto:** La interfaz necesita enviar documentos y recuperar resultados sin acceder directamente al sistema de archivos.
- **Decisión:** Utilizar Pydantic, autorizacion mediante clave, identificadores de trabajo y validacion de archivos.
- **Alternativas descartadas:** Exponer rutas locales al navegador y aceptar archivos sin restricciones.
- **Costo:** La arquitectura actual no proporciona aislamiento multiusuario ni analisis antivirus (LIM-07).

## D-06 Procesamiento linguistico bilingue

- **Estado:** vigente
- **Contexto:** Los documentos y solicitudes contienen terminologia tecnica en espanol y portugues.
- **Decisión:** Utilizar NLTK, normalizacion morfologica, preservacion de restricciones y clasificacion TF-IDF.
- **Alternativas descartadas:** Eliminar indiscriminadamente stopwords o delegar toda la clasificacion al LLM.
- **Costo:** Persisten ambiguedades linguisticas y limites de generalizacion del clasificador (LIM-05, LIM-06).

## D-07 Observabilidad y control del contexto

- **Estado:** vigente
- **Contexto:** Las llamadas al modelo necesitan trazabilidad de consumo, costo y latencia.
- **Decisión:** Registrar metricas por ejecucion, versionar prompts y controlar el contexto recuperado.
- **Alternativas descartadas:** Enviar todo el corpus al modelo y depender exclusivamente de registros manuales.
- **Costo:** Mantener instrumentacion adicional sin garantizar un presupuesto monetario absoluto (LIM-04).