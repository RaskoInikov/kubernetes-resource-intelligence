"""Focused offline tests for the M17 acceptance report boundary."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from kri.acceptance import (
    MAX_ACCEPTANCE_REPORT_BYTES,
    AcceptanceReportStore,
    AcceptanceReportStoreError,
    acceptance_report_digest,
)
from kri.contracts import (
    AcceptanceArtifactEvidence,
    AcceptanceCheck,
    AcceptanceCheckEvidence,
    AcceptanceCheckResult,
    AcceptanceDecision,
    AcceptanceDependencyIdentity,
    AcceptanceEvidenceClass,
    AcceptanceLimitation,
    AcceptanceLimitationKind,
    AcceptanceReport,
    AcceptanceReportEnvelope,
    VerificationStatus,
)

NOW = datetime(2026, 11, 15, 12, 0, tzinfo=UTC)
DIGEST = "1" * 64


def check(
    check_id: str = "offline_tests",
    *,
    mandatory: bool = True,
    result: AcceptanceCheckResult = AcceptanceCheckResult.PASSED,
) -> AcceptanceCheck:
    return AcceptanceCheck(
        check_id=check_id,
        criterion="Run branch-covered offline tests.",
        mandatory=mandatory,
        result=result,
        evidence_class=AcceptanceEvidenceClass.RECORDED,
        commands=("python -m pytest --cov=kri",),
        evidence=(
            AcceptanceArtifactEvidence(
                artifact_path="results/acceptance/offline-tests.json",
                artifact_sha256=DIGEST,
            ),
        ),
        details="The recorded command completed with the stated result.",
    )


def report(
    *,
    checks: tuple[AcceptanceCheck, ...] | None = None,
    limitations: tuple[AcceptanceLimitation, ...] = (),
    cleanup_status: VerificationStatus = VerificationStatus.VERIFIED,
    decision: AcceptanceDecision = AcceptanceDecision.ACCEPTED,
) -> AcceptanceReport:
    return AcceptanceReport(
        suite_version="1.0.0",
        report_id="m17-offline-report",
        started_at=NOW,
        ended_at=NOW + timedelta(seconds=2),
        environment={"python": "3.13.5", "evidence_scope": "offline-only"},
        dependencies=(
            AcceptanceDependencyIdentity(
                identity_type="repository",
                name="kubernetes-resource-intelligence",
                version="m17",
                sha256="2" * 64,
            ),
        ),
        contract_versions={"acceptance_report": "1.0"},
        checks=checks or (check(),),
        limitations=limitations,
        cleanup_status=cleanup_status,
        decision=decision,
    )


def test_known_history_and_optional_unverified_check_remain_distinct() -> None:
    historical = AcceptanceLimitation(
        limitation_id="legacy_lineage",
        kind=AcceptanceLimitationKind.KNOWN_HISTORICAL,
        summary="Legacy artifacts retain missing parents outside the supported set.",
        blocking=False,
        related_check_ids=("artifact_replay",),
    )
    value = report(
        checks=(
            check("artifact_replay"),
            check(
                "real_services",
                mandatory=False,
                result=AcceptanceCheckResult.UNVERIFIED,
            ),
        ),
        limitations=(historical,),
    )

    assert value.decision is AcceptanceDecision.ACCEPTED
    assert value.limitations[0].kind is AcceptanceLimitationKind.KNOWN_HISTORICAL
    assert value.checks[1].result is AcceptanceCheckResult.UNVERIFIED


@pytest.mark.parametrize(
    "result",
    [
        AcceptanceCheckResult.FAILED,
        AcceptanceCheckResult.SKIPPED,
        AcceptanceCheckResult.INCONCLUSIVE,
        AcceptanceCheckResult.UNVERIFIED,
    ],
)
def test_every_nonpassing_mandatory_result_fails_closed(
    result: AcceptanceCheckResult,
) -> None:
    rejected = report(
        checks=(check(result=result),), decision=AcceptanceDecision.NOT_ACCEPTED
    )
    assert rejected.decision is AcceptanceDecision.NOT_ACCEPTED

    with pytest.raises(ValidationError, match="mandatory evidence"):
        report(checks=(check(result=result),))


def test_cleanup_and_blocking_limitations_prevent_acceptance() -> None:
    blocking = AcceptanceLimitation(
        limitation_id="unresolved_cleanup",
        kind=AcceptanceLimitationKind.UNRESOLVED_RISK,
        summary="Cleanup has not been verified.",
        blocking=True,
        related_check_ids=("offline_tests",),
    )
    assert (
        report(
            limitations=(blocking,), decision=AcceptanceDecision.NOT_ACCEPTED
        ).decision
        is AcceptanceDecision.NOT_ACCEPTED
    )
    assert (
        report(
            cleanup_status=VerificationStatus.NOT_VERIFIED,
            decision=AcceptanceDecision.NOT_ACCEPTED,
        ).decision
        is AcceptanceDecision.NOT_ACCEPTED
    )


@pytest.mark.parametrize(
    "updates, message",
    [
        ({"report_id": "Unsafe"}, "report ID"),
        ({"started_at": datetime(2026, 11, 15)}, "timezone"),
        ({"ended_at": NOW - timedelta(seconds=1)}, "cannot precede"),
        ({"checks": (check(), check())}, "check IDs must be unique"),
        (
            {
                "limitations": (
                    AcceptanceLimitation(
                        limitation_id="orphan",
                        kind=AcceptanceLimitationKind.KNOWN_HISTORICAL,
                        summary="References an absent check.",
                        blocking=False,
                        related_check_ids=("missing_check",),
                    ),
                )
            },
            "known checks",
        ),
    ],
)
def test_report_rejects_ambiguous_or_invalid_identity(
    updates: dict[str, Any], message: str
) -> None:
    payload = report().model_dump()
    payload.update(updates)
    with pytest.raises(ValidationError, match=message):
        AcceptanceReport.model_validate(payload)


def test_evidence_rejects_escaping_paths_and_blank_commands() -> None:
    with pytest.raises(ValidationError, match="contained"):
        AcceptanceArtifactEvidence(
            artifact_path="../secret.json", artifact_sha256=DIGEST
        )
    with pytest.raises(ValidationError, match="cannot be blank"):
        check().model_copy(update={"commands": (" ",)}).__class__.model_validate(
            {**check().model_dump(), "commands": (" ",)}
        )
    with pytest.raises(ValidationError, match="at least 1 item"):
        AcceptanceCheck.model_validate({**check().model_dump(), "commands": ()})


def test_store_is_immutable_and_detects_digest_corruption(tmp_path: Path) -> None:
    store = AcceptanceReportStore(tmp_path)
    value = report()
    invalid = value.model_copy(update={"decision": AcceptanceDecision.NOT_ACCEPTED})
    with pytest.raises(AcceptanceReportStoreError, match="invalid acceptance report"):
        store.save(invalid)
    path = store.save(value)
    envelope = store.load_envelope(value.report_id)

    assert store.load(value.report_id) == value
    assert envelope.report_sha256 == acceptance_report_digest(value)
    with pytest.raises(AcceptanceReportStoreError, match="already exists"):
        store.save(value)

    payload = json.loads(path.read_text())
    payload["report"]["environment"]["python"] = "changed"
    path.write_text(json.dumps(payload))
    with pytest.raises(AcceptanceReportStoreError, match="invalid acceptance report"):
        store.load(value.report_id)


def test_store_rejects_missing_unsafe_symlink_and_oversize_reports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = AcceptanceReportStore(tmp_path / "reports")
    with pytest.raises(AcceptanceReportStoreError, match="does not exist"):
        store.load("missing-report")
    with pytest.raises(
        AcceptanceReportStoreError, match="invalid acceptance report ID"
    ):
        store.load("Unsafe")

    outside = tmp_path / "outside.json"
    outside.write_text("{}")
    store.directory.mkdir()
    (store.directory / "linked-report.json").symlink_to(outside)
    with pytest.raises(AcceptanceReportStoreError, match="symlink"):
        store.load("linked-report")

    oversized_store = AcceptanceReportStore(tmp_path / "oversized")
    oversized_store.save(report())
    monkeypatch.setattr("kri.acceptance.MAX_ACCEPTANCE_REPORT_BYTES", 1)
    with pytest.raises(AcceptanceReportStoreError, match="size limit"):
        oversized_store.load("m17-offline-report")
    with pytest.raises(AcceptanceReportStoreError, match="size limit"):
        AcceptanceReportStore(tmp_path / "too-large").save(report())
    assert MAX_ACCEPTANCE_REPORT_BYTES > 1


def test_store_reports_filesystem_write_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = AcceptanceReportStore(tmp_path / "reports")
    original_open = Path.open

    def fail_open(self: Path, *args: Any, **kwargs: Any) -> Any:
        if self.parent == store.directory:
            raise OSError("disk full")
        return original_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fail_open)
    with pytest.raises(AcceptanceReportStoreError, match="disk full"):
        store.save(report())


def test_acceptance_check_evidence_rejects_every_inconsistent_state() -> None:
    empty_digest = hashlib.sha256(b"").hexdigest()
    base = {
        "check_id": "offline_tests",
        "started_at": NOW,
        "ended_at": NOW,
        "command": ("python", "-m", "pytest"),
        "result": "passed",
        "exit_code": 0,
        "stdout": "",
        "stderr": "",
        "stdout_bytes": 0,
        "stderr_bytes": 0,
        "stdout_sha256": empty_digest,
        "stderr_sha256": empty_digest,
    }
    invalid = (
        ({"started_at": datetime(2026, 11, 15)}, "timestamps"),
        ({"command": ("",)}, "arguments"),
        ({"ended_at": NOW - timedelta(seconds=1)}, "cannot precede"),
        ({"result": "passed", "exit_code": 1}, "exit code"),
        (
            {
                "output_truncated": True,
                "stdout": "value",
                "stdout_bytes": 1,
            },
            "cannot shrink",
        ),
        ({"stdout": "changed", "stdout_bytes": 7}, "digest"),
    )
    for update, message in invalid:
        with pytest.raises(ValidationError, match=message):
            AcceptanceCheckEvidence.model_validate({**base, **update})


def test_acceptance_report_rejects_duplicate_and_blank_metadata() -> None:
    limitation = AcceptanceLimitation(
        limitation_id="known",
        kind=AcceptanceLimitationKind.KNOWN_HISTORICAL,
        summary="Known limitation.",
        blocking=False,
        related_check_ids=("offline_tests",),
    )
    dependency = AcceptanceDependencyIdentity(
        identity_type="repository", name="duplicate", version="1"
    )
    base = report().model_dump(mode="json")
    invalid = (
        ({"limitations": [limitation, limitation]}, "limitation IDs"),
        ({"dependencies": [dependency, dependency]}, "dependency identities"),
        ({"environment": {"python": " "}}, "environment"),
        ({"contract_versions": {"acceptance": " "}}, "contract versions"),
    )
    for update, message in invalid:
        with pytest.raises(ValidationError, match=message):
            AcceptanceReport.model_validate({**base, **update})

    with pytest.raises(ValidationError, match="digest"):
        AcceptanceReportEnvelope(report_sha256="0" * 64, report=report())
