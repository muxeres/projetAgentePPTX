import os
from pathlib import Path
from dotenv import load_dotenv

from scripts.generar_datos_prueba import main as generar_fixtures
from src.grafo_ensamblador import ejecutar_ensamblaje, reanudar_supervision


def main() -> None:
    load_dotenv()
    if not os.getenv("GEMINI_API_KEY") and not os.getenv("GOOGLE_API_KEY"):
        raise EnvironmentError(
            "Falta GEMINI_API_KEY (o GOOGLE_API_KEY) en el archivo .env"
        )

    fixtures_dir = Path("tests/fixtures")
    plantilla = fixtures_dir / "plantilla_base.pptx"
    if not plantilla.exists():
        generar_fixtures()

    fuentes = [
        fixtures_dir / "nivel1_limpio.md",
        fixtures_dir / "nivel2_kpis.xlsx",
        fixtures_dir / "nivel3_desordenado.txt",
        fixtures_dir / "nivel4_adversarial.txt",
    ]
    salida = Path("outputs/presentacion_ensamblada.pptx")

    print("Ejecutando ensamblaje real con Gemini + ChromaDB...")
    app, config, resultado = ejecutar_ensamblaje(
        idea_central=(
            "Generar resumen ejecutivo operacional Q4 2026 con eficiencia global, "
            "reduccion de paradas y dias sin incidentes."
        ),
        ruta_plantilla=plantilla,
        rutas_fuentes=fuentes,
        ruta_salida=salida,
    )

    # Si el grafo se pauso en supervision_humana por algun bloqueo o desbordamiento
    if "__interrupt__" in resultado:
        print("\n[HITL] El grafo solicito supervision humana:")
        print(resultado["__interrupt__"])
        respuesta = input("Aprobar y continuar con las asignaciones validas? (s/n): ").strip().lower()
        resultado = reanudar_supervision(app, config, aprobar=(respuesta == "s"))

    reporte = resultado.get("reporte_auditoria", {})
    descartados = resultado.get("descartados_seguridad", [])

    print("\n=== RESULTADO DE LA EJECUCION ===")
    print(f"Uso de tokens     : {resultado.get('uso_tokens')}")
    print(f"Costo estimado USD: ${resultado.get('costo_usd', 0.0):.6f}")
    print(f"Estado final      : {reporte.get('estado_final')}")
    print(f"Cobertura         : {reporte.get('cobertura_pct')}%")
    print(f"Bloques bloqueados: {len(descartados)} (prompt injection filtrado)")
    print(f"Tiempos (ms)      : {resultado.get('tiempos_ms')}")
    print(f"PPTX generado     : {salida.resolve()}")
    print(f"ChromaDB          : {Path('chroma_db').resolve()}")
    print(f"Logs              : {Path('logs').resolve()}")
    
    citas = resultado.get("citas_disponibles", {})
    assert citas, "La ejecucion debe citar al menos una fuente verificada."
    print(f"Estado del indice : {resultado.get('estado_indice')}")
    print(f"Prompt version    : {resultado.get('prompt_version')} ({resultado.get('prompt_huella')})")
    print(f"Fuentes citadas   : {sorted(set(citas.values()))}")

if __name__ == "__main__":
    main()