"""Offline tests for approval-gated M17 readiness diagnostic evidence."""

import hashlib
import os
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

import kri.readiness_diagnostic as diagnostic
from kri.contracts import ApiReadinessResponse, DependencyCheck, DependencyStatus
from kri.readiness_diagnostic import (
    APPROVAL_SCOPE,
    DIAGNOSTIC_ROOT,
    EXPECTED_CHECKS,
    MAX_DIAGNOSTIC_FILE_BYTES,
    PRESERVED_FILE_SHA256,
    PROCEDURE_PATH,
    PROCEDURE_SHA256,
    DiagnosticExecution,
    DiagnosticStatus,
    ReadinessCheckDiagnostic,
    ReadinessDiagnosticApproval,
    ReadinessDiagnosticEnvelope,
    ReadinessDiagnosticError,
    ReadinessDiagnosticEvidence,
    ReadinessDiagnosticRunner,
    ReadinessDiagnosticStore,
    SanitizedDiagnosticConfiguration,
    redacted_checks,
)

NOW = datetime(2026, 11, 24, 12, 0, tzinfo=UTC)
ROOT = Path(__file__).resolve().parents[1]


def configuration() -> SanitizedDiagnosticConfiguration:
    return SanitizedDiagnosticConfiguration(
        k8s_context="kind-kube-optimizer",
        k8s_namespace="payments",
        workload_image="kri-workload:local",
        prometheus_url="http://localhost:9090/",
        qdrant_url="http://localhost:6333/",
        qdrant_collection="kubernetes_knowledge",
        ollama_url="http://localhost:11434/",
        ollama_model="qwen3:4b",
    )


def checks(
    *, failed: str | None = "prometheus"
) -> tuple[ReadinessCheckDiagnostic, ...]:
    return tuple(
        ReadinessCheckDiagnostic(
            name=name,
            status=(
                DependencyStatus.NOT_READY if name == failed else DependencyStatus.READY
            ),
            checked_at=NOW,
            message="connection refused" if name == failed else "dependency is ready",
        )
        for name in sorted(EXPECTED_CHECKS)
    )


def execution(*, failed: str | None = "prometheus") -> DiagnosticExecution:
    return DiagnosticExecution(
        started_at=NOW,
        ended_at=NOW + timedelta(seconds=1),
        configuration=configuration(),
        pid=123,
        process_start_ticks=456,
        listener_verified=True,
        cleanup_verified=True,
        health_request_count=1,
        readiness_request_count=1,
        health_http_status=200,
        readiness_http_status=503 if failed else 200,
        health_response_bytes=55,
        readiness_response_bytes=900,
        readiness_status=(
            DependencyStatus.NOT_READY if failed else DependencyStatus.READY
        ),
        checks=checks(failed=failed),
    )


def approval(
    diagnostic_id: str = "m17-readiness-diagnostic-test",
) -> ReadinessDiagnosticApproval:
    return ReadinessDiagnosticApproval(
        approval_id=f"{diagnostic_id}-approval",
        diagnostic_id=diagnostic_id,
        procedure_sha256=PROCEDURE_SHA256,
        approver="offline-test",
        approved_at=NOW,
        scope=APPROVAL_SCOPE,
    )


def save_approval(root: Path, value: ReadinessDiagnosticApproval) -> Path:
    path = root / DIAGNOSTIC_ROOT / value.diagnostic_id / "approval.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return path


@pytest.fixture
def project(tmp_path: Path) -> Path:
    for relative in (PROCEDURE_PATH, *map(Path, PRESERVED_FILE_SHA256)):
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / relative, target)
    return tmp_path


class Backend:
    def __init__(self, value: DiagnosticExecution | None = None) -> None:
        self.value = value or execution()
        self.calls = 0

    def execute(self) -> DiagnosticExecution:
        self.calls += 1
        return self.value


@pytest.mark.parametrize("failed", [None, "prometheus"])
def test_runner_persists_completed_200_or_503_diagnostic(
    project: Path, failed: str | None
) -> None:
    backend = Backend(execution(failed=failed))
    path = save_approval(project, approval(f"diagnostic-{failed or 'ready'}"))
    envelope = ReadinessDiagnosticRunner(project, backend).run(path)

    assert envelope.evidence.status is DiagnosticStatus.COMPLETED
    assert backend.calls == 1
    assert (
        envelope.evidence.approval_sha256
        == hashlib.sha256(path.read_bytes()).hexdigest()
    )
    assert (
        ReadinessDiagnosticStore(
            project
            / DIAGNOSTIC_ROOT
            / envelope.evidence.diagnostic_id
            / "evidence.json"
        ).load()
        == envelope
    )


def test_runner_persists_fail_closed_partial_execution(project: Path) -> None:
    stopped = DiagnosticExecution(
        started_at=NOW,
        ended_at=NOW,
        configuration=configuration(),
        cleanup_verified=True,
        health_request_count=1,
        readiness_request_count=0,
        health_http_status=503,
        stop_reasons=("RuntimeError: health unavailable",),
    )
    path = save_approval(project, approval())
    envelope = ReadinessDiagnosticRunner(project, Backend(stopped)).run(path)

    assert envelope.evidence.status is DiagnosticStatus.STOPPED
    assert envelope.evidence.execution.readiness_request_count == 0


def test_approval_configuration_check_and_execution_validation() -> None:
    with pytest.raises(ValidationError, match="exact diagnostic procedure"):
        approval().model_copy(update={"procedure_sha256": "0" * 64}).model_validate(
            {**approval().model_dump(), "procedure_sha256": "0" * 64}
        )
    with pytest.raises(ValidationError, match="timezone"):
        ReadinessDiagnosticApproval.model_validate(
            {**approval().model_dump(), "approved_at": NOW.replace(tzinfo=None)}
        )
    with pytest.raises(ValidationError, match="scope differs"):
        ReadinessDiagnosticApproval.model_validate(
            {**approval().model_dump(), "scope": "expanded"}
        )
    with pytest.raises(ValidationError, match="contains credentials"):
        SanitizedDiagnosticConfiguration.model_validate(
            {**configuration().model_dump(), "qdrant_url": "http://user:secret@host"}
        )
    with pytest.raises(ValidationError, match="timestamp"):
        ReadinessCheckDiagnostic(
            name="qdrant",
            status=DependencyStatus.READY,
            checked_at=NOW.replace(tzinfo=None),
            message="ready",
        )
    with pytest.raises(ValidationError, match="contains a credential"):
        ReadinessCheckDiagnostic(
            name="qdrant",
            status=DependencyStatus.NOT_READY,
            checked_at=NOW,
            message="token=do-not-store",
        )

    base = DiagnosticExecution(
        started_at=NOW,
        ended_at=NOW,
        configuration=configuration(),
        health_request_count=0,
        readiness_request_count=0,
        stop_reasons=("stopped",),
    )
    for update, message in (
        ({"started_at": NOW.replace(tzinfo=None)}, "timezone"),
        ({"ended_at": NOW - timedelta(seconds=1)}, "before"),
        ({"checks": (checks()[0], checks()[0])}, "unique"),
        (
            {"stop_reasons": ("authorization: Bearer do-not-store",)},
            "bounded and redacted",
        ),
    ):
        with pytest.raises(ValidationError, match=message):
            DiagnosticExecution.model_validate({**base.model_dump(), **update})


def test_evidence_and_envelope_reject_inconsistent_results() -> None:
    base = ReadinessDiagnosticEvidence(
        diagnostic_id="diagnostic-base",
        procedure_sha256=PROCEDURE_SHA256,
        approval_sha256="a" * 64,
        status=DiagnosticStatus.COMPLETED,
        execution=execution(),
    )
    with pytest.raises(ValidationError, match="exact procedure"):
        ReadinessDiagnosticEvidence.model_validate(
            {**base.model_dump(), "procedure_sha256": "0" * 64}
        )
    with pytest.raises(ValidationError, match="status does not match"):
        ReadinessDiagnosticEvidence.model_validate(
            {**base.model_dump(), "status": DiagnosticStatus.STOPPED}
        )
    with pytest.raises(ValidationError, match="HTTP 200"):
        ReadinessDiagnosticEvidence.model_validate(
            {
                **base.model_dump(),
                "execution": execution().model_copy(
                    update={"readiness_http_status": 200}
                ),
            }
        )
    with pytest.raises(ValidationError, match="HTTP 503"):
        ReadinessDiagnosticEvidence.model_validate(
            {
                **base.model_dump(),
                "execution": execution(failed=None).model_copy(
                    update={"readiness_http_status": 503}
                ),
            }
        )
    with pytest.raises(ValidationError, match="digest"):
        ReadinessDiagnosticEnvelope(evidence_sha256="0" * 64, evidence=base)


def test_store_rejects_duplicate_missing_symlink_invalid_and_oversize(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    evidence = ReadinessDiagnosticEvidence(
        diagnostic_id="diagnostic-store",
        procedure_sha256=PROCEDURE_SHA256,
        approval_sha256="a" * 64,
        status=DiagnosticStatus.COMPLETED,
        execution=execution(),
    )
    path = tmp_path / "evidence.json"
    store = ReadinessDiagnosticStore(path)
    with pytest.raises(ReadinessDiagnosticError, match="does not exist"):
        store.load()
    store.save(evidence)
    with pytest.raises(ReadinessDiagnosticError, match="persist"):
        store.save(evidence)
    path.unlink()
    target = tmp_path / "target"
    target.write_text("{}", encoding="utf-8")
    path.symlink_to(target)
    with pytest.raises(ReadinessDiagnosticError, match="symlink"):
        store.load()
    path.unlink()
    path.write_text("{}", encoding="utf-8")
    with pytest.raises(ReadinessDiagnosticError, match="invalid"):
        store.load()
    path.write_bytes(b"x" * (MAX_DIAGNOSTIC_FILE_BYTES + 1))
    with pytest.raises(ReadinessDiagnosticError, match="size limit"):
        store.load()

    monkeypatch.setattr(diagnostic, "MAX_DIAGNOSTIC_FILE_BYTES", 1)
    with pytest.raises(ReadinessDiagnosticError, match="size limit"):
        ReadinessDiagnosticStore(tmp_path / "large.json").save(evidence)


def test_runner_rejects_bad_approval_frozen_input_and_existing_evidence(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend = Backend()
    runner = ReadinessDiagnosticRunner(project, backend)
    path = save_approval(project, approval())
    outside = project / "outside.json"
    shutil.copy2(path, outside)
    with pytest.raises(ReadinessDiagnosticError, match="contained root"):
        runner.run(outside)
    link = path.with_name("link.json")
    link.symlink_to(path)
    with pytest.raises(ReadinessDiagnosticError, match="symlink"):
        runner.run(link)
    path.write_text("{}", encoding="utf-8")
    with pytest.raises(ReadinessDiagnosticError, match="invalid diagnostic approval"):
        runner.run(path)

    path = save_approval(project, approval("diagnostic-oversize"))
    monkeypatch.setattr(diagnostic, "MAX_DIAGNOSTIC_FILE_BYTES", 1)
    with pytest.raises(ReadinessDiagnosticError, match="approval exceeds"):
        runner.run(path)
    monkeypatch.setattr(
        diagnostic, "MAX_DIAGNOSTIC_FILE_BYTES", MAX_DIAGNOSTIC_FILE_BYTES
    )

    path = save_approval(project, approval("diagnostic-drift"))
    (project / PROCEDURE_PATH).write_text("changed", encoding="utf-8")
    with pytest.raises(ReadinessDiagnosticError, match="frozen diagnostic input"):
        runner.run(path)
    shutil.copy2(ROOT / PROCEDURE_PATH, project / PROCEDURE_PATH)

    preserved = project / next(iter(PRESERVED_FILE_SHA256))
    preserved.unlink()
    missing_path = save_approval(project, approval("diagnostic-missing"))
    with pytest.raises(ReadinessDiagnosticError, match="could not read frozen"):
        runner.run(missing_path)
    source = ROOT / next(iter(PRESERVED_FILE_SHA256))
    shutil.copy2(source, preserved)

    procedure_target = project / "procedure-target.md"
    procedure_target.write_bytes((project / PROCEDURE_PATH).read_bytes())
    (project / PROCEDURE_PATH).unlink()
    (project / PROCEDURE_PATH).symlink_to(procedure_target)
    symlink_path = save_approval(project, approval("diagnostic-symlink-input"))
    with pytest.raises(ReadinessDiagnosticError, match="frozen diagnostic input"):
        runner.run(symlink_path)
    (project / PROCEDURE_PATH).unlink()
    shutil.copy2(ROOT / PROCEDURE_PATH, project / PROCEDURE_PATH)

    existing = project / DIAGNOSTIC_ROOT / "diagnostic-existing"
    existing.mkdir(parents=True)
    existing_path = save_approval(project, approval("diagnostic-existing"))
    (existing / "evidence.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ReadinessDiagnosticError, match="already exists"):
        runner.run(existing_path)
    assert backend.calls == 0


def test_runner_rejects_symlinked_contained_root_and_post_backend_drift(
    project: Path,
) -> None:
    value = approval("diagnostic-linked-root")
    outside = project / "linked-outside"
    outside.mkdir()
    outside_approval = outside / "approval.json"
    outside_approval.write_text(value.model_dump_json(), encoding="utf-8")
    linked_root = project / DIAGNOSTIC_ROOT / value.diagnostic_id
    linked_root.parent.mkdir(parents=True)
    linked_root.symlink_to(outside, target_is_directory=True)
    with pytest.raises(ReadinessDiagnosticError, match="roots cannot be symlinks"):
        ReadinessDiagnosticRunner(project, Backend()).run(linked_root / "approval.json")

    drift_value = approval("diagnostic-backend-drift")
    drift_path = save_approval(project, drift_value)

    class DriftingBackend:
        def execute(self) -> DiagnosticExecution:
            (project / PROCEDURE_PATH).write_text("drift", encoding="utf-8")
            return execution()

    with pytest.raises(ReadinessDiagnosticError, match="frozen diagnostic input"):
        ReadinessDiagnosticRunner(project, DriftingBackend()).run(drift_path)


def test_redacted_checks_removes_credentials_and_preserves_all_names() -> None:
    response = ApiReadinessResponse(
        status=DependencyStatus.NOT_READY,
        checks=tuple(
            DependencyCheck(
                name=name,
                status=(
                    DependencyStatus.NOT_READY
                    if name == "qdrant"
                    else DependencyStatus.READY
                ),
                checked_at=NOW,
                message=(
                    "authorization: Bearer do-not-store"
                    if name == "qdrant"
                    else "dependency is ready"
                ),
            )
            for name in sorted(EXPECTED_CHECKS)
        ),
    )
    result = redacted_checks(response)

    assert {item.name for item in result} == EXPECTED_CHECKS
    assert "do-not-store" not in str(result)
    assert "[REDACTED]" in str(result)


def test_store_wraps_os_error(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    evidence = ReadinessDiagnosticEvidence(
        diagnostic_id="diagnostic-os-error",
        procedure_sha256=PROCEDURE_SHA256,
        approval_sha256="a" * 64,
        status=DiagnosticStatus.COMPLETED,
        execution=execution(),
    )
    monkeypatch.setattr(os, "link", lambda *_: (_ for _ in ()).throw(OSError("disk")))
    with pytest.raises(ReadinessDiagnosticError, match="disk"):
        ReadinessDiagnosticStore(tmp_path / "evidence.json").save(evidence)
