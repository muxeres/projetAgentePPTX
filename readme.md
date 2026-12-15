# Store Template Pilot (STP)

## Agente inteligente de ingeniería documental

Store Template Pilot es una aplicación de inteligencia artificial
especializada en el ensamblaje de presentaciones PowerPoint a partir
de plantillas corporativas y fuentes documentales heterogéneas.

Integra RAG híbrido, procesamiento de lenguaje natural, supervisión
humana, seguridad documental, trazabilidad y auditoría automatizada,
preservando la estructura y los estilos de la plantilla original.

Proyecto Capstone — Gate 3.

---

## 1. Instalación y ejecución con Docker

### Requisitos

- Git.
- Docker Desktop con Docker Compose.
- Una clave de API de Google Gemini.
- Conexión a Internet para utilizar Gemini.

No es necesario instalar Python, Node.js ni crear un entorno
virtual para ejecutar la versión contenerizada.

### 1.1. Clonar el repositorio

```powershell
git clone https://github.com/muxeres/projetAgentePPTX.git
cd projetAgentePPTX
```

### 1.2. Configurar las variables de entorno

Crear un archivo `.env` en la raíz del proyecto:

```env
GEMINI_API_KEY=tu_clave_de_gemini
TEMPLATE_PILOT_API_KEY=tu_clave_privada_de_autorizacion
```

La clave TEMPLATE_PILOT_API_KEY debe tener al menos 32 caracteres.

Para generar una clave aleatoria de 64 caracteres hexadecimales
desde PowerShell:

```powershell
$bytes = New-Object byte[] 32
$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
try {
    $rng.GetBytes($bytes)
} finally {
    $rng.Dispose()
}
[BitConverter]::ToString($bytes).Replace("-", "").ToLowerInvariant()
```

Copiar el valor generado en TEMPLATE_PILOT_API_KEY.

El archivo `.env` está excluido de Git y nunca debe publicarse.

### 1.3. Construir e iniciar los contenedores

Con Docker Desktop iniciado, ejecutar:

```powershell
docker compose up -d --build
```

Comprobar el estado de los servicios:

```powershell
docker compose ps
```

La aplicación utiliza dos contenedores:

| Servicio | Tecnología | Puerto |
|---|---|---|
| Backend | Python, FastAPI y Uvicorn | 8000 interno |
| Frontend | Vue.js y Nginx | 8081 local |

### 1.4. Acceder a Store Template Pilot

Abrir en el navegador:

**http://127.0.0.1:8081**

La interfaz permite:

1. Seleccionar una plantilla PowerPoint.
2. Adjuntar las fuentes documentales.
3. Introducir la idea central o instrucción.
4. Ejecutar el ensamblaje.
5. Revisar el resultado y la supervisión humana, cuando corresponda.
6. Descargar la presentación generada.

### 1.5. Verificar el estado de la API

```powershell
Invoke-RestMethod http://127.0.0.1:8081/api/salud
```

### 1.6. Consultar los registros

```powershell
docker compose logs -f api
```

### 1.7. Detener la aplicación

```powershell
docker compose stop
```

Para iniciarla nuevamente:

```powershell
docker compose up -d
```

---

## 2. Arquitectura

```mermaid
flowchart TD
    A[Usuario] --> B[Vue.js]
    B --> C[Nginx]
    C --> D[FastAPI y Pydantic]
    D --> E[LangGraph]
    E --> F[Ingesta y seguridad documental]
    F --> G[ChromaDB y TF-IDF]
    G --> H[Fusión RRF]
    H --> I[Gemini]
    I --> J[Plan de mapeo estructurado]
    J --> K[Supervisión humana]
    K --> L[Ensamblaje python-pptx]
    L --> M[Auditoría determinista]
    M --> N[Presentación PPTX]
```

La arquitectura separa la interpretación del modelo de lenguaje
de la escritura determinista del archivo PowerPoint.

---

## 3. Tecnologías utilizadas

| Componente | Tecnología |
|---|---|
| Lenguaje backend | Python 3.13 |
| API REST | FastAPI |
| Validación de esquemas | Pydantic |
| Orquestación | LangGraph |
| Modelo generativo | Google Gemini |
| Framework de integración LLM | LangChain |
| Base de datos vectorial | ChromaDB |
| Recuperación léxica | TF-IDF |
| Recuperación híbrida | Reciprocal Rank Fusion |
| Procesamiento lingüístico | NLTK |
| Machine Learning | Scikit-learn |
| Ingeniería PPTX | python-pptx |
| Procesamiento documental | openpyxl, pdfplumber, python-docx |
| Frontend | Vue.js y Vite |
| Proxy inverso | Nginx |
| Contenerización | Docker Compose |
| Pruebas automatizadas | Pytest |

---

## 4. Estructura del proyecto

```text
projetAgentePPTX/
├── api/
│   └── main.py
├── asset/
├── data/
│   └── dataset_intenciones.csv
├── docs/
│   ├── decisiones.md
│   ├── limitaciones.md
│   ├── matriz_riesgos.md
│   ├── matriz_riesgos_y_personalizacion.md
│   ├── defensa.md
│   └── STP_Defensa_Gate3.pptx
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── App.vue
│   │   ├── main.js
│   │   └── style.css
│   ├── Dockerfile
│   ├── default.conf.template
│   ├── package.json
│   ├── package-lock.json
│   └── vite.config.js
├── scripts/
│   ├── probar_agente_real.py
│   └── generar_reporte_nlp.py
├── src/
│   ├── auditor_pptx.py
│   ├── clasificador_intenciones.py
│   ├── config.py
│   ├── esquemas_pptx.py
│   ├── evaluador_rag_pptx.py
│   ├── grafo_ensamblador.py
│   ├── ingesta_documentos.py
│   ├── nlp_espanol.py
│   ├── observabilidad_rag.py
│   ├── pptx_inspector.py
│   ├── pptx_writer.py
│   ├── prevencion_prompt_inyection.py
│   └── prompts/
│       └── banco.py
├── tests/
├── Dockerfile
├── compose.yaml
├── requirements.txt
├── riesgos.py
├── transferencia.py
├── verificar_entorno.py
├── verificar_riesgos.py
├── verificar_decisiones.py
└── verificar_mitigaciones.py
```

---

## 5. Persistencia y almacenamiento

Docker utiliza carpetas locales vinculadas al backend:

| Carpeta | Finalidad |
|---|---|
| chroma_db/ | Persistencia del índice vectorial |
| logs/ | Registros estructurados y métricas |
| outputs/ | Archivos de salida del agente |
| data/ | Dataset de clasificación de intenciones |

Los archivos generados, índices, registros de ejecución y
credenciales quedan excluidos del control de versiones.

El estado de supervisión y seguimiento de trabajos reside en
memoria en la versión actual.

---

## 6. Instalación alternativa para desarrollo local

Entorno validado con Python 3.13.5.

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m nltk.downloader punkt punkt_tab stopwords
```

Configurar las variables de entorno descritas en la sección 1.2.

Verificar el entorno:

```powershell
python verificar_entorno.py
```

Ejecutar el pipeline completo desde Python:

```powershell
python -m scripts.probar_agente_real
```

El pipeline realiza:

- Inspección de la plantilla.
- Ingesta documental segura.
- Indexación incremental.
- Recuperación de evidencias.
- Mapeo estructurado mediante Gemini.
- Supervisión humana, cuando corresponda.
- Escritura y auditoría del PPTX.

La aprobación y disponibilidad del archivo dependen del resultado
de las validaciones.

---

## 7. Seguridad y supervisión humana

Store Template Pilot incorpora:

- Detección de prompt injection directo e indirecto.
- Validación de archivos y esquemas.
- Autorización mediante Bearer Token.
- Separación entre instrucciones y evidencia documental.
- Versionado de prompts mediante huellas SHA-256.
- Supervisión humana mediante LangGraph.
- Trazabilidad mediante trace_id.
- Auditoría determinista de las presentaciones.
- Registros sin contenido documental crudo sensible.

### Estados del ensamblaje

| Estado | Descripción |
|---|---|
| COMPLETADO | Presentación disponible para descarga |
| BORRADOR | Resultado parcial disponible |
| PENDIENTE_SUPERVISION | Requiere decisión humana |
| BLOQUEADO | La ejecución no está autorizada para entrega |
| ERROR | Error de procesamiento |

Una solicitud de inyección directa detectada devuelve HTTP 400.

Un HTTP 200 no implica necesariamente que el ensamblaje haya
sido aprobado. Debe verificarse su estado funcional.

---

## 8. Evaluación y observabilidad

El proyecto incorpora mecanismos de evaluación mediante:

- Precision@K.
- Recall@K.
- Mean Reciprocal Rank (MRR).
- Groundedness.
- Similitud coseno.
- Precision, Recall y F1-score del clasificador.
- Consumo de tokens.
- Estimación de costos.
- Latencia por etapa.

Para regenerar los reportes NLP:

```powershell
python -m scripts.generar_reporte_nlp
```

Los resultados de latencia y costo se registran en:

```text
logs/registro_latencia_costo.jsonl
```

---

## 9. Pruebas automatizadas

Ejecutar la suite completa:

```powershell
python -m pytest -q
```

Validar los criterios no compensables del Gate 2:

```powershell
python -m pytest tests/test_gate2.py -v
```

Verificar las mitigaciones, riesgos y decisiones:

```powershell
python verificar_mitigaciones.py
python verificar_riesgos.py
python verificar_decisiones.py
```

Evidencias verificadas durante el desarrollo:

| Verificación | Resultado registrado |
|---|---|
| Controles de mitigación | 22 de 22 |
| Casos asociados a las mitigaciones | 35 aprobados |
| Verificador de riesgos | 6 de 6 |
| Verificador de decisiones | 7 de 7 |

---

## 10. Decisiones tecnicas

Detalle completo: [Decisiones de arquitectura](docs/decisiones.md).

- D-01: Recuperacion hibrida RAG.
- D-02: Ensamblaje determinista PPTX.
- D-03: Seguridad mediante controles en capas.
- D-04: Supervision humana con LangGraph.
- D-05: Contratos y autorizacion FastAPI.
- D-06: Procesamiento linguistico bilingue.
- D-07: Observabilidad y control del contexto.

---

## 11. Limitaciones conocidas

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

La versión actual implementa el modo estricto. No genera
presentaciones desde cero ni modifica libremente la estructura
y el diseño de las plantillas.

---

## 12. Documentación y entrega Gate 3

- [Presentación](docs/STP_Defensa_Gate3.pptx)
- [Guion de defensa técnica](docs/defensa.md)
- [Matriz de riesgos](docs/matriz_riesgos.md)
- [Registro de decisiones](docs/decisiones.md)
- [Registro de limitaciones](docs/limitaciones.md)
- [Evaluación RAG y personalización](docs/matriz_riesgos_y_personalizacion.md)

---

## Autora

Carola J. Guerrero Luco

Store Template Pilot — Proyecto Capstone, Gate 3.