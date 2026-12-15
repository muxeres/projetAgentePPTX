# Defensa técnica — Store Template Pilot

## 1. Problema (1 min)

Store Template Pilot automatiza el ensamblaje de
presentaciones corporativas a partir de plantillas
existentes y fuentes documentales heterogéneas.

Busca reducir el trabajo manual y los riesgos de
alteración del diseño, pérdida de trazabilidad y
generación de información sin respaldo.

La versión actual implementa el modo estricto.
El ahorro de tiempo todavía no se ha cuantificado.

## 2. Arquitectura (2 min)

La solución integra Vue.js, FastAPI, Docker,
LangGraph, Gemini, ChromaDB y Pydantic.

D-01: recuperación híbrida mediante embeddings,
TF-IDF y fusión RRF.

D-02: ensamblaje determinista con python-pptx,
separado de la generación del modelo.

D-03: seguridad mediante validación de entradas
y filtrado documental.

D-04: supervisión humana ante bloqueos.

D-05: API REST con autorización y gestión de trabajos.

D-06: procesamiento NLP y clasificación de intenciones.

D-07: observabilidad, trazabilidad y control del contexto.

El proyecto registra 7 decisiones arquitectónicas.

## 3. Riesgos y límites (2 min)

La matriz registra 9 riesgos.

Los riesgos de mayor nivel residual son R-01,
R-03 y R-09: inyección de prompt, alucinaciones
y seguridad de API y archivos.

Las mitigaciones reducen estos riesgos, pero
no garantizan su eliminación.

Se documentan 8 limitaciones conocidas.

La prueba de transferencia T-01 identificó
que una relación semántica invertida puede
obtener la misma puntuación de similitud que
una afirmación correcta, registrada en LIM-08.

La dependencia de servicios externos también
puede provocar errores de cuota HTTP 429.

## 4. Demo (2 min)

1. Mostrar los contenedores activos.
2. Verificar el endpoint de salud.
3. Cargar la plantilla y las fuentes documentales.
4. Ejecutar el ensamblaje y revisar su estado.
5. Descargar el PPTX cuando esté disponible.
6. Probar una instrucción adversarial.
7. Mostrar los registros y las limitaciones.

Plan B: utilizar las evidencias de ejecución
previamente registradas, las capturas y el PPTX
generado en las pruebas anteriores.

## 5. Cierre (1 min)

Store Template Pilot integra inteligencia
artificial con ingeniería documental,
validación estructurada y supervisión humana.

El proyecto dispone de pruebas automatizadas,
documentación técnica y ejecución contenerizada.

Las siguientes mejoras son el control de cuotas,
la persistencia del estado de supervisión y
la incorporación controlada de un modo creativo.

## Diapositivas

| N | Sección | Contenido |
|---|---|---|
| 1 | Problema | Objetivo y alcance |
| 2 | Arquitectura | Esquema tecnológico |
| 3 | Arquitectura | Decisiones técnicas y QA |
| 4 | Riesgos | Seguridad y limitaciones |
| 5 | Demo | Demostración en siete pasos |
| 6 | Demo | Evidencias y resultados |
| 7 | Cierre | Conclusiones y mejoras |