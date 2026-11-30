from importlib.metadata import PackageNotFoundError, version
import os
import sys

PAQUETES = [
    "langchain-core",
    "langchain-chroma",
    "langchain-google-genai",
    "langgraph",
    "python-dotenv",
    "python-pptx",
    "nltk",
]
VARIABLES = ["GEMINI_API_KEY"]
INDICE_DIR = "chroma_db"

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

problemas: list[str] = []
print("Python:", sys.version.split()[0])
if sys.version_info < (3, 10):
    problemas.append("usar Python 3.10 o superior")

for paquete in PAQUETES:
    try:
        print(f"{paquete}: {version(paquete)}")
    except PackageNotFoundError:
        print(f"{paquete}: NO instalado")
        problemas.append(f"instalar {paquete}")

for nombre in VARIABLES:
    estado = "definida" if os.getenv(nombre) else "FALTA"
    print(f"{nombre}: {estado}")
    if estado == "FALTA":
        problemas.append(f"definir {nombre} en el archivo .env")

if os.path.isdir(INDICE_DIR) and os.listdir(INDICE_DIR):
    print(f"indice en {INDICE_DIR}/: ok")
else:
    print(f"indice en {INDICE_DIR}/: NO existe o esta vacio")
    problemas.append("indexar el corpus ejecutando python -m scripts.probar_agente_real")

print()
if problemas:
    print("Pendiente: " + "; ".join(problemas))
    sys.exit(1)

print("Boraaaa!")