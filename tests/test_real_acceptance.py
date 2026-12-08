"""Offline tests for the approval-gated M17 real-service runner."""

import hashlib
import json
import shutil
from datetime import UTC, datetime, timedelta
from email.message import Message
from io import BytesIO
from pathlib import Path
from typing import Any, cast
from urllib.error import HTTPError

import pytest
from pydantic import ValidationError

import kri.real_acceptance as real
from kri.acceptance import AcceptanceReportStore, acceptance_report_digest
from kri.contracts import (
    AcceptanceCheckEvidence,
    AcceptanceCheckResult,
    AcceptanceReportEnvelope,
    VerificationStatus,
)
from kri.real_acceptance import (
    ACTION_DIAGNOSTICS_KEY,
    ACTION_SEQUENCE,
    CONTAINED_ROOT,
    D1_EVIDENCE_PATH,
    FROZEN_FILE_SHA256,
    G1_APPROVAL_SCOPE,
    PLAN_ID,
    PLAN_PATH,
    PLAN_SHA256,
    Q1_V3_EVIDENCE_PATH,
    REAL_RUNNER_PATH,
    REQUIRED_CHECKS,
    STOP_DIAGNOSTIC_POLICY_VERSION,
    V1_PRESERVED_FILE_SHA256,
    GateAction,
    GateActionDiagnostic,
    GateActionOutcome,
    GateActionResult,
    GateExecution,
    GateStatus,
    P1StartupRecord,
    P1StartupStore,
    P1Status,
    PlanGateBackend,
    RealAcceptanceApproval,
    RealAcceptanceError,
    RealAcceptanceEvidenceStore,
    RealAcceptanceGate,
    RealAcceptanceGateEnvelope,
    RealAcceptanceGateEvidence,
    RealAcceptanceRunner,
    approval_digest,
)

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 11, 19, 12, 0, tzinfo=UTC)


class Clock:
    def __init__(self) -> None:
        self.calls = 0

    def __call__(self) -> datetime:
        value = NOW + timedelta(seconds=self.calls)
        self.calls += 1
        return value


class CompleteTransport:
    def __init__(self) -> None:
        self.actions: list[tuple[RealAcceptanceGate, GateAction]] = []

    def perform(
        self,
        gate: RealAcceptanceGate,
        action: GateAction,
        prior: RealAcceptanceGateEvidence | None,
    ) -> GateActionResult:
        self.actions.append((gate, action))
        if gate is RealAcceptanceGate.G1:
            assert prior is None
        else:
            assert prior is not None
        checks: dict[str, bool] = {}
        if action is ACTION_SEQUENCE[gate][-1]:
            checks = {
                name: True
                for name in REQUIRED_CHECKS[gate]
                if name != "frozen_evidence_valid"
            }
        return GateActionResult(
            checks=checks,
            observations={
                "action": action.value,
                "nested": [
                    "token=do-not-store",
                    {"password": "safe label", "ready": True},
                ],
            },
        )


class ErrorBackend:
    def execute(
        self,
        gate: RealAcceptanceGate,
        prior: RealAcceptanceGateEvidence | None,
    ) -> GateExecution:
        del gate, prior
        raise RuntimeError("authorization: Bearer do-not-store")


class IncompleteBackend:
    def execute(
        self,
        gate: RealAcceptanceGate,
        prior: RealAcceptanceGateEvidence | None,
    ) -> GateExecution:
        del prior
        return GateExecution(
            actions=(ACTION_SEQUENCE[gate][0], ACTION_SEQUENCE[gate][0]),
            checks={"unexpected": True},
            observations={},
        )


@pytest.fixture
def project(tmp_path: Path) -> Path:
    for relative in (
        PLAN_PATH,
        *map(Path, FROZEN_FILE_SHA256),
        *map(Path, V1_PRESERVED_FILE_SHA256),
        Q1_V3_EVIDENCE_PATH,
        D1_EVIDENCE_PATH,
        REAL_RUNNER_PATH,
    ):
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / relative, target)
    compatibility = Path("evaluation/m17-backend-compatibility-v1-1.json")
    (tmp_path / compatibility).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / compatibility, tmp_path / compatibility)
    shutil.copytree(
        ROOT / ".kri-state/acceptance",
        tmp_path / ".kri-state/acceptance",
    )
    return tmp_path


def approval(
    gate: RealAcceptanceGate,
    *,
    prior: str | None = None,
    g1: str | None = None,
    report_id: str | None = None,
) -> RealAcceptanceApproval:
    return RealAcceptanceApproval(
        approval_id=f"approval-{gate.value}",
        gate=gate,
        plan_id=PLAN_ID,
        plan_sha256=PLAN_SHA256,
        prior_evidence_sha256=prior,
        g1_evidence_sha256=g1,
        approver="offline-reviewer",
        approved_at=NOW,
        report_id=report_id,
        scope=G1_APPROVAL_SCOPE if gate is RealAcceptanceGate.G1 else None,
    )


def save_approval(root: Path, value: RealAcceptanceApproval) -> Path:
    path = root / CONTAINED_ROOT / "approvals" / f"{value.gate.value}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return path


def run_gate(
    runner: RealAcceptanceRunner,
    root: Path,
    gate: RealAcceptanceGate,
    prior: str | None = None,
    report_id: str | None = None,
) -> RealAcceptanceGateEnvelope:
    g1 = None
    if gate is RealAcceptanceGate.G3:
        g1 = (
            RealAcceptanceEvidenceStore(root / CONTAINED_ROOT / "evidence")
            .load(RealAcceptanceGate.G1)
            .evidence_sha256
        )
    return runner.run(
        save_approval(
            root,
            approval(gate, prior=prior, g1=g1, report_id=report_id),
        )
    )


def test_three_gates_chain_exact_evidence_and_create_accepted_report(
    project: Path,
) -> None:
    transport = CompleteTransport()
    runner = RealAcceptanceRunner(project, PlanGateBackend(transport), clock=Clock())

    g1 = run_gate(runner, project, RealAcceptanceGate.G1)
    g2 = run_gate(runner, project, RealAcceptanceGate.G2, prior=g1.evidence_sha256)
    g3 = run_gate(
        runner,
        project,
        RealAcceptanceGate.G3,
        prior=g2.evidence_sha256,
        report_id="m17-real-accepted-v1",
    )

    assert [value.evidence.status for value in (g1, g2, g3)] == [
        GateStatus.PASSED,
        GateStatus.PASSED,
        GateStatus.PASSED,
    ]
    assert transport.actions == [
        (gate, action)
        for gate in RealAcceptanceGate
        for action in ACTION_SEQUENCE[gate]
    ]
    assert g1.evidence.observations["ollama_model"] == {
        "action": "ollama_model",
        "nested": [
            "token=[REDACTED]",
            {"password": "[REDACTED]", "ready": True},
        ],
    }
    report = AcceptanceReportStore(project / CONTAINED_ROOT / "reports").load(
        "m17-real-accepted-v1"
    )
    assert report.decision.value == "accepted"
    assert report.cleanup_status is VerificationStatus.VERIFIED
    assert (
        next(
            item for item in report.checks if item.check_id == "real_service_suite"
        ).result.value
        == "passed"
    )


def test_backend_failure_is_redacted_persisted_stop(project: Path) -> None:
    runner = RealAcceptanceRunner(project, ErrorBackend(), clock=Clock())
    result = run_gate(runner, project, RealAcceptanceGate.G1)

    assert result.evidence.status is GateStatus.STOPPED
    assert result.evidence.actions == ()
    assert "do-not-store" not in result.evidence.stop_reasons[0]
    assert "[REDACTED]" in result.evidence.stop_reasons[0]
    with pytest.raises(RealAcceptanceError, match="could not persist"):
        run_gate(runner, project, RealAcceptanceGate.G1)


def test_action_failure_preserves_bounded_redacted_completed_prefix(
    project: Path,
) -> None:
    class ReadinessFailureTransport:
        def perform(
            self,
            gate: RealAcceptanceGate,
            action: GateAction,
            prior: RealAcceptanceGateEvidence | None,
        ) -> GateActionResult:
            assert gate is RealAcceptanceGate.G1
            assert prior is None
            if action is GateAction.API_READINESS:
                raise HTTPError(
                    "http://127.0.0.1:8000/readyz",
                    503,
                    "authorization: Bearer do-not-store " + ("x" * 800),
                    Message(),
                    BytesIO(b'{"secret":"response-body-must-not-be-stored"}'),
                )
            return GateActionResult(
                observations={
                    "action": action.value,
                    "authorization": "Bearer do-not-store",
                }
            )

    result = run_gate(
        RealAcceptanceRunner(
            project,
            PlanGateBackend(ReadinessFailureTransport()),
            clock=Clock(),
        ),
        project,
        RealAcceptanceGate.G1,
    )

    evidence = result.evidence
    assert evidence.status is GateStatus.STOPPED
    assert evidence.actions == (
        GateAction.FROZEN_EVIDENCE,
        GateAction.API_HEALTH,
    )
    assert evidence.checks["frozen_evidence_valid"] is True
    assert all(
        passed is False
        for name, passed in evidence.checks.items()
        if name != "frozen_evidence_valid"
    )
    diagnostics = evidence.observations[ACTION_DIAGNOSTICS_KEY]
    assert isinstance(diagnostics, dict)
    assert diagnostics["policy_version"] == STOP_DIAGNOSTIC_POLICY_VERSION
    records = diagnostics["records"]
    assert isinstance(records, list)
    typed_records = [cast(dict[str, Any], item) for item in records]
    assert [item["action"] for item in typed_records] == [
        GateAction.FROZEN_EVIDENCE.value,
        GateAction.API_HEALTH.value,
        GateAction.API_READINESS.value,
    ]
    assert [item["outcome"] for item in typed_records] == [
        GateActionOutcome.COMPLETED.value,
        GateActionOutcome.COMPLETED.value,
        GateActionOutcome.FAILED.value,
    ]
    failed = typed_records[-1]
    assert failed["http_status"] == 503
    assert failed["error_type"] == "HTTPError"
    assert len(failed["message"]) == real.MAX_ACTION_DIAGNOSTIC_MESSAGE_CHARS
    serialized = json.dumps(result.model_dump(mode="json"))
    assert "do-not-store" not in serialized
    assert "response-body-must-not-be-stored" not in serialized
    assert "[REDACTED]" in serialized
    assert "approved action evidence is incomplete" in evidence.stop_reasons
    assert "HTTPError:" in evidence.stop_reasons[0]


def test_action_diagnostic_contract_rejects_inconsistent_outcomes() -> None:
    with pytest.raises(ValidationError, match="require a bounded error"):
        GateActionDiagnostic(
            action=GateAction.API_READINESS,
            outcome=GateActionOutcome.FAILED,
        )
    with pytest.raises(ValidationError, match="cannot have HTTP failure status"):
        GateActionDiagnostic(
            action=GateAction.API_HEALTH,
            outcome=GateActionOutcome.COMPLETED,
            http_status=200,
        )

    class NonHttpError(RuntimeError):
        code = "503"

    diagnostic = real._failed_action_diagnostic(
        GateAction.API_HEALTH, NonHttpError("plain failure")
    )
    assert diagnostic.http_status is None
    assert diagnostic.message == "plain failure"


def test_incomplete_or_duplicate_backend_evidence_stops(project: Path) -> None:
    result = run_gate(
        RealAcceptanceRunner(project, IncompleteBackend(), clock=Clock()),
        project,
        RealAcceptanceGate.G1,
    )

    assert result.evidence.status is GateStatus.STOPPED
    assert set(result.evidence.stop_reasons) == {
        "duplicate action recorded",
        "approved action evidence is incomplete",
        "mandatory check set is incomplete or expanded",
    }


def test_action_outside_gate_allowlist_and_failed_check_stop(project: Path) -> None:
    class WrongActionBackend:
        def execute(
            self,
            gate: RealAcceptanceGate,
            prior: RealAcceptanceGateEvidence | None,
        ) -> GateExecution:
            del gate, prior
            checks = {
                name: name != "workload_ready"
                for name in REQUIRED_CHECKS[RealAcceptanceGate.G1]
                if name != "frozen_evidence_valid"
            }
            return GateExecution(
                actions=(*ACTION_SEQUENCE[RealAcceptanceGate.G1], GateAction.API_START),
                checks=checks,
                observations={},
            )

    result = run_gate(
        RealAcceptanceRunner(project, WrongActionBackend(), clock=Clock()),
        project,
        RealAcceptanceGate.G1,
    )
    assert "action outside approved allowlist" in result.evidence.stop_reasons
    assert "mandatory check failed: workload_ready" in result.evidence.stop_reasons


def test_reordered_backend_actions_stop(project: Path) -> None:
    class ReorderedBackend:
        def execute(
            self,
            gate: RealAcceptanceGate,
            prior: RealAcceptanceGateEvidence | None,
        ) -> GateExecution:
            del prior
            return GateExecution(
                actions=tuple(reversed(ACTION_SEQUENCE[gate])),
                checks={
                    name: True
                    for name in REQUIRED_CHECKS[gate]
                    if name != "frozen_evidence_valid"
                },
                observations={},
            )

    result = run_gate(
        RealAcceptanceRunner(project, ReorderedBackend(), clock=Clock()),
        project,
        RealAcceptanceGate.G1,
    )
    assert result.evidence.status is GateStatus.STOPPED
    assert result.evidence.stop_reasons == ("approved action order differs",)


def test_prior_gate_digest_mismatch_stops_before_backend(project: Path) -> None:
    transport = CompleteTransport()
    runner = RealAcceptanceRunner(project, PlanGateBackend(transport), clock=Clock())
    run_gate(runner, project, RealAcceptanceGate.G1)
    result = run_gate(
        runner,
        project,
        RealAcceptanceGate.G2,
        prior="0" * 64,
    )

    assert result.evidence.status is GateStatus.STOPPED
    assert "exact prior evidence" in result.evidence.stop_reasons[0]
    assert all(gate is RealAcceptanceGate.G1 for gate, _ in transport.actions)


def test_stopped_prior_gate_cannot_authorize_next_gate(project: Path) -> None:
    runner = RealAcceptanceRunner(project, ErrorBackend(), clock=Clock())
    g1 = run_gate(runner, project, RealAcceptanceGate.G1)
    g2 = run_gate(
        runner,
        project,
        RealAcceptanceGate.G2,
        prior=g1.evidence_sha256,
    )
    assert g2.evidence.status is GateStatus.STOPPED
    assert "prior gate did not pass" in g2.evidence.stop_reasons[0]


def test_frozen_digest_mismatch_stops_before_backend(project: Path) -> None:
    target = project / next(iter(FROZEN_FILE_SHA256))
    target.write_text("changed", encoding="utf-8")
    transport = CompleteTransport()
    result = run_gate(
        RealAcceptanceRunner(project, PlanGateBackend(transport), clock=Clock()),
        project,
        RealAcceptanceGate.G1,
    )

    assert result.evidence.status is GateStatus.STOPPED
    assert "frozen artifact digest changed" in result.evidence.stop_reasons[0]
    assert transport.actions == []


def test_preserved_v1_failure_drift_stops_before_backend(project: Path) -> None:
    target = project / next(iter(V1_PRESERVED_FILE_SHA256))
    target.write_text("changed", encoding="utf-8")
    transport = CompleteTransport()
    result = run_gate(
        RealAcceptanceRunner(project, PlanGateBackend(transport), clock=Clock()),
        project,
        RealAcceptanceGate.G1,
    )

    assert result.evidence.status is GateStatus.STOPPED
    assert "preserved historical evidence changed" in result.evidence.stop_reasons[0]
    assert transport.actions == []


@pytest.mark.parametrize(
    "updates",
    [
        {"plan_id": "other"},
        {"plan_sha256": "0" * 64},
        {"approved_at": datetime(2026, 11, 19)},
        {"prior_evidence_sha256": "0" * 64},
        {"report_id": "unexpected"},
        {"scope": "broader than P1"},
    ],
)
def test_g1_approval_rejects_wrong_binding(updates: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        approval(RealAcceptanceGate.G1).model_copy(update=updates).model_validate(
            {
                **approval(RealAcceptanceGate.G1).model_dump(),
                **updates,
            }
        )


def test_later_approval_requires_prior_and_g3_report() -> None:
    with pytest.raises(ValidationError, match="bind prior"):
        approval(RealAcceptanceGate.G2)
    with pytest.raises(ValidationError, match="safe report"):
        approval(RealAcceptanceGate.G3, prior="0" * 64, g1="1" * 64)
    with pytest.raises(ValidationError, match="only G3"):
        approval(
            RealAcceptanceGate.G2,
            prior="0" * 64,
            g1="1" * 64,
            report_id="not-allowed",
        )
    with pytest.raises(ValidationError, match="distinct G1/G2"):
        approval(
            RealAcceptanceGate.G3,
            prior="0" * 64,
            g1="0" * 64,
            report_id="report-id",
        )
    with pytest.raises(ValidationError, match="safe report"):
        approval(
            RealAcceptanceGate.G3,
            prior="0" * 64,
            g1="1" * 64,
            report_id="INVALID",
        )
    assert len(approval_digest(approval(RealAcceptanceGate.G1))) == 64


def test_g3_requires_passing_exact_g1_evidence(project: Path) -> None:
    passing = RealAcceptanceRunner(
        project, PlanGateBackend(CompleteTransport()), clock=Clock()
    )
    g1 = run_gate(passing, project, RealAcceptanceGate.G1)
    g2 = run_gate(
        passing,
        project,
        RealAcceptanceGate.G2,
        prior=g1.evidence_sha256,
    )
    wrong = approval(
        RealAcceptanceGate.G3,
        prior=g2.evidence_sha256,
        g1="f" * 64,
        report_id="wrong-g1-report",
    )
    result = passing.run(save_approval(project, wrong))
    assert result.evidence.status is GateStatus.STOPPED
    assert "exact G1" in result.evidence.stop_reasons[0]


def test_g3_rejects_stopped_g1_even_with_passing_g2(project: Path) -> None:
    stopped = run_gate(
        RealAcceptanceRunner(project, ErrorBackend(), clock=Clock()),
        project,
        RealAcceptanceGate.G1,
    )
    g2_evidence = RealAcceptanceGateEvidence(
        plan_id=PLAN_ID,
        plan_sha256=PLAN_SHA256,
        gate=RealAcceptanceGate.G2,
        approval_sha256="2" * 64,
        prior_evidence_sha256=stopped.evidence_sha256,
        started_at=NOW,
        ended_at=NOW,
        status=GateStatus.PASSED,
        actions=ACTION_SEQUENCE[RealAcceptanceGate.G2],
        checks={name: True for name in REQUIRED_CHECKS[RealAcceptanceGate.G2]},
        observations={},
    )
    store = RealAcceptanceEvidenceStore(project / CONTAINED_ROOT / "evidence")
    store.save(g2_evidence)
    g2_sha = store.load(RealAcceptanceGate.G2).evidence_sha256
    g3 = approval(
        RealAcceptanceGate.G3,
        prior=g2_sha,
        g1=stopped.evidence_sha256,
        report_id="stopped-g1-report",
    )
    result = RealAcceptanceRunner(project, ErrorBackend(), clock=Clock()).run(
        save_approval(project, g3)
    )
    assert result.evidence.status is GateStatus.STOPPED
    assert "G1 evidence did not pass" in result.evidence.stop_reasons[0]


def test_g3_can_verify_cleanup_after_stopped_g2_but_report_is_not_accepted(
    project: Path,
) -> None:
    passing = RealAcceptanceRunner(
        project, PlanGateBackend(CompleteTransport()), clock=Clock()
    )
    g1 = run_gate(passing, project, RealAcceptanceGate.G1)
    g2 = run_gate(
        RealAcceptanceRunner(project, ErrorBackend(), clock=Clock()),
        project,
        RealAcceptanceGate.G2,
        prior=g1.evidence_sha256,
    )
    assert g2.evidence.status is GateStatus.STOPPED

    g3 = run_gate(
        passing,
        project,
        RealAcceptanceGate.G3,
        prior=g2.evidence_sha256,
        report_id="m17-real-failed-g2-cleanup",
    )
    assert g3.evidence.status is GateStatus.PASSED
    report = AcceptanceReportStore(project / CONTAINED_ROOT / "reports").load(
        "m17-real-failed-g2-cleanup"
    )
    assert report.decision.value == "not_accepted"
    assert report.cleanup_status is VerificationStatus.VERIFIED
    real_suite = next(
        item for item in report.checks if item.check_id == "real_service_suite"
    )
    assert real_suite.result is AcceptanceCheckResult.FAILED


def test_plan_backend_rejects_duplicate_checks() -> None:
    class DuplicateTransport:
        def perform(
            self,
            gate: RealAcceptanceGate,
            action: GateAction,
            prior: RealAcceptanceGateEvidence | None,
        ) -> GateActionResult:
            del gate, action, prior
            return GateActionResult(checks={"same": True})

    with pytest.raises(RealAcceptanceError, match="duplicate check"):
        PlanGateBackend(DuplicateTransport()).execute(RealAcceptanceGate.G1, None)


def test_store_rejects_missing_corrupt_symlink_and_oversize(tmp_path: Path) -> None:
    store = RealAcceptanceEvidenceStore(tmp_path)
    with pytest.raises(RealAcceptanceError, match="missing"):
        store.load(RealAcceptanceGate.G1)

    path = store.path(RealAcceptanceGate.G1)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{}", encoding="utf-8")
    with pytest.raises(RealAcceptanceError, match="invalid"):
        store.load(RealAcceptanceGate.G1)

    path.unlink()
    path.symlink_to(tmp_path / "outside")
    with pytest.raises(RealAcceptanceError, match="symlink"):
        store.load(RealAcceptanceGate.G1)

    path.unlink()
    path.write_bytes(b"x" * (2 * 1024 * 1024 + 1))
    with pytest.raises(RealAcceptanceError, match="size"):
        store.load(RealAcceptanceGate.G1)

    oversized = RealAcceptanceGateEvidence(
        plan_id=PLAN_ID,
        plan_sha256=PLAN_SHA256,
        gate=RealAcceptanceGate.G1,
        approval_sha256="1" * 64,
        started_at=NOW,
        ended_at=NOW,
        status=GateStatus.STOPPED,
        actions=(),
        checks={name: False for name in REQUIRED_CHECKS[RealAcceptanceGate.G1]},
        observations={"large": "x" * (2 * 1024 * 1024)},
        stop_reasons=("stopped",),
    )
    with pytest.raises(RealAcceptanceError, match="size"):
        RealAcceptanceEvidenceStore(tmp_path / "other").save(oversized)


def test_p1_record_is_strict_create_only_and_digest_validated(tmp_path: Path) -> None:
    record = P1StartupRecord(
        plan_id=PLAN_ID,
        plan_sha256=PLAN_SHA256,
        approval_sha256="a" * 64,
        started_at=NOW,
        ended_at=NOW + timedelta(seconds=1),
        command=(".venv/bin/kri-api",),
        working_directory="/project",
        pid=123,
        process_start_ticks=456,
        listener_verified=True,
        cleanup_verified=True,
        status=P1Status.PASSED,
    )
    store = P1StartupStore(tmp_path / "startup/p1.json")
    store.save(record)
    assert store.load().record == record
    with pytest.raises(RealAcceptanceError, match="persist P1"):
        store.save(record)

    value = json.loads(store.path.read_text())
    value["record"]["cleanup_verified"] = False
    store.path.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(RealAcceptanceError, match="invalid P1"):
        store.load()


def test_invalid_p1_record_contracts_fail_closed() -> None:
    base = {
        "plan_id": PLAN_ID,
        "plan_sha256": PLAN_SHA256,
        "approval_sha256": "a" * 64,
        "started_at": NOW,
        "ended_at": NOW,
        "command": (".venv/bin/kri-api",),
        "working_directory": "/project",
        "pid": 123,
        "process_start_ticks": 456,
        "listener_verified": True,
        "cleanup_verified": True,
        "status": P1Status.PASSED,
    }
    for update in (
        {"plan_sha256": "0" * 64},
        {"command": ("uvicorn",)},
        {"ended_at": NOW - timedelta(seconds=1)},
        {"cleanup_verified": False},
        {"stop_reasons": ("unexpected",)},
    ):
        with pytest.raises(ValidationError):
            P1StartupRecord.model_validate({**base, **update})
    with pytest.raises(ValidationError, match="timezone"):
        P1StartupRecord.model_validate({**base, "started_at": datetime(2026, 11, 19)})


def test_p1_store_rejects_digest_missing_symlink_and_oversize(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "p1.json"
    store = P1StartupStore(path)
    with pytest.raises(RealAcceptanceError, match="missing P1"):
        store.load()

    path.symlink_to(tmp_path / "outside")
    with pytest.raises(RealAcceptanceError, match="symlink"):
        store.load()
    path.unlink()
    path.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(real, "MAX_GATE_FILE_BYTES", 1)
    with pytest.raises(RealAcceptanceError, match="size limit"):
        store.load()

    stopped = P1StartupRecord(
        plan_id=PLAN_ID,
        plan_sha256=PLAN_SHA256,
        approval_sha256="a" * 64,
        started_at=NOW,
        ended_at=NOW,
        command=(".venv/bin/kri-api",),
        working_directory="/project",
        listener_verified=False,
        cleanup_verified=True,
        status=P1Status.STOPPED,
        stop_reasons=("startup failed",),
    )
    with pytest.raises(RealAcceptanceError, match="size limit"):
        P1StartupStore(tmp_path / "other/p1.json").save(stopped)


def test_p1_envelope_rejects_wrong_digest() -> None:
    record = P1StartupRecord(
        plan_id=PLAN_ID,
        plan_sha256=PLAN_SHA256,
        approval_sha256="a" * 64,
        started_at=NOW,
        ended_at=NOW,
        command=(".venv/bin/kri-api",),
        working_directory="/project",
        listener_verified=False,
        cleanup_verified=True,
        status=P1Status.STOPPED,
        stop_reasons=("startup failed",),
    )
    with pytest.raises(ValidationError, match="digest"):
        real.P1StartupEnvelope(record_sha256="0" * 64, record=record)


def test_invalid_evidence_contracts_fail_closed() -> None:
    base = RealAcceptanceGateEvidence(
        plan_id=PLAN_ID,
        plan_sha256=PLAN_SHA256,
        gate=RealAcceptanceGate.G1,
        approval_sha256="1" * 64,
        started_at=NOW,
        ended_at=NOW,
        status=GateStatus.STOPPED,
        actions=(),
        checks={name: False for name in REQUIRED_CHECKS[RealAcceptanceGate.G1]},
        observations={},
        stop_reasons=("stopped",),
    )
    invalid_values: list[dict[str, Any]] = [
        {"plan_id": "other"},
        {"started_at": datetime(2026, 11, 19)},
        {"ended_at": NOW - timedelta(seconds=1)},
        {"status": GateStatus.PASSED},
    ]
    for update in invalid_values:
        with pytest.raises(ValidationError):
            RealAcceptanceGateEvidence.model_validate({**base.model_dump(), **update})
    with pytest.raises(ValidationError, match="digest"):
        RealAcceptanceGateEnvelope(evidence_sha256="0" * 64, evidence=base)
    with pytest.raises(ValidationError, match="G1 evidence"):
        RealAcceptanceGateEvidence.model_validate(
            {**base.model_dump(), "prior_evidence_sha256": "1" * 64}
        )
    with pytest.raises(ValidationError, match="G2 evidence"):
        RealAcceptanceGateEvidence.model_validate(
            {**base.model_dump(), "gate": RealAcceptanceGate.G2}
        )
    with pytest.raises(ValidationError, match="G3 evidence"):
        RealAcceptanceGateEvidence.model_validate(
            {**base.model_dump(), "gate": RealAcceptanceGate.G3}
        )


def test_runner_rejects_unsafe_approval_and_naive_clock(
    project: Path, tmp_path: Path
) -> None:
    outside = tmp_path.parent / "outside-approval.json"
    outside.write_text(approval(RealAcceptanceGate.G1).model_dump_json())
    runner = RealAcceptanceRunner(project, ErrorBackend(), clock=Clock())
    with pytest.raises(RealAcceptanceError, match="contained"):
        runner.run(outside)

    linked = project / "linked-approval.json"
    linked.symlink_to(outside)
    with pytest.raises(RealAcceptanceError, match="symlink"):
        runner.run(linked)

    invalid = project / CONTAINED_ROOT / "approvals/g1.json"
    invalid.parent.mkdir(parents=True, exist_ok=True)
    invalid.write_text("{}")
    with pytest.raises(RealAcceptanceError, match="invalid approval"):
        runner.run(invalid)

    invalid.unlink()
    huge = project / CONTAINED_ROOT / "approvals/g1.json"
    huge.write_bytes(b"x" * (2 * 1024 * 1024 + 1))
    with pytest.raises(RealAcceptanceError, match="size"):
        runner.run(huge)

    naive = RealAcceptanceRunner(
        project,
        ErrorBackend(),
        clock=lambda: datetime(2026, 11, 19),
    )
    with pytest.raises(RealAcceptanceError, match="naive"):
        naive.run(save_approval(project, approval(RealAcceptanceGate.G1)))


def test_runner_rejects_approval_filename_that_differs_from_gate(project: Path) -> None:
    path = project / CONTAINED_ROOT / "approvals/not-g1.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(approval(RealAcceptanceGate.G1).model_dump_json())
    with pytest.raises(RealAcceptanceError, match="filename"):
        RealAcceptanceRunner(project, ErrorBackend()).run(path)


def test_file_and_offline_evidence_integrity_stops(project: Path) -> None:
    evidence = next(
        (project / ".kri-state/acceptance/evidence/m17-offline-20261119-02").glob(
            "*.json"
        )
    )
    evidence.write_text("{}")
    result = run_gate(
        RealAcceptanceRunner(project, ErrorBackend(), clock=Clock()),
        project,
        RealAcceptanceGate.G1,
    )
    assert result.evidence.status is GateStatus.STOPPED
    assert "offline evidence digest changed" in result.evidence.stop_reasons[0]


def test_dependency_evidence_drift_and_invalid_content_stop(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner = RealAcceptanceRunner(project, ErrorBackend(), clock=Clock())
    q1_path = project / Q1_V3_EVIDENCE_PATH
    q1_path.write_text("changed", encoding="utf-8")
    with pytest.raises(RealAcceptanceError, match="file changed"):
        runner._validate_dependency_evidence()

    q1_path.write_text('{"evidence_sha256":"bad","evidence":{}}')
    monkeypatch.setattr(
        real,
        "Q1_V3_EVIDENCE_FILE_SHA256",
        hashlib.sha256(q1_path.read_bytes()).hexdigest(),
    )
    with pytest.raises(RealAcceptanceError, match="evidence is invalid"):
        runner._validate_dependency_evidence()

    q1_path.write_text("not-json", encoding="utf-8")
    monkeypatch.setattr(
        real,
        "Q1_V3_EVIDENCE_FILE_SHA256",
        hashlib.sha256(q1_path.read_bytes()).hexdigest(),
    )
    with pytest.raises(RealAcceptanceError, match="evidence is invalid"):
        runner._validate_dependency_evidence()


def test_frozen_identity_and_contract_failures_stop(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner = RealAcceptanceRunner(project, ErrorBackend(), clock=Clock())

    monkeypatch.setattr(real, "PLAN_SHA256", "0" * 64)
    with pytest.raises(RealAcceptanceError, match="plan file"):
        runner._validate_frozen_evidence()
    monkeypatch.setattr(real, "PLAN_SHA256", PLAN_SHA256)

    runner_path = project / REAL_RUNNER_PATH
    runner_path.write_text("changed")
    with pytest.raises(RealAcceptanceError, match="runner file"):
        runner._validate_frozen_evidence()
    shutil.copy2(ROOT / REAL_RUNNER_PATH, runner_path)

    monkeypatch.setattr(real, "COMPATIBILITY_SHA256", "0" * 64)
    with pytest.raises(RealAcceptanceError, match="compatibility"):
        runner._validate_frozen_evidence()
    monkeypatch.setattr(
        real,
        "COMPATIBILITY_SHA256",
        "c1f760c47e34edb459426205f4719b4a8e0f70dcf24df55298a5bb282bfb9a62",
    )

    monkeypatch.setattr(real, "OFFLINE_REPORT_SHA256", "0" * 64)
    with pytest.raises(RealAcceptanceError, match="offline acceptance"):
        runner._validate_frozen_evidence()
    monkeypatch.setattr(
        real,
        "OFFLINE_REPORT_SHA256",
        "8fff872bdd0ca3f1d65bfa3c845b6ce31e801917924b16cfa751d2bcc8bcc091",
    )

    def invalid(_: str) -> AcceptanceCheckEvidence:
        raise OSError("invalid evidence")

    monkeypatch.setattr(AcceptanceCheckEvidence, "model_validate_json", invalid)
    with pytest.raises(RealAcceptanceError, match="offline evidence is invalid"):
        runner._validate_frozen_evidence()


def test_nonpassing_offline_report_and_missing_frozen_file_stop(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner = RealAcceptanceRunner(project, ErrorBackend(), clock=Clock())
    original = AcceptanceReportStore(
        project / ".kri-state/acceptance/reports"
    ).load_envelope("m17-offline-20261119-02")
    first = original.report.checks[0].model_copy(
        update={"result": AcceptanceCheckResult.FAILED}
    )
    changed_report = original.report.model_copy(
        update={"checks": (first, *original.report.checks[1:])}
    )
    changed = AcceptanceReportEnvelope(
        report_sha256=acceptance_report_digest(changed_report),
        report=changed_report,
    )
    monkeypatch.setattr(real, "OFFLINE_REPORT_SHA256", changed.report_sha256)
    monkeypatch.setattr(
        AcceptanceReportStore,
        "load_envelope",
        lambda self, report_id: changed,
    )
    with pytest.raises(RealAcceptanceError, match="not all passing"):
        runner._validate_frozen_evidence()

    missing = project / next(iter(FROZEN_FILE_SHA256))
    missing.unlink()
    with pytest.raises(RealAcceptanceError, match="could not read"):
        real._file_sha256(missing)


def test_v1_stop_evidence_semantics_and_json_fail_closed(project: Path) -> None:
    runner = RealAcceptanceRunner(project, ErrorBackend())
    relative = Path(
        ".kri-state/acceptance-real/"
        "m17-real-service-acceptance-20261119-v1/evidence/g1.json"
    )
    path = project / relative
    value = json.loads(path.read_text())
    value["evidence"]["status"] = "passed"
    path.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(RealAcceptanceError, match="STOP evidence is invalid"):
        runner._validate_v1_stop_evidence()

    path.write_text("{", encoding="utf-8")
    with pytest.raises(RealAcceptanceError, match="STOP evidence is invalid"):
        runner._validate_v1_stop_evidence()


def test_plan_file_symlink_is_a_mandatory_stop(project: Path) -> None:
    plan = project / PLAN_PATH
    content = plan.read_bytes()
    plan.unlink()
    outside = project / "plan-copy.md"
    outside.write_bytes(content)
    plan.symlink_to(outside)
    result = run_gate(
        RealAcceptanceRunner(project, ErrorBackend(), clock=Clock()),
        project,
        RealAcceptanceGate.G1,
    )
    assert result.evidence.status is GateStatus.STOPPED
    assert "cannot be a symlink" in result.evidence.stop_reasons[0]


def test_evidence_file_sha_matches_reference(project: Path) -> None:
    runner = RealAcceptanceRunner(project, PlanGateBackend(CompleteTransport()))
    envelope = run_gate(runner, project, RealAcceptanceGate.G1)
    path = project / CONTAINED_ROOT / "evidence/g1.json"
    assert (
        hashlib.sha256(path.read_bytes()).hexdigest()
        == runner._gate_ref(envelope).artifact_sha256
    )
    assert json.loads(path.read_text())["evidence_sha256"] == envelope.evidence_sha256
