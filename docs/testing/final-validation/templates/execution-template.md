# EX-<ID>-<YYYYMMDD>-<NN>

- Execution id:
- Scenario: FV-0N, enlace a `../test-plan.md`
- Procedure version: 2
- Status: IN_PROGRESS
- Review status: NOT_REVIEWED

## Sesión

- Inicio (ISO 8601 con desfase numérico):
- Fin (ISO 8601 con desfase numérico):
- Operator:
- Otras personas:

## Revisión bajo prueba

En FV-01 se completa. En otro recorrido de la misma sesión alcanza «igual que
EX-FV-01-... salvo:» y el desvío, si lo hay.

- Máquina y rama, Pi:
- `git rev-parse HEAD` y `git status --porcelain`, Pi:
- Máquina y rama, PC:
- `git rev-parse HEAD` y `git status --porcelain`, PC:
- Commit de esta especificación:

## Condiciones

Una vez por sesión, en FV-01, con el bloque del
[protocolo](../measurement-protocol.md#condiciones-que-permiten-leer-los-tiempos).
Después, enlazar esa ejecución.

- Enlace, o resumen si esta es FV-01:
- Qué cambió respecto de ese enlace:

## Checklist

Marcar el recorrido de esta ejecución. El texto de cada ítem está en el plan.

- [ ] Ítems del checklist de FV-0N revisados
- [ ] Stock esperado y observado escritos en el cierre
- [ ] SQL o HTTP de cierre enlazado una sola vez
- [ ] Incidencias: ninguna, o enlace

## Intentos de FV-02

Completar durante la demostración las columnas de la derecha. La frase y la
intención ya están escritas: no se cambian después de ver la respuesta. Si se
dijeron otras palabras, van en una nota y la intención queda.

`Coincide` compara la propuesta con la intención de la fila. `Stock leído` se
llena al confirmar. Si no hubo confirmación, dejar el último stock conocido.
La clase se completa al cierre, no con el botón en la mano.

| Intento | Frase asignada | Intención | Texto o aviso | Propuesta | Coincide | Decisión | Tiempo | Stock leído | Nota | Clase |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A1 | Agregá dos Coca Zero de dos veinticinco | Agregar 2, Zero 2,25 L | | | | | | | | |
| A2 | Sumá dos Coca-Cola Zero de dos litros veinticinco | Agregar 2, Zero 2,25 L | | | | | | | | |
| A3 | Agregame dos Coca sin azúcar de dos litros y cuarto | Agregar 2, Zero 2,25 L | | | | | | | | |
| A4 | Quiero agregar dos gaseosas Coca Zero de dos veinticinco | Agregar 2, Zero 2,25 L | | | | | | | | |
| A5 | Agregá dos unidades de Coca-Cola Zero de dos litros y cuarto | Agregar 2, Zero 2,25 L | | | | | | | | |
| B1 | Quitá una Coca chica | Quitar 1, original 500 ml | | | | | | | | |
| B2 | Sacá una Coca-Cola original de quinientos mililitros | Quitar 1, original 500 ml | | | | | | | | |
| B3 | Quiero quitar una gaseosa Coca-Cola original de quinientos mililitros | Quitar 1, original 500 ml | | | | | | | | |
| B4 | Restá una Coca chica | Quitar 1, original 500 ml | | | | | | | | |
| B5 | Quitame una Coca-Cola original chica | Quitar 1, original 500 ml | | | | | | | | |

Extras, si hicieron falta para el circuito. No ocupan el lugar de una fila A o B.

| Extra | Frase reutilizada | Intención | Texto o aviso | Propuesta | Coincide | Decisión | Tiempo | Stock leído | Clase |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| | | | | | | | | | |

Si esta ejecución no es FV-02, tachar esta sección.

## Pasos de FV-03, FV-04 o FV-05

Una fila por paso del plan. En FV-02 no se usa.

| Paso | Qué se hizo | Qué se vio | Decisión | Stock leído |
| --- | --- | --- | --- | --- |
| | | | | |

## Cierre del recorrido

Se completa al terminar el recorrido, con una consulta. El detalle de entorno
no se repite aquí.

- Stock esperado, por producto:
- Stock observado, por producto:
- Enlace a la transcripción SQL o HTTP:
- `operation_id` relevantes:

## Desempeño de los diez

Solo FV-02. Los extras no entran en estas cuentas. No es un porcentaje mínimo
ni una tasa general de reconocimiento.

- Propusieron bien acción, producto y cantidad: de 10
- Se confirmaron: de 10
- No se confirmaron, y por qué:

## Resumen de tiempos

Solo confirmaciones coincidentes de esta ejecución. Sin desvío, sin percentil
y sin umbral. La media solo si hay al menos dos valores. El reintento de FV-03
no se mezcla con A1–B5.

| Intervalo | n | Unidad | Mínimo | Mediana | Máximo | Media, si n >= 2 |
| --- | --- | --- | --- | --- | --- | --- |
| t_propuesta | | | | | | |
| t_stock | | | | | | |
| t_aviso | | | | | | |

## Evidencia

| Id | Descripción | SHA-256 | Ubicación |
| --- | --- | --- | --- |
| | | | |

Las rutas son relativas al repositorio o URI externos. El audio y el video
quedan fuera del repositorio. Sin claves y sin la frase de la red.

## Esperado y observado

| Criterio | Esperado | Observado |
| --- | --- | --- |
| | | |

## Incidencias

- Ninguna, o enlaces a `INC-<execution-id>-<nn>` junto a este archivo.

## Desvíos

- Ninguno, o qué cambió y por qué la ejecución siguió.

## Decisión

- Estado al cerrar: PASSED, FAILED o BLOCKED
- Fundamento, con los id de criterio. En FV-02, separar el circuito funcional del conteo de los diez:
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
