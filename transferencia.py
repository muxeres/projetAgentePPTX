from src.evaluador_rag_pptx import calcular_groundedness_determinista


OBSERVACIONES = (
    {
        "id": "T-01",
        "causa": "producto",
        "ref": "LIM-08",
        "limite": "L-08",
        "riesgo": "R-03",
        "descripcion": (
            "La metrica lexica no distingue relaciones invertidas "
            "cuando las palabras coinciden."
        ),
    },
)


def evaluar_transferencia():
    evidencia = ["La bomba alimenta el tanque."]

    correcta = calcular_groundedness_determinista(
        "La bomba alimenta el tanque.",
        evidencia,
    )

    invertida = calcular_groundedness_determinista(
        "El tanque alimenta la bomba.",
        evidencia,
    )

    return {
        "T-01": {
            "correcta": correcta,
            "invertida": invertida,
            "limitacion_confirmada": correcta == invertida == 1.0,
        }
    }


def main():
    resultados = evaluar_transferencia()

    for id_, resultado in resultados.items():
        print(f"{id_}: {resultado}")

    confirmado = all(
        resultado["limitacion_confirmada"]
        for resultado in resultados.values()
    )

    print(
        "Limitacion reproducida"
        if confirmado
        else "Comportamiento cambiado: revisar documentacion"
    )

    return 0 if confirmado else 1


if __name__ == "__main__":
    raise SystemExit(main())