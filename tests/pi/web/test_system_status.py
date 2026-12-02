"""HTTP view of the public operation cycle."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
import pytest
from pydantic import ValidationError

from pi.pending_operation import (
    OperationCycleStatus,
    OperationFailure,
    OperationFailureCategory,
    OperationPhase,
    PendingOperationView,
)
from pi.web.app import create_app
from pi.web.schemas import OperationFailureResponse, SystemStatusResponse

pytestmark = pytest.mark.anyio


class FakeStatusPort:
    def __init__(self, status: OperationCycleStatus) -> None:
        self.status = status
        self.calls = 0

    def get_status(self) -> OperationCycleStatus:
        self.calls += 1
        return self.status


@asynccontextmanager
async def client_for(
    status_port: object | None = None,
) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(status_port=status_port)  # type: ignore[arg-type]
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://testserver",
    ) as client:
        yield client


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def test_system_status_is_not_ready_without_a_port() -> None:
    async with client_for() as client:
        response = await client.get("/api/v1/system-status")

    assert response.status_code == 503
    assert response.json() == {
        "code": "application_not_ready",
        "detail": "pending-operation application ports are not configured",
    }


async def test_system_status_returns_the_public_phase() -> None:
    view = PendingOperationView(
        operation_id="op-aaa",
        recognized_text="sumá dos",
        product="Coca Cola Zero 2L",
        operation="agregar",
        quantity=2,
        unit="unidad",
        confirmation_message="Agregar 2 unidades de Coca Cola Zero 2L",
    )
    port = FakeStatusPort(
        OperationCycleStatus(
            phase=OperationPhase.WAIT_CONFIRMATION,
            headline="Operación pendiente de confirmación",
            detail="",
            operator_message=None,
            pending_operation=view,
        )
    )
    async with client_for(status_port=port) as client:
        response = await client.get("/api/v1/system-status")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {
        "phase": "wait_confirmation",
        "headline": "Operación pendiente de confirmación",
        "detail": "",
        "operator_message": None,
        "failure": None,
        "pending_operation": {
            "operation_id": "op-aaa",
            "recognized_text": "sumá dos",
            "product": "Coca Cola Zero 2L",
            "operation": "agregar",
            "quantity": 2,
            "unit": "unidad",
            "confirmation_message": "Agregar 2 unidades de Coca Cola Zero 2L",
        },
    }
    assert port.calls == 1


async def test_system_status_has_no_failure_while_idle() -> None:
    port = FakeStatusPort(
        OperationCycleStatus(
            phase=OperationPhase.IDLE,
            headline="Listo para escuchar",
            detail="Presioná el botón para hablar",
            operator_message=None,
            pending_operation=None,
        )
    )
    async with client_for(status_port=port) as client:
        response = await client.get("/api/v1/system-status")

    assert response.status_code == 200
    assert response.json()["phase"] == "idle"
    assert response.json()["failure"] is None
    assert response.json()["operator_message"] is None
    assert response.json()["pending_operation"] is None


async def test_system_status_reports_the_last_pipeline_failure() -> None:
    failure = OperationFailure.for_category(OperationFailureCategory.CAPTURE_FAILED)
    port = FakeStatusPort(
        OperationCycleStatus(
            phase=OperationPhase.IDLE,
            headline="Listo para escuchar",
            detail="Presioná el botón para hablar",
            operator_message=failure.message,
            pending_operation=None,
            failure=failure,
        )
    )
    async with client_for(status_port=port) as client:
        response = await client.get("/api/v1/system-status")

    body = response.json()
    assert response.status_code == 200
    assert body["phase"] == "idle"
    assert body["pending_operation"] is None
    assert body["failure"] == {
        "category": "capture_failed",
        "message": failure.message,
    }
    assert body["operator_message"] == failure.message
    assert set(body["failure"]) == {"category", "message"}
    assert "Bearer" not in response.text


def test_system_status_rejects_a_message_that_contradicts_the_failure() -> None:
    failure = OperationFailure.for_category(
        OperationFailureCategory.PROVIDER_NOT_CONFIGURED
    )
    with pytest.raises(ValidationError):
        SystemStatusResponse(
            phase=OperationPhase.IDLE,
            headline="Listo para escuchar",
            detail="Presioná el botón para hablar",
            operator_message="Bearer secret-key",
            failure=OperationFailureResponse.from_failure(failure),
        )
