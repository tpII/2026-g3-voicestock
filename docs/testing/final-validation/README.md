# Validación final de VoiceStock

Plan para demostrar el prototipo con el hardware real y el pipeline de voz
que está en `develop`. Este directorio es la especificación. Al escribirla
no había ninguna ejecución física. Los resultados están en `executions/` y
el cierre documental en el [informe](informe.md).

La campaña de la Raspberry Pi en
[raspberry-validation](../raspberry-validation/README.md) es el antecedente de
v0.5.0. Quedó cerrada con limitaciones conocidas y sus ejecuciones no se
modifican ni se reutilizan como evidencia de este código.

## Qué se demuestra

Un operador, en una sesión parecida a la presentación ante los profesores,
usa la Raspberry Pi 3 con su pulsador y su micrófono USB. La PC está unida a
la red VoiceStock y sale a Internet por otra interfaz. La PC corre
`voicestock-pc-server` con `VOICESTOCK_AUDIO_PIPELINE=groq`. La Pi corre
`voicestock-pi`, valida el contrato, muestra la propuesta y, solo después de
confirmar, actualiza el stock y el historial en su SQLite.

El recorrido principal es el registro por voz. La carga manual es una
alternativa de uso: se valida una vez y pesa menos que la voz.

Los cinco recorridos, el estado inicial y la forma de calcular el stock
esperado están en el [plan](test-plan.md). Cómo medir y cómo resumir está en
el [protocolo de medición](measurement-protocol.md).

| Id | Recorrido |
| --- | --- |
| FV-01 | Preparación, arranque y conectividad del sistema completo |
| FV-02 | Agregar y quitar stock por voz, del botón a la confirmación y a la base |
| FV-03 | Cancelación, pedido no usable, falla de comunicación recuperable y reintento |
| FV-04 | Una operación manual y su efecto en stock e historial |
| FV-05 | Reinicio: lo confirmado permanece; lo no confirmado no se aplica |

## Qué queda fuera

- Repetir una prueba por componente de la campaña v0.5.0.
- El servidor stub, `voicestock-pi-web`, `voicestock-pi-ptt`,
  `voicestock-pi-client` y `voicestock-pi --demo`.
- Un umbral de latencia o un porcentaje mínimo de acierto.
- Un video. Puede grabarse después como respaldo de la presentación. No hace
  falta para cerrar el informe de esta campaña.
- La pieza física de la carcasa. Los planos pueden existir sin esa pieza.
  Esta campaña no la exige ni la evalúa.
- Cambios de código de producción dentro del commit que agrega este plan.

## Estado

Ejecuciones: FV-01 a FV-05 están **PASSED**. La revisión formal de cada
ficha sigue **NOT_REVIEWED**.

Cierre documental: escrito en el [informe](informe.md) y en la bitácora del
3 y del 4 de diciembre de 2026. Los números quedan en las ejecuciones.

Release: este cierre no decide publicar una versión ni crea una etiqueta.

| Id | Resultado | Ejecución |
| --- | --- | --- |
| FV-01 | **PASSED** | [EX-FV-01-20261203-01](executions/EX-FV-01-20261203-01.md) |
| FV-02 | **PASSED** | [EX-FV-02-20261203-01](executions/EX-FV-02-20261203-01.md) |
| FV-03 | **PASSED** | [EX-FV-03-20261204-01](executions/EX-FV-03-20261204-01.md) |
| FV-04 | **PASSED** | [EX-FV-04-20261204-01](executions/EX-FV-04-20261204-01.md) |
| FV-05 | **PASSED** | [EX-FV-05-20261204-01](executions/EX-FV-05-20261204-01.md) |

El comportamiento descrito se leyó en `develop` en
`3f0e1b764fdc3ef6a66708197ffc25256aaa5e8c`. Al ejecutar, el registro cita el
commit que realmente corre en la Pi y en la PC.

## Cómo ejecutar

1. Leer el [plan](test-plan.md) y el
   [protocolo](measurement-protocol.md).
2. Seguir FV-01, FV-02, FV-03, FV-04 y FV-05 en ese orden. Si un recorrido
   queda **BLOCKED**, los que dependen de su estado no se marcan como
   aprobados.
3. Copiar [templates/execution-template.md](templates/execution-template.md) a
   `executions/EX-<id>-<YYYYMMDD>-<nn>.md` antes de medir.
   Ejemplo: `executions/EX-FV-02-20261202-01.md`.
4. Cada intento, también el que falla, ocupa una fila. Una repetición usa un
   id nuevo. No se edita una ejecución anterior para convertirla en un acierto.
5. La evidencia sigue [evidence/README.md](evidence/README.md).
6. Si un criterio obligatorio no se cumple, el estado es **FAILED** y se abre
   [templates/incident-template.md](templates/incident-template.md) como
   `executions/INC-<execution-id>-<nn>.md`.
7. La bitácora se escribe una vez, al final del día de prueba, en español, y
   enlaza los registros. No se crea una entrada antes de que ese día ocurra.

## Si aparece un defecto

La corrección futura se hace en `tests/final-validation`, con un commit
identificable, y se vuelve a ejecutar solo el recorrido afectado. El registro
y la evidencia del fallo original quedan como estaban. La ejecución nueva
tiene otro id y cita el commit de la corrección.

## Documentos que no mandan en esta campaña

Estas frases quedaron atrás del código de `3f0e1b7` y no se siguen:

- `docs/setup/pc-audio-pipeline.md` todavía dice, al principio, que la
  confirmación usa `ProvisionalOperationExecutor` y no persiste stock.
  `voicestock-pi` con base configurada usa `InventoryExecutor`.
- `docs/setup/pi-runtime.md` todavía presenta el handler de la PC como stub.
  Esta campaña arranca la PC en `groq`.
- El flujo de la operación pendiente describe el stub como respuesta por
  defecto. Con `groq`, la PC devuelve un contrato versión 1.

La fuente de los comandos, los mensajes y la persistencia es el plan, que
sigue el código y los contratos vigentes:
[confirmación](../../interfaces/operation-confirmation.md),
[runtime](../../setup/pi-runtime.md),
[pipeline](../../setup/pc-audio-pipeline.md) y
[página](../../interfaces/pending-operation-web-ui.md).
