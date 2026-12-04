# EX-FV-05-20261204-01 — HTTP y SQLite

Transcripción aportada por el operador. No es una consulta ni un pedido HTTP
ejecutados al escribir este archivo.

- Ejecución: [EX-FV-05-20261204-01](../executions/EX-FV-05-20261204-01.md)
- Base nombrada por el operador: `~/.local/share/voicestock/final-validation-20261203.sqlite3`
- SHA-256: no calculado

## system-status antes del reinicio

```json
{"phase":"wait_confirmation","headline":"Operación pendiente de confirmación","detail":"","operator_message":null,"failure":null,"pending_operation":{"operation_id":"9cd090ce-2011-4dfb-81a7-6affe8d3ad20","recognized_text":"Agregar un paquete de yerba playadito de un kilo","product":"Yerba Playadito 1 kg","operation":"agregar","quantity":1,"unit":"unidad","confirmation_message":"Agregar 1 unidad de Yerba Playadito 1 kg"}}
```

## SQLite antes del reinicio

Stock:

| product_id | quantity | unit |
| --- | ---: | --- |
| `gaseosa-coca-cola-original-500` | 25 | unit |
| `gaseosa-coca-cola-zero-2250` | 24 | unit |
| `yerba-playadito-1000` | 19 | unit |

Historial: 102 movimientos. Última secuencia: 102.

Confirmaciones anteriores:

| sequence | origin | product_id | delta | quantity_after | operation_id | status |
| ---: | --- | --- | ---: | ---: | --- | --- |
| 101 | voice_operation | `gaseosa-coca-cola-zero-2250` | 2 | 24 | `9cf44ee5-e40f-41f2-9679-65b3e2562ce6` | confirmed |
| 102 | manual_adjustment | `yerba-playadito-1000` | 1 | 19 | `38827a6a-cdb9-4e3e-9a80-60a74d8252c4` | confirmed |

Id pendiente `9cd090ce-2011-4dfb-81a7-6affe8d3ad20`:

- Movimientos: ninguno
- Resultados: ninguno

## Salida al detener voicestock-pi

```text
^CINFO:     Shutting down
INFO:     Waiting for application shutdown.
INFO:     Application shutdown complete.
INFO:     Finished server process [5390]
```

El código de salida no está en esta transcripción.

## system-status después del arranque

```json
{"phase":"idle","headline":"Listo para escuchar","detail":"Presioná el botón para hablar","operator_message":null,"failure":null,"pending_operation":null}
```

## SQLite después del arranque

Stock:

| product_id | quantity | unit |
| --- | ---: | --- |
| `gaseosa-coca-cola-original-500` | 25 | unit |
| `gaseosa-coca-cola-zero-2250` | 24 | unit |
| `yerba-playadito-1000` | 19 | unit |

Historial: 102 movimientos. Última secuencia: 102.

Confirmaciones anteriores:

| sequence | origin | product_id | delta | quantity_after | operation_id | status |
| ---: | --- | --- | ---: | ---: | --- | --- |
| 101 | voice_operation | `gaseosa-coca-cola-zero-2250` | 2 | 24 | `9cf44ee5-e40f-41f2-9679-65b3e2562ce6` | confirmed |
| 102 | manual_adjustment | `yerba-playadito-1000` | 1 | 19 | `38827a6a-cdb9-4e3e-9a80-60a74d8252c4` | confirmed |

Id pendiente `9cd090ce-2011-4dfb-81a7-6affe8d3ad20`:

- Movimientos: ninguno
- Resultados: ninguno
