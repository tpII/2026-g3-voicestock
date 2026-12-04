# Informe de la validación final

Cierre documental de FV-01 a FV-05. Las cifras y los tiempos se copian de
las ejecuciones. No se recalculan. Este archivo no decide publicar una
release y no revisa las fichas: las cinco siguen **NOT_REVIEWED**.

La campaña de v0.5.0 tiene otro alcance, sus fallos históricos y su
[informe](../raspberry-validation/v0.5.0-campaign-report.md). No se
reescribe aquí y esta campaña no la corrige hacia atrás.

## Qué se probó

Un operador, Juan Cruz Ferreira Monteiro, usó la Raspberry Pi con pulsador
y micrófono, y la PC con `voicestock-pc-server` en `groq`. La base de los
recorridos es `final-validation-20261203.sqlite3`, separada de
`final-validation.sqlite3`, que se creó con el reloj mal y no se borró.

| Id | Recorrido | Resultado | Ejecución |
| --- | --- | --- | --- |
| FV-01 | Preparación, arranque y conectividad | **PASSED** | [EX-FV-01-20261203-01](executions/EX-FV-01-20261203-01.md) |
| FV-02 | Altas y bajas por voz | **PASSED** | [EX-FV-02-20261203-01](executions/EX-FV-02-20261203-01.md) |
| FV-03 | Cancelación, pedido no usable y comunicación | **PASSED** | [EX-FV-03-20261204-01](executions/EX-FV-03-20261204-01.md) |
| FV-04 | Carga manual | **PASSED** | [EX-FV-04-20261204-01](executions/EX-FV-04-20261204-01.md) |
| FV-05 | Reinicio del proceso de la Pi | **PASSED** | [EX-FV-05-20261204-01](executions/EX-FV-05-20261204-01.md) |

Esos **PASSED** son el resultado de cada ejecución. La revisión formal sigue
**NOT_REVIEWED**. El cierre documental es este informe y las entradas del
3 y del 4 de diciembre en la [bitácora](../../bitacora/bitacora.md). Ninguna
de las dos cosas es una decisión de release.

## Entorno y revisión registrados en FV-01

Lo leído en la PC al documentar FV-01, sin volver a medirlo después:

- Rama `tests/final-validation`, commit
  `59aba23487c154ce4974329ad29e4c318021de43`. El `git status --porcelain`
  de la PC estaba vacío antes de crear esa ficha.
- Arch Linux. El intérprete del servidor era Python 3.14.7. El paquete
  `voicestock` del `.venv` de la PC era 0.5.0.
- `VOICESTOCK_AUDIO_PIPELINE=groq`, escucha en `192.168.50.2:8000`,
  `VOICESTOCK_PI_URL=http://192.168.50.1:8000`. La clave entró por
  `scripts/run_with_api_keys.sh`. No se copia.
- `wlo1` en `192.168.1.87/24`, ruta por defecto por `192.168.1.1`.
  `wlp0s20f0u1` en `192.168.50.2/24`. El `curl -I` a `https://api.groq.com`
  devolvió `404`. Ese código no es prueba de autenticación.
- La página en `http://192.168.50.1:8000/` se vio en reposo, con carga
  manual y sin «Generar pedido de prueba».

Lo informado por el operador y no releído en las fichas siguientes:

- La Pi en el mismo commit. Su `git status --porcelain` quedó
  **NOT_MEASURED**.
- Python 3.13.5 en la Pi. Pin `17`, `--bounce-time 0.05`,
  `--input-device voicestock_mic`, en el script de arranque.
- `VOICESTOCK_PC_URL=http://192.168.50.2:8000` y la base
  `/home/g3voicestock/.local/share/voicestock/final-validation-20261203.sqlite3`.
  `VOICESTOCK_PC_TIMEOUT` no está en ese script.
- `vcgencmd get_throttled` devolvió `throttled=0x50005`: subtensión y
  throttling actuales, y ambos ya ocurridos. Se decidió continuar.
  Alimentación visible: UNKNOWN. Temperatura: **NOT MEASURED**.
- El reloj de la Pi estuvo en 2026-11-05, sin NTP, al crear la primera
  base. Después de activar NTP, una lectura fue
  `2026-12-03T12:16:30-03:00`. No se restan relojes.

FV-02 a FV-05 enlazan esas condiciones y no informan un cambio de entorno.

## FV-01

Preparación y arranque. Criterios FV-01-A a FV-01-D cumplidos en
[la ejecución](executions/EX-FV-01-20261203-01.md). La evidencia de red,
proceso y HTTP está en esa ficha. No hay archivo aparte en `evidence/`.

## FV-02

### Éxito funcional

En esa sesión, cinco altas de 2 unidades de Gaseosa Coca-Cola Zero 2,25 L
y cinco bajas de 1 unidad de Gaseosa Coca-Cola Original 500 ml se
confirmaron, con movimiento y fila `confirmed`. El stock pasó de 12 a 22
en la Zero y de 30 a 25 en la original. No hizo falta un intento extra.
Evidencia:
[salida SQLite aportada por el operador](evidence/EX-FV-02-20261203-01-sqlite.md).

### Desempeño observado de voz

Sobre los diez intentos A1–B5 de esa sesión, sin dejar ninguno afuera:
10 propusieron la acción, el producto y la cantidad de su fila, y 10 se
confirmaron. No quedó un intento sin confirmar. En B3 el texto reconocido
omite «original» y la tarjeta mostró el producto de la intención. Ese
conteo describe esta sesión. No es una tasa general de acierto.

### Tiempos

Copiados de la ejecución. A1 quedó **NOT_MEASURED** y no entra. `t_aviso`
no aplica: los diez produjeron tarjeta.

| Intervalo | n | Unidad | Mínimo | Mediana | Máximo | Media, si n >= 2 |
| --- | --- | --- | --- | --- | --- | --- |
| t_propuesta | 9 | s | 1,98 | 2,10 | 20 | 5,61 |
| t_stock | 9 | s | 0,20 | 0,30 | 0,75 | 0,39 |

La ficha escribe la suma 50,48 y el cociente `50,48 / 9 = 5,608…` para
`t_propuesta`, y la suma 3,53 y el cociente `3,53 / 9 = 0,3922…` para
`t_stock`. La media de la tabla es ese cociente redondeado al centésimo.
No se agrega otra precisión. Esos tiempos se leen con
`throttled=0x50005`. La resolución del cronómetro es **NOT_MEASURED**.

## FV-03

Cancelación planificada de una tarjeta coincidente: la Zero siguió en 22
y no hubo movimiento de esa cancelación. El arroz y el saludo repetido
volvieron a «Listo para escuchar», sin tarjeta y sin confirmación, con el
aviso «El pedido no tiene un formato válido. Presioná el botón para
intentar de nuevo.» No hay `system-status` de esos dos pasos, así que no
se asigna `failure.category`.

Desvío: en el lugar del saludo, el operador dijo primero una operación
válida de stock. La frase y el tiempo no se registraron. La canceló y
después dijo «Hola, ¿cómo estás?». Los dos `operation_id` cancelados no se
atribuyen uno a cada cancelación.

Con `voicestock-pc-server` detenido, `failure.category` fue
`pc_unreachable`. El reintento, otra vez en `groq` según el operador,
confirmó un alta y llevó la Zero de 22 a 24. La original quedó en 25 y la
yerba en 18. Esos tiempos no entran en A1–B5. Evidencia:
[HTTP y SQLite](evidence/EX-FV-03-20261204-01-http-sqlite.md).

## FV-04

Una sola carga manual: agregar 1 de Yerba Playadito 1 kg. Antes de preparar
había 18. Después de confirmar, la página y el SQLite muestran 19. El único
movimiento posterior a FV-03 es la secuencia 102, `manual_adjustment`, de
18 a 19. No hubo una lectura independiente entre preparar y confirmar. La
original sigue en 25 y la Zero en 24. No hay serie de tiempos. Evidencia:
[SQLite](evidence/EX-FV-04-20261204-01-sqlite.md).

## FV-05

La propuesta abandonada se preparó por voz: agregar 1 de Yerba Playadito
1 kg, id `9cd090ce-2011-4dfb-81a7-6affe8d3ad20`. No es la carga manual de
FV-04. La lectura SQLite se tomó con esa propuesta ya pendiente, antes de
detener la Pi. El cierre de FV-04, 25 / 24 / 19, es la referencia previa.

Se detuvo solo `voicestock-pi` con Ctrl+C. El equipo no se reinició. La
salida muestra un cierre ordenado. El código de salida no se midió. Tras
volver a arrancar, la página y `system-status` quedaron en reposo, sin la
tarjeta. El stock siguió en 25 / 24 / 19. Los movimientos siguieron en 102,
con las confirmaciones 101 y 102 y sus mismos id. El id abandonado no tiene
movimiento ni fila de resultado, ni antes ni después. Evidencia:
[HTTP, cierre del proceso y SQLite](evidence/EX-FV-05-20261204-01-http-sqlite.md).

## Limitaciones

- Una campaña, en el hardware y el entorno registrados en FV-01. No afirma
  estabilidad ni se extiende a otra sala, otra red u otra revisión.
- Depende de Internet y de Groq. El `404` hacia `api.groq.com` solo muestra
  salida por la interfaz que no es la celda.
- La resolución del cronómetro no está registrada. Un `t_propuesta` corto
  puede incluir el sondeo de aproximadamente un segundo. No se restó.
- `throttled=0x50005` en FV-01 limita la lectura de los tiempos. No se
  volvió a medir. La temperatura es **NOT MEASURED**.
- Las capturas de pantalla no están en el repositorio. No hay SHA-256 de
  imágenes.
- Las cinco fichas siguen **NOT_REVIEWED**.
- No se publican desvío estándar, percentil, intervalo de confianza ni un
  umbral de acierto. El 10/10 de FV-02 no sale de esa sesión.
- Lo que una ficha marca como informe del operador, o como no releído, no
  se convierte aquí en una medición nueva.
