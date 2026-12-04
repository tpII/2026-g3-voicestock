# Ejecuciones

Registros de esta campaña:

- [EX-FV-01-20261203-01](EX-FV-01-20261203-01.md) — **PASSED**. FV-01, procedimiento versión 2. Revisión NOT_REVIEWED. Cierra FV-01.
- [EX-FV-02-20261203-01](EX-FV-02-20261203-01.md) — **PASSED**. FV-02, procedimiento versión 2. Diez confirmaciones de esta sesión. Revisión NOT_REVIEWED.
- [EX-FV-03-20261204-01](EX-FV-03-20261204-01.md) — **PASSED**. FV-03, procedimiento versión 2. Revisión NOT_REVIEWED. Incluye el intento accidental del saludo.
- [EX-FV-04-20261204-01](EX-FV-04-20261204-01.md) — **PASSED**. FV-04, procedimiento versión 2. Una carga manual. Revisión NOT_REVIEWED.
- [EX-FV-05-20261204-01](EX-FV-05-20261204-01.md) — **PASSED**. FV-05, procedimiento versión 2. Reinicio de `voicestock-pi` con Ctrl+C. Revisión NOT_REVIEWED.

El cierre que cita estas fichas está en el [informe](../informe.md). No
repite sus cifras. La revisión formal sigue **NOT_REVIEWED**. No es una
decisión de release.

Un archivo entra en esta carpeta cuando empieza una corrida.

Copiar `../templates/execution-template.md` a
`EX-<recorrido>-<YYYYMMDD>-<nn>.md`. Copiar
`../templates/incident-template.md` a `INC-<execution-id>-<nn>.md`.

Cada corrida, también la que repite un recorrido después de una corrección,
usa un id nuevo. No se edita una ejecución anterior para convertirla en otro
resultado. La corrección es un commit aparte en `tests/final-validation`; la
ejecución nueva cita ese commit.

El estado de `../README.md` sigue en **NOT_EXECUTED** solo mientras no
exista un registro. FV-01 a FV-05 tienen ejecución **PASSED**. El cierre
documental está en el [informe](../informe.md). La revisión de las fichas
sigue **NOT_REVIEWED**. Eso no publica una release. Los tiempos medidos no
se escriben en el plan.
