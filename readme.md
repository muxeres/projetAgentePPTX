### Hito 1: Base limpia y contratos
0. venv, .env.example
1. requirements.txt
2. config.py Centraliza el modelo, tarifas, rutas y corrige la extracción de texto cuando Gemini devuelve bloques estructurados en lugar de str.
3. esquemas_pptx.py
Contratos Pydantic estrictos para el inventario de la plantilla, las evidencias RAG, el mapeo P06 y la auditoría P09.

### Hito 2: Módulos deterministas de PPTX e Ingesta
En este hito la idea basal es que todos los módulos sean 100% deterministas, verificables y preserven el formato original de la plantilla.

1. src/pptx_inspector.py Inspecciona la plantilla .pptx en modo solo lectura y devuelve InventarioPPTX con slide_idx, shape_id, placeholder_idx y capacidad estimada.


