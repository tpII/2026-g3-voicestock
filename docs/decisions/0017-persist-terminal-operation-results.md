# ADR-0017: Persist terminal operation results, not the pending operation

## Status

Accepted — 1 December 2026. Implemented by migration 6 (`operation_results`),
`InventoryExecutor`, and the pending-operation gateway. The cycle owner stays
[ADR-0008](0008-use-a-single-raspberry-pi-operation-workflow.md). Stock,
history, and this table stay in one Pi database
([ADR-0014](0014-keep-catalog-stock-and-history-in-one-pi-sqlite-database.md)).
The contract is the
[operation confirmation](../interfaces/operation-confirmation.md).

## Context

ADR-0008 kept one in-process pending operation and a provisional executor.
A successful confirm then wrote neither stock nor history. The only retry
memory was `last_resolution` in that process. A lost HTTP response, or a
`clear` that failed after a real stock change, could not be told apart from
a confirm that had not happened. A restart dropped both the pending
operation and that memory.

The operator must confirm before stock changes. An unconfirmed request is
not a stock fact. A confirmation, cancellation, or business rejection that
already finished is a fact the next process has to be able to read.

## Decision

1. The pending operation stays in the flow's memory. Process start does not
   load it and does not execute it.
2. A confirmation, a cancellation, and a deterministic business rejection
   each insert one append-only row in `operation_results`, keyed by the
   public `operation_id`.
3. Only an explicit confirm applies a stock delta. That confirm is one
   SQLite transaction: previous result, `InventoryService.apply_delta`,
   `SQLiteMovementRecorder.record`, confirmed result, then `commit`.
4. Cancellation and business rejection commit a terminal row and do not
   write a movement or change stock. A SQLite or I/O error is not stored as
   a business rejection.
5. If the outcome cannot be read back, the executor reports
   `outcome_unknown` and does not run the delta again until a read succeeds.
   A determined rollback, with no row, stays `execution_failed` and may be
   retried.
6. A resend of the same id and a compatible action returns the stored row.
   A different action, origin, or effect is a conflict and does not apply
   another delta.
7. Before publishing a pending operation, an id that already has a terminal
   row is not reused. The new operation receives another id. The original
   row remains queryable.
8. `voicestock-pi` with a database, and the local demo, use
   `InventoryExecutor`. `ProvisionalOperationExecutor` remains the stand-in
   only when no executor is injected.

## Alternatives considered

- **Keep the provisional executor.** Confirm would keep reporting success
  without stock. Rejected once the catalog and the stock tables existed.
- **Persist the pending operation and execute it on startup.** A reboot
  would change stock without a new confirmation. Rejected.
- **Use only the movement's causation key as the confirmation record.**
  A cancellation and an insufficient-stock rejection have no movement, so
  they would be indistinguishable from a confirm that never happened.
- **Treat a SQLite error as `rejected`.** The operator could start another
  operation while the first transaction's outcome was still unknown.
  Rejected.
- **Let the same `operation_id` mean whichever pending operation is in
  memory.** An old terminal row would clear or replay a different command.
  Rejected. The id is allocated again before publish, and a confirm of a
  different operation already holding that id conflicts without clearing it.

## Consequences

- A lost confirm or cancel response can be recovered with
  `GET /api/v1/pending-operation/{operation_id}/result`.
- Restart discards only the unconfirmed request. Terminal rows survive.
- The in-memory `last_resolution` still covers the provisional executor. It
  is not the durable record.
- A voice movement stores the public id in `operation_id` and
  `causation_key`. A manual movement stores that id only in `causation_key`;
  its `operation_id` column stays `NULL`.
- No Raspberry Pi execution of this decision is recorded. Automated tests
  cover the transaction, the replay, and the restart with a temporary file.
