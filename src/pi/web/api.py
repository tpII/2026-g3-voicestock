"""Versioned HTTP adapter for the current pending operation.

Routes call application ports and map their results. They do not touch the
slot, the executor, or the FSM.
"""

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse, Response

from pi.pending_operation.confirmation import OperationResultUnavailable
from pi.pending_operation.resolution import ResolutionResult, ResolutionStatus
from pi.web.conditional import if_none_match_is_current, quoted_etag
from pi.web.dependencies import (
    APIError,
    CatalogPortDep,
    QueryPortDep,
    ResolutionPortDep,
    StatusPortDep,
    call_resolution,
    validated_operation_id,
)
from pi.web.schemas import (
    CatalogSnapshotResponse,
    OperationResultResponse,
    PendingOperationResponse,
    ResolutionResponse,
    SystemStatusResponse,
)

router = APIRouter(prefix="/api/v1")

NO_STORE = {"Cache-Control": "no-store"}

_HTTP_STATUS = {
    ResolutionStatus.SUCCESS: 200,
    ResolutionStatus.ALREADY_RESOLVED: 200,
    ResolutionStatus.NO_PENDING: 404,
    ResolutionStatus.STALE_OPERATION: 409,
    ResolutionStatus.CONFLICT: 409,
    ResolutionStatus.EXECUTION_FAILED: 503,
    ResolutionStatus.REJECTED: 409,
    ResolutionStatus.OUTCOME_UNKNOWN: 503,
}


def register_exception_handlers(app: FastAPI) -> None:
    """Render ``APIError`` as the documented error body."""

    @app.exception_handler(APIError)
    async def handle_api_error(request: Request, exc: APIError) -> JSONResponse:
        del request
        return JSONResponse(status_code=exc.status_code, content=exc.body.model_dump())


def resolution_http_response(result: ResolutionResult) -> JSONResponse:
    """Map one application outcome to its HTTP status and body.

    ``execution_failed`` uses this same map if a cancel call returns it.
    The application cancel path does not produce that status; the map stays
    shared so confirm and cancel cannot drift.
    """
    body = ResolutionResponse.from_result(result)
    payload = body.model_dump(mode="json")
    if payload.get("reason") is None:
        payload.pop("reason", None)
    return JSONResponse(
        status_code=_HTTP_STATUS[result.status],
        content=payload,
    )


@router.get("/catalog")
async def read_catalog(request: Request, catalog_port: CatalogPortDep) -> Response:
    """Return the active catalog, or 304 when ``If-None-Match`` is current.

    The handler stays on the server thread. The integrated runtime opens a
    SQLite connection inside ``read_snapshot`` and closes it before returning.
    A reader that already owns a connection must have opened it on this thread.
    """
    snapshot = catalog_port.read_snapshot()
    headers = {**NO_STORE, "ETag": quoted_etag(snapshot.revision)}
    if if_none_match_is_current(
        request.headers.get("if-none-match"), snapshot.revision
    ):
        return Response(status_code=304, headers=headers)
    body = CatalogSnapshotResponse.from_snapshot(snapshot)
    return JSONResponse(content=body.model_dump(mode="json"), headers=headers)


@router.get("/system-status")
def read_system_status(status_port: StatusPortDep) -> JSONResponse:
    """Return the public phase. The route does not change the cycle."""
    body = SystemStatusResponse.from_status(status_port.get_status())
    return JSONResponse(content=body.model_dump(mode="json"), headers=NO_STORE)


@router.get("/pending-operation")
def read_pending_operation(query_port: QueryPortDep) -> Response:
    """Return the current snapshot, or 204 when nothing is pending."""
    current = query_port.get_current()
    if current is None:
        return Response(status_code=204, headers=NO_STORE)
    body = PendingOperationResponse.from_view(current)
    return JSONResponse(content=body.model_dump(mode="json"), headers=NO_STORE)


@router.get("/pending-operation/{operation_id}/result")
def read_operation_result(
    operation_id: str,
    resolution_port: ResolutionPortDep,
) -> JSONResponse:
    """Return the durable outcome, or 404 when this id was never resolved."""
    operation_id = validated_operation_id(operation_id)
    try:
        found = resolution_port.get_result(operation_id)
    except OperationResultUnavailable:
        return resolution_http_response(
            ResolutionResult(
                status=ResolutionStatus.OUTCOME_UNKNOWN,
                operation_id=operation_id,
            )
        )
    if found is None:
        return JSONResponse(
            status_code=404,
            content={"status": "not_found", "operation_id": operation_id},
            headers=NO_STORE,
        )
    body = OperationResultResponse.from_stored(found)
    return JSONResponse(
        content=body.model_dump(mode="json"),
        headers=NO_STORE,
    )


@router.post("/pending-operation/{operation_id}/confirm")
def confirm_pending_operation(
    operation_id: str,
    resolution_port: ResolutionPortDep,
) -> JSONResponse:
    """Confirm the named operation through the resolution port."""
    operation_id = validated_operation_id(operation_id)
    result = call_resolution(resolution_port.confirm, operation_id)
    return resolution_http_response(result)


@router.post("/pending-operation/{operation_id}/cancel")
def cancel_pending_operation(
    operation_id: str,
    resolution_port: ResolutionPortDep,
) -> JSONResponse:
    """Cancel the named operation through the resolution port."""
    operation_id = validated_operation_id(operation_id)
    result = call_resolution(resolution_port.cancel, operation_id)
    return resolution_http_response(result)
