import re
import textwrap

import riesgos

from verificar_mitigaciones import verificar


HUELLA = re.compile(r"^Huella: `([a-f0-9]{12})`$", re.MULTILINE)

ESTADOS_VALIDOS = {"verificado", "parcial", "aceptada"}


def texto_valido(valor):
    return isinstance(valor, str) and bool(valor.strip())


def estructura(lista):
    errores = []
    ids = set()

    if not lista:
        return False, "matriz vacia"

    for r in lista:
        if not re.fullmatch(r"R-\d{2}", r.id):
            errores.append(f"{r.id}: identificador invalido")

        if r.id in ids:
            errores.append(f"{r.id}: identificador duplicado")

        ids.add(r.id)

        for campo in ("riesgo", "mitigacion", "nota"):
            if not texto_valido(getattr(r, campo)):
                errores.append(f"{r.id}: falta {campo}")

        if r.estado not in ESTADOS_VALIDOS:
            errores.append(f"{r.id}: estado invalido")

        for campo in ("inherente", "residual"):
            valores = getattr(r, campo)

            if (
                not isinstance(valores, tuple)
                or len(valores) != 2
                or any(
                    type(v) is not int or not 1 <= v <= 5
                    for v in valores
                )
            ):
                errores.append(f"{r.id}: {campo} fuera de 1 a 5")

        if (
            not isinstance(r.evidencia, tuple)
            or any(not texto_valido(e) for e in r.evidencia)
        ):
            errores.append(f"{r.id}: evidencia invalida")

        if r.estado != "aceptada" and not r.evidencia:
            errores.append(f"{r.id}: sin evidencia")

        if (
            not isinstance(r.limites, tuple)
            or any(not texto_valido(l) for l in r.limites)
        ):
            errores.append(f"{r.id}: limites invalidos")

        if (
            not isinstance(r.supervision, tuple)
            or len(r.supervision) != 3
        ):
            errores.append(f"{r.id}: estructura de supervision invalida")

    if errores:
        return False, "; ".join(errores)

    return True, f"{len(lista)} riesgos completos"


def residual_coherente(lista):
    errores = []

    for r in lista:
        inherente = riesgos.puntaje(r.inherente)
        residual = riesgos.puntaje(r.residual)

        if residual > inherente:
            errores.append(f"{r.id}: aumenta el riesgo")

        elif (
            r.estado in {"verificado", "parcial"}
            and residual >= inherente
        ):
            errores.append(f"{r.id}: mitiga y no baja el riesgo")

    if errores:
        return False, "; ".join(errores)

    return True, "riesgos residuales coherentes con las mitigaciones"


def evidencia_ejecutada(lista):
    resultados, codigo = verificar()
    errores = []

    for r in lista:
        for referencia in r.evidencia:
            resultado = resultados.get(referencia)

            if resultado is None:
                errores.append(
                    f"{r.id}: {referencia} -> DESCONOCIDA"
                )

            elif resultado.estado != "PASA":
                errores.append(
                    f"{r.id}: {referencia} -> {resultado.estado}"
                )

    if codigo != 0:
        errores.append(f"pytest finalizo con codigo {codigo}")

    if errores:
        return False, "; ".join(errores)

    total_casos = sum(r.casos for r in resultados.values())

    return True, (
        f"{len(resultados)} evidencias verificadas, "
        f"{total_casos} pruebas ejecutadas"
    )


def limites_declarados(lista):
    errores = []
    cubiertos = set()

    for r in lista:
        if r.estado == "parcial" and (
            not r.limites or not texto_valido(r.nota)
        ):
            errores.append(f"{r.id}: sin nota o sin limites")

        if r.estado == "verificado" and r.limites:
            errores.append(f"{r.id}: verificado con limitaciones")

        for limite in r.limites:
            if limite not in riesgos.LIMITACIONES:
                errores.append(f"{r.id}: limite desconocido {limite}")
            else:
                cubiertos.add(limite)

    faltantes = set(riesgos.LIMITACIONES) - cubiertos

    if faltantes:
        errores.append(
            f"limitaciones sin riesgo: {sorted(faltantes)}"
        )

    if errores:
        return False, "; ".join(errores)

    return True, f"{len(cubiertos)} limitaciones cubiertas"


def supervision(lista):
    errores = []

    for r in lista:
        nivel = riesgos.nivel(riesgos.puntaje(r.residual))

        if nivel in {"ALTO", "CRITICO"}:
            if not all(texto_valido(v) for v in r.supervision):
                errores.append(f"{r.id}: {nivel} sin supervision")

    if errores:
        return False, "; ".join(errores)

    return True, "riesgos altos y criticos con supervision definida"


def registro_vigente():
    try:
        texto = riesgos.REGISTRO.read_text(encoding="utf-8")
    except OSError:
        return False, f"no existe {riesgos.REGISTRO}"

    coincidencia = HUELLA.search(texto)

    if not coincidencia:
        return False, "el registro no trae huella"

    actual = riesgos.huella()

    if coincidencia.group(1) != actual:
        return False, (
            f"huella {coincidencia.group(1)}, "
            f"la matriz es {actual}"
        )

    try:
        esperado = riesgos.renderizar()
    except (KeyError, TypeError, ValueError) as exc:
        return False, f"registro no reproducible: {exc}"

    if texto != esperado:
        return False, "el contenido del registro fue modificado"

    return True, f"registro de la matriz {actual}"


def main():
    lista = riesgos.RIESGOS

    resultado_estructura = estructura(lista)

    comprobaciones = [
        ("RIE-1", "estructura", resultado_estructura),
    ]

    validadores = [
        ("RIE-2", "residual coherente", residual_coherente),
        ("RIE-3", "evidencia", evidencia_ejecutada),
        ("RIE-4", "limitaciones", limites_declarados),
        ("RIE-5", "supervision", supervision),
        ("RIE-6", "registro vigente", lambda _: registro_vigente()),
    ]

    for id_, nombre, validar in validadores:
        resultado = (
            validar(lista)
            if resultado_estructura[0]
            else (False, "no evaluado: estructura invalida")
        )

        comprobaciones.append((id_, nombre, resultado))

    print("\nVERIFICACION DE RIESGOS\n")

    cumplidas = 0

    for id_, nombre, (ok, evidencia) in comprobaciones:
        cumplidas += int(ok)
        marca = "PASA " if ok else "FALLA"

        linea = f"{marca} {id_} {nombre} -> {evidencia}"

        print(textwrap.fill(
            linea,
            width=100,
            subsequent_indent="      ",
        ))

    total = len(comprobaciones)

    print(f"\n{cumplidas} de {total} comprobaciones cumplidas")

    return 0 if cumplidas == total else 1


if __name__ == "__main__":
    raise SystemExit(main())