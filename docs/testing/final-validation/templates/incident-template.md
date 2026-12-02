# INC-<EXECUTION-ID>-<NN>

- Incident id:
- Execution: enlace al registro
- Scenario:
- Severity: bloquea el recorrido, falla un criterio, u observación
- Status: OPEN

## Cuándo

- ISO 8601 con desfase numérico:
- Operator:

## Qué ocurrió

Hecho observado. En esta sección no se propone el cambio de código.

## Clase

- `falla_sistema`, `interpretacion` o `inducido`:
- `failure.category` y el mensaje mostrado, si la página produjo uno:

## Evidencia

| Id | SHA-256 | Ubicación |
| --- | --- | --- |
| | | |

## Criterio afectado

- Id de criterio del plan, o `precondition`.

## Stock

- Producto, cantidad esperada y cantidad observada.
- Si se agregó un movimiento o una fila de `operation_results`:

## Recuperación inmediata

Qué se hizo para dejar el equipo usable. Eso no cierra la incidencia.

## Seguimiento

- Preguntas abiertas:
- Commit de corrección en `tests/final-validation`, cuando exista:
- Id de la ejecución nueva, si hace falta:

No marcar la ejecución padre como **PASSED** mientras esta incidencia esté
OPEN y falle un criterio o impida una evidencia obligatoria. No editar la
ejecución padre para convertirla en un resultado posterior.
