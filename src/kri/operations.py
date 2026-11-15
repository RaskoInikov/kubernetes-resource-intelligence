"""Filesystem-backed M16 operation lifecycle and dependency readiness."""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Callable, Mapping
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import RLock
from typing import Any, Protocol, cast
from uuid import uuid4

from pydantic import JsonValue, ValidationError

from kri.contracts import (
    OBSERVATION_ID_PATTERN,
    ApiReadinessResponse,
    BackendOperation,
    DependencyCheck,
    DependencyStatus,
    OperationEnvelope,
    OperationFailure,
    OperationPage,
    OperationProgress,
    OperationResultReference,
    OperationStatus,
    OperationType,
)

TERMINAL_STATUSES = frozenset(
    {
        OperationStatus.SUCCEEDED,
        OperationStatus.FAILED,
        OperationStatus.CANCELLED,
        OperationStatus.TIMED_OUT,
    }
)
MAX_OPERATION_FILES = 1000
MAX_OPERATION_FILE_BYTES = 2 * 1024 * 1024


class OperationError(RuntimeError):
    """Base error for durable operation management."""


class OperationStoreError(OperationError):
    """A durable operation file was missing or invalid."""


class OperationConflictError(OperationError):
    """An ID or idempotency key was reused for different work."""


class OperationCapacityError(OperationError):
    """The bounded pending-operation capacity is exhausted."""


class OperationCancelledError(OperationError):
    """Cooperative execution reached a requested cancellation boundary."""


class OperationTimedOutError(OperationError):
    """Cooperative execution reached its deadline before starting a stage."""


def canonical_json_digest(value: object) -> str:
    """Return the canonical digest of a JSON-compatible value."""

    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


class OperationStore:
    """Atomic mutable operation records with digest-validating envelopes."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self._lock = RLock()

    def _path(self, operation_id: str) -> Path:
        if OBSERVATION_ID_PATTERN.fullmatch(operation_id) is None:
            raise OperationStoreError("invalid operation ID")
        return self.directory / f"{operation_id}.json"

    @staticmethod
    def _envelope(
        operation: BackendOperation, request_payload: JsonValue
    ) -> OperationEnvelope:
        try:
            validated = BackendOperation.model_validate(
                operation.model_dump(mode="json")
            )
            return OperationEnvelope(
                operation_sha256=canonical_json_digest(
                    validated.model_dump(mode="json")
                ),
                request_payload=request_payload,
                operation=validated,
            )
        except ValidationError as error:
            raise OperationStoreError(f"invalid operation state: {error}") from error

    @staticmethod
    def _write(path: Path, envelope: OperationEnvelope, *, create: bool) -> None:
        temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
        content = envelope.model_dump_json(indent=2) + "\n"
        if len(content.encode()) > MAX_OPERATION_FILE_BYTES:
            raise OperationStoreError("operation record exceeds the size limit")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with temporary.open("w", encoding="utf-8") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            if create:
                os.link(temporary, path)
                temporary.unlink()
            else:
                os.replace(temporary, path)
            directory = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        except FileExistsError as error:
            with suppress(OSError):
                temporary.unlink(missing_ok=True)
            raise OperationConflictError(
                f"operation already exists: {envelope.operation.operation_id}"
            ) from error
        except OSError as error:
            with suppress(OSError):
                temporary.unlink(missing_ok=True)
            raise OperationStoreError(str(error)) from error

    def create(self, operation: BackendOperation, request_payload: JsonValue) -> Path:
        path = self._path(operation.operation_id)
        with self._lock:
            self._write(path, self._envelope(operation, request_payload), create=True)
        return path

    def replace(self, operation: BackendOperation, request_payload: JsonValue) -> Path:
        path = self._path(operation.operation_id)
        with self._lock:
            if path.is_symlink():
                raise OperationStoreError("operation record cannot be a symlink")
            if not path.is_file():
                raise OperationStoreError(
                    f"operation does not exist: {operation.operation_id}"
                )
            self._write(path, self._envelope(operation, request_payload), create=False)
        return path

    def load_envelope(self, operation_id: str) -> OperationEnvelope:
        path = self._path(operation_id)
        try:
            if path.is_symlink():
                raise OperationStoreError("operation record cannot be a symlink")
            if path.stat().st_size > MAX_OPERATION_FILE_BYTES:
                raise OperationStoreError("operation record exceeds the size limit")
            return OperationEnvelope.model_validate_json(
                path.read_text(encoding="utf-8")
            )
        except FileNotFoundError as error:
            raise OperationStoreError(
                f"operation does not exist: {operation_id}"
            ) from error
        except (OSError, ValidationError) as error:
            raise OperationStoreError(f"invalid operation record: {error}") from error

    def load(self, operation_id: str) -> BackendOperation:
        return self.load_envelope(operation_id).operation

    def envelopes(self) -> tuple[OperationEnvelope, ...]:
        if not self.directory.exists():
            return ()
        envelopes: list[OperationEnvelope] = []
        paths = sorted(self.directory.glob("*.json"))
        if len(paths) > MAX_OPERATION_FILES:
            raise OperationStoreError("operation store exceeds the file limit")
        for path in paths:
            try:
                if path.is_symlink():
                    raise OperationStoreError(
                        f"operation record cannot be a symlink: {path.name}"
                    )
                if path.stat().st_size > MAX_OPERATION_FILE_BYTES:
                    raise OperationStoreError(
                        f"operation record exceeds the size limit: {path.name}"
                    )
                envelopes.append(
                    OperationEnvelope.model_validate_json(
                        path.read_text(encoding="utf-8")
                    )
                )
            except (OSError, ValidationError) as error:
                raise OperationStoreError(
                    f"invalid operation record {path.name}: {error}"
                ) from error
        return tuple(envelopes)

    def list(
        self,
        *,
        operation_type: OperationType | None = None,
        status: OperationStatus | None = None,
        page_size: int = 50,
        cursor: str | None = None,
    ) -> OperationPage:
        if page_size < 1 or page_size > 100:
            raise OperationStoreError("operation page size must be from 1 through 100")
        try:
            offset = int(cursor) if cursor is not None else 0
        except ValueError as error:
            raise OperationStoreError(
                "operation cursor must be a decimal offset"
            ) from error
        if offset < 0:
            raise OperationStoreError("operation cursor cannot be negative")
        operations = [item.operation for item in self.envelopes()]
        operations.sort(key=lambda item: (item.created_at, item.operation_id))
        if operation_type is not None:
            operations = [
                item for item in operations if item.operation_type is operation_type
            ]
        if status is not None:
            operations = [item for item in operations if item.status is status]
        page = tuple(operations[offset : offset + page_size])
        next_offset = offset + len(page)
        return OperationPage(
            operations=page,
            total_count=len(operations),
            next_cursor=str(next_offset) if next_offset < len(operations) else None,
        )


class OperationContext:
    """Cooperative cancellation/deadline boundary available to handlers."""

    def __init__(
        self,
        store: OperationStore,
        operation_id: str,
        clock: Callable[[], datetime],
    ) -> None:
        self.store = store
        self.operation_id = operation_id
        self.clock = clock

    def checkpoint(self) -> None:
        operation = self.store.load(self.operation_id)
        if operation.cancel_requested_at is not None:
            raise OperationCancelledError("operation cancellation was requested")
        if self.clock() >= operation.deadline_at:
            raise OperationTimedOutError("operation deadline elapsed")


class OperationHandler(Protocol):
    """Owning-component adapter used for execution and restart reconciliation."""

    def execute(
        self, payload: Mapping[str, Any], context: OperationContext
    ) -> OperationResultReference: ...

    def reconcile(
        self, payload: Mapping[str, Any]
    ) -> OperationResultReference | None: ...


class OperationManager:
    """Bounded executor whose lifecycle state is durable on the filesystem."""

    def __init__(
        self,
        store: OperationStore,
        *,
        max_workers: int = 2,
        max_pending: int = 32,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if max_workers < 1 or max_pending < max_workers:
            raise ValueError("operation bounds are invalid")
        self.store = store
        self.max_pending = max_pending
        self.clock = clock
        self._executor = ThreadPoolExecutor(
            max_workers=max_workers, thread_name_prefix="kri-operation"
        )
        self._lock = RLock()
        self._handlers: dict[OperationType, OperationHandler] = {}
        self._futures: dict[str, Future[None]] = {}
        self._started = False

    def start(self, handlers: Mapping[OperationType, OperationHandler]) -> None:
        """Register handlers and recover durable nonterminal operations once."""

        with self._lock:
            if self._started:
                return
            missing = set(OperationType) - set(handlers)
            if missing:
                raise ValueError(f"missing operation handlers: {sorted(missing)}")
            self._handlers = dict(handlers)
            self._started = True
            for envelope in self.store.envelopes():
                operation = envelope.operation
                payload = self._payload_mapping(envelope.request_payload)
                if operation.status is OperationStatus.QUEUED:
                    self._schedule(operation.operation_id)
                elif operation.status is OperationStatus.RUNNING:
                    self._reconcile_interrupted(operation, payload)

    @staticmethod
    def _payload_mapping(payload: JsonValue) -> Mapping[str, Any]:
        if not isinstance(payload, dict):
            raise OperationStoreError("operation request payload must be an object")
        return cast(Mapping[str, Any], payload)

    def submit(
        self,
        *,
        operation_id: str,
        idempotency_key: str,
        operation_type: OperationType,
        request_payload: JsonValue,
        timeout_seconds: int,
    ) -> BackendOperation:
        if not self._started:
            raise OperationError("operation manager has not started")
        request_sha256 = canonical_json_digest(request_payload)
        with self._lock:
            envelopes = self.store.envelopes()
            for envelope in envelopes:
                existing = envelope.operation
                if existing.operation_id == operation_id or (
                    existing.idempotency_key == idempotency_key
                ):
                    if (
                        existing.operation_type is operation_type
                        and existing.request_sha256 == request_sha256
                        and existing.idempotency_key == idempotency_key
                    ):
                        return existing
                    raise OperationConflictError(
                        "operation ID or idempotency key is bound to different input"
                    )
            if len(envelopes) >= MAX_OPERATION_FILES:
                raise OperationCapacityError("operation history capacity is exhausted")
            active = sum(
                item.operation.status not in TERMINAL_STATUSES for item in envelopes
            )
            if active >= self.max_pending:
                raise OperationCapacityError("operation capacity is exhausted")
            created_at = self._now()
            operation = BackendOperation(
                operation_id=operation_id,
                idempotency_key=idempotency_key,
                operation_type=operation_type,
                status=OperationStatus.QUEUED,
                created_at=created_at,
                deadline_at=created_at + timedelta(seconds=timeout_seconds),
                timeout_seconds=timeout_seconds,
                progress=OperationProgress(
                    completed=0, total=1, message="queued for bounded execution"
                ),
                request_sha256=request_sha256,
                revision=1,
            )
            self.store.create(operation, request_payload)
            self._schedule(operation.operation_id)
            return operation

    def _now(self) -> datetime:
        value = self.clock()
        if value.tzinfo is None:
            raise OperationError("operation clock returned a naive timestamp")
        return value.astimezone(UTC)

    def _schedule(self, operation_id: str) -> None:
        self._futures[operation_id] = self._executor.submit(self._execute, operation_id)

    def _execute(self, operation_id: str) -> None:
        try:
            with self._lock:
                envelope = self.store.load_envelope(operation_id)
                operation = envelope.operation
                if operation.status is not OperationStatus.QUEUED:
                    return
                now = self._now()
                if operation.cancel_requested_at is not None:
                    self._finish_cancelled(envelope, now)
                    return
                if now >= operation.deadline_at:
                    self._finish_failure(
                        envelope,
                        OperationStatus.TIMED_OUT,
                        "operation_timed_out",
                        "operation deadline elapsed before execution",
                        now,
                    )
                    return
                running = operation.model_copy(
                    update={
                        "status": OperationStatus.RUNNING,
                        "started_at": now,
                        "progress": OperationProgress(
                            completed=0,
                            total=1,
                            message="executing owning component",
                        ),
                        "revision": operation.revision + 1,
                    }
                )
                self.store.replace(running, envelope.request_payload)
            context = OperationContext(self.store, operation_id, self.clock)
            context.checkpoint()
            result = self._handlers[running.operation_type].execute(
                self._payload_mapping(envelope.request_payload), context
            )
            with self._lock:
                current = self.store.load_envelope(operation_id)
                if current.operation.status in TERMINAL_STATUSES:
                    return
                succeeded = current.operation.model_copy(
                    update={
                        "status": OperationStatus.SUCCEEDED,
                        "ended_at": self._now(),
                        "progress": OperationProgress(
                            completed=1,
                            total=1,
                            message="immutable result persisted",
                        ),
                        "result": result,
                        "revision": current.operation.revision + 1,
                    }
                )
                self.store.replace(succeeded, current.request_payload)
        except OperationCancelledError:
            self._terminal_from_exception(operation_id, cancelled=True)
        except OperationTimedOutError as error:
            self._terminal_from_exception(operation_id, timeout=error)
        except Exception as error:
            self._terminal_from_exception(operation_id, failure=error)

    def _terminal_from_exception(
        self,
        operation_id: str,
        *,
        cancelled: bool = False,
        timeout: Exception | None = None,
        failure: Exception | None = None,
    ) -> None:
        with self._lock, suppress(OperationStoreError):
            envelope = self.store.load_envelope(operation_id)
            if envelope.operation.status in TERMINAL_STATUSES:
                return
            now = self._now()
            if cancelled:
                self._finish_cancelled(envelope, now)
            elif timeout is not None:
                self._finish_failure(
                    envelope,
                    OperationStatus.TIMED_OUT,
                    "operation_timed_out",
                    str(timeout),
                    now,
                )
            elif failure is not None:
                self._finish_failure(
                    envelope,
                    OperationStatus.FAILED,
                    "operation_failed",
                    str(failure) or failure.__class__.__name__,
                    now,
                )

    def _finish_cancelled(
        self, envelope: OperationEnvelope, now: datetime, *, recovered: bool = False
    ) -> None:
        operation = envelope.operation.model_copy(
            update={
                "status": OperationStatus.CANCELLED,
                "ended_at": now,
                "progress": OperationProgress(
                    completed=0, total=1, message="cancelled before result persistence"
                ),
                "revision": envelope.operation.revision + 1,
                "recovery_count": envelope.operation.recovery_count + int(recovered),
            }
        )
        self.store.replace(operation, envelope.request_payload)

    def _finish_failure(
        self,
        envelope: OperationEnvelope,
        status: OperationStatus,
        code: str,
        message: str,
        now: datetime,
        *,
        recovered: bool = False,
    ) -> None:
        operation = envelope.operation.model_copy(
            update={
                "status": status,
                "ended_at": now,
                "progress": OperationProgress(
                    completed=0, total=1, message="terminal without a result"
                ),
                "failure": OperationFailure(code=code, message=message[:1000]),
                "revision": envelope.operation.revision + 1,
                "recovery_count": envelope.operation.recovery_count + int(recovered),
            }
        )
        self.store.replace(operation, envelope.request_payload)

    def _reconcile_interrupted(
        self, operation: BackendOperation, payload: Mapping[str, Any]
    ) -> None:
        envelope = self.store.load_envelope(operation.operation_id)
        try:
            result = self._handlers[operation.operation_type].reconcile(payload)
        except Exception as error:
            self._finish_failure(
                envelope,
                OperationStatus.FAILED,
                "recovery_validation_failed",
                str(error) or error.__class__.__name__,
                self._now(),
                recovered=True,
            )
            return
        if result is not None:
            recovered = operation.model_copy(
                update={
                    "status": OperationStatus.SUCCEEDED,
                    "ended_at": self._now(),
                    "progress": OperationProgress(
                        completed=1,
                        total=1,
                        message="reconciled immutable result after restart",
                    ),
                    "result": result,
                    "revision": operation.revision + 1,
                    "recovery_count": operation.recovery_count + 1,
                }
            )
            self.store.replace(recovered, envelope.request_payload)
        elif operation.cancel_requested_at is not None:
            self._finish_cancelled(envelope, self._now(), recovered=True)
        else:
            self._finish_failure(
                envelope,
                OperationStatus.FAILED,
                "process_interrupted",
                "running operation was interrupted before a result was persisted",
                self._now(),
                recovered=True,
            )

    def get(self, operation_id: str) -> BackendOperation:
        return self.store.load(operation_id)

    def list(
        self,
        *,
        operation_type: OperationType | None = None,
        status: OperationStatus | None = None,
        page_size: int = 50,
        cursor: str | None = None,
    ) -> OperationPage:
        return self.store.list(
            operation_type=operation_type,
            status=status,
            page_size=page_size,
            cursor=cursor,
        )

    def cancel(self, operation_id: str) -> BackendOperation:
        with self._lock:
            envelope = self.store.load_envelope(operation_id)
            operation = envelope.operation
            if operation.status in TERMINAL_STATUSES:
                return operation
            now = self._now()
            if operation.status is OperationStatus.QUEUED:
                future = self._futures.get(operation_id)
                if future is not None:
                    future.cancel()
                self._finish_cancelled(envelope, now)
            elif operation.cancel_requested_at is None:
                requested = operation.model_copy(
                    update={
                        "cancel_requested_at": now,
                        "progress": OperationProgress(
                            completed=0,
                            total=1,
                            message="cancellation requested; awaiting safe boundary",
                        ),
                        "revision": operation.revision + 1,
                    }
                )
                self.store.replace(requested, envelope.request_payload)
            return self.store.load(operation_id)

    def shutdown(self, *, wait: bool = True) -> None:
        self._executor.shutdown(wait=wait, cancel_futures=False)


class DependencyReadiness:
    """Run independent read-only dependency probes and retain every result."""

    def __init__(
        self,
        probes: Mapping[str, Callable[[], None]],
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if not probes:
            raise ValueError("at least one readiness probe is required")
        self.probes = dict(probes)
        self.clock = clock

    def check(self) -> ApiReadinessResponse:
        checks: list[DependencyCheck] = []
        with ThreadPoolExecutor(
            max_workers=len(self.probes), thread_name_prefix="kri-readiness"
        ) as executor:
            futures = {
                name: executor.submit(probe) for name, probe in self.probes.items()
            }
        for name, future in futures.items():
            try:
                future.result()
            except Exception as error:
                status = DependencyStatus.NOT_READY
                message = str(error) or error.__class__.__name__
            else:
                status = DependencyStatus.READY
                message = "dependency is ready"
            checked_at = self.clock()
            if checked_at.tzinfo is None:
                raise OperationError("readiness clock returned a naive timestamp")
            checks.append(
                DependencyCheck(
                    name=name,
                    status=status,
                    checked_at=checked_at,
                    message=message[:500],
                )
            )
        aggregate = (
            DependencyStatus.READY
            if all(item.status is DependencyStatus.READY for item in checks)
            else DependencyStatus.NOT_READY
        )
        return ApiReadinessResponse(status=aggregate, checks=tuple(checks))
