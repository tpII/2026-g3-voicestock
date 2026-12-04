# EX-FV-03-20261204-01 — HTTP y SQLite

Transcripción aportada por el operador. No es una consulta ni un pedido HTTP
ejecutados al escribir este archivo.

- Ejecución: [EX-FV-03-20261204-01](../executions/EX-FV-03-20261204-01.md)
- Base nombrada por el operador: `~/.local/share/voicestock/final-validation-20261203.sqlite3`
- SHA-256: no calculado

## GET /api/v1/system-status después del corte

Copiado por el operador antes de restaurar `voicestock-pc-server`.

```json
{"phase":"idle","headline":"Listo para escuchar","detail":"Presioná el botón para hablar","operator_message":"No se pudo comunicar con la PC. Presioná el botón para intentar de nuevo.","failure":{"category":"pc_unreachable","message":"No se pudo comunicar con la PC. Presioná el botón para intentar de nuevo."},"pending_operation":null}
```

## GET /api/v1/system-status después del reintento confirmado

```json
{"phase":"idle","headline":"Listo para escuchar","detail":"Presioná el botón para hablar","operator_message":null,"failure":null,"pending_operation":null}
```

No se aportó `system-status` del arroz ni del saludo.

## Stock final

El operador lo obtuvo con Python sqlite3 en modo de solo lectura.

| product_id | quantity | unit |
| --- | ---: | --- |
| `gaseosa-coca-cola-original-500` | 25 | unit |
| `gaseosa-coca-cola-zero-2250` | 24 | unit |
| `yerba-playadito-1000` | 18 | unit |

## Movimientos con sequence > 100

La consulta devolvió una sola fila.

| sequence | product_id | origin | delta | quantity_after | operation_id | causation_key | cause |
| ---: | --- | --- | ---: | ---: | --- | --- | --- |
| 101 | `gaseosa-coca-cola-zero-2250` | voice_operation | +2 | 24 | `9cf44ee5-e40f-41f2-9679-65b3e2562ce6` | `9cf44ee5-e40f-41f2-9679-65b3e2562ce6` | `{"recognized_text": "Agregar 2 coca 0 de 2,25"}` |

## operation_results posteriores a las cinco confirmaciones de FV-02

Producto `gaseosa-coca-cola-zero-2250`. Las cinco confirmaciones de FV-02
estaban en la salida y no se repiten aquí.

| operation_id | origin | action | status | catalog_operation | quantity | delta | movement_id | reason |
| --- | --- | --- | --- | --- | ---: | ---: | --- | --- |
| `58806e9a-815f-4319-b4df-c93a85d8fbb3` | voice | cancel | cancelled | add_stock | 2 | 2 | NULL | NULL |
| `27a4b97b-14c5-485e-8fb0-95644b24afff` | voice | cancel | cancelled | add_stock | 2 | 2 | NULL | NULL |
| `9cf44ee5-e40f-41f2-9679-65b3e2562ce6` | voice | confirm | confirmed | add_stock | 2 | 2 | no está en la línea compartida | no está en la línea compartida |

La línea de la confirmación quedó cortada antes de `movement_id` y `reason`.
Esos dos campos no se completan. El movimiento 101 usa el mismo
`operation_id` y deja `quantity_after` 24.

Las dos filas `cancelled` no se atribuyen: la salida no dice cuál es la
cancelación planificada y cuál es la cancelación del intento accidental.
