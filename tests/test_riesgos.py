from dataclasses import replace

import riesgos
import verificar_riesgos as verificador

from verificar_mitigaciones import Resultado


def test_estructura_invalida():
    riesgo = replace(riesgos.RIESGOS[0], inherente=(0, 5))
    assert not verificador.estructura((riesgo,))[0]


def test_residual_incoherente():
    original = riesgos.RIESGOS[0]
    riesgo = replace(original, residual=original.inherente)

    assert not verificador.residual_coherente((riesgo,))[0]


def test_evidencia_desconocida(monkeypatch):
    riesgo = replace(
        riesgos.RIESGOS[0],
        evidencia=("tests/test_inexistente.py::test_inexistente",),
    )

    monkeypatch.setattr(verificador, "verificar", lambda: ({}, 0))

    ok, detalle = verificador.evidencia_ejecutada((riesgo,))

    assert not ok
    assert "DESCONOCIDA" in detalle


def test_evidencia_fallida(monkeypatch):
    riesgo = riesgos.RIESGOS[0]

    resultados = {
        referencia: Resultado("FALLA", 1, "Defensa desactivada")
        for referencia in riesgo.evidencia
    }

    monkeypatch.setattr(
        verificador,
        "verificar",
        lambda: (resultados, 1),
    )

    assert not verificador.evidencia_ejecutada((riesgo,))[0]


def test_limitacion_sin_cobertura():
    lista = (
        replace(riesgos.RIESGOS[0], limites=()),
        *riesgos.RIESGOS[1:],
    )

    assert not verificador.limites_declarados(lista)[0]


def test_riesgo_alto_sin_supervision():
    riesgo = replace(
        riesgos.RIESGOS[0],
        supervision=("", "", ""),
    )

    assert not verificador.supervision((riesgo,))[0]


def test_registro_obsoleto(tmp_path, monkeypatch):
    registro = tmp_path / "matriz_riesgos.md"
    registro.write_text(riesgos.renderizar(), encoding="utf-8")

    monkeypatch.setattr(riesgos, "REGISTRO", registro)

    assert verificador.registro_vigente()[0]

    lista = (
        replace(riesgos.RIESGOS[0], nota="Nota modificada"),
        *riesgos.RIESGOS[1:],
    )

    monkeypatch.setattr(riesgos, "RIESGOS", lista)

    assert not verificador.registro_vigente()[0]


def test_registro_manipulado(tmp_path, monkeypatch):
    registro = tmp_path / "matriz_riesgos.md"

    registro.write_text(
        riesgos.renderizar() + "\nContenido modificado\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(riesgos, "REGISTRO", registro)

    assert not verificador.registro_vigente()[0]