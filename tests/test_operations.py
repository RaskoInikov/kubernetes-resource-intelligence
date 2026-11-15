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
    ArtifactType,
    BackendOperation,
    DependencyStatus,
    OperationProgress,
    OperationResultReference,
    OperationStatus,
    OperationType,
)
from kri.operations import (
    DependencyReadiness,
    OperationCapacityError,
    OperationConflictError,
    OperationContext,
    OperationManager,
    OperationStore,
    OperationStoreError,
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
