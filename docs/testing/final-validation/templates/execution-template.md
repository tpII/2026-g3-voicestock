# EX-<ID>-<YYYYMMDD>-<NN>

- Execution id:
- Scenario: FV-0N, enlace a `../test-plan.md`
- Procedure version: 1
- Status: IN_PROGRESS
- Review status: NOT_REVIEWED

## Sesión

- Inicio (ISO 8601 con desfase numérico):
- Fin (ISO 8601 con desfase numérico):
- Operator:
- Otras personas:

## Revisión bajo prueba

Completar en la Pi y en la PC. Si la PC no cambió desde una ejecución citada,
alcanza el enlace y el desvío nuevo.

- Máquina:
- Rama:
- `git rev-parse HEAD`:
- `git status --porcelain` (vacío o el desvío):
- Commit de esta especificación:

## Condiciones

Copiar el bloque del
[protocolo](../measurement-protocol.md#condiciones-que-permiten-leer-los-tiempos)
o escribir «igual que EX-... salvo:».

- Pi:
- PC:
- Ruta de la base:
- `voicestock-pi-database status`:
- Cantidades base:
- Interfaces y direcciones:
- Dispositivo de audio:
- Pipeline: `groq` y modelos, sin pegar la clave
- Condiciones notadas, o ninguna:

## Procedimiento

- Desvíos, o ninguno:
- Método de reinicio, si este registro es FV-05:

## Intentos

Una fila por intento, incluido el que falla. Los tiempos usan la unidad que
mostró el instrumento. `not_collected` no es un fallo del producto.

| # | Frase | Acción, producto y cantidad previstos | Texto reconocido o aviso | Acción, producto y cantidad propuestos | Campos coinciden | Decisión | Clase | Tiempo | Stock esperado | Stock observado |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| | | | | | | | | | | |

## Resumen de tiempos

Solo intentos `exito` de esta ejecución. Sin desvío, sin percentil y sin
umbral. La media solo si hay al menos dos valores. FV-03 y FV-04 no se mezclan
con el resumen de FV-02.

| Intervalo | n | Unidad | Mínimo | Mediana | Máximo | Media, si n >= 2 |
| --- | --- | --- | --- | --- | --- | --- |
| t_propuesta | | | | | | |
| t_stock | | | | | | |
| t_aviso | | | | | | |

Conteos: intentos, exito, interpretacion, falla_sistema, inducido, not_collected.

## Evidencia

| Id | Descripción | SHA-256 | Ubicación |
| --- | --- | --- | --- |
| | | | |

Las rutas son relativas al repositorio o URI externos. El audio y el video
quedan fuera del repositorio. Sin claves y sin la frase de la red.

## Esperado y observado

| Paso o criterio | Esperado | Observado |
| --- | --- | --- |
| | | |

## Incidencias

- Ninguna, o enlaces a `INC-<execution-id>-<nn>` junto a este archivo.

## Desvíos

- Ninguno, o qué cambió y por qué la ejecución siguió.

## Decisión

- Estado al cerrar: PASSED, FAILED o BLOCKED
- Fundamento, con los id de criterio:
- Paso siguiente: continuar, nueva ejecución, o un commit posterior de
  corrección en `tests/final-validation` seguido de una ejecución nueva de
  este recorrido

Este archivo queda como se escribió. Un intento posterior usa otro id.

## Revisión

- Revisor:
- Fecha:
- Notas:
- Review status: NOT_REVIEWED, REVIEWED o CHANGES_REQUESTED

Una revisión que pide cambios no borra este archivo.

Este registro no actualiza por sí solo `docs/bitacora/bitacora.md`. Al final
del día de prueba se agrega una entrada en español que enlaza las ejecuciones
de ese día.
