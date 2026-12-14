from dataclasses import replace

import verificar_decisiones as v


def test_lectura_decisiones():
    decisiones = v.leer_decisiones()
    assert len(decisiones) >= 5
    assert v.decisiones_completas(decisiones)[0]


def test_decision_sin_costo():
    decisiones = v.leer_decisiones()
    decisiones["D-01"].pop("Costo")

    assert not v.decisiones_completas(decisiones)[0]
    assert not v.costos_reales(decisiones)[0]


def test_lectura_limitaciones():
    filas = v.leer_limitaciones()

    assert filas["LIM-08"]["riesgo"] == "R-03"
    assert "transferencia:T-01" in v.origenes(filas["LIM-08"])


def test_limitaciones_completas():
    assert v.limitaciones_completas(v.leer_limitaciones())[0]


def test_limitacion_ausente():
    filas = v.leer_limitaciones()
    filas.pop("LIM-08")

    ok, detalle = v.limitaciones_completas(filas)

    assert not ok
    assert "transferencia:T-01" in detalle


def test_identificador_exacto():
    assert v.ID_D.findall("PED-1001 y D-03") == ["D-03"]


def test_riesgo_no_cubre_limitacion(monkeypatch):
    lista = tuple(
        replace(r, limites=("L-03",))
        if r.id == "R-03" else r
        for r in v.riesgos.RIESGOS
    )

    monkeypatch.setattr(v.riesgos, "RIESGOS", lista)

    ok, detalle = v.limitaciones_utiles(v.leer_limitaciones())

    assert not ok
    assert "L-08" in detalle


def test_transferencia_registrada():
    assert v.transferencia_registrada(v.leer_limitaciones())[0]