# Raspberry Pi operation workflow

`PendingOperationFlow` (`pi.pending_operation.flow`) is the orchestrator of one
spoken inventory command on the Raspberry Pi. It owns the cycle phase and the
only in-memory pending operation. Capture, HTTP, speech recognition, language
interpretation, contract rules, and inventory persistence stay in their own
components. The flow only orders those components and keeps the phase
consistent with the pending operation.

The decision to keep that ownership in one in-process object is
[ADR-0008](../decisions/0008-use-a-single-raspberry-pi-operation-workflow.md).
How a confirmation changes stock is
[operation confirmation](../interfaces/operation-confirmation.md)
([ADR-0017](../decisions/0017-persist-terminal-operation-results.md)).
How to start the process is the
[integrated runtime](../setup/pi-runtime.md). The browser contract is the
[pending-operation web API](../interfaces/pending-operation-web-api.md). What
the page draws from that contract is the
[pending operation page](../interfaces/pending-operation-web-ui.md).

## Responsibility

The flow does:

- keep the operation-cycle state machine;
- accept or refuse a new capture;
- classify the PC answer and call contract validation;
- create at most one pending operation after a successful validation;
- publish the phase the operator UI may show;
- return to idle after a successful confirmation or cancellation, so another
  command can start.

The flow does not capture audio, transcribe speech, speak HTTP, call a
language model, apply product-matching rules, or write SQLite itself. Those
belong to `AudioCapture` and `PushToTalkController`, the PC,
`OperationValidator`, and `InventoryExecutor`. The flow only orders the
executor through the gateway.

## State machine

The public phases are `OperationPhase`:

| Phase | Value | Meaning |
| --- | --- | --- |
| `IDLE` | `idle` | No cycle is open. A button press may start one. |
| `RECORDING` | `recording` | The microphone is held for this cycle. |
| `PROCESSING` | `processing` | The recording was accepted and the PC request is in flight. |
| `WAIT_CONFIRMATION` | `wait_confirmation` | One validated operation is waiting for the operator. |

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> RECORDING: button press accepted
    RECORDING --> IDLE: capture failed
    RECORDING --> PROCESSING: recording accepted
    PROCESSING --> IDLE: transport, service, contract, or unexpected failure
    PROCESSING --> WAIT_CONFIRMATION: validated operation stored
    WAIT_CONFIRMATION --> IDLE: confirmed, cancelled, or business rejection
    WAIT_CONFIRMATION --> WAIT_CONFIRMATION: execution failed or outcome unknown
```

Entering and leaving:

| Phase | Enters when | Leaves when | Allowed | Blocked |
| --- | --- | --- | --- | --- |
| `IDLE` | Process start, a failed attempt, a confirm, a cancel, or a business rejection | `try_begin_recording()` accepts a press | Start a capture. Read status. Query a terminal result by id. | There is no pending operation to confirm or cancel. |
| `RECORDING` | `try_begin_recording()` from `IDLE` | Capture error, or a finished recording that the flow accepts | Finish or fail the capture already started | Another capture. Confirm and cancel have nothing pending. |
| `PROCESSING` | A recording is accepted while the phase is `RECORDING` | The PC answer is classified | Read status | A new capture. The pending slot is still empty, so confirm and cancel do not resolve an operation. |
| `WAIT_CONFIRMATION` | A `PendingOperation` is stored | The gateway clears that operation | Confirm or cancel that `operation_id`. Read status | A new capture. A second pending operation. |

A press that the flow refuses does not change the phase. The push-to-talk
worker asks `try_begin_recording()` before it starts the microphone, and a
`False` answer drops that press.

### Invariants

- A new cycle starts only from `IDLE`, and only when no pending operation is
  held.
- At most one pending operation exists.
- `WAIT_CONFIRMATION` is the only phase that holds one.
- `IDLE`, `RECORDING`, and `PROCESSING` hold none.
- A confirm, a cancel, or a business rejection that reaches a terminal row
  removes that operation and returns to `IDLE`.
- `WAIT_CONFIRMATION` does not expire. The pending operation stays until a
  terminal result clears it or the process stops. Restart discards it and
  does not confirm or resend anything.
- `execution_failed` and `outcome_unknown` leave the same operation pending.
- Cancel calls the executor. With `InventoryExecutor` it stores a
  cancellation and does not change stock. The provisional executor writes
  nothing.

If validation finishes after `close()`, the flow drops the result and returns
to `IDLE` without storing an operation. If the phase is no longer
`PROCESSING`, or a pending operation is already present, the flow logs and
refuses to replace it.

### Push-to-talk is a different machine

`PushToTalkController` has its own states: `IDLE`, `RECORDING`, and
`WAITING_FOR_RELEASE`. They describe one button hold and the microphone.
They are not `OperationPhase`.

The controller reaches `WAITING_FOR_RELEASE` when a recording hits
`max_duration` and must wait for the physical release before another hold.
The operation flow has no such phase. While the flow is `PROCESSING` or
`WAIT_CONFIRMATION`, the controller can already be idle, and a new press is
still refused by `try_begin_recording()`.

The standalone `voicestock-pi-ptt` command does not pass
`can_start_capture`, so its controller keeps the earlier behavior and does
not enter this cycle.

## Information flow

```text
PushToTalkController
        |
        v
AudioCaptureResult
        |
        v
RecordingSender
        |
        v
HttpInterpretationClient
        |
        v
PC HTTP server
        |
        v
TransportEnvelope
        |
        v
PcResponseInterpreter
        |
        v
OperationValidator
        |
        v
ValidatedOperation
        |
        v
PendingOperationFlow
        |
        v
PendingOperation
        |
        v
WAIT_CONFIRMATION
```

Implemented on the Raspberry Pi today:

- The button notifies `PushToTalkController`. The controller records a WAV
  through `AudioCapture` and delivers an `AudioCaptureResult`.
- `RecordingSender` uploads that WAV with `HttpInterpretationClient` and
  returns a `TransportEnvelope`. The audio transport is
  [ADR-0007](../decisions/0007-send-push-to-talk-audio-as-raw-wav-over-http.md).
- `PcResponseInterpreter` separates a transport failure, a service failure,
  and a contract payload. Only a successful service payload is passed to
  `OperationValidator`.
- `recognized_text`, when the PC included it as a string, is removed before
  validation. It is not a field of `ContractPayload`. The JSON contract is
  the [operation contract](../interfaces/operation-contract.md).
- A `ValidatedOperation` becomes one `PendingOperation`. The phase becomes
  `WAIT_CONFIRMATION`.

Not implemented as a production voice pipeline:

- Speech-to-text runs conceptually on the PC, not on the Raspberry Pi. The
  PC process still wires the provisional handler `describe_received_audio`
  in `pc.main`. That handler describes the received WAV. It does not
  transcribe it and it does not return a `ContractPayload`.
- A current PC therefore answers with a payload the Pi rejects as a contract.
  The cycle returns to `IDLE` with `invalid_contract`. Replacing
  that handler is other work. This document does not treat a full spoken
  command, from microphone to confirmed stock, as validated.

The earlier plan that put speech-to-text on the Pi is recorded in
[audio and interpretation integration](audio-interpretation-integration.md).

## Pending operation

`PendingOperation` is the object the flow stores. `ValidatedOperation` is only
the inventory request the validator already accepted.

| Field | Meaning |
| --- | --- |
| `operation_id` | Identifier generated on the Raspberry Pi (`uuid.uuid4()` unless a test supplies another factory). The PC does not assign it. If that id already has a terminal row, the flow allocates a different id before publishing. |
| `recognized_text` | Text the PC attached, after `strip()`. Missing, blank, or non-string input is stored as `""`. The flow does not invent a sentence. |
| `validated_operation` | The `ValidatedOperation` from `OperationValidator`. |

A pending operation is created only after validation succeeds. It lives in
the flow's memory. Creating it does not change stock, write history, or
survive a process restart.

`to_view()` builds the `PendingOperationView` the web already renders:

- `add_stock` is shown as `agregar`, `remove_stock` as `quitar`;
- the contract unit `unit` is shown as `unidad`, and the confirmation
  sentence uses `unidades` when the quantity is not 1;
- `confirmation_message` is that sentence plus the catalog product name,
  for example `Agregar 2 unidades de Coca Cola Zero 2L`.

The view is a snapshot. It is not a second stored operation. The contract
JSON itself stays defined only in the
[operation contract](../interfaces/operation-contract.md).

## Confirmation and cancellation

| Piece | Role |
| --- | --- |
| `PendingOperationFlow` | Owns the phase and the domain object. Implements `PendingOperationSlot`: `current()` and `clear(operation_id)`. |
| `PendingOperationSlot` | The seam the gateway uses. Not a second model. |
| `PendingOperationGateway` | The only object that clears the slot. Applies confirm, cancel, stale ids, durable results, and the in-memory note used by the provisional executor. |
| `PendingOperationQueryPort` | `get_current()`. The flow exposes the gateway as `query_port`. |
| `PendingOperationResolutionPort` | `confirm(operation_id)` and `cancel(operation_id)`. The flow exposes the same gateway as `resolution_port`. |
| `OperationExecutor` | Applies the inventory effect of one confirmation. It must not clear the slot or call the gateway. |
| `InventoryExecutor` | The executor used when a database is configured. Confirms in one SQLite transaction. |
| `ProvisionalOperationExecutor` | Used only when no executor is injected. `execute` returns success and changes nothing. |

The flow does not reimplement the gateway rules. The durable rules are the
[operation confirmation](../interfaces/operation-confirmation.md). Confirm
runs the executor and clears the slot only after a terminal success,
cancellation, or business rejection. `execution_failed` and
`outcome_unknown` do not clear it. A compatible resend returns the stored
outcome and does not execute again. An incompatible resend returns
`conflict`. Confirm of a different pending operation that collides with a
terminal id returns `conflict` and leaves that pending operation in place.
An id that is not the current one, and has no terminal row, returns
`stale_operation`. The HTTP mapping is the
[web API](../interfaces/pending-operation-web-api.md).

`clear` returns the phase to `IDLE` only when the id still matches and the
phase is `WAIT_CONFIRMATION`. A durable terminal result is still returned if
`clear` fails. The next status read drops a pending operation whose stored
result matches it.

The gateway still keeps one in-process note for the provisional executor.
That note is not the durable record. `InventoryExecutor` reads
`operation_results`. A restart forgets the pending operation and the note.
It does not forget a terminal row, and it does not execute stock.

## Concurrency

Three mechanisms coordinate the cycle:

- **Push-to-talk worker.** Thread `voicestock-push-to-talk` serializes press,
  release, and max-duration events. `try_begin_recording()` runs on that
  worker, before `AudioCapture.start()`, so the phase change and the start
  of capture are not interleaved with another button event. GPIO callbacks
  only enqueue.
- **Processing pool.** `ThreadPoolExecutor` with one worker,
  `voicestock-operation-cycle`, runs `RecordingSender` and the interpreter.
  The button thread is not blocked on the PC timeout. A second recording is
  not processed in parallel.
- **Locks.** The flow guards phase, the pending operation, the operator
  message, and the in-flight job count with one `threading.Condition`. The
  gateway guards confirm and cancel, including the executor call, with its
  own `threading.Lock`. The gateway calls the slot while holding that lock.

Guarantees that follow from this:

- One cycle at a time. A press during `RECORDING`, `PROCESSING`, or
  `WAIT_CONFIRMATION` does not start another capture.
- At most one pending operation, published to the page as a view.
- Confirm and cancel of the same id are serialized.
- Status reads can proceed while a PC request runs. They do not change the
  phase.

Limits:

- The pending operation and the provisional `last_resolution` die with the
  process. A terminal row in `operation_results` does not.
- The flow does not retry a failed capture or a failed PC request.
- An unexpected exception from `AudioCapture.start()` is logged and reported
  as an `AudioStreamError`, so the worker stays alive and the flow can return
  to `IDLE`. That is a release of the current attempt, not a retry.
- If `InventoryExecutor` commits and `clear` then fails, the response is
  still the durable outcome. The next status read removes a matching pending
  operation, so a retry does not apply the delta again. The provisional
  executor is not durable: a failed `clear` after its success is still
  `stale_operation`.

## Errors

A failed capture or interpretation returns to `IDLE`. It does not create a
pending operation, does not call the executor, and does not change stock.
The flow does not retry audio or interpretation. The last failure stays in
memory as `OperationFailure`: a stable category and one fixed Spanish
message. `operator_message` is that same message, not a second text. The
failure is cleared when a new recording starts or a pending operation is
stored. There is no `ERROR` phase.

The category comes from the structured code already produced by capture, the
HTTP client, the PC `ServiceResult`, or `OperationValidator`. The free-text
`detail` is not read. Service and transport codes are defined in the
[interpretation service](../interfaces/interpretation-service.md) and the
[PC communication](../interfaces/pc-communication.md) documents. An interpretation outcome is mapped by `category_for_outcome` in
`pi.pending_operation.failure`.

| Category | Operator message | Signal |
| --- | --- | --- |
| `capture_failed` | No se pudo grabar el audio. Presioná el botón para intentar de nuevo. | `AudioCaptureError` while `RECORDING` and nothing is pending. |
| `audio_read_failed` | No se pudo leer la grabación. Presioná el botón para intentar de nuevo. | Client `audio_read_failure`. The WAV was not sent. |
| `transcription_empty` | No se entendió lo que dijiste. Presioná el botón para intentar de nuevo. | Service `empty_transcription`. |
| `transcription_failed` | No se pudo transcribir el audio. Presioná el botón para intentar de nuevo. | Service `transcription_failure`. |
| `transcription_timeout` | La transcripción tardó demasiado. Presioná el botón para intentar de nuevo. | Service `transcription_timeout`. |
| `pc_unreachable` | No se pudo comunicar con la PC. Presioná el botón para intentar de nuevo. | Client `connection_failed`. |
| `communication_timeout` | La PC no respondió a tiempo. Presioná el botón para intentar de nuevo. | Client `timeout`. |
| `provider_not_configured` | La interpretación no está configurada. Presioná el botón para intentar de nuevo. | Service `provider_not_configured`. |
| `provider_unavailable` | El servicio de interpretación no está disponible. Presioná el botón para intentar de nuevo. | Service `provider_unavailable` or `catalog_unavailable`. |
| `provider_timeout` | La interpretación tardó demasiado. Presioná el botón para intentar de nuevo. | Service `provider_timeout`. |
| `provider_failed` | No se pudo interpretar el pedido. Presioná el botón para intentar de nuevo. | Service `provider_failure`. |
| `invalid_response` | La respuesta de la PC no se pudo leer. Presioná el botón para intentar de nuevo. | Service `invalid_input`, a missing service code, or a transport or server code that means the body could not be used: `unexpected_status`, `invalid_response_encoding`, `invalid_envelope`, `invalid_json`, `unsupported_media_type`, `invalid_request`, `handler_failure`, `serialization_failure`, `audio_too_large`, `empty_audio`, `invalid_audio`. |
| `invalid_contract` | El pedido no tiene un formato válido. Presioná el botón para intentar de nuevo. | Service `unsupported_command` or `contract_mapping_failure`, or a structural `RejectionReason`. |
| `unknown_product` | No se reconoció el producto. Presioná el botón para intentar de nuevo. | Service or rejection `unknown_product`. |
| `semantic_rejection` | El pedido no es una operación válida. Presioná el botón para intentar de nuevo. | Service `ambiguous_product` or `insufficient_product`, or a semantic `RejectionReason`. |
| `unexpected` | Ocurrió un error inesperado. Presioná el botón para intentar de nuevo. | An unknown service or rejection code, or a transport code the audio cycle does not emit. `request_encoding_failure` belongs only to the text client. |

A capture error is applied only while the phase is `RECORDING`. The same
callback in another phase does not move the cycle. A late result from an
older attempt does not clear a newer pending operation.

| Confirmation outcome | Phase after | Pending operation |
| --- | --- | --- |
| `execution_failed` or `outcome_unknown` | `WAIT_CONFIRMATION` | kept. The flow stores no operator message; the page explains it. |
| Confirm, cancel, or business rejection reaches a terminal row | `IDLE` | removed, and the previous failure is cleared. |

Persistence of a terminal confirmation is the
[operation confirmation](../interfaces/operation-confirmation.md), not a
replay of the capture. The page shows the failure and reconciles a lost
confirm or cancel in the
[pending operation page](../interfaces/pending-operation-web-ui.md).

## Limits

- The pending operation is not persisted. A terminal result is.
- With `InventoryExecutor`, confirm modifies stock and appends one movement.
  Cancel and a business rejection do neither.
- `ProvisionalOperationExecutor` is not the runtime executor. It is the
  stand-in when no executor is injected.
- The PC voice pipeline still depends on replacing `describe_received_audio`
  when the PC is left on the diagnostic stub. `groq` mode returns a contract;
  this document does not record a physical run of that path through confirm.
- `recognized_text` may be empty on the pending operation. The page hides
  that section when the string is empty. A voice confirm whose text is blank
  cannot be recorded as a movement, so that confirm fails technically and
  stays pending.
- A physical run of the whole path, from the button to a real PC contract
  and back to the page, is a separate validation. This document describes
  the implemented orchestration, not that demonstration.

## Public status and the web

`get_status()` returns an `OperationCycleStatus`: phase, headline, detail,
optional `operator_message`, the last `failure` or `null`, and the pending
view only in `WAIT_CONFIRMATION`. When `failure` is set, `operator_message`
is `failure.message`. The integrated runtime passes the flow itself as the
status port of `create_app`.

`GET /api/v1/system-status` copies that snapshot. The route does not change
the phase. Field names, status codes, and the confirm and cancel routes are
specified once in the
[pending-operation web API](../interfaces/pending-operation-web-api.md).

The page polls that endpoint. It does not press the button, start a capture,
or choose the next phase. Confirm and cancel go through the resolution port
and name the `operation_id` on screen.
