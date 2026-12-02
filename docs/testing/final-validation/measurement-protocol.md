# Protocolo de medición

Reglas comunes de la [validación final](README.md). Un recorrido puede pedir
un dato más. No reemplaza estas reglas por una impresión sin registro.

No hay umbral de tiempo ni de acierto. La muestra prevista no alcanza para un
intervalo de confianza, un percentil ni una afirmación de estabilidad. El
informe describe lo observado.

## Instrumento

Un cronómetro, o un video cuyo encuadre muestre a la vez el momento de soltar
el botón y la página. El mismo instrumento se usa en toda la sesión. Se anota
cuál es y qué resolución muestra. No se agregan dígitos que el instrumento no
dio. No se restan relojes de la Pi y de la PC: no están sincronizados.

El video, si se usa para leer un tiempo, queda fuera del repositorio. En el
registro van los tiempos leídos y el identificador del archivo.

## Intervalos

| Nombre | Inicio | Fin | Qué incluye |
| --- | --- | --- | --- |
| `t_propuesta` | Se suelta el pulsador | El título de la tarjeta pendiente se lee en la página | Corte del audio, envío, catálogo, Groq, validación en la Pi y la espera del sondeo de la página |
| `t_stock` | Se presiona Confirmar | La celda Stock de ese producto, en Catálogo, muestra la cantidad nueva | La confirmación, la transacción y el paso manual hasta ver el número |
| `t_aviso` | Se suelta el pulsador | Aparece el aviso de fallo y la página vuelve a poder escuchar | Un intento que no produjo tarjeta |

La página pide `GET /api/v1/system-status` cerca de una vez por segundo, y
cerca de dos segundos después de perder la conexión. Un `t_propuesta` corto
puede incluir esa espera. Se informa el tiempo leído, sin restarle un segundo.

`t_stock` se toma siempre con la misma secuencia: Confirmar, abrir Catálogo,
filtrar por marca, variante y presentación de ese producto, Aplicar, y leer
la celda Stock de esa fila. Es el tiempo que ve el operador. No es el tiempo
del `commit` de SQLite.

`t_propuesta` y `t_stock` se resumen solo con intentos confirmados y
coincidentes con lo dicho. `t_aviso` se resume aparte. Un timeout no se usa
como si fuera el tiempo de una propuesta exitosa.

## Repeticiones de voz

FV-02 prevé 5 intentos de alta y 5 de baja, en el orden del plan. Cada uno se
anota, salga bien o mal. No se descarta el primero y no se reemplaza una fila
fallida por otra posterior.

Esos diez intentos son el plan de la sesión. No son una muestra que autorice
desvío estándar, percentil ni prueba de hipótesis.

Si al terminar los diez falta un alta confirmada o una baja confirmada, se
puede seguir en la misma ejecución. Las filas extra también se conservan. Si
se corta antes, lo que no se hizo queda `not_collected`: no es un fallo del
producto, y el criterio de haber visto ese efecto queda sin cumplir.

FV-03 aporta un reintento después de la falla inducida. Su tiempo no entra en
el resumen de FV-02: el servidor acaba de reiniciarse. FV-04 no se cronometra
en serie.

## Qué se anota en cada intento de voz

- Frase dicha.
- Acción, producto y cantidad previstos.
- Texto reconocido, o el aviso si no hay tarjeta.
- Acción, producto, cantidad y unidad propuestos. Si no hay tarjeta, `ninguno`.
- Coincidencia de cada campo: `si` o `no`.
- Decisión: `confirmar`, `cancelar` o `sin tarjeta`.
- Clase, según la tabla de abajo.
- `t_propuesta`, `t_stock` o `t_aviso`, con la unidad que mostró el instrumento.
- Stock esperado y stock leído después de la decisión.

Se confirma solo cuando acción, producto y cantidad coinciden con lo dicho.
Una propuesta distinta se cancela. Confirmar una propuesta distinta es un
fallo del recorrido: el stock dejaría de corresponder a la intención
registrada.

## Clases de resultado

| Clase | Cuándo se usa |
| --- | --- |
| `exito` | La propuesta coincide, se confirma, y el stock, el movimiento y `operation_results` cierran con la cuenta |
| `interpretacion` | El sistema volvió a un estado usable y no cambió el stock, pero el sentido no coincidió: transcripción vacía, producto desconocido, rechazo semántico, contrato inválido por el contenido, o una tarjeta con otro producto, otra acción u otra cantidad |
| `falla_sistema` | La captura, la comunicación, el proveedor, la lectura de la respuesta, un error inesperado, `execution_failed`, `outcome_unknown`, o un stock distinto del que corresponde a lo confirmado |
| `inducido` | La falla de comunicación pedida por FV-03, recuperada después |
| `not_collected` | El operador no llegó a hacer ese intento |

`transcription_empty` («No se entendió lo que dijiste») es `interpretacion`.
`transcription_failed` y `transcription_timeout` son `falla_sistema`: el
reconocimiento no llegó a devolver un texto usable por una falla del servicio.

`invalid_contract` y `semantic_rejection` en FV-03 son el manejo previsto de
un pedido no usable. Se anotan como `interpretacion` cuando no mueven stock.
Si el modelo elige un producto ante una frase ambigua, también es
`interpretacion`: se cancela y no se lo trata como defecto por sí solo.

`pc_unreachable`, `communication_timeout`, `provider_unavailable`,
`provider_timeout`, `provider_failed`, `provider_not_configured`,
`catalog_unavailable` (visible como `provider_unavailable`), `invalid_response`,
`capture_failed`, `audio_read_failed` y `unexpected` son `falla_sistema`,
salvo el corte de servidor pedido por FV-03, que es `inducido`.

La categoría sale de `failure.category` en `GET /api/v1/system-status`. El
mensaje de la página tiene que ser el de esa categoría. El texto libre del
proveedor no se copia al registro si puede contener datos de la cuenta.

## Resumen para el informe

Cuando existan registros, el informe cuenta:

- intentos, éxitos, interpretaciones, fallas de sistema e intentos no hechos;
- para `t_propuesta` y para `t_stock` de los éxitos: cantidad, mínimo, mediana
  y máximo;
- la media aritmética solo si hay al menos dos éxitos en ese intervalo, dicha
  como descripción de esas lecturas.

La mediana, con cantidad impar, es el valor central. Con cantidad par, es el
promedio de los dos centrales, sin agregar precisión que las lecturas no
tienen. No se publica desvío, percentil ni intervalo. No se mezcla `t_aviso`
con `t_propuesta`. No se informa una tasa como si fuera la exactitud del
producto fuera de esta sesión.

Al lado van las limitaciones que se hayan observado y las que este protocolo
ya acepta: dependencia de Internet y de Groq, una sola operación por frase,
nombres de catálogo que pueden ser ambiguos, sondeo de aproximadamente un
segundo, resolución del cronómetro y sala sin control ambiental. La
temperatura se escribe solo si hubo termómetro; si no, **NOT MEASURED**.

## Condiciones que permiten leer los tiempos

En la primera ejecución de la sesión, y de nuevo si algo cambia:

- `git rev-parse HEAD`, `git status --porcelain` y la rama, en la Pi y en la PC;
- modelo de la Pi, `PRETTY_NAME`, `uname -srvmo`, `python --version`;
- versiones de `voicestock`, `gpiozero`, `sounddevice`, `httpx`, `fastapi` y
  `uvicorn`;
- `vcgencmd get_throttled` si el comando existe; si no, el comando ausente;
- pin BCM, `--bounce-time`, nombre de `--input-device` y micrófono conectado;
- ruta de `VOICESTOCK_DATABASE` y la salida de `voicestock-pi-database status`;
- `VOICESTOCK_PC_URL`, `VOICESTOCK_PC_TIMEOUT`, `VOICESTOCK_WEB_HOST`,
  `VOICESTOCK_WEB_PORT`;
- en la PC, `VOICESTOCK_AUDIO_PIPELINE`, modelos, `VOICESTOCK_PI_URL`, host y
  puerto, y que la ruta por defecto no sea la interfaz VoiceStock;
- nombres de interfaz leídos con `ip` o `nmcli`, no supuestos;
- alimentación visible, o **UNKNOWN**;
- cualquier cambio notado: otro puerto USB, un hub, otro proceso usando el
  micrófono, otra red con el mismo SSID.

No se anota la clave de Groq ni la frase de la red Wi-Fi.

Una copia de trabajo sucia, o un commit distinto del que se acordó para la
sesión, es un desvío. Se escribe antes de la primera medición. La sesión puede
seguir con ese desvío explícito.
