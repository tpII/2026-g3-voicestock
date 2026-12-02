# Ejecuciones

Todavía no hay ninguna. Un archivo entra en esta carpeta cuando empieza una
corrida.

Copiar `../templates/execution-template.md` a
`EX-<recorrido>-<YYYYMMDD>-<nn>.md`. Copiar
`../templates/incident-template.md` a `INC-<execution-id>-<nn>.md`.

Cada corrida, también la que repite un recorrido después de una corrección,
usa un id nuevo. No se edita una ejecución anterior para convertirla en otro
resultado. La corrección es un commit aparte en `tests/final-validation`; la
ejecución nueva cita ese commit.

Mientras no exista un registro, el estado de `../README.md` sigue en
**NOT_EXECUTED**. Los tiempos medidos no se escriben en el plan.
