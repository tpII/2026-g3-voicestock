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

FV-02 tiene diez intentos, A1–A5 y B1–B5, con la frase y la intención ya
escritas en el plan. Cada uno se anota, salga bien o mal. No se descarta el
primero y no se reemplaza una fila fallida por otra posterior. La comparación
usa la intención de esa fila. No se cambia después de oír el resultado.

Esos diez intentos son el plan de la sesión. No son una muestra que autorice
desvío estándar, percentil, prueba de hipótesis ni un porcentaje mínimo de
acierto.

Un intento `extra`, si hizo falta para ver un alta o una baja confirmada,
queda en la tabla y fuera del conteo de los diez. Si se corta antes, lo que
no se hizo queda `not_collected`: no es un fallo del producto, y el criterio
funcional queda sin cumplir.

FV-03 aporta un reintento después de la falla inducida. Su tiempo no entra en
el resumen de FV-02: el servidor acaba de reiniciarse. FV-04 no se cronometra
en serie.

## Qué se anota, y cuándo

Durante el intento se completa una fila chica: texto reconocido o aviso,
propuesta, si coincide con la intención ya escrita, decisión y un tiempo. El
stock leído se anota en esa fila cuando se abrió Catálogo para confirmar. Si
no hubo confirmación, el stock de la fila queda como el último leído.

La frase asignada y la intención no se reescriben en la sesión: ya están en
la fila. Si se dijo otra cosa, se agrega una nota con las palabras dichas.

Al cerrar el recorrido se completan la clase, el stock esperado contra el
observado y, una sola vez, el SQL o el HTTP de ese recorrido. El entorno y el
Git se registran en FV-01. Los recorridos siguientes enlazan esa ejecución y
anotan solo lo que cambió.

Se confirma solo cuando acción, producto y cantidad coinciden con la intención
de la fila y la tarjeta muestra texto reconocido. Una propuesta distinta se
cancela. Confirmar una propuesta distinta deja el stock fuera de la cuenta y
el recorrido no cumple el criterio de stock.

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

Cuando existan registros, el informe separa dos conclusiones.

**Éxito funcional del circuito.** Dice si al menos un alta y una baja
correctas llegaron a confirmación, stock, movimiento e historial. Es el
criterio FV-02-A. Si ese alta o esa baja fue un intento `extra`, se lo nombra.
Un recorrido **PASSED** puede apoyarse en ese circuito. No se presenta como
prueba de una tasa general de reconocimiento.

**Desempeño observado de voz.** Sobre A1–B5, sin elegir solo los que salieron
bien: cuántos propusieron la acción, el producto y la cantidad de su fila;
cuántos de esos diez se confirmaron; y por qué no se confirmó cada uno de los
demás. Los motivos se agrupan en propuesta distinta, rechazo o aviso, falla
técnica, texto reconocido vacío y `not_collected`. Los intentos `extra` se
cuentan aparte.

Al lado, para `t_propuesta` y para `t_stock` de las confirmaciones coincidentes:
cantidad, mínimo, mediana y máximo. La media aritmética solo si hay al menos
dos valores, dicha como descripción de esas lecturas.

La mediana, con cantidad impar, es el valor central. Con cantidad par, es el
promedio de los dos centrales, sin agregar precisión que las lecturas no
tienen. No se publica desvío, percentil, intervalo ni un porcentaje mínimo. No
se mezcla `t_aviso` con `t_propuesta`. No se convierte el conteo de los diez
en la exactitud del producto fuera de esta sesión.

Al lado van las limitaciones que se hayan observado y las que este protocolo
ya acepta: dependencia de Internet y de Groq, una sola operación por frase,
nombres de catálogo que pueden ser ambiguos, sondeo de aproximadamente un
segundo, resolución del cronómetro y sala sin control ambiental. La
temperatura se escribe solo si hubo termómetro; si no, **NOT MEASURED**.

## Condiciones que permiten leer los tiempos

Se escriben una vez, en FV-01. Otra ejecución de la misma sesión enlaza ese
registro y copia un ítem solo si cambió. FV-01 incluye:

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
