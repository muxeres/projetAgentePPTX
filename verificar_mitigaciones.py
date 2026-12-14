from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import pytest

from riesgos import RIESGOS


RAIZ = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Resultado:
    estado: str
    casos: int
    detalle: str


class VerificadorEvidencias:

    def __init__(self, referencias: tuple[str, ...]):
        self.referencias = referencias
        self.casos = defaultdict(list)
        self.reportes = defaultdict(dict)

    @staticmethod
    def coincide(nodeid: str, referencia: str) -> bool:
        return (
            nodeid == referencia
            or nodeid.startswith(f"{referencia}[")
        )

    @pytest.hookimpl(trylast=True)
    def pytest_collection_modifyitems(self, config, items):
        seleccionados = []
        descartados = []

        for item in items:
            if any(
                self.coincide(item.nodeid, referencia)
                for referencia in self.referencias
            ):
                seleccionados.append(item)
            else:
                descartados.append(item)

        items[:] = seleccionados

        if descartados:
            config.hook.pytest_deselected(items=descartados)

    def pytest_collection_finish(self, session):
        for item in session.items:
            for referencia in self.referencias:
                if self.coincide(item.nodeid, referencia):
                    self.casos[referencia].append(item.nodeid)

    def pytest_runtest_logreport(self, report):
        self.reportes[report.nodeid][report.when] = (
            report.passed
            and not hasattr(report, "wasxfail")
        )

    def resultados(self) -> dict[str, Resultado]:
        resultados = {}

        for referencia in self.referencias:
            casos = self.casos.get(referencia, [])

            if not casos:
                resultados[referencia] = Resultado(
                    estado="DESCONOCIDA",
                    casos=0,
                    detalle="No se encontro la prueba",
                )
                continue

            fallidos = []

            for caso in casos:
                fases = self.reportes.get(caso, {})

                if not all(
                    fases.get(fase, False)
                    for fase in ("setup", "call", "teardown")
                ):
                    fallidos.append(caso)

            resultados[referencia] = Resultado(
                estado="FALLA" if fallidos else "PASA",
                casos=len(casos),
                detalle=(
                    "; ".join(fallidos)
                    if fallidos
                    else "Todos los casos ejecutados correctamente"
                ),
            )

        return resultados


def obtener_referencias() -> tuple[str, ...]:
    return tuple(dict.fromkeys(
        evidencia
        for riesgo in RIESGOS
        for evidencia in riesgo.evidencia
    ))


def verificar() -> tuple[dict[str, Resultado], int]:
    plugin = VerificadorEvidencias(obtener_referencias())

    codigo = pytest.main(
        [
            str(RAIZ / "tests"),
            f"--rootdir={RAIZ}",
            "-q",
            "--tb=short",
            "-p", "no:cacheprovider",
        ],
        plugins=[plugin],
    )

    return plugin.resultados(), int(codigo)


def main() -> int:
    resultados, codigo = verificar()

    print("\nVERIFICACION DE MITIGACIONES\n")

    aprobadas = 0
    total_casos = 0

    for referencia, resultado in resultados.items():
        aprobadas += resultado.estado == "PASA"
        total_casos += resultado.casos

        print(
            f"{resultado.estado:12} "
            f"{referencia} "
            f"({resultado.casos} casos)"
        )

        if resultado.estado != "PASA":
            print(f"    {resultado.detalle}")

    print(
        f"\n{aprobadas} de {len(resultados)} "
        "evidencias verificadas"
    )

    print(f"Casos individuales: {total_casos}")

    return 0 if (
        codigo == 0
        and resultados
        and aprobadas == len(resultados)
    ) else 1


if __name__ == "__main__":
    raise SystemExit(main())