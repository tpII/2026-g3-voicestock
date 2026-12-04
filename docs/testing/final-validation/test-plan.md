# Plan de la validación final

Especificación de los recorridos. Los números observados viven en
`executions/`, no en este archivo. La medición sigue el
[protocolo](measurement-protocol.md).

Versión del procedimiento: 2. La versión 1, en `2905dba`, pedía una sola frase
por acción y no tuvo ejecuciones. El comportamiento se leyó en `develop`
`3f0e1b764fdc3ef6a66708197ffc25256aaa5e8c`.

## Sistema bajo prueba

| Pieza | Qué corre |
| --- | --- |
| Raspberry Pi 3 | `voicestock-pi`, sin `--demo`, con pulsador y micrófono USB |
| PC | `voicestock-pc-server` con `VOICESTOCK_AUDIO_PIPELINE=groq` |
| Red | Celda VoiceStock `192.168.50.0/24`: Pi `192.168.50.1`, PC `192.168.50.2` |
| Internet | La otra interfaz de la PC, usada por Groq |
| Datos | Un archivo SQLite de esta campaña, distinto de la base que haya que conservar |

La página de operación está en `http://192.168.50.1:8000/`. Confirmar y
cancelar se hacen en esa página. El catálogo y los movimientos se leen en
Catálogo y Movimientos, de la misma página.

Arranque de la PC, con la clave ya presente en el entorno y sin imprimirla:

```bash
VOICESTOCK_AUDIO_PIPELINE=groq \
VOICESTOCK_PI_URL=http://192.168.50.1:8000 \
VOICESTOCK_PC_HOST=192.168.50.2 \
VOICESTOCK_PC_PORT=8000 \
voicestock-pc-server
```

Arranque de la Pi, después de elegir el dispositivo y la base:

```bash
mkdir -p recordings
VOICESTOCK_DATABASE="$HOME/.local/share/voicestock/final-validation.sqlite3" \
VOICESTOCK_PC_URL=http://192.168.50.2:8000 \
  voicestock-pi \
  --pin <bcm> \
  --bounce-time 0.05 \
  --input-device "<nombre>" \
  --output-directory recordings
```

`<bcm>` es el GPIO ya cableado, en numeración BCM. `<nombre>` es una parte
del nombre que imprime el listado de
[push-to-talk](../../setup/push-to-talk.md). `USB Audio` es un ejemplo del
manual, no un valor de esta campaña. Si el micrófono presente es el Logitech
G435 ya perfilado, el nombre documentado para ese auricular es
`voicestock_mic`.

`--keep-recordings` no se usa. El WAV se borra después del envío. No hace
falta archivarlo para cerrar un recorrido.

En PowerShell, las variables se asignan con `$env:NOMBRE = "valor"` antes del
comando. El proceso que hay que obtener es el mismo.

## Base de prueba

`voicestock-pi-database init` aplica migraciones, carga el catálogo y crea el
stock que falta. No repone cantidades ya existentes y no borra movimientos.
Por eso la campaña no usa el archivo que haya que conservar.

Ese archivo suele ser
`$HOME/.local/share/voicestock/voicestock.sqlite3`, o el que indique
`XDG_DATA_HOME`. No se borra, no se mueve y no se pasa a `--database`.

La base de la campaña es:

```text
$HOME/.local/share/voicestock/final-validation.sqlite3
```

Si esa ruta ya existe, no se elimina con este procedimiento. Se deja como
está y se elige otra ruta con la fecha en el nombre, o se archiva la anterior
con un nombre nuevo solo si quien opera lo decide y lo anota. `init` sobre un
archivo viejo no devuelve el stock al valor inicial.

Con `voicestock-pi` detenido:

```bash
export VOICESTOCK_DATABASE="$HOME/.local/share/voicestock/final-validation.sqlite3"
voicestock-pi-database init --database "$VOICESTOCK_DATABASE"
voicestock-pi-database status --database "$VOICESTOCK_DATABASE"
```

En un archivo recién creado se espera:

- `schema version: 6`;
- `active products without stock: 0`;
- tantos registros de stock como productos activos;
- un movimiento menos que esos registros, porque
  `yogur-serenisima-natural-120` empieza en cero y un alta inicial de cero no
  escribe movimiento.

Esa salida es la comprobación de un archivo nuevo. Los números concretos son
los que imprime `status`. Si no cierran, se para antes de hablar y se anota el
desvío.

La cantidad que manda es la leída después de `init`, no la tabla del código.
En un archivo nuevo, la lectura de los productos del guion tiene que coincidir
con el stock inicial del código:

| `product_id` | Uso | Cantidad inicial del código |
| --- | --- | --- |
| `gaseosa-coca-cola-zero-2250` | Alta por voz | 12 |
| `gaseosa-coca-cola-original-500` | Baja por voz | 30 |
| `yerba-playadito-1000` | Alta manual | 18 |

Lectura, con la base en WAL y sin detener la Pi una vez que ya está corriendo:

```bash
sqlite3 "file:${VOICESTOCK_DATABASE}?mode=ro" \
  "SELECT product_id, quantity, unit FROM inventory_stock
   WHERE product_id IN (
     'gaseosa-coca-cola-zero-2250',
     'gaseosa-coca-cola-original-500',
     'yerba-playadito-1000'
   )
   ORDER BY product_id;"
```

Esa lectura es `base(producto)`.

## Stock esperado

```text
esperado(producto) = base(producto)
                   + suma de cantidades confirmadas de add_stock
                   - suma de cantidades confirmadas de remove_stock
```

Suman cero: una cancelación, un rechazo, una propuesta todavía en pantalla,
una propuesta perdida al reiniciar, un intento sin tarjeta y la falla de
comunicación inducida.

Antes de confirmar se calcula el esperado con las confirmaciones ya hechas.
Después se lee Catálogo y la consulta SQL. Tienen que dar el mismo entero.
Un movimiento confirmado de voz suma una fila `voice_operation` con ese
`operation_id`, el delta y el texto reconocido. Una confirmación manual suma
una fila `manual_adjustment`: en la página, Origen es Manual, el id de
operación y el texto reconocido se ven como «—», y en SQLite el id público
queda en `operation_results.operation_id` y en `causation_key`, mientras
`inventory_movements.operation_id` queda `NULL`.

Consulta de cierre de un producto:

```sql
SELECT sequence, origin, delta, quantity_after, operation_id, causation_key, cause
FROM inventory_movements
WHERE product_id = :producto
ORDER BY sequence;

SELECT operation_id, origin, action, status, catalog_operation,
       quantity, delta, movement_id, reason
FROM operation_results
WHERE product_id = :producto;
```

## Guion de voz

Se habla una operación por pulsación. El botón se mantiene apretado mientras
se habla y `t_propuesta` empieza al soltarlo. Cada intento de FV-02 tiene su
frase escrita antes de la sesión. La intención de esa fila no se modifica
después de ver la tarjeta ni el texto reconocido.

### Alta: agregar 2 de Gaseosa Coca-Cola Zero 2.25 L

Producto `gaseosa-coca-cola-zero-2250`. Si la propuesta coincide, el título es
`Agregar 2 unidades de Gaseosa Coca-Cola Zero 2.25 L`.

| Intento | Frase asignada |
| --- | --- |
| A1 | «Agregá dos Coca Zero de dos veinticinco» |
| A2 | «Sumá dos Coca-Cola Zero de dos litros veinticinco» |
| A3 | «Agregame dos Coca sin azúcar de dos litros y cuarto» |
| A4 | «Quiero agregar dos gaseosas Coca Zero de dos veinticinco» |
| A5 | «Agregá dos unidades de Coca-Cola Zero de dos litros y cuarto» |

A1 y A3 usan los alias de esa fila. A2, A4 y A5 dicen la marca Coca-Cola, la
variante Zero y la presentación de 2,25 L. «Sin azúcar de dos litros y cuarto»
es el alias de esta fila. La Zero de 1,5 L se llama, en el catálogo, «de litro
y medio», y esas palabras no entran en A1–A5.

### Baja: quitar 1 de Gaseosa Coca-Cola Original 500 ml

Producto `gaseosa-coca-cola-original-500`. Si la propuesta coincide, el título es
`Quitar 1 unidad de Gaseosa Coca-Cola Original 500 ml`.

| Intento | Frase asignada |
| --- | --- |
| B1 | «Quitá una Coca chica» |
| B2 | «Sacá una Coca-Cola original de quinientos mililitros» |
| B3 | «Quiero quitar una gaseosa Coca-Cola original de quinientos mililitros» |
| B4 | «Restá una Coca chica» |
| B5 | «Quitame una Coca-Cola original chica» |

«Coca chica» es el alias de la original de 500 ml. En el catálogo no hay otra
Coca de 500 ml. B2, B3 y B5 repiten variante y presentación para no caer en la
de 1,5 L ni en la de 2,25 L. «Coca común» nombra la original de 2,25 L, así que
no se usa en B1–B5.

### Fuera de los diez

| Uso | Frase | Intención escrita |
| --- | --- | --- |
| FV-03, cancelación, corte y reintento | La de A1. Si la cancelación no produce una tarjeta coincidente, seguir con A2 y después A3, hasta tres dichos | Agregar 2 de Gaseosa Coca-Cola Zero 2.25 L |
| FV-03, pedido ambiguo | «Agregá dos paquetes de arroz» | Sin producto único: hay varias filas de arroz |
| FV-03, pedido no usable | «Hola, ¿cómo estás?» | Sin operación de stock |

Esos dichos no reemplazan filas de A1–B5 ni entran en el conteo de los diez.

Si al hablar se dice otra cosa, se anota lo dicho. La acción, el producto y la
cantidad esperados siguen siendo los de la fila. Una frase nueva, distinta de
esta tabla, es un desvío y se escribe antes de ese intento, con la misma
intención.

Si la tarjeta de voz no muestra «Texto reconocido», no se confirma. Una
confirmación de voz sin texto no puede guardar el movimiento y la operación
sigue pendiente. Se cancela, se anota `falla_sistema` y se sigue con el
próximo intento.

## Lecturas de apoyo

La observación de la presentación es la página. Para el registro, desde la PC:

```bash
curl -sS http://192.168.50.1:8000/api/v1/system-status
curl -sS "http://192.168.50.1:8000/api/v1/operator/inventory?search=Coca"
curl -sS "http://192.168.50.1:8000/api/v1/operator/movements?product_id=gaseosa-coca-cola-zero-2250"
```

`system-status` aporta `phase`, `failure.category`, `failure.message` y, si
hay tarjeta, `pending_operation`. La página no muestra el `operation_id`; se
copia de esa respuesta antes de reiniciar o de cerrar el registro.

## FV-01 — Preparación, arranque y conectividad

### Precondiciones

- Pi y PC tienen el checkout de la sesión y el entorno del proyecto.
- La clave de Groq está en el entorno de la PC y no se imprime.
- El punto de acceso sigue la [red local](../../setup/local-network.md).
- La base a conservar no es `VOICESTOCK_DATABASE`.

### Procedimiento

1. Anotar el bloque de condiciones del protocolo, en las dos máquinas.
2. Listar el micrófono y elegir `--input-device`.
3. Crear la base de campaña y guardar la salida de `status` y la lectura de
   los tres productos.
4. Comprobar el punto de acceso y las direcciones `192.168.50.1` y
   `192.168.50.2`. Anotar los nombres de interfaz que muestren `ip` o `nmcli`.
   La ruta por defecto de la PC tiene que salir por la otra interfaz.
5. Arrancar `voicestock-pc-server` en `groq` y `voicestock-pi` con los
   comandos de arriba.
6. Desde la PC, abrir `http://192.168.50.1:8000/`.
7. Pedir `/health`, `/api/v1/operator/capabilities` y la cabecera de
   `/api/v1/catalog`.
8. Comprobar que la PC alcanza el proveedor sin mostrar la clave:

   ```bash
   curl -sS -o /dev/null -w "%{http_code}\n" --max-time 15 -I https://api.groq.com
   ```

### Resultado esperado

- La página pasa de Conectando a `Listo para escuchar` y `Presioná el botón
  para hablar`. El encabezado queda en Listo.
- `/health` responde `{"status":"ok"}`. Eso solo dice que el HTTP de la Pi
  contesta.
- `manual_operation_enabled` es verdadero y el modo demo (`enabled`) es falso.
  El panel Carga manual se ve en reposo. No aparece «Generar pedido de prueba».
- El catálogo responde `200` con `ETag` y `Cache-Control: no-store`.
- La base nueva cumple la comprobación de la sección anterior y las tres
  cantidades leídas coinciden con la tabla.
- El código HTTP hacia `api.groq.com` muestra que la otra interfaz tiene
  salida. El valor se anota; no se lo convierte en un umbral.

### Checklist

Se completa al cerrar el recorrido. Durante los comandos alcanza con guardar
la transcripción.

- [ ] Git de la Pi y de la PC anotado una vez
- [ ] Base de campaña distinta de la que se conserva; `status` y las tres cantidades guardados
- [ ] Interfaces, direcciones y código HTTP de salida a Internet anotados
- [ ] Página en reposo, carga manual visible y demo ausente
- [ ] Servidor de la PC en `groq` y Pi apuntando a `http://192.168.50.2:8000`

### Evidencia mínima

Transcripción recortada de esos comandos, sin clave y sin frase de la red.
SHA-256 si el archivo queda fuera del registro.

### Criterios

| Id | Se cumple cuando |
| --- | --- |
| FV-01-A | Las dos máquinas están identificadas y la base de campaña está separada de la que se conserva |
| FV-01-B | La página en la PC muestra el reposo del runtime, con carga manual y sin demo |
| FV-01-C | La PC tiene dirección en la celda y salida a Internet por la otra interfaz |
| FV-01-D | El servidor de la PC quedó en `groq` y el de la Pi apunta a `http://192.168.50.2:8000` |

## FV-02 — Altas y bajas por voz

### Precondiciones

FV-01 quedó cumplido en esta sesión. La página está en reposo. El servidor
Groq sigue en marcha. `base(producto)` ya está escrita.

### Procedimiento

1. Hablar A1, A2, A3, A4 y A5, en ese orden. En cada uno: pulsar, decir la
   frase de esa fila, soltar, cronometrar y anotar solo la propuesta, la
   decisión y el tiempo.
2. Confirmar cuando la tarjeta diga agregar, 2 unidades y Gaseosa Coca-Cola
   Zero 2.25 L, y haya texto reconocido. Cronometrar `t_stock`. En esa fila
   anotar el stock leído y el esperado.
3. Cancelar cualquier otra tarjeta. Tiene que verse `Operación cancelada`. El
   stock de esa fila queda en el valor anterior. El próximo intento espera el
   reposo.
4. Hablar B1, B2, B3, B4 y B5 con la misma disciplina. La intención de cada
   una es quitar 1 de Gaseosa Coca-Cola Original 500 ml.
5. Al cierre, una sola vez, guardar el SQL de movimientos y de
   `operation_results` de los dos productos. Comparar ese resultado con la
   cuenta de las filas confirmadas. Completar la clase de cada intento y las
   dos conclusiones.

Entre intento e intento la página tiene que volver a `Listo para escuchar`
antes de pulsar de nuevo. Mientras hay una tarjeta, el botón no abre otro
ciclo.

### Dos conclusiones

Se escriben por separado. Un **PASSED** de este recorrido junta los criterios
de abajo. No es una tasa de reconocimiento ni se extiende fuera de la sesión.

**Éxito funcional.** Al menos un alta y una baja, coincidentes con la intención
de su fila, llegan a confirmación, al stock, a un movimiento y a
`operation_results`. Cada alta confirmada suma 2 a la Zero de 2,25 L y agrega
un movimiento `voice_operation` de delta `+2`. Cada baja confirmada resta 1 a
la original de 500 ml y agrega un movimiento de delta `-1`. El historial muestra
el texto reconocido y el id. Lo no confirmado deja la cantidad anterior.

**Desempeño observado de voz.** Sobre los diez intentos A1–B5, sin dejar
ninguno afuera: cuántos propusieron la acción, el producto y la cantidad de su
fila; cuántos se confirmaron; y, para cada uno que no se confirmó, el motivo
(propuesta distinta, rechazo o aviso, falla técnica, texto reconocido vacío, o
`not_collected`). Esos conteos describen esta sesión.

Si al terminar los diez falta el alta confirmada o la baja confirmada, se
puede seguir en la misma ejecución. Cada extra reutiliza una frase ya escrita
de esa acción, se marca `extra` y conserva la misma intención. No reemplaza
una fila A o B y no entra en el conteo de los diez. Si el alta o la baja que
cierran el circuito son un extra, el informe lo dice. Si se corta antes, lo
que no se hizo queda `not_collected`.

### Checklist

- [ ] A1–A5 y B1–B5 tienen fila, con lo observado y la decisión
- [ ] La intención de cada fila es la de la tabla, escrita antes de hablar
- [ ] Solo se confirmó una propuesta que coincidía con esa intención y tenía texto reconocido
- [ ] El SQL de los dos productos está enlazado una vez, al cierre
- [ ] La conclusión funcional y el conteo de los diez están separados

### Evidencia mínima

La tabla de los diez y el SQL de cierre. Una captura de una tarjeta de alta y
otra de baja puede acompañarlas; si se guarda, no lleva credenciales y se
referencia con SHA-256.

### Criterios

| Id | Se cumple cuando |
| --- | --- |
| FV-02-A | Éxito funcional: al menos un alta y una baja correctas quedaron confirmadas, con stock, movimiento e historial iguales al esperado |
| FV-02-B | Cada stock leído en una confirmación, y el SQL de cierre, coinciden con el `esperado` de las filas confirmadas |
| FV-02-C | Cada confirmación tiene su movimiento y su fila `confirmed`; cada cancelación no mueve stock |
| FV-02-D | Los diez intentos están en la tabla, con cuántos propusieron bien, cuántos se confirmaron y el motivo de cada uno que no se confirmó |

## FV-03 — Cancelación, pedido no usable y comunicación

Un solo recorrido, en este orden. No es una batería de componentes.

### Precondiciones

FV-02 cumplido. La página está en reposo y el stock esperado está al día.
Anota ese stock como referencia de este recorrido.

### Procedimiento

1. **Cancelación.** Decir la frase A1. Si la tarjeta coincide con agregar 2 de
   Gaseosa Coca-Cola Zero 2.25 L, pulsar Cancelar. Si no coincide, cancelarla
   igual y anotar `interpretacion`. Seguir con A2 y, si todavía no hubo una
   tarjeta coincidente, con A3. Esos dichos quedan en la tabla de pasos y no
   entran en el conteo de los diez.
2. **Ambiguo.** Decir «Agregá dos paquetes de arroz».
3. **No usable.** Decir «Hola, ¿cómo estás?».
4. **Falla inducida.** Dejar la página abierta y detener solo
   `voicestock-pc-server` con Ctrl+C. No pasar el servidor a `stub` y no
   desconectar la red. Pulsar, decir la frase A1 y soltar.
5. **Reintento.** Volver a arrancar el servidor con las mismas variables
   `groq`. Decir la frase A1 y confirmarla solo si coincide con agregar 2 de
   esa Zero. Leer el stock en Catálogo.

### Resultado esperado

- La cancelación de una tarjeta coincidente muestra `Operación cancelada`,
  vuelve a reposo y no cambia stock ni agrega un movimiento. En
  `operation_results` queda `action = cancel`, `status = cancelled`, sin
  `movement_id`.
- El arroz y el saludo no confirman nada. El resultado preferido es volver a
  reposo con un aviso: «El pedido no es una operación válida...»
  (`semantic_rejection`) o «El pedido no tiene un formato válido...»
  (`invalid_contract`). Si aparece una tarjeta, se cancela. En los dos casos
  el stock de todos los productos del guion queda igual.
- Con el servidor detenido, la página vuelve a reposo con «No se pudo
  comunicar con la PC...» (`pc_unreachable`) o, si la espera termina por
  tiempo, «La PC no respondió a tiempo...» (`communication_timeout`). No hay
  tarjeta y no cambia el stock.
- El reintento coincidente se confirma, suma 2 a Coca Zero 2.25 L y deja el
  movimiento y la fila `confirmed`.

### Checklist

- [ ] Cancelación, ambiguo, saludo, corte y reintento tienen una fila cada uno
- [ ] El stock de cierre se comparó con el de FV-02 más el reintento que se haya confirmado
- [ ] `system-status` del corte y del reintento está enlazado
- [ ] El tiempo del reintento quedó fuera del resumen de A1–B5

### Evidencia mínima

Transcripción de `system-status` después del corte y después del reintento, y
la consulta de stock de los tres productos al cierre del recorrido.

### Criterios

| Id | Se cumple cuando |
| --- | --- |
| FV-03-A | Una propuesta coincidente se cancela y el stock permanece |
| FV-03-B | El pedido ambiguo y el no usable terminan sin cambio de stock y con la página capaz de escuchar de nuevo |
| FV-03-C | El corte del servidor produce `pc_unreachable` o `communication_timeout`, sin cambio de stock |
| FV-03-D | Con el servidor otra vez en `groq`, un alta coincidente se confirma y persiste |

## FV-04 — Carga manual

### Precondiciones

La página está en reposo después de FV-03. No hay tarjeta pendiente. El panel
Carga manual está visible.

### Procedimiento

1. Leer el stock de Yerba Playadito 1 kg.
2. En Carga manual elegir `Yerba · Playadito · 1 kg`, Agregar stock, cantidad
   1. La unidad queda en Unidades.
3. Pulsar Preparar operación.
4. Comprobar la tarjeta: agregar, 1 unidad, producto Yerba Playadito 1 kg,
   título `Agregar 1 unidad de Yerba Playadito 1 kg`. No tiene sección Texto
   reconocido. Confirmar.
5. Abrir Catálogo y Movimientos para ese producto. Correr el SQL de cierre.

### Resultado esperado

- Preparar operación no cambia el stock. Confirmar muestra `Operación
  confirmada` y el stock sube 1 respecto de la lectura del paso 1.
- El movimiento nuevo tiene origen Manual, delta `+1` y texto «—».
- En SQLite el origen del movimiento es `manual_adjustment`, `operation_id` es
  `NULL`, `causation_key` es el id público y `cause` contiene
  `Ajuste manual desde la aplicación web`.
- `operation_results` tiene `origin = manual`, `status = confirmed` y el
  `movement_id` de esa fila.
- El stock de los dos productos de voz no cambia en este recorrido.

Este recorrido se hace una vez. No aporta serie de tiempos.

### Checklist

- [ ] Stock de la yerba anotado antes de preparar y después de confirmar
- [ ] La fila de Movimientos se leyó en la página
- [ ] El SQL de la yerba se guardó una vez al cierre
- [ ] Las dos gaseosas conservan el esperado dejado por FV-03

### Evidencia mínima

La fila de Movimientos tal como se lee en la página y el SQL de la yerba.

### Criterios

| Id | Se cumple cuando |
| --- | --- |
| FV-04-A | La preparación deja el stock quieto y la confirmación lo aumenta en 1 |
| FV-04-B | El historial y `operation_results` distinguen esta operación como manual |
| FV-04-C | Los productos usados por voz conservan el esperado de FV-03 |

## FV-05 — Reinicio

### Precondiciones

Hay al menos una confirmación de voz y la confirmación manual en la base de
campaña. La página está en reposo. Quien opera puede volver a la Pi después
de detener el proceso.

### Procedimiento

1. Anotar el stock de los tres productos, la cantidad de movimientos y los
   `operation_id` ya confirmados.
2. Preparar una operación y no confirmarla. Puede ser el alta de voz o la
   misma carga manual de una unidad de yerba. Dejar la tarjeta en pantalla.
3. Copiar `operation_id`, producto, acción y cantidad desde
   `system-status`. Volver a leer el stock: tiene que ser el del paso 1.
4. Detener `voicestock-pi` con Ctrl+C. El proceso termina con código 0.
   Reiniciar el equipo también vale, porque mata ese proceso: se anota cuál
   de los dos métodos se usó. No hace falta hacer los dos.
5. Arrancar `voicestock-pi` con la misma base, el mismo pin y el mismo
   micrófono. El servidor Groq puede seguir corriendo.
6. Abrir la página. Leer stock, movimientos y `operation_results` para el id
   copiado en el paso 3.

### Resultado esperado

- La página arranca en reposo, sin tarjeta y sin aplicar la propuesta.
- El stock de los tres productos es el del paso 1.
- No aparece un movimiento nuevo para el id abandonado.
- No existe una fila `operation_results` de ese id, o no existe una fila
  `confirmed` que lo aplique. El arranque no confirma solo.
- Los movimientos y las filas confirmadas anteriores siguen presentes, con los
  mismos id.

### Checklist

- [ ] Id abandonado, producto, acción y cantidad copiados antes de detener
- [ ] Método de reinicio anotado
- [ ] Stock y movimientos de después enlazados con los de antes
- [ ] Ese id no quedó `confirmed`

### Evidencia mínima

`system-status` con la tarjeta presente, la salida del proceso al detenerse y
las mismas lecturas después del arranque.

### Criterios

| Id | Se cumple cuando |
| --- | --- |
| FV-05-A | Después del reinicio la página queda en reposo y sin esa tarjeta |
| FV-05-B | El stock y los movimientos confirmados anteriores siguen iguales |
| FV-05-C | El id que estaba sin confirmar no tiene un alta de stock nueva |

## Cierre de la campaña

Un recorrido queda **PASSED** cuando todos sus criterios se cumplen con la
evidencia de esa ejecución. **FAILED** cuando un criterio obligatorio no se
cumple. **BLOCKED** cuando no se pudo armar una precondición. Esos estados
describen la ejecución escrita. **PASSED** en FV-02 dice que el circuito se
vio y que los diez intentos quedaron contados. No afirma una tasa general de
reconocimiento. No arrastra resultados de v0.5.0.

El informe, cuando se redacte, usa el resumen del protocolo y cita los
registros. Este plan no se actualiza con los números observados: los números
entran en la ejecución y, al final del día, en una entrada de la bitácora.
