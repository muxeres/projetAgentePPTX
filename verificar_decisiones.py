import re
from pathlib import Path

import riesgos
import transferencia


RAIZ = Path(__file__).resolve().parent
DECISIONES = RAIZ / "docs" / "decisiones.md"
LIMITACIONES = RAIZ / "docs" / "limitaciones.md"
README = RAIZ / "README.md"

CAMPOS = (
    "Estado",
    "Contexto",
    "Decisión",
    "Alternativas descartadas",
    "Costo",
)

ID_D = re.compile(r"\bD-\d{2}\b")
ID_L = re.compile(r"\bLIM-\d{2}\b")


def resultado(errores, mensaje):
    return (False, "; ".join(errores)) if errores else (True, mensaje)


def leer_decisiones():
    texto = DECISIONES.read_text(encoding="utf-8")
    partes = re.split(r"^## (D-\d{2}) .*$", texto, flags=re.M)
    decisiones = {}

    for i in range(1, len(partes), 2):
        id_ = partes[i]

        if id_ in decisiones:
            raise ValueError(f"Decision duplicada: {id_}")

        campos = {}
        actual = None

        for linea in partes[i + 1].splitlines():
            m = re.match(r"- \*\*(.+?):\*\*\s*(.*)", linea)

            if m:
                actual = m.group(1)

                if actual in campos:
                    raise ValueError(f"{id_}: campo duplicado {actual}")

                campos[actual] = m.group(2).strip()

            elif actual and linea.startswith("  "):
                campos[actual] += " " + linea.strip()

        decisiones[id_] = campos

    return decisiones


def leer_limitaciones():
    filas = {}

    for linea in LIMITACIONES.read_text(encoding="utf-8").splitlines():
        celdas = [
            c.strip()
            for c in linea.strip().strip("|").split("|")
        ]

        if not celdas or not ID_L.fullmatch(celdas[0]):
            continue

        if len(celdas) != 6:
            raise ValueError(f"Fila invalida: {celdas[0]}")

        id_ = celdas[0]

        if id_ in filas:
            raise ValueError(f"Limitacion duplicada: {id_}")

        filas[id_] = dict(zip(
            ("que", "origen", "riesgo", "efecto", "decision"),
            celdas[1:],
        ))

    return filas


def origenes(fila):
    return {
        origen.strip()
        for origen in fila["origen"].split(",")
        if origen.strip()
    }


def declaradas():
    return {
        f"riesgos:{id_}"
        for id_ in riesgos.LIMITACIONES
    } | {
        f"transferencia:{o['id']}"
        for o in transferencia.OBSERVACIONES
        if o["causa"] == "producto"
    }


def decisiones_completas(decisiones):
    errores = []

    if len(decisiones) < 5:
        errores.append("Se requieren al menos cinco decisiones")

    for id_, campos in decisiones.items():
        for campo in CAMPOS:
            if not campos.get(campo, "").strip():
                errores.append(f"{id_}: falta {campo}")

        if campos.get("Estado") not in {"vigente", "reemplazada"}:
            errores.append(f"{id_}: estado invalido")

    return resultado(
        errores,
        f"{len(decisiones)} decisiones completas",
    )


def costos_reales(decisiones):
    errores = []

    for id_, campos in decisiones.items():
        for campo in ("Alternativas descartadas", "Costo"):
            if len(campos.get(campo, "").strip()) < 30:
                errores.append(f"{id_}: {campo} insuficiente")

    return resultado(errores, "Alternativas y costos documentados")


def readme_cita(decisiones):
    texto = README.read_text(encoding="utf-8")
    citadas = set(ID_D.findall(texto))

    vigentes = {
        id_ for id_, campos in decisiones.items()
        if campos["Estado"] == "vigente"
    }

    errores = [
        f"README no cita {id_}"
        for id_ in sorted(vigentes - citadas)
    ]

    errores.extend(
        f"Decision desconocida: {id_}"
        for id_ in sorted(citadas - set(decisiones))
    )

    for ruta in ("docs/decisiones.md", "docs/limitaciones.md"):
        if f"({ruta})" not in texto:
            errores.append(f"README no enlaza {ruta}")

    return resultado(
        errores,
        f"README cita {len(citadas)} decisiones y ambos documentos",
    )


def limitaciones_completas(filas):
    registradas = set()
    errores = []

    for id_, fila in filas.items():
        actuales = origenes(fila)

        if registradas & actuales:
            errores.append(f"{id_}: origen duplicado")

        registradas.update(actuales)

    conocidas = declaradas()

    errores.extend(
        f"{o}: declarada pero no registrada"
        for o in sorted(conocidas - registradas)
    )

    errores.extend(
        f"{o}: registrada pero no declarada"
        for o in sorted(registradas - conocidas)
    )

    return resultado(
        errores,
        f"{len(conocidas)} origenes en {len(filas)} limitaciones",
    )


def limitaciones_utiles(filas):
    matriz = {r.id: r for r in riesgos.RIESGOS}
    decisiones = leer_decisiones()
    observaciones = {
        o["id"]: o
        for o in transferencia.OBSERVACIONES
    }
    errores = []

    for id_, fila in filas.items():
        riesgo = matriz.get(fila["riesgo"])

        for campo in ("que", "efecto", "decision"):
            if not fila[campo].strip():
                errores.append(f"{id_}: falta {campo}")

        for campo in ("efecto", "decision"):
            if len(fila[campo]) < 30:
                errores.append(f"{id_}: {campo} insuficiente")

        referencias = set(ID_D.findall(fila["decision"]))

        if not referencias or referencias - set(decisiones):
            errores.append(f"{id_}: decision desconocida o ausente")

        if riesgo is None:
            errores.append(f"{id_}: riesgo inexistente")
            continue

        if riesgo.estado not in {"parcial", "aceptada"}:
            errores.append(f"{id_}: riesgo incompatible")

        for origen in origenes(fila):
            tipo, _, codigo = origen.partition(":")

            if tipo == "riesgos":
                limite = codigo

            elif tipo == "transferencia" and codigo in observaciones:
                limite = observaciones[codigo]["limite"]

                if observaciones[codigo]["riesgo"] != riesgo.id:
                    errores.append(f"{id_}: riesgo de transferencia incorrecto")

            else:
                errores.append(f"{id_}: origen desconocido {origen}")
                continue

            if limite not in riesgo.limites:
                errores.append(f"{id_}: {riesgo.id} no lista {limite}")

    return resultado(
        errores,
        "Limitaciones vinculadas a riesgos y decisiones",
    )


def readme_limitaciones(filas):
    citadas = set(ID_L.findall(README.read_text(encoding="utf-8")))

    errores = [
        f"README no menciona {id_}"
        for id_ in sorted(set(filas) - citadas)
    ]

    errores.extend(
        f"Limitacion desconocida: {id_}"
        for id_ in sorted(citadas - set(filas))
    )

    return resultado(
        errores,
        f"README menciona las {len(filas)} limitaciones",
    )


def transferencia_registrada(filas):
    errores = []
    evaluaciones = transferencia.evaluar_transferencia()

    for o in transferencia.OBSERVACIONES:
        if o["causa"] != "producto":
            continue

        fila = filas.get(o["ref"])

        if not fila:
            errores.append(f"{o['id']}: falta {o['ref']}")
            continue

        if f"transferencia:{o['id']}" not in origenes(fila):
            errores.append(f"{o['ref']}: falta origen {o['id']}")

        if not evaluaciones.get(o["id"], {}).get("limitacion_confirmada"):
            errores.append(f"{o['id']}: comportamiento cambiado")

    return resultado(errores, "Transferencia registrada y reproducida")


def main():
    try:
        decisiones = leer_decisiones()
        filas = leer_limitaciones()

        comprobaciones = (
            ("DEC-1", decisiones_completas(decisiones)),
            ("DEC-2", costos_reales(decisiones)),
            ("DEC-3", readme_cita(decisiones)),
            ("DEC-4", limitaciones_completas(filas)),
            ("DEC-5", limitaciones_utiles(filas)),
            ("DEC-6", readme_limitaciones(filas)),
            ("DEC-7", transferencia_registrada(filas)),
        )

    except (OSError, ValueError, KeyError) as exc:
        print(f"FALLA: {exc}")
        return 1

    cumplidas = 0

    for id_, (ok, detalle) in comprobaciones:
        cumplidas += int(ok)
        print(f"{'PASA' if ok else 'FALLA'} {id_} -> {detalle}")

    print(f"\n{cumplidas} de 7 comprobaciones cumplidas")

    return 0 if cumplidas == 7 else 1


if __name__ == "__main__":
    raise SystemExit(main())