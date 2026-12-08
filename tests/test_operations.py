"""Offline M16 durable-operation, recovery, and readiness tests."""

import json
import time
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event, Lock
from typing import Any

import pytest
from pydantic import ValidationError

from kri.contracts import (
    ApiReadinessResponse,
    ArtifactType,
    BackendOperation,
    DependencyCheck,
    DependencyStatus,
    OperationEnvelope,
    OperationFailure,
    OperationProgress,
    OperationResultReference,
    OperationStatus,
    OperationSubmitBase,
    OperationType,
)
from kri.operations import (
    DependencyReadiness,
    OperationCancelledError,
    OperationCapacityError,
    OperationConflictError,
    OperationContext,
    OperationError,
    OperationManager,
    OperationStore,
    OperationStoreError,
    OperationTimedOutError,
    canonical_json_digest,
)

NOW = datetime(2026, 11, 15, 12, 0, tzinfo=UTC)
RESULT = OperationResultReference(
    artifact_type=ArtifactType.INFERENCE,
    artifact_id="run-operation",
    artifact_sha256="a" * 64,
)


class ImmediateHandler:
    def __init__(self, result: OperationResultReference | None = RESULT) -> None:
        self.result = result
        self.executions = 0

    def execute(
        self, payload: Mapping[str, Any], context: OperationContext
    ) -> OperationResultReference:
        context.checkpoint()
        assert payload["value"] == 1
        self.executions += 1
        assert self.result is not None
        return self.result

    def reconcile(self, payload: Mapping[str, Any]) -> OperationResultReference | None:
        assert payload["value"] == 1
        return self.result


class BlockingHandler(ImmediateHandler):
    def __init__(self, *, cooperative: bool = False) -> None:
        super().__init__()
        self.started = Event()
        self.release = Event()
        self.cooperative = cooperative
        self.active = 0
        self.maximum_active = 0
        self.lock = Lock()

    def execute(
        self, payload: Mapping[str, Any], context: OperationContext
    ) -> OperationResultReference:
        with self.lock:
            self.active += 1
            self.maximum_active = max(self.maximum_active, self.active)
        self.started.set()
        assert self.release.wait(timeout=2)
        if self.cooperative:
            context.checkpoint()
        with self.lock:
            self.active -= 1
        return super().execute(payload, context)


class FailingHandler(ImmediateHandler):
    def execute(
        self, payload: Mapping[str, Any], context: OperationContext
    ) -> OperationResultReference:
        raise RuntimeError("component failed safely")


class ReconcileFailingHandler(ImmediateHandler):
    def reconcile(self, payload: Mapping[str, Any]) -> OperationResultReference | None:
        raise RuntimeError("persisted result is corrupt")


class MutableClock:
    def __init__(self, value: datetime = NOW) -> None:
        self.value = value

    def __call__(self) -> datetime:
        return self.value


def handlers(handler: ImmediateHandler) -> dict[OperationType, ImmediateHandler]:
    return {operation_type: handler for operation_type in OperationType}


def wait_for(
    manager: OperationManager,
    operation_id: str,
    expected: set[OperationStatus],
) -> BackendOperation:
    for _ in range(200):
        operation = manager.get(operation_id)
        if operation.status in expected:
            return operation
        time.sleep(0.005)
    raise AssertionError(f"operation did not reach {expected}")


def submit(
    manager: OperationManager, operation_id: str = "operation-one"
) -> BackendOperation:
    return manager.submit(
        operation_id=operation_id,
        idempotency_key=f"idem-{operation_id}",
        operation_type=OperationType.INFERENCE,
        request_payload={"value": 1},
        timeout_seconds=30,
    )


def test_operation_success_persistence_idempotency_and_conflict(tmp_path: Path) -> None:
    store = OperationStore(tmp_path)
    handler = ImmediateHandler()
    manager = OperationManager(store, clock=lambda: NOW)
    manager.start(handlers(handler))

    submitted = submit(manager)
    assert submitted.status in {OperationStatus.QUEUED, OperationStatus.RUNNING}
    completed = wait_for(manager, "operation-one", {OperationStatus.SUCCEEDED})
    assert completed.result == RESULT
    assert completed.progress.completed == 1
    assert store.load("operation-one") == completed
    assert submit(manager) == completed
    assert handler.executions == 1

    with pytest.raises(OperationConflictError, match="different input"):
        manager.submit(
            operation_id="operation-two",
            idempotency_key="idem-operation-one",
            operation_type=OperationType.INFERENCE,
            request_payload={"value": 2},
            timeout_seconds=30,
        )
    manager.shutdown()


def test_bounded_execution_queued_cancellation_and_capacity(tmp_path: Path) -> None:
    handler = BlockingHandler()
    manager = OperationManager(
        OperationStore(tmp_path), max_workers=1, max_pending=2, clock=lambda: NOW
    )
    manager.start(handlers(handler))
    submit(manager, "operation-one")
    assert handler.started.wait(timeout=1)
    submit(manager, "operation-two")
    assert manager.get("operation-two").status is OperationStatus.QUEUED
    with pytest.raises(OperationCapacityError, match="capacity"):
        submit(manager, "operation-three")

    cancelled = manager.cancel("operation-two")
    assert cancelled.status is OperationStatus.CANCELLED
    handler.release.set()
    wait_for(manager, "operation-one", {OperationStatus.SUCCEEDED})
    assert handler.maximum_active == 1
    assert manager.get("operation-two").result is None
    manager.shutdown()


def test_running_cancellation_stops_at_cooperative_boundary(tmp_path: Path) -> None:
    handler = BlockingHandler(cooperative=True)
    manager = OperationManager(OperationStore(tmp_path), clock=lambda: NOW)
    manager.start(handlers(handler))
    submit(manager)
    assert handler.started.wait(timeout=1)

    requested = manager.cancel("operation-one")
    assert requested.status is OperationStatus.RUNNING
    assert requested.cancel_requested_at == NOW
    handler.release.set()
    cancelled = wait_for(manager, "operation-one", {OperationStatus.CANCELLED})
    assert cancelled.result is None
    manager.shutdown()


def test_component_failure_is_structured_and_terminal(tmp_path: Path) -> None:
    handler = FailingHandler()
    manager = OperationManager(OperationStore(tmp_path), clock=lambda: NOW)
    manager.start(handlers(handler))
    submit(manager)

    failed = wait_for(manager, "operation-one", {OperationStatus.FAILED})
    assert failed.result is None
    assert failed.failure is not None
    assert failed.failure.code == "operation_failed"
    assert failed.failure.message == "component failed safely"
    manager.shutdown()


def test_queued_operation_times_out_before_execution(tmp_path: Path) -> None:
    clock = MutableClock()
    handler = BlockingHandler()
    manager = OperationManager(
        OperationStore(tmp_path), max_workers=1, max_pending=2, clock=clock
    )
    manager.start(handlers(handler))
    submit(manager, "operation-one")
    assert handler.started.wait(timeout=1)
    manager.submit(
        operation_id="operation-two",
        idempotency_key="idem-operation-two",
        operation_type=OperationType.INFERENCE,
        request_payload={"value": 1},
        timeout_seconds=1,
    )
    clock.value = NOW + timedelta(seconds=2)
    handler.release.set()

    timed_out = wait_for(manager, "operation-two", {OperationStatus.TIMED_OUT})
    assert timed_out.failure is not None
    assert timed_out.failure.code == "operation_timed_out"
    manager.shutdown()


def operation(
    operation_id: str,
    status: OperationStatus,
    *,
    cancel_requested: bool = False,
) -> BackendOperation:
    return BackendOperation(
        operation_id=operation_id,
        idempotency_key=f"idem-{operation_id}",
        operation_type=OperationType.INFERENCE,
        status=status,
        created_at=NOW,
        started_at=NOW if status is OperationStatus.RUNNING else None,
        deadline_at=NOW + timedelta(minutes=5),
        timeout_seconds=300,
        cancel_requested_at=NOW if cancel_requested else None,
        progress=OperationProgress(completed=0, total=1, message="retained state"),
        request_sha256=canonical_json_digest({"value": 1}),
        revision=2 if status is OperationStatus.RUNNING else 1,
    )


@pytest.mark.parametrize(
    ("result", "cancel_requested", "expected", "failure_code"),
    [
        (RESULT, False, OperationStatus.SUCCEEDED, None),
        (None, False, OperationStatus.FAILED, "process_interrupted"),
        (None, True, OperationStatus.CANCELLED, None),
    ],
)
def test_restart_reconciles_running_without_rerunning(
    tmp_path: Path,
    result: OperationResultReference | None,
    cancel_requested: bool,
    expected: OperationStatus,
    failure_code: str | None,
) -> None:
    store = OperationStore(tmp_path)
    store.create(
        operation(
            "operation-one",
            OperationStatus.RUNNING,
            cancel_requested=cancel_requested,
        ),
        {"value": 1},
    )
    handler = ImmediateHandler(result)
    manager = OperationManager(store, clock=lambda: NOW + timedelta(seconds=1))
    manager.start(handlers(handler))

    recovered = manager.get("operation-one")
    assert recovered.status is expected
    assert recovered.recovery_count == 1
    assert handler.executions == 0
    if failure_code is not None:
        assert recovered.failure is not None
        assert recovered.failure.code == failure_code
    manager.shutdown()


def test_restart_resumes_queued_work(tmp_path: Path) -> None:
    store = OperationStore(tmp_path)
    store.create(operation("operation-one", OperationStatus.QUEUED), {"value": 1})
    handler = ImmediateHandler()
    manager = OperationManager(store, clock=lambda: NOW + timedelta(seconds=1))
    manager.start(handlers(handler))
    recovered = wait_for(manager, "operation-one", {OperationStatus.SUCCEEDED})
    assert recovered.result == RESULT
    assert handler.executions == 1
    manager.shutdown()


def test_restart_fails_closed_when_result_reconciliation_is_invalid(
    tmp_path: Path,
) -> None:
    store = OperationStore(tmp_path)
    store.create(operation("operation-one", OperationStatus.RUNNING), {"value": 1})
    manager = OperationManager(store, clock=lambda: NOW + timedelta(seconds=1))
    manager.start(handlers(ReconcileFailingHandler()))

    recovered = manager.get("operation-one")
    assert recovered.status is OperationStatus.FAILED
    assert recovered.failure is not None
    assert recovered.failure.code == "recovery_validation_failed"
    assert recovered.recovery_count == 1
    manager.shutdown()


def test_operation_store_rejects_digest_corruption_and_unsafe_ids(
    tmp_path: Path,
) -> None:
    store = OperationStore(tmp_path)
    store.create(operation("operation-one", OperationStatus.QUEUED), {"value": 1})
    path = tmp_path / "operation-one.json"
    document = json.loads(path.read_text())
    document["request_payload"]["value"] = 2
    path.write_text(json.dumps(document))

    with pytest.raises(OperationStoreError, match="invalid operation record"):
        store.load("operation-one")
    with pytest.raises(OperationStoreError, match="invalid operation ID"):
        store.load("../escape")


def test_operation_store_pagination_filters_and_symlink_rejection(
    tmp_path: Path,
) -> None:
    store = OperationStore(tmp_path / "operations")
    for operation_id in ("operation-c", "operation-a", "operation-b"):
        store.create(operation(operation_id, OperationStatus.QUEUED), {"value": 1})

    first = store.list(operation_type=OperationType.INFERENCE, page_size=2)
    assert [item.operation_id for item in first.operations] == [
        "operation-a",
        "operation-b",
    ]
    assert first.total_count == 3
    assert first.next_cursor == "2"
    second = store.list(page_size=2, cursor=first.next_cursor)
    assert [item.operation_id for item in second.operations] == ["operation-c"]
    assert store.list(status=OperationStatus.RUNNING).total_count == 0
    with pytest.raises(OperationStoreError, match="decimal offset"):
        store.list(cursor="invalid")

    outside = tmp_path / "outside.json"
    outside.write_text("{}")
    (store.directory / "operation-link.json").symlink_to(outside)
    with pytest.raises(OperationStoreError, match="symlink"):
        store.load("operation-link")


def test_readiness_reports_every_dependency_and_aggregate_failure() -> None:
    calls: list[str] = []

    def ready() -> None:
        calls.append("ready")

    def failed() -> None:
        calls.append("failed")
        raise RuntimeError("model unavailable")

    report = DependencyReadiness(
        {"artifact_stores": ready, "ollama_model": failed}, clock=lambda: NOW
    ).check()

    assert sorted(calls) == ["failed", "ready"]
    assert report.status is DependencyStatus.NOT_READY
    assert [item.status for item in report.checks] == [
        DependencyStatus.READY,
        DependencyStatus.NOT_READY,
    ]
    assert report.checks[1].message == "model unavailable"


def test_operation_contract_rejects_inconsistent_terminal_state() -> None:
    base = operation("operation-one", OperationStatus.QUEUED).model_dump(mode="json")
    with pytest.raises(ValidationError, match="deadline must match"):
        BackendOperation.model_validate(
            {**base, "deadline_at": (NOW + timedelta(seconds=1)).isoformat()}
        )
    with pytest.raises(ValidationError, match="successful operation requires"):
        BackendOperation.model_validate(
            {
                **base,
                "status": "succeeded",
                "ended_at": NOW.isoformat(),
                "progress": {"completed": 1, "total": 1, "message": "done"},
            }
        )


def test_store_revalidates_model_copy_before_persistence(tmp_path: Path) -> None:
    invalid = operation("operation-one", OperationStatus.QUEUED).model_copy(
        update={"status": OperationStatus.SUCCEEDED}
    )
    with pytest.raises(OperationStoreError, match="invalid operation state"):
        OperationStore(tmp_path).create(invalid, {"value": 1})


def test_operation_store_all_bounded_failure_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    oversized = OperationStore(tmp_path / "oversized")
    monkeypatch.setattr("kri.operations.MAX_OPERATION_FILE_BYTES", 1)
    with pytest.raises(OperationStoreError, match="size limit"):
        oversized.create(
            operation("operation-one", OperationStatus.QUEUED), {"value": 1}
        )
    monkeypatch.setattr("kri.operations.MAX_OPERATION_FILE_BYTES", 2 * 1024 * 1024)

    store = OperationStore(tmp_path / "store")
    value = operation("operation-one", OperationStatus.QUEUED)
    store.create(value, {"value": 1})
    with pytest.raises(OperationConflictError, match="already exists"):
        store.create(value, {"value": 1})
    with pytest.raises(OperationStoreError, match="does not exist"):
        store.replace(operation("operation-missing", OperationStatus.QUEUED), {})
    with pytest.raises(OperationStoreError, match="page size"):
        store.list(page_size=0)
    with pytest.raises(OperationStoreError, match="negative"):
        store.list(cursor="-1")

    outside = tmp_path / "outside.json"
    outside.write_text("{}")
    link = store.directory / "operation-link.json"
    link.symlink_to(outside)
    with pytest.raises(OperationStoreError, match="symlink"):
        store.replace(operation("operation-link", OperationStatus.QUEUED), {})
    with pytest.raises(OperationStoreError, match="symlink"):
        store.envelopes()
    link.unlink()

    invalid = store.directory / "operation-invalid.json"
    invalid.write_text("{")
    with pytest.raises(OperationStoreError, match="invalid operation record"):
        store.envelopes()
    invalid.unlink()

    large = store.directory / "operation-large.json"
    large.write_bytes(b"xx")
    monkeypatch.setattr("kri.operations.MAX_OPERATION_FILE_BYTES", 1)
    with pytest.raises(OperationStoreError, match="size limit"):
        store.load("operation-large")
    with pytest.raises(OperationStoreError, match="size limit"):
        store.envelopes()
    monkeypatch.setattr("kri.operations.MAX_OPERATION_FILE_BYTES", 2 * 1024 * 1024)
    large.unlink()
    monkeypatch.setattr("kri.operations.MAX_OPERATION_FILES", 0)
    with pytest.raises(OperationStoreError, match="file limit"):
        store.envelopes()


def test_operation_store_wraps_write_os_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = Path.open

    def denied(self: Path, *args: Any, **kwargs: Any) -> Any:
        if self.suffix == ".tmp":
            raise PermissionError("read-only filesystem")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", denied)
    with pytest.raises(OperationStoreError, match="read-only filesystem"):
        OperationStore(tmp_path).create(
            operation("operation-one", OperationStatus.QUEUED), {"value": 1}
        )


def test_operation_manager_guard_and_readiness_failure_paths(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="bounds"):
        OperationManager(OperationStore(tmp_path), max_workers=0)
    with pytest.raises(ValueError, match="probe"):
        DependencyReadiness({})

    manager = OperationManager(OperationStore(tmp_path / "manager"), clock=lambda: NOW)
    with pytest.raises(OperationError, match="has not started"):
        submit(manager)
    with pytest.raises(ValueError, match="missing operation handlers"):
        manager.start({})
    manager.start(handlers(ImmediateHandler()))
    manager.start(handlers(ImmediateHandler()))
    with pytest.raises(OperationStoreError, match="must be an object"):
        manager._payload_mapping([])
    manager.clock = lambda: datetime(2026, 11, 15)
    with pytest.raises(OperationError, match="naive"):
        manager._now()
    manager.shutdown()

    store = OperationStore(tmp_path / "context")
    store.create(operation("operation-one", OperationStatus.QUEUED), {"value": 1})
    context = OperationContext(
        store, "operation-one", lambda: NOW + timedelta(minutes=10)
    )
    with pytest.raises(OperationTimedOutError, match="deadline"):
        context.checkpoint()
    cancelled = operation(
        "operation-cancelled", OperationStatus.RUNNING, cancel_requested=True
    )
    store.create(cancelled, {"value": 1})
    with pytest.raises(OperationCancelledError, match="cancellation"):
        OperationContext(store, "operation-cancelled", lambda: NOW).checkpoint()

    with pytest.raises(OperationError, match="naive"):
        DependencyReadiness(
            {"ready": lambda: None}, clock=lambda: datetime(2026, 11, 15)
        ).check()
    ready = DependencyReadiness({"ready": lambda: None}, clock=lambda: NOW).check()
    assert ready.status is DependencyStatus.READY


def test_operation_history_capacity_and_terminal_cancel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = OperationStore(tmp_path)
    store.create(operation("operation-one", OperationStatus.QUEUED), {"value": 1})
    manager = OperationManager(store, clock=lambda: NOW)
    manager.start(handlers(ImmediateHandler()))
    wait_for(manager, "operation-one", {OperationStatus.SUCCEEDED})
    terminal = manager.cancel("operation-one")
    assert terminal.status is OperationStatus.SUCCEEDED
    monkeypatch.setattr("kri.operations.MAX_OPERATION_FILES", 1)
    with pytest.raises(OperationCapacityError, match="history capacity"):
        submit(manager, "operation-two")
    manager.shutdown()


def test_execute_exception_and_already_terminal_paths(tmp_path: Path) -> None:
    class TimeoutHandler(ImmediateHandler):
        def execute(
            self, payload: Mapping[str, Any], context: OperationContext
        ) -> OperationResultReference:
            raise OperationTimedOutError("stage deadline")

    store = OperationStore(tmp_path / "timeout")
    manager = OperationManager(store, clock=lambda: NOW)
    manager.start(handlers(TimeoutHandler()))
    submit(manager)
    timed_out = wait_for(manager, "operation-one", {OperationStatus.TIMED_OUT})
    assert timed_out.failure is not None
    assert timed_out.failure.message == "stage deadline"
    manager._execute("operation-one")
    manager._terminal_from_exception("operation-one", cancelled=True)
    manager.shutdown()

    class EmptyFailureError(Exception):
        def __str__(self) -> str:
            return ""

    manager = OperationManager(OperationStore(tmp_path / "empty"), clock=lambda: NOW)
    manager.start(handlers(ImmediateHandler()))
    queued = operation("operation-empty", OperationStatus.QUEUED)
    manager.store.create(queued, {"value": 1})
    manager._terminal_from_exception("operation-empty", failure=EmptyFailureError())
    failed = manager.get("operation-empty")
    assert failed.failure is not None
    assert failed.failure.message == "EmptyFailureError"
    manager.shutdown()


def test_remaining_operation_control_flow_paths(tmp_path: Path) -> None:
    missing = OperationStore(tmp_path / "missing")
    with pytest.raises(OperationStoreError, match="does not exist"):
        missing.load("operation-missing")

    terminal_store = OperationStore(tmp_path / "terminal-start")
    first = OperationManager(terminal_store, clock=lambda: NOW)
    first.start(handlers(ImmediateHandler()))
    submit(first)
    wait_for(first, "operation-one", {OperationStatus.SUCCEEDED})
    first.shutdown()
    recovered = OperationManager(terminal_store, clock=lambda: NOW)
    recovered.start(handlers(ImmediateHandler()))
    assert recovered.list().total_count == 1
    recovered.shutdown()

    queued_store = OperationStore(tmp_path / "queued-cancel")
    queued_store.create(
        operation("operation-queued", OperationStatus.QUEUED, cancel_requested=True),
        {"value": 1},
    )
    queued_manager = OperationManager(queued_store, clock=lambda: NOW)
    queued_manager._execute("operation-queued")
    assert queued_manager.get("operation-queued").status is OperationStatus.CANCELLED
    queued_manager.shutdown()

    no_future_store = OperationStore(tmp_path / "no-future")
    no_future_store.create(
        operation("operation-queued", OperationStatus.QUEUED), {"value": 1}
    )
    no_future_manager = OperationManager(no_future_store, clock=lambda: NOW)
    no_future_manager._terminal_from_exception("operation-queued")
    cancelled = no_future_manager.cancel("operation-queued")
    assert cancelled.status is OperationStatus.CANCELLED
    no_future_manager.shutdown()

    requested_store = OperationStore(tmp_path / "already-requested")
    requested_store.create(
        operation("operation-running", OperationStatus.RUNNING, cancel_requested=True),
        {"value": 1},
    )
    requested_manager = OperationManager(requested_store, clock=lambda: NOW)
    unchanged = requested_manager.cancel("operation-running")
    assert unchanged.cancel_requested_at == NOW
    requested_manager.shutdown()

    class TerminalizingHandler(ImmediateHandler):
        def execute(
            self, payload: Mapping[str, Any], context: OperationContext
        ) -> OperationResultReference:
            envelope = context.store.load_envelope(context.operation_id)
            terminal = envelope.operation.model_copy(
                update={
                    "status": OperationStatus.CANCELLED,
                    "ended_at": NOW,
                    "progress": OperationProgress(
                        completed=0, total=1, message="completed elsewhere"
                    ),
                    "revision": envelope.operation.revision + 1,
                }
            )
            context.store.replace(terminal, envelope.request_payload)
            return RESULT

    final_store = OperationStore(tmp_path / "terminal-during-execute")
    final_manager = OperationManager(final_store, clock=lambda: NOW)
    final_manager.start(handlers(TerminalizingHandler()))
    submit(final_manager)
    assert (
        wait_for(final_manager, "operation-one", {OperationStatus.CANCELLED}).result
        is None
    )
    final_manager.shutdown()


def test_operation_contract_all_lifecycle_and_digest_guards() -> None:
    with pytest.raises(ValidationError, match="progress"):
        OperationProgress(completed=2, total=1, message="invalid")
    with pytest.raises(ValidationError, match="artifact ID"):
        OperationResultReference(
            artifact_type=ArtifactType.INFERENCE,
            artifact_id="INVALID",
            artifact_sha256="a" * 64,
        )
    with pytest.raises(ValidationError, match="operation IDs"):
        OperationSubmitBase(operation_id="INVALID", idempotency_key="valid")

    base = operation("operation-one", OperationStatus.QUEUED).model_dump(mode="json")

    def invalid(message: str, **updates: object) -> None:
        with pytest.raises(ValidationError, match=message):
            BackendOperation.model_validate({**base, **updates})

    invalid("operation IDs", operation_id="INVALID")
    invalid("timezone", created_at=datetime(2026, 11, 15))
    invalid(
        "start before creation",
        status="running",
        started_at=(NOW - timedelta(seconds=1)).isoformat(),
    )
    invalid(
        "end before",
        status="cancelled",
        ended_at=(NOW - timedelta(seconds=1)).isoformat(),
    )
    invalid(
        "cancellation timestamp",
        cancel_requested_at=(NOW - timedelta(seconds=1)).isoformat(),
    )
    invalid(
        "cancellation timestamp",
        status="cancelled",
        ended_at=NOW.isoformat(),
        cancel_requested_at=(NOW + timedelta(seconds=1)).isoformat(),
    )
    invalid("queued operation", started_at=NOW.isoformat())
    invalid("running operation", status="running")
    invalid(
        "progress must be complete",
        status="succeeded",
        ended_at=NOW.isoformat(),
        result=RESULT.model_dump(mode="json"),
    )
    invalid(
        "failed operation",
        status="failed",
        ended_at=NOW.isoformat(),
    )
    invalid("terminal evidence", result=RESULT.model_dump(mode="json"))

    value = operation("operation-one", OperationStatus.QUEUED)
    with pytest.raises(ValidationError, match="payload must be an object"):
        OperationEnvelope(
            operation_sha256=canonical_json_digest(value.model_dump(mode="json")),
            request_payload=[],
            operation=value,
        )
    with pytest.raises(ValidationError, match="operation digest"):
        OperationEnvelope(
            operation_sha256="0" * 64,
            request_payload={"value": 1},
            operation=value,
        )

    with pytest.raises(ValidationError, match="readiness timestamp"):
        DependencyCheck(
            name="test",
            status=DependencyStatus.READY,
            checked_at=datetime(2026, 11, 15),
            message="ready",
        )
    check = DependencyCheck(
        name="test", status=DependencyStatus.READY, checked_at=NOW, message="ready"
    )
    with pytest.raises(ValidationError, match="aggregate readiness"):
        ApiReadinessResponse(status=DependencyStatus.NOT_READY, checks=(check,))

    failed = BackendOperation.model_validate(
        {
            **base,
            "status": "failed",
            "ended_at": NOW.isoformat(),
            "failure": OperationFailure(code="failed", message="failed").model_dump(
                mode="json"
            ),
        }
    )
    assert failed.status is OperationStatus.FAILED
