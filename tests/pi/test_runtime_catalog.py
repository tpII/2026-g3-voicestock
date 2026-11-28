"""The integrated runtime uses one SQLite catalog on the calling thread."""

import sqlite3
import threading
import wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pi.audio.artifact import AudioArtifact
from pi.catalog import CatalogService, Category, Product
from pi.catalog.access import (
    CatalogNotInitializedError,
    OpeningProductResolver,
    OpeningSnapshotReader,
    require_initialized_catalog,
)
from pi.catalog.resolver import SqliteProductResolver
from pi.inventory.stock import create_stock_record
from pi.operation_contract import OperationValidator, ProductQuery, ResolutionStatus
from pi.runtime import build_runtime, main
from pi.storage import apply_migrations, connect, open_database
from pi.web.app import create_app
from pi.web.settings import WebServerSettings
from shared.communication import TransportEnvelope


class FakeButton:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


class FakeClient:
    def __init__(self, envelope: TransportEnvelope) -> None:
        self.envelope = envelope
        self.closed = False
        self.calls = 0

    def interpret_audio(self, wav_path: Path) -> TransportEnvelope:
        self.calls += 1
        wav_path.read_bytes()
        return self.envelope

    def close(self) -> None:
        self.closed = True


class OneTake:
    def __init__(self, path: Path) -> None:
        self._path = path
        self.starts = 0

    def start(self) -> None:
        self.starts += 1

    def stop(self) -> AudioArtifact:
        with wave.open(str(self._path), "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(16_000)
            wav_file.writeframes(b"\x00\x00" * 1600)
        return AudioArtifact(self._path.stem, self._path)


def _envelope() -> TransportEnvelope:
    return TransportEnvelope.success(
        {
            "status": "success",
            "payload": {
                "contract_version": "1",
                "recognized_text": "sumá dos",
                "operations": [
                    {
                        "operation": "add_stock",
                        "product": {"name": "Coca Cola Zero 2L"},
                        "quantity": 2,
                        "unit": "unit",
                    }
                ],
            },
            "error": None,
        }
    )


def _database(tmp_path: Path) -> Path:
    path = tmp_path / "voicestock.sqlite3"
    connection = connect(path)
    apply_migrations(connection)
    catalog = CatalogService(connection)
    catalog.add_category(Category("bebidas", "Bebidas"))
    catalog.add_product(
        Product(
            product_id="coca-zero",
            name="Coca Cola Zero 2L",
            category_id="bebidas",
            aliases=("Coca Zero",),
        )
    )
    catalog.add_product(
        Product(
            product_id="retired-soda",
            name="Gaseosa retirada",
            category_id="bebidas",
        )
    )
    catalog.retire_product("retired-soda")
    connection.close()
    return path


def test_the_integrated_command_does_not_accept_a_json_catalog(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(
            [
                "--pin",
                "17",
                "--bounce-time",
                "0.05",
                "--input-device",
                "mic",
                "--output-directory",
                str(tmp_path),
                "--catalog",
                "catalog.json",
            ]
        )

    assert exit_info.value.code == 2


def test_an_empty_catalog_stops_startup(tmp_path: Path, monkeypatch, capsys) -> None:
    path = tmp_path / "voicestock.sqlite3"
    monkeypatch.setenv("VOICESTOCK_DATABASE", str(path))
    monkeypatch.setattr(
        "pi.catalog.access.open_database",
        lambda target, volatile_roots=(): open_database(target, ()),
    )

    code = main(
        [
            "--pin",
            "17",
            "--bounce-time",
            "0.05",
            "--input-device",
            "mic",
            "--output-directory",
            str(tmp_path / "recordings"),
        ]
    )

    assert code == 1
    assert "voicestock-pi-database init" in capsys.readouterr().err


def test_an_initialized_catalog_is_what_startup_wires(
    tmp_path: Path, monkeypatch
) -> None:
    path = _database(tmp_path)
    monkeypatch.setenv("VOICESTOCK_DATABASE", str(path))
    monkeypatch.setattr(
        "pi.catalog.access.open_database",
        lambda target, volatile_roots=(): open_database(target, ()),
    )
    captured: dict[str, object] = {}

    class _Client:
        def __init__(self, settings: object) -> None:
            del settings

        def close(self) -> None:
            return None

    def capture_runtime(**kwargs: object) -> object:
        captured.update(kwargs)
        raise KeyboardInterrupt

    monkeypatch.setattr("pi.runtime.HttpInterpretationClient", _Client)
    monkeypatch.setattr("pi.runtime.build_runtime", capture_runtime)

    assert (
        main(
            [
                "--pin",
                "17",
                "--bounce-time",
                "0.05",
                "--input-device",
                "mic",
                "--output-directory",
                str(tmp_path / "recordings"),
            ]
        )
        == 0
    )
    validator = captured["validator"]
    assert isinstance(validator, OperationValidator)
    assert isinstance(validator._resolver, OpeningProductResolver)
    assert isinstance(captured["catalog_port"], OpeningSnapshotReader)
    assert captured["database_path"] == path


def test_startup_check_closes_its_connection(tmp_path: Path, monkeypatch) -> None:
    path = _database(tmp_path)
    held: list[sqlite3.Connection] = []
    real = open_database

    def remember(
        target: Path, volatile_roots: tuple[Path, ...] = ()
    ) -> sqlite3.Connection:
        del volatile_roots
        connection = real(target, ())
        held.append(connection)
        return connection

    monkeypatch.setattr("pi.catalog.access.open_database", remember)
    assert require_initialized_catalog(path, volatile_roots=()) == path
    with pytest.raises(sqlite3.ProgrammingError):
        held[0].execute("SELECT 1")


def test_a_database_without_products_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "voicestock.sqlite3"
    connection = open_database(path, ())
    connection.close()

    with pytest.raises(CatalogNotInitializedError):
        require_initialized_catalog(path, volatile_roots=())


def test_resolution_and_the_snapshot_share_the_database(tmp_path: Path) -> None:
    path = _database(tmp_path)
    resolved = OpeningProductResolver(path).resolve(ProductQuery("Coca Cola Zero 2L"))
    retired = OpeningProductResolver(path).resolve(ProductQuery("Gaseosa retirada"))
    snapshot = OpeningSnapshotReader(path).read_snapshot()

    assert resolved.status is ResolutionStatus.IDENTIFIED
    assert resolved.product is not None
    assert resolved.product.product_id == "coca-zero"
    assert retired.status is ResolutionStatus.UNKNOWN
    assert [product.product_id for product in snapshot.products] == ["coca-zero"]
    assert snapshot.products[0].aliases == ("Coca Zero",)
    assert "quantity" not in snapshot.as_dict()["products"][0]


def test_resolution_runs_on_the_worker_and_closes_every_connection(
    tmp_path: Path, monkeypatch
) -> None:
    path = _database(tmp_path)
    opened: list[sqlite3.Connection] = []
    real_connect = connect

    def track(target: Path) -> sqlite3.Connection:
        connection = real_connect(target)
        opened.append(connection)
        return connection

    monkeypatch.setattr("pi.catalog.access.connect", track)

    def resolve() -> tuple[int, ResolutionStatus]:
        status = (
            OpeningProductResolver(path)
            .resolve(ProductQuery("Coca Cola Zero 2L"))
            .status
        )
        return threading.get_ident(), status

    with ThreadPoolExecutor(max_workers=1) as pool:
        worker_ident, status = pool.submit(resolve).result()
        worker_ident_again, status_again = pool.submit(resolve).result()

    assert status is ResolutionStatus.IDENTIFIED
    assert status_again is ResolutionStatus.IDENTIFIED
    assert worker_ident != threading.get_ident()
    assert worker_ident_again == worker_ident
    assert len(opened) == 2
    for connection in opened:
        with pytest.raises(sqlite3.ProgrammingError):
            connection.execute("SELECT 1")


def test_a_failed_resolution_closes_the_connection(tmp_path: Path, monkeypatch) -> None:
    path = _database(tmp_path)
    opened: list[sqlite3.Connection] = []
    real_connect = connect

    def track(target: Path) -> sqlite3.Connection:
        connection = real_connect(target)
        opened.append(connection)
        return connection

    monkeypatch.setattr("pi.catalog.access.connect", track)

    def fail(self: SqliteProductResolver, query: ProductQuery) -> None:
        del self, query
        raise RuntimeError("resolution failed")

    monkeypatch.setattr(SqliteProductResolver, "resolve", fail)
    with pytest.raises(RuntimeError, match="resolution failed"):
        OpeningProductResolver(path).resolve(ProductQuery("Coca Cola Zero 2L"))

    with pytest.raises(sqlite3.ProgrammingError):
        opened[0].execute("SELECT 1")


def test_a_failed_snapshot_read_closes_the_connection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = _database(tmp_path)
    opened: list[sqlite3.Connection] = []
    real_connect = connect

    def track(target: Path) -> sqlite3.Connection:
        connection = real_connect(target)
        opened.append(connection)
        return connection

    def fail(self: CatalogService) -> None:
        del self
        raise RuntimeError("snapshot failed")

    monkeypatch.setattr("pi.catalog.access.connect", track)
    monkeypatch.setattr(CatalogService, "read_snapshot", fail)
    with pytest.raises(RuntimeError, match="snapshot failed"):
        OpeningSnapshotReader(path).read_snapshot()

    with pytest.raises(sqlite3.ProgrammingError):
        opened[0].execute("SELECT 1")


def test_stock_does_not_change_the_catalog_revision(tmp_path: Path) -> None:
    path = _database(tmp_path)
    before = OpeningSnapshotReader(path).read_snapshot().revision
    connection = connect(path)
    create_stock_record(connection, "coca-zero", 4)
    connection.execute(
        "UPDATE inventory_stock SET quantity = 9 WHERE product_id = ?",
        ("coca-zero",),
    )
    connection.close()
    after = OpeningSnapshotReader(path).read_snapshot().revision

    assert before == after


def test_the_http_read_opens_its_connection_on_the_server_thread(
    tmp_path: Path,
) -> None:
    path = _database(tmp_path)
    seen: dict[str, int] = {}

    class RecordingReader(OpeningSnapshotReader):
        def read_snapshot(self):  # type: ignore[no-untyped-def]
            seen["thread"] = threading.get_ident()
            return super().read_snapshot()

    def request_catalog() -> None:
        app = create_app(catalog_port=RecordingReader(path))
        with TestClient(app) as client:
            response = client.get("/api/v1/catalog")
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        assert response.json()["products"][0]["product_id"] == "coca-zero"
        assert "quantity" not in response.text
        assert "movement" not in response.text

    with ThreadPoolExecutor(max_workers=1) as pool:
        pool.submit(request_catalog).result()

    direct = OpeningSnapshotReader(path)
    holder: dict[str, int] = {}

    def read_elsewhere() -> None:
        holder["thread"] = threading.get_ident()
        snapshot = direct.read_snapshot()
        assert snapshot.products[0].product_id == "coca-zero"

    with ThreadPoolExecutor(max_workers=1) as pool:
        pool.submit(read_elsewhere).result()

    assert seen["thread"] != threading.get_ident()
    assert holder["thread"] != threading.get_ident()
    assert holder["thread"] != seen["thread"]


def test_raspberry_web_uses_sqlite_for_voice_and_manual_operations(
    tmp_path: Path,
) -> None:
    path = _database(tmp_path)
    connection = connect(path)
    try:
        create_stock_record(connection, "coca-zero", 4)
    finally:
        connection.close()
    client = FakeClient(_envelope())
    button = FakeButton()
    runtime = build_runtime(
        client=client,  # type: ignore[arg-type]
        validator=OperationValidator(OpeningProductResolver(path)),
        catalog_port=OpeningSnapshotReader(path),
        database_path=path,
        capture=OneTake(tmp_path / "take.wav"),  # type: ignore[arg-type]
        button_factory=lambda controller: button,
        web_settings=WebServerSettings(host="127.0.0.1", port=8123),
        delete_after_send=True,
    )

    def runner(application, host: str, port: int) -> None:  # type: ignore[no-untyped-def]
        del host, port
        runtime.controller.notify_pressed()
        runtime.controller.notify_released()
        runtime.controller.wait_until_caught_up()
        runtime.flow.wait_until_settled()
        with TestClient(application) as web:
            assert web.get("/api/v1/operator/capabilities").json() == {
                "enabled": False,
                "catalog_enabled": True,
                "inventory_enabled": True,
                "movements_enabled": True,
                "manual_operation_enabled": True,
            }
            assert web.post("/api/v1/demo-order").status_code == 404
            assert web.post("/api/v1/demo/manual-operation").status_code == 404
            assert web.get("/api/v1/catalog").json()["products"][0]["product_id"] == (
                "coca-zero"
            )
            catalog = web.get(
                "/api/v1/operator/catalog", params={"category": "bebidas"}
            )
            assert catalog.json()["products"][0]["name"] == "Coca Cola Zero 2L"
            pending = web.get("/api/v1/pending-operation").json()
            assert pending["product"] == "Coca Cola Zero 2L"
            voice_id = pending["operation_id"]
            manual_path = "/api/v1/operator/manual-operation"
            manual = {
                "product_id": "coca-zero",
                "operation": "remove_stock",
                "quantity": 1,
                "unit": "unit",
            }
            assert web.post(manual_path, json=manual).status_code == 409
            confirm_voice = f"/api/v1/pending-operation/{voice_id}/confirm"
            assert web.post(confirm_voice).status_code == 200
            assert web.post(confirm_voice).status_code == 200

            assert web.post(manual_path, json=manual).status_code == 201
            inventory_path = "/api/v1/operator/inventory"
            assert web.get(inventory_path).json()["inventory"][0]["quantity"] == 6
            manual_id = web.get("/api/v1/pending-operation").json()["operation_id"]
            assert (
                web.post(f"/api/v1/pending-operation/{manual_id}/confirm").status_code
                == 200
            )
            assert web.get(inventory_path).json()["inventory"][0]["quantity"] == 5
            movements = web.get("/api/v1/operator/movements").json()["movements"]
            assert [
                (row["origin"], row["operation_id"], row["quantity_after"])
                for row in movements
            ] == [("manual_adjustment", None, 5), ("voice_operation", voice_id, 6)]

    runtime.serve(runner=runner)
    assert client.calls == 1
    assert button.closed is True
    assert client.closed is True
