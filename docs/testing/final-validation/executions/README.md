# Ejecuciones

Registros de esta campaña:

- [EX-FV-01-20261203-01](EX-FV-01-20261203-01.md) — **PASSED**. FV-01, procedimiento versión 2. Revisión NOT_REVIEWED. Cierra FV-01. FV-02 no se inició.

Un archivo entra en esta carpeta cuando empieza una corrida.

Copiar `../templates/execution-template.md` a
`EX-<recorrido>-<YYYYMMDD>-<nn>.md`. Copiar
`../templates/incident-template.md` a `INC-<execution-id>-<nn>.md`.

Cada corrida, también la que repite un recorrido después de una corrección,
usa un id nuevo. No se edita una ejecución anterior para convertirla en otro
resultado. La corrección es un commit aparte en `tests/final-validation`; la
ejecución nueva cita ese commit.

El estado de `../README.md` sigue en **NOT_EXECUTED** solo mientras no
exista un registro. Con FV-01 **PASSED** y el resto sin ejecutar, la campaña
queda **IN_PROGRESS** y sin bitácora. Los tiempos medidos no se escriben en
el plan.
