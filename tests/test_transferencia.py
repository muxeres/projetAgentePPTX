from transferencia import evaluar_transferencia


def test_lim_08_relacion_invertida():
    resultado = evaluar_transferencia()["T-01"]

    assert resultado["correcta"] == 1.0
    assert resultado["invertida"] == 1.0
    assert resultado["limitacion_confirmada"]