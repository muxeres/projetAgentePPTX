# Limitaciones conocidas - Store Template Pilot

| ID | Qué no hace | Origen | Riesgo | Efecto | Qué se decidió |
|---|---|---|---|---|---|
| LIM-01 | Detectar todas las variantes de prompt injection | riesgos:L-01 | R-01 | Una instruccion no contemplada puede atravesar el filtro. | Mantener filtrado determinista y revisar ataques ante cambios de seguridad (D-03). |
| LIM-02 | Garantizar fidelidad visual absoluta del PPTX | riesgos:L-02 | R-02 | Pueden existir diferencias visuales no detectadas por la auditoria estructural. | Revisar visualmente cada presentacion antes de utilizarla (D-02). |
| LIM-03 | Certificar la veracidad semantica de cada afirmacion | riesgos:L-03 | R-03 | Una afirmacion puede utilizar terminos presentes en fuentes sin estar realmente respaldada. | Mantener supervision humana y revision de las fuentes documentales (D-01, D-04). |
| LIM-04 | Garantizar un limite monetario absoluto | riesgos:L-04 | R-05 | El costo acumulado puede superar las expectativas del responsable. | Revisar consumo, latencia y costos registrados por cada ejecucion (D-07). |
| LIM-05 | Resolver todas las ambiguedades linguisticas | riesgos:L-05 | R-06 | Una expresion ambigua puede afectar la recuperacion documental. | Mantener las pruebas bilingues y revisar restricciones criticas (D-06). |
| LIM-06 | Garantizar generalizacion del clasificador | riesgos:L-06 | R-07 | Una intencion nueva puede clasificarse incorrectamente fuera del dataset. | Evaluar periodicamente el clasificador y ampliar ejemplos representativos (D-06). |
| LIM-07 | Proporcionar aislamiento multiusuario y antivirus | riesgos:L-07 | R-09 | El despliegue actual no debe considerarse seguro para usuarios independientes. | Restringir el uso al entorno controlado y no exponerlo como servicio publico (D-05). |
| LIM-08 | Distinguir relaciones semanticas invertidas | riesgos:L-08, transferencia:T-01 | R-03 | La metrica puede asignar 1.0 a una afirmacion que invierte la relacion original. | Conservar la revision humana y la prueba de regresion de esta limitacion (D-01, D-04). |