# Operation confirmation

## Purpose

A validated operation does not change stock until the operator confirms it.
`InventoryExecutor` (`pi.operator.executor`) is the executor the runtime and
the local demo use when a SQLite database is configured. It writes one
terminal row in `operation_results` for a confirmation, a cancellation, or a
deterministic business rejection.

The decision to keep the pending operation in memory and the terminal result
in SQLite is
[ADR-0017](../decisions/0017-persist-terminal-operation-results.md).
The cycle that reaches `WAIT_CONFIRMATION` is
[the operation workflow](../architecture/pending-operation-flow.md).
HTTP status codes are the
[pending-operation web API](pending-operation-web-api.md).
What the page shows is the
[pending operation page](pending-operation-web-ui.md).

`ProvisionalOperationExecutor` remains only when a `PendingOperationFlow` is
built without an executor. It reports success and writes nothing. That is
not the path of `voicestock-pi` with a database, nor of `voicestock-pi --demo`.

## From a validated operation to `WAIT_CONFIRMATION`

A voice command becomes pending only after `OperationValidator` accepts the
PC payload. A manual command becomes pending only after the same validator
accepts the form. In both cases the flow stores one `PendingOperation` and
moves to `WAIT_CONFIRMATION`.

Creating that object does not call `InventoryService`, does not append a
movement, and does not insert `operation_results`. Stock changes only inside
a later confirm transaction.

The public `operation_id` is chosen on the Pi. The factory runs once. If
that id already has a terminal row, the flow allocates another id and
publishes the new operation under it. The old row stays queryable. If SQLite
cannot be read, the flow does not publish the operation. An unconfirmed
pending operation is not loaded at startup, so a restart never executes it.

The executor receives a `ConfirmationRequest`: the validated operation
(`add_stock` or `remove_stock`, `product_id`, quantity, canonical `unit`)
plus `operation_id`, origin (`voice` or `manual`), and `recognized_text`.
The stock delta is `+quantity` for `add_stock` and `-quantity` for
`remove_stock`. Display labels such as `agregar`, `quitar`, or `unidad` are
not an input to the delta.

## Confirmation transaction

`InventoryExecutor.execute` opens one SQLite transaction and, before
`commit`:

1. reads `operation_results` for that `operation_id`;
2. if a compatible row exists, returns it and does not apply another delta;
3. if an incompatible row exists, returns a conflict and does not apply a delta;
4. if a movement with the same causation already matches, stores a confirmed
   result that points at that movement and does not apply another delta;
5. otherwise calls `InventoryService.apply_delta`, then
   `SQLiteMovementRecorder.record`, then inserts the confirmed result.

`apply_delta` and `record` join the caller's transaction and do not commit
it. A failure before `commit` rolls the stock change, the movement, and the
result back together. The transaction uses `BEGIN IMMEDIATE`. The gateway
also serializes confirm and cancel of the single pending operation with one
lock.

A confirmed row has `status = confirmed`, `action = confirm`, a non-null
`movement_id`, and no `reason`. `movement_id` references
`inventory_movements` and is unique among results.

## Cancellation and business rejection

Cancellation is a terminal row with `action = cancel` and
`status = cancelled`. It has no `movement_id` and no `reason`. Stock and
`inventory_movements` stay unchanged.

A deterministic business rejection is also terminal: `action = confirm`,
`status = rejected`, a `reason`, and no movement. The row commits, the
pending operation is cleared, and another command can start. The reasons the
executor stores are:

| `reason` | Meaning |
| --- | --- |
| `insufficient_stock` | The removal would take the balance below zero. |
| `unknown_product` | The product id is not in the catalog. |
| `retired_product` | The product is retired. |
| `incompatible_unit` | The unit is not the product's stock unit. |
| `stock_not_initialized` | The product has no stock row. |

`insufficient_stock` is not a SQLite error and not an uncertain outcome.
The balance is unchanged and no movement is appended.

`sqlite3.Error`, a failed read after that error, and an invalid movement
(for example a voice cause whose `recognized_text` is blank) are not stored
as `rejected`. A blank voice transcription fails movement validation, the
transaction rolls back, and the application reports `execution_failed`. The
pending operation stays. The page may retry.

If the follow-up read can see that no row was committed, the status is
`execution_failed`: the effect did not happen, and a later confirm may try
again. If that read also fails, the status is `outcome_unknown`. The
executor remembers the id in the process and does not apply a second delta
until a read succeeds. The gateway returns `outcome_unknown` when
`find_result` itself raises `sqlite3.Error`, without calling `execute`.

## Resend, conflict, and a lost response

`operation_id` is the primary key of `operation_results`. Origin, product,
catalog operation, quantity, unit, and delta are the compatibility
fingerprint, not a second key.

| Later request | Result |
| --- | --- |
| Same id, same action, and the same fingerprint when the request is still in memory | The stored outcome. No second delta. `already_resolved` for confirmed or cancelled; `rejected` again for a business rejection. |
| Same id, no in-memory request, same action | Treated as a lost response of that id. The stored outcome is returned. |
| Same id with another action, origin, or fingerprint | `conflict`. No second delta. |
| Same id already terminal, but the current pending operation is a different operation | Confirm returns `conflict` and does not clear that pending operation. Cancel is the explicit discard: it clears the in-memory operation and does not write another result row. |

A matching terminal row is also dropped from memory on the next status or
current read, even if `clear` failed after the commit. An incompatible row
is not dropped by that read. A lost HTTP response does not apply a second
delta: the next confirm or cancel of that id reads the row first. `404` from
the result route means no row is stored yet, not that the attempt failed.
How the page keeps the same id and the original action, and when it offers
one manual retry, is the
[pending operation page](pending-operation-web-ui.md#confirm-and-cancel).

`ProvisionalOperationExecutor` has no row. Its retry memory is the in-process
`last_resolution`, and it disappears with the process.

## Restart

An unconfirmed pending operation lives only in the flow. It does not expire
while the page is waiting. Process start does not restore it, does not
resend the audio, and does not confirm it.

A terminal row remains. Another process that opens the same file can read it
by `operation_id`. Confirming that id again returns the stored outcome and
does not change stock a second time.

Startup applies pending migrations, including migration 6
(`create_operation_results`), when it opens the database. That is not by
itself evidence that a particular Raspberry Pi file has already been migrated.

## Voice and manual movements

The public id is always the `operation_results.operation_id`. The movement
table does not use that column for manual adjustments.

| | Voice confirmation | Manual confirmation |
| --- | --- | --- |
| Result `origin` | `voice` | `manual` |
| Movement `origin` | `voice_operation` | `manual_adjustment` |
| Movement `operation_id` | The public id | `NULL` |
| Movement `causation_key` | The public id, equal to `operation_id` | The public id |
| `cause` | `{"recognized_text": "..."}` | `{"reason": "Ajuste manual desde la aplicación web"}` |

The movement checks require `operation_id` exactly when the origin is
`voice_operation`, and then `causation_key` must be that same id.
`(origin, causation_key)` is unique. A manual movement therefore keeps the
public id in `causation_key` without claiming a voice `operation_id`.

The same public id is not confirmed twice under two origins. The second
attempt conflicts and does not write a second movement. Querying the id
still returns the first terminal row.

## What was checked, and what was not

`tests/pi/operator/test_confirmation.py` and the pending-operation, web API,
and runtime tests cover, without a Raspberry Pi and without an external
service:

- one confirm applies one delta and stores the movement and the result;
- a resend does not apply another delta;
- an incompatible action, origin, or payload conflicts;
- voice and manual ids are not treated as the same operation;
- cancellation and `insufficient_stock` persist with no movement and no
  stock change;
- a stale id does not change stock;
- a failure between steps rolls the transaction back;
- a SQLite error is not stored as a business rejection;
- an unreadable database blocks a second execution until a read succeeds;
- overlapping confirms apply one delta;
- a lost response after commit is recovered from the row;
- the row is still readable after a new process, and startup does not execute;
- an occupied id is not reused for a different pending operation;
- confirming that different operation conflicts and leaves it pending.

No execution of this feature on the Raspberry Pi is recorded. A physical run
from the button, through the PC, to the operator database after a reboot is
still future integrated validation. The local demo and the test module above
are the checks that do not need that hardware.

## Check the cycle locally

Automated coverage:

```bash
pytest tests/pi/operator/test_confirmation.py
```

The demo uses `InventoryExecutor` on a database separate from the operator
file. It does not use the microphone, GPIO, or the PC:

```bash
voicestock-pi --demo
```

Open `http://127.0.0.1:8124/`. Prepare a manual operation, or use
**Generar pedido de prueba**, then confirm or cancel. The page and the
result route are the
[web API](pending-operation-web-api.md) and the
[page](pending-operation-web-ui.md). The demo file is
`var/demo/voicestock-catalog.sqlite3` unless `VOICESTOCK_DEMO_DATABASE` is
set. After a confirm, `operation_results` should contain one row and the
stock should have moved once. After a cancel or an insufficient-stock
rejection, stock and `inventory_movements` stay as they were, and the result
row is still there.

Stopping the process and starting it again should show no pending operation
and should not apply the delta again. `GET` of the previous
`operation_id` should still return the terminal outcome.

This procedure is not a Raspberry Pi validation and it does not replace the
automated tests.
