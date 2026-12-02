# Pending operation web API

## Purpose

The browser on the PC reads and resolves the current pending operation
through this HTTP API. The server runs on the Raspberry Pi.

FastAPI is an adapter. A route calls `PendingOperationQueryPort`,
`PendingOperationResolutionPort`, or `OperationCycleQueryPort` and maps the
result. It does not own the pending operation, clear it, change the FSM, or
execute inventory. Those rules live in `pi.pending_operation` and
`InventoryExecutor`, described in
[the operation workflow](../architecture/pending-operation-flow.md) and
[operation confirmation](operation-confirmation.md).

The page that calls this API is described in the
[pending operation page](pending-operation-web-ui.md). This document is only
the HTTP contract.

## Base path

```text
/api/v1
```

There is one current pending operation, so the path is singular. There is
no collection and no alternate route.

| Method | Path | Port |
| --- | --- | --- |
| `GET` | `/api/v1/system-status` | `get_status()` |
| `GET` | `/api/v1/pending-operation` | `get_current()` |
| `GET` | `/api/v1/pending-operation/{operation_id}/result` | `get_result(operation_id)` |
| `POST` | `/api/v1/pending-operation/{operation_id}/confirm` | `confirm(operation_id)` |
| `POST` | `/api/v1/pending-operation/{operation_id}/cancel` | `cancel(operation_id)` |
| `GET` | `/api/v1/catalog` | `read_snapshot()` |

Confirm and cancel have no request body. The id is the path segment.
`Content-Type` is not required. The catalog route is read-only and is
specified in the [product catalog](product-catalog.md).

The standalone `voicestock-pi-web` command does not receive ports. `/health`,
`/`, and `/static/*` still answer. The pending-operation routes above then
return `503` with `application_not_ready`. `GET /api/v1/catalog` returns
`503` with `catalog_not_ready` until a catalog port is provided. `/health`
does not check the ports. `voicestock-pi` passes the three
pending-operation ports and a snapshot reader for the persistent catalog.
See the [integrated runtime](../setup/pi-runtime.md).

## Read the cycle

`GET /api/v1/system-status`

Returns `200` and the public `OperationCycleStatus`. The route does not
change the phase. `Cache-Control` is `no-store`.

```json
{
  "phase": "wait_confirmation",
  "headline": "Operación pendiente de confirmación",
  "detail": "",
  "operator_message": null,
  "failure": null,
  "pending_operation": {
    "operation_id": "op-aaa",
    "recognized_text": "agregar diez unidades de coca cola",
    "product": "Coca-Cola",
    "operation": "agregar",
    "quantity": 10,
    "unit": "unidad",
    "confirmation_message": "Agregar 10 unidades de Coca-Cola"
  }
}
```

| Field | Meaning |
| --- | --- |
| `phase` | `idle`, `recording`, `processing`, or `wait_confirmation`. |
| `headline` | Primary line for that phase. |
| `detail` | Secondary line. Empty for `processing` and `wait_confirmation`. |
| `operator_message` | The safe text of `failure`, or `null`. It does not carry provider output, a raw response, or a credential. |
| `failure` | The last pipeline failure, or `null`. `{ "category", "message" }`. `message` equals `operator_message`. Categories and the codes that produce them are [the operation workflow](../architecture/pending-operation-flow.md#errors). |
| `pending_operation` | The same object as `GET /api/v1/pending-operation`, or `null`. Present only while `phase` is `wait_confirmation`. |

An idle cycle after a failed attempt looks like this. There is no pending
operation and no confirm action in the body:

```json
{
  "phase": "idle",
  "headline": "Listo para escuchar",
  "detail": "Presioná el botón para hablar",
  "operator_message": "No se pudo leer la grabación. Presioná el botón para intentar de nuevo.",
  "failure": {
    "category": "audio_read_failed",
    "message": "No se pudo leer la grabación. Presioná el botón para intentar de nuevo."
  },
  "pending_operation": null
}
```

`recognized_text` may be `""`. The page decides whether to show it. This
endpoint does not fill in a sentence the PC did not send.

The phrases for each phase are fixed in `describe_phase`:

| `phase` | `headline` | `detail` |
| --- | --- | --- |
| `idle` | `Listo para escuchar` | `Presioná el botón para hablar` |
| `recording` | `Escuchando...` | `Soltá el botón para terminar` |
| `processing` | `Procesando solicitud...` | `""` |
| `wait_confirmation` | `Operación pendiente de confirmación` | `""` |

What the operator sees for each phase is the
[pending operation page](pending-operation-web-ui.md). What each phase allows
is [the operation workflow](../architecture/pending-operation-flow.md).

## Get the current operation

`GET /api/v1/pending-operation`

When one exists, `200` and only the public view fields:

```json
{
  "operation_id": "op-aaa",
  "recognized_text": "agregar diez unidades de coca cola",
  "product": "Coca-Cola",
  "operation": "agregar",
  "quantity": 10,
  "unit": "unidad",
  "confirmation_message": "Agregar 10 unidades de Coca-Cola"
}
```

`operation` is the opaque label carried by `PendingOperationView`. It is not
an FSM state. `quantity` is an integer.

When nothing is pending, `204` and an empty body. That is a normal state,
not an error. This GET does not use `404`.

Both responses send `Cache-Control: no-store`. The body is the current
state, not a document to cache.

## Confirm and cancel

```text
POST /api/v1/pending-operation/op-aaa/confirm
POST /api/v1/pending-operation/op-aaa/cancel
```

The HTTP status comes from `ResolutionResult.status`:

| Application status | HTTP | Body `status` |
| --- | --- | --- |
| `success` | `200` | `success` |
| `already_resolved` | `200` | `already_resolved` |
| `no_pending` | `404` | `no_pending` |
| `stale_operation` | `409` | `stale_operation` |
| `conflict` | `409` | `conflict` |
| `rejected` | `409` | `rejected` |
| `execution_failed` | `503` | `execution_failed` |
| `outcome_unknown` | `503` | `outcome_unknown` |

`200` body:

```json
{
  "status": "success",
  "operation_id": "op-aaa",
  "resolved_action": "confirm"
}
```

`resolved_action` is `confirm` or `cancel`. On `success` and
`already_resolved` it is the action that stands. On `conflict` it is the
action that already won, not the one that was rejected:

```json
{
  "status": "conflict",
  "operation_id": "op-aaa",
  "resolved_action": "confirm"
}
```

On `stale_operation`, `execution_failed`, `outcome_unknown`, and
`no_pending`, `resolved_action` is `null`. `no_pending` also has
`operation_id` `null`,
because the application result does not name a current operation. The others
repeat the requested id. A stale response does not include the id that is
still current.

`already_resolved` is `200`, not `409`. A retry of the same action did not
run the operation again, and the client's intent already holds. With
`InventoryExecutor` that fact is the `operation_results` row. It survives a
restart. The in-process `last_resolution` remains only for
`ProvisionalOperationExecutor`, which writes no row.

`rejected` is `409`. The body includes `reason`. Stock was not changed and
no movement was written. The pending operation was cleared. `reason` is
omitted from the JSON when it is null, so the other statuses do not grow a
`reason` field.

```json
{
  "status": "rejected",
  "operation_id": "op-aaa",
  "resolved_action": "confirm",
  "reason": "insufficient_stock"
}
```

`execution_failed` stays `503`. The route does not clear the pending
operation. The application layer keeps it so the client can retry. The body
has no exception text. This is a determined rollback: no terminal row was
committed.

`outcome_unknown` is also `503`, with `"status": "outcome_unknown"`. SQLite
could not show whether a row exists. The client must not send another
confirm until `GET .../result` or a later confirm can read the database.
The body has no exception text.

Cancel uses the same map. A business rejection is a confirm outcome, not a
cancel outcome.

## Scenarios

The application rule for each row is the
[operation workflow](../architecture/pending-operation-flow.md). This
table is only the HTTP result.

| Situation | HTTP |
| --- | --- |
| `confirm(AAA)` commits, the response is lost, `confirm(AAA)` is sent again | `200` `already_resolved` when the stored row matches. Stock is not changed again. |
| The page shows AAA, the current operation is already BBB, and AAA has no terminal row | `409` `stale_operation`. BBB is unchanged. |
| AAA was confirmed, then `cancel(AAA)` arrives | `409` `conflict`. `resolved_action` is `confirm`. |
| Confirm would remove more units than are in stock | `409` `rejected`, `reason` `insufficient_stock`. No movement. The flow returns to idle. |
| The executor rolls back and can see that no row exists | `503` `execution_failed`. The operation stays pending. |
| The executor cannot read SQLite after an error | `503` `outcome_unknown`. No second execution until a read succeeds. |
| `cancel(id)` of the current compatible operation | `200` `success`, `resolved_action` `cancel`. Stock and history are unchanged. The cancellation row remains. |

There is no route that confirms whatever happens to be current. The path
always names `operation_id`.

With `InventoryExecutor`, `200` `success` on confirm means the stock delta
and its movement were committed. `200` `success` on cancel means a
cancellation row was committed and stock was not changed.
`ProvisionalOperationExecutor` still reports `success` without writing. The
integrated runtime and the demo do not use it. Which process uses which
executor is the
[operation confirmation](operation-confirmation.md).

Clearing the pending operation before `execute` is not this contract. A
failed or unknown execution stays pending. A committed result is not lost
when `clear` fails: the next read returns the row.

A blank or whitespace `operation_id` is `422`:

```json
{
  "code": "invalid_operation_id",
  "detail": "operation_id must be a non-blank string"
}
```

The route rejects it before calling the port. If the port still raises
`ValueError` with that same message, the adapter returns this `422`. Any
other exception is left to the server. It is not rewritten as `no_pending`
or `execution_failed`.

## Application not ready

When the route's port was not passed to `create_app`:

```json
{
  "code": "application_not_ready",
  "detail": "pending-operation application ports are not configured"
}
```

Status `503`. `GET /api/v1/system-status` checks the status port.
`GET /api/v1/pending-operation` checks the query port. The result route,
confirm, and cancel check the resolution port. This is a different `503`
body from `execution_failed` and `outcome_unknown`.

## Read a terminal result

`GET /api/v1/pending-operation/{operation_id}/result`

Returns the durable row, whether or not that id is still the pending
operation. `Cache-Control` is `no-store`.

`200`:

```json
{
  "operation_id": "op-aaa",
  "outcome": "confirmed",
  "resolved_action": "confirm",
  "origin": "voice",
  "movement_id": "mov-1",
  "reason": null
}
```

`outcome` is `confirmed`, `cancelled`, or `rejected`. `origin` is `voice` or
`manual`. `movement_id` is present for `confirmed` and null otherwise.
`reason` is present for `rejected` and null otherwise.

`404` when this id has no terminal row yet. That is not `no_pending`, and it
is not proof that a confirm or cancel failed: the original request may still
be in transit. The body names the requested id. The page does not treat this
status as a final outcome; see the
[pending operation page](pending-operation-web-ui.md#confirm-and-cancel).

```json
{
  "status": "not_found",
  "operation_id": "op-aaa"
}
```

`503` with `"status": "outcome_unknown"` when the row cannot be read. A
blank id is the same `422` as confirm and cancel.

This GET does not apply a delta. If a pending copy of a matching id is still
in memory, reading the row releases that copy.

## What this API does not do

- It does not list several pending operations.
- It does not authenticate the caller.
- It does not use CORS, TLS, or a push channel.
- It does not cache the GET response.
- It does not keep an unconfirmed operation across a process restart. A
  terminal result does survive that restart.
