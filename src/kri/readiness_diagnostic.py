"""Approval-gated, read-only M17 readiness diagnostic contracts and storage."""

from __future__ import annotations

import hashlib
import os
from contextlib import suppress
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Literal, Protocol
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from kri.compatibility import canonical_json_digest
from kri.contracts import (
    OBSERVATION_ID_PATTERN,
    ApiReadinessResponse,
    DependencyStatus,
)
from kri.safety import redact_sensitive_text

PROCEDURE_PATH = Path("docs/M17_READINESS_DIAGNOSTIC_PROCEDURE_V1.md")
PROCEDURE_SHA256 = "c8371e7a2f6dc2cb00065e9d2e3eed2a817f83c9fdb85561ae9b38b8894c3a74"
DIAGNOSTIC_ROOT = Path(".kri-state/diagnostics")
MAX_DIAGNOSTIC_FILE_BYTES = 256 * 1024
MAX_DIAGNOSTIC_RESPONSE_BYTES = 64 * 1024
EXPECTED_CHECKS = frozenset(
    {
        "kubernetes",
        "prometheus",
        "qdrant",
        "ollama_model",
        "artifact_stores",
        "knowledge_index",
    }
)
APPROVAL_SCOPE = (
    "D1: start exactly one repository-root .venv/bin/kri-api process on "
    "127.0.0.1:8000; issue exactly one GET /healthz and one GET /readyz; "
    "persist bounded redacted six-check evidence; stop only the owned process; "
    "stop without acceptance, retry, repair, or dependency mutation."
)

PRESERVED_FILE_SHA256 = {
    (
        ".kri-state/acceptance-real/"
        "m17-real-service-acceptance-20261119-v1/evidence/g1.json"
    ): "9965a141901b73f41b65c23a998bee60ba01e7630065d0e8886af0819b61f48b",
    (
        ".kri-state/acceptance-real/"
        "m17-real-service-acceptance-20261119-v2/approvals/g1.json"
    ): "deae81b8789c9e761df5aa23fda9128271a3a91f9a4852c29d108037dcb51019",
    (
        ".kri-state/acceptance-real/"
        "m17-real-service-acceptance-20261119-v2/startup/p1.json"
    ): "f0376f708162f2c47809df03acb51a26eed1fbbfade1f406219ddf1cc07a20b6",
    (
        ".kri-state/acceptance-real/"
        "m17-real-service-acceptance-20261119-v2/evidence/g1.json"
    ): "90c959f5de880307b8f9c3b7ab6bcc6a89b0a53ca64d8b53ab90b9b8994e10ea",
    "docs/M17_G1_READ_ONLY_RESULT_V1.md": (
        "41d07f2fa1b1ab7ef953dee21b069fbf0303c556b31806a2d8f491e6369553ee"
    ),
    "docs/M17_P1_G1_RESULT_V2.md": (
        "99297936213964b9c54d85e3ee7f2543ce89464d6926bb0bbf744e1172801fb5"
    ),
}


class ReadinessDiagnosticError(RuntimeError):
    """The diagnostic cannot safely produce or validate evidence."""


class DiagnosticStatus(StrEnum):
    COMPLETED = "completed"
    STOPPED = "stopped"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ReadinessDiagnosticApproval(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    approval_id: str = Field(pattern=OBSERVATION_ID_PATTERN)
    diagnostic_id: str = Field(pattern=OBSERVATION_ID_PATTERN)
    procedure_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    approver: str = Field(min_length=1, max_length=200)
    approved_at: datetime
    scope: str = Field(max_length=500)

    @model_validator(mode="after")
    def binds_exact_procedure(self) -> ReadinessDiagnosticApproval:
        if self.procedure_sha256 != PROCEDURE_SHA256:
            raise ValueError("approval does not bind the exact diagnostic procedure")
        if self.approved_at.tzinfo is None:
            raise ValueError("approval timestamp must include a timezone")
        if self.scope != APPROVAL_SCOPE:
            raise ValueError("approval scope differs from D1")
        return self


class SanitizedDiagnosticConfiguration(StrictModel):
    k8s_context: str = Field(min_length=1, max_length=200)
    k8s_namespace: str = Field(min_length=1, max_length=200)
    workload_image: str = Field(min_length=1, max_length=500)
    prometheus_url: str = Field(min_length=1, max_length=500)
    qdrant_url: str = Field(min_length=1, max_length=500)
    qdrant_collection: str = Field(min_length=1, max_length=200)
    ollama_url: str = Field(min_length=1, max_length=500)
    ollama_model: str = Field(min_length=1, max_length=200)
    ollama_model_digest: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def contains_no_url_credentials(self) -> SanitizedDiagnosticConfiguration:
        for value in (self.prometheus_url, self.qdrant_url, self.ollama_url):
            if "@" in value or redact_sensitive_text(value) != value:
                raise ValueError("diagnostic configuration contains credentials")
        return self


class ReadinessCheckDiagnostic(StrictModel):
    name: str
    status: DependencyStatus
    checked_at: datetime
    message: str = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def is_redacted_and_utc(self) -> ReadinessCheckDiagnostic:
        if self.checked_at.tzinfo is None:
            raise ValueError("diagnostic check timestamp must include a timezone")
        if redact_sensitive_text(self.message) != self.message:
            raise ValueError("diagnostic check message contains a credential")
        return self


class DiagnosticExecution(StrictModel):
    started_at: datetime
    ended_at: datetime
    configuration: SanitizedDiagnosticConfiguration
    pid: int | None = Field(default=None, gt=0)
    process_start_ticks: int | None = Field(default=None, ge=0)
    listener_verified: bool = False
    cleanup_verified: bool = False
    health_request_count: int = Field(ge=0, le=1)
    readiness_request_count: int = Field(ge=0, le=1)
    health_http_status: int | None = Field(default=None, ge=100, le=599)
    readiness_http_status: int | None = Field(default=None, ge=100, le=599)
    health_response_bytes: int | None = Field(
        default=None, ge=0, le=MAX_DIAGNOSTIC_RESPONSE_BYTES
    )
    readiness_response_bytes: int | None = Field(
        default=None, ge=0, le=MAX_DIAGNOSTIC_RESPONSE_BYTES
    )
    readiness_status: DependencyStatus | None = None
    checks: tuple[ReadinessCheckDiagnostic, ...] = ()
    stop_reasons: tuple[str, ...] = ()

    @model_validator(mode="after")
    def execution_is_consistent(self) -> DiagnosticExecution:
        if self.started_at.tzinfo is None or self.ended_at.tzinfo is None:
            raise ValueError("diagnostic timestamps must include a timezone")
        if self.ended_at < self.started_at:
            raise ValueError("diagnostic cannot end before it starts")
        names = [item.name for item in self.checks]
        if len(names) != len(set(names)) or not set(names).issubset(EXPECTED_CHECKS):
            raise ValueError("diagnostic checks must be unique and allowlisted")
        for reason in self.stop_reasons:
            if len(reason) > 500 or redact_sensitive_text(reason) != reason:
                raise ValueError("diagnostic stop reason is not bounded and redacted")
        return self


class ReadinessDiagnosticEvidence(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    diagnostic_id: str = Field(pattern=OBSERVATION_ID_PATTERN)
    procedure_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    approval_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    status: DiagnosticStatus
    execution: DiagnosticExecution

    @model_validator(mode="after")
    def evidence_is_consistent(self) -> ReadinessDiagnosticEvidence:
        if self.procedure_sha256 != PROCEDURE_SHA256:
            raise ValueError("evidence does not bind the exact procedure")
        execution = self.execution
        completed = (
            execution.pid is not None
            and execution.process_start_ticks is not None
            and execution.listener_verified
            and execution.cleanup_verified
            and execution.health_request_count == 1
            and execution.readiness_request_count == 1
            and execution.health_http_status == 200
            and execution.readiness_http_status in {200, 503}
            and execution.health_response_bytes is not None
            and execution.readiness_response_bytes is not None
            and execution.readiness_status is not None
            and {item.name for item in execution.checks} == EXPECTED_CHECKS
            and len(execution.checks) == len(EXPECTED_CHECKS)
            and not execution.stop_reasons
        )
        if completed:
            check_statuses = {item.status for item in execution.checks}
            if execution.readiness_http_status == 200 and check_statuses != {
                DependencyStatus.READY
            }:
                raise ValueError("HTTP 200 requires every dependency ready")
            if execution.readiness_http_status == 503 and (
                DependencyStatus.NOT_READY not in check_statuses
            ):
                raise ValueError("HTTP 503 requires a not-ready dependency")
        if (self.status is DiagnosticStatus.COMPLETED) != completed:
            raise ValueError("diagnostic status does not match capture and cleanup")
        return self


class ReadinessDiagnosticEnvelope(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    evidence: ReadinessDiagnosticEvidence

    @model_validator(mode="after")
    def digest_matches(self) -> ReadinessDiagnosticEnvelope:
        if canonical_json_digest(self.evidence) != self.evidence_sha256:
            raise ValueError("readiness diagnostic evidence digest does not match")
        return self


class DiagnosticBackend(Protocol):
    def execute(self) -> DiagnosticExecution: ...


class ReadinessDiagnosticStore:
    """Create-only, digest-validating storage for one diagnostic ID."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def save(self, evidence: ReadinessDiagnosticEvidence) -> Path:
        envelope = ReadinessDiagnosticEnvelope(
            evidence_sha256=canonical_json_digest(evidence), evidence=evidence
        )
        content = envelope.model_dump_json(indent=2) + "\n"
        if len(content.encode()) > MAX_DIAGNOSTIC_FILE_BYTES:
            raise ReadinessDiagnosticError("diagnostic evidence exceeds size limit")
        temporary = self.path.with_name(f".{self.path.name}.{uuid4().hex}.tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with temporary.open("x", encoding="utf-8") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.link(temporary, self.path)
            temporary.unlink()
            directory = os.open(self.path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        except OSError as error:
            with suppress(OSError):
                temporary.unlink(missing_ok=True)
            raise ReadinessDiagnosticError(
                f"could not persist diagnostic evidence: {error}"
            ) from error
        return self.path

    def load(self) -> ReadinessDiagnosticEnvelope:
        try:
            if self.path.is_symlink():
                raise ReadinessDiagnosticError(
                    "diagnostic evidence cannot be a symlink"
                )
            if self.path.stat().st_size > MAX_DIAGNOSTIC_FILE_BYTES:
                raise ReadinessDiagnosticError("diagnostic evidence exceeds size limit")
            return ReadinessDiagnosticEnvelope.model_validate_json(
                self.path.read_text(encoding="utf-8")
            )
        except FileNotFoundError as error:
            raise ReadinessDiagnosticError(
                "diagnostic evidence does not exist"
            ) from error
        except (OSError, ValidationError) as error:
            raise ReadinessDiagnosticError(
                f"invalid diagnostic evidence: {error}"
            ) from error


class ReadinessDiagnosticRunner:
    """Validate one exact D1 approval and persist one backend execution."""

    def __init__(self, project_root: Path, backend: DiagnosticBackend) -> None:
        self.project_root = project_root.resolve()
        self.backend = backend

    def run(self, approval_path: Path) -> ReadinessDiagnosticEnvelope:
        approval, approval_sha256 = self._load_approval(approval_path)
        self._validate_frozen_inputs()
        evidence_path = (
            self.project_root
            / DIAGNOSTIC_ROOT
            / approval.diagnostic_id
            / "evidence.json"
        )
        if evidence_path.exists() or evidence_path.is_symlink():
            raise ReadinessDiagnosticError("diagnostic evidence already exists")
        execution = self.backend.execute()
        self._validate_frozen_inputs()
        evidence = ReadinessDiagnosticEvidence(
            diagnostic_id=approval.diagnostic_id,
            procedure_sha256=PROCEDURE_SHA256,
            approval_sha256=approval_sha256,
            status=(
                DiagnosticStatus.STOPPED
                if execution.stop_reasons
                else DiagnosticStatus.COMPLETED
            ),
            execution=execution,
        )
        store = ReadinessDiagnosticStore(evidence_path)
        store.save(evidence)
        return store.load()

    def _load_approval(self, path: Path) -> tuple[ReadinessDiagnosticApproval, str]:
        try:
            if path.is_symlink():
                raise ReadinessDiagnosticError(
                    "diagnostic approval cannot be a symlink"
                )
            content = path.read_bytes()
            if len(content) > MAX_DIAGNOSTIC_FILE_BYTES:
                raise ReadinessDiagnosticError("diagnostic approval exceeds size limit")
            approval = ReadinessDiagnosticApproval.model_validate_json(content)
            root = self.project_root / DIAGNOSTIC_ROOT
            diagnostic_root = root / approval.diagnostic_id
            expected = diagnostic_root / "approval.json"
            if root.is_symlink() or diagnostic_root.is_symlink():
                raise ReadinessDiagnosticError(
                    "diagnostic contained roots cannot be symlinks"
                )
            if path.absolute() != expected.absolute():
                raise ReadinessDiagnosticError(
                    "diagnostic approval is outside its exact contained root"
                )
            return approval, hashlib.sha256(content).hexdigest()
        except (OSError, ValidationError) as error:
            raise ReadinessDiagnosticError(
                f"invalid diagnostic approval: {error}"
            ) from error

    def _validate_frozen_inputs(self) -> None:
        expected = {
            PROCEDURE_PATH.as_posix(): PROCEDURE_SHA256,
            **PRESERVED_FILE_SHA256,
        }
        for relative, digest in expected.items():
            path = self.project_root / relative
            try:
                if (
                    path.is_symlink()
                    or hashlib.sha256(path.read_bytes()).hexdigest() != digest
                ):
                    raise ReadinessDiagnosticError(
                        f"frozen diagnostic input changed: {relative}"
                    )
            except OSError as error:
                raise ReadinessDiagnosticError(
                    f"could not read frozen diagnostic input: {relative}"
                ) from error


def redacted_checks(
    response: ApiReadinessResponse,
) -> tuple[ReadinessCheckDiagnostic, ...]:
    """Convert the API response to bounded persistable diagnostic checks."""

    return tuple(
        ReadinessCheckDiagnostic(
            name=item.name,
            status=item.status,
            checked_at=item.checked_at.astimezone(UTC),
            message=redact_sensitive_text(item.message)[:500],
        )
        for item in response.checks
    )
