"""Offline-only tests for the fail-closed M17 acceptance harness."""

import hashlib
import json
import subprocess
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from kri.acceptance import AcceptanceReportStore
from kri.acceptance_harness import (
    MAX_CAPTURE_BYTES,
    AcceptanceHarnessError,
    CommandCheckSpec,
    CommandOutcome,
    OfflineAcceptanceHarness,
    SubprocessCommandRunner,
    _OfflineSchemaOperations,
    default_command_checks,
    offline_openapi_document,
)
from kri.compatibility import canonical_json_digest, load_compatibility_manifest
from kri.contracts import (
    AcceptanceCheckResult,
    AcceptanceDecision,
    CompatibilityIssue,
    CompatibilityValidationResult,
    VerificationStatus,
)

NOW = datetime(2026, 11, 15, 16, 0, tzinfo=UTC)
DIGEST = "1" * 64


class Clock:
    def __init__(self) -> None:
        self.calls = 0

    def __call__(self) -> datetime:
        value = NOW + timedelta(seconds=self.calls)
        self.calls += 1
        return value


class FakeRunner:
    def __init__(self, outcomes: list[CommandOutcome]) -> None:
        self.outcomes = outcomes
        self.commands: list[tuple[str, ...]] = []

    def run(
        self, command: Sequence[str], cwd: Path, timeout_seconds: int
    ) -> CommandOutcome:
        assert cwd.is_absolute()
        assert timeout_seconds == 30
        self.commands.append(tuple(command))
        return self.outcomes.pop(0)


def compatible() -> tuple[CompatibilityValidationResult, str, int]:
    return (
        CompatibilityValidationResult(
            manifest_id="m17-backend-compatibility-v1",
            manifest_sha256=DIGEST,
            openapi_sha256="2" * 64,
            compatible=True,
            issues=(),
        ),
        DIGEST,
        15,
    )


def harness(
    tmp_path: Path,
    runner: FakeRunner,
    checks: tuple[CommandCheckSpec, ...],
    *,
    compatibility_provider: Any = compatible,
    clock: Any = None,
) -> OfflineAcceptanceHarness:
    (tmp_path / "evaluation").mkdir()
    (tmp_path / "results").mkdir()
    manifest = tmp_path / "evaluation/manifest.json"
    manifest.write_text("{}")
    return OfflineAcceptanceHarness(
        project_root=tmp_path,
        manifest_path=manifest,
        report_store=AcceptanceReportStore(tmp_path / ".state/reports"),
        evidence_root=tmp_path / ".state/evidence",
        command_runner=runner,
        command_checks=checks,
        compatibility_provider=compatibility_provider,
        clock=clock or Clock(),
        timeout_seconds=30,
    )


def test_harness_continues_and_reports_every_failure_and_unverified_check(
    tmp_path: Path,
) -> None:
    checks = tuple(
        CommandCheckSpec(f"check_{index}", f"Criterion {index}.", ("tool", str(index)))
        for index in range(1, 5)
    )
    runner = FakeRunner(
        [
            CommandOutcome(0, b"token=do-not-persist", b""),
            CommandOutcome(2, b"", b"failed"),
            CommandOutcome(None, b"", b"not installed"),
            CommandOutcome(0, b"x" * (MAX_CAPTURE_BYTES + 1), b""),
        ]
    )
    value = harness(tmp_path, runner, checks).run("offline-report")
    by_id = {item.check_id: item for item in value.report.checks}

    assert runner.commands == [item.command for item in checks]
    assert by_id["check_1"].result is AcceptanceCheckResult.PASSED
    assert by_id["check_2"].result is AcceptanceCheckResult.FAILED
    assert by_id["check_3"].result is AcceptanceCheckResult.UNVERIFIED
    assert by_id["check_4"].result is AcceptanceCheckResult.INCONCLUSIVE
    assert by_id["compatibility"].result is AcceptanceCheckResult.PASSED
    assert {
        item.check_id
        for item in value.report.checks
        if item.mandatory and item.result is AcceptanceCheckResult.UNVERIFIED
    } == {"check_3", "real_service_suite", "real_cleanup"}
    assert value.report.decision is AcceptanceDecision.NOT_ACCEPTED
    assert value.report.cleanup_status is VerificationStatus.NOT_VERIFIED
    assert value.report.limitations[0].blocking is False
    assert "15 exact" in value.report.limitations[0].summary
    assert value.report_path.is_file()
    assert AcceptanceReportStore(value.report_path.parent).load("offline-report") == (
        value.report
    )

    evidence_files = sorted(
        (tmp_path / ".state/evidence/offline-report").glob("*.json")
    )
    assert len(evidence_files) == 5
    for check in value.report.checks[:5]:
        assert len(check.evidence) == 1
        evidence_path = tmp_path / check.evidence[0].artifact_path
        assert hashlib.sha256(evidence_path.read_bytes()).hexdigest() == (
            check.evidence[0].artifact_sha256
        )
    first_evidence = json.loads(evidence_files[0].read_text())
    assert first_evidence["stdout"] == "token=[REDACTED]"
    assert (
        first_evidence["stdout_sha256"]
        == hashlib.sha256(b"token=[REDACTED]").hexdigest()
    )


def test_compatibility_failure_is_reported_and_does_not_abort_report(
    tmp_path: Path,
) -> None:
    failure = CompatibilityValidationResult(
        manifest_id="m17-backend-compatibility-v1",
        manifest_sha256=DIGEST,
        openapi_sha256="2" * 64,
        compatible=False,
        issues=(
            CompatibilityIssue(
                code="openapi_digest_mismatch",
                subject="openapi",
                message="changed",
            ),
        ),
    )
    value = harness(
        tmp_path,
        FakeRunner([CommandOutcome(0, b"ok", b"")]),
        (CommandCheckSpec("offline", "Offline check.", ("tool",)),),
        compatibility_provider=lambda: (failure, DIGEST, 15),
    ).run("compatibility-failed")
    compatibility = next(
        item for item in value.report.checks if item.check_id == "compatibility"
    )
    assert compatibility.result is AcceptanceCheckResult.FAILED
    assert value.report.decision is AcceptanceDecision.NOT_ACCEPTED


def test_compatibility_exception_and_missing_manifest_still_produce_report(
    tmp_path: Path,
) -> None:
    def fail() -> tuple[CompatibilityValidationResult, str, int]:
        raise RuntimeError("invalid manifest")

    value_harness = harness(
        tmp_path,
        FakeRunner([CommandOutcome(0, b"ok", b"")]),
        (CommandCheckSpec("offline", "Offline check.", ("tool",)),),
        compatibility_provider=fail,
    )
    value_harness.manifest_path.unlink()
    value = value_harness.run("manifest-failed")
    compatibility = next(
        item for item in value.report.checks if item.check_id == "compatibility"
    )
    assert compatibility.result is AcceptanceCheckResult.FAILED
    assert value.report.limitations[0].evidence == ()
    assert value.report.dependencies[1].sha256 is None


def test_harness_rejects_unsafe_or_reused_state_and_invalid_configuration(
    tmp_path: Path,
) -> None:
    checks = (CommandCheckSpec("offline", "Offline check.", ("tool",)),)
    runner = FakeRunner([CommandOutcome(0, b"ok", b"")])
    value = harness(tmp_path, runner, checks)
    with pytest.raises(AcceptanceHarnessError, match="invalid acceptance report ID"):
        value.run("Unsafe")
    value.run("one-report")
    with pytest.raises(AcceptanceHarnessError, match="already exists"):
        value.run("one-report")

    for manifest, report_root, evidence_root in (
        (
            tmp_path.parent / "manifest.json",
            tmp_path / ".state/reports",
            tmp_path / ".state/evidence",
        ),
        (
            tmp_path / "evaluation/manifest.json",
            tmp_path.parent / "reports",
            tmp_path / ".state/evidence",
        ),
        (
            tmp_path / "evaluation/manifest.json",
            tmp_path / ".state/reports",
            tmp_path.parent / "evidence",
        ),
    ):
        with pytest.raises(AcceptanceHarnessError, match="contained"):
            OfflineAcceptanceHarness(
                project_root=tmp_path,
                manifest_path=manifest,
                report_store=AcceptanceReportStore(report_root),
                evidence_root=evidence_root,
                command_checks=checks,
            )
    with pytest.raises(AcceptanceHarnessError, match="timeout"):
        OfflineAcceptanceHarness(
            project_root=tmp_path,
            manifest_path=tmp_path / "evaluation/manifest.json",
            report_store=AcceptanceReportStore(tmp_path / ".state/reports"),
            evidence_root=tmp_path / "other-evidence",
            command_checks=checks,
            timeout_seconds=0,
        )
    with pytest.raises(AcceptanceHarnessError, match="unique"):
        OfflineAcceptanceHarness(
            project_root=tmp_path,
            manifest_path=tmp_path / "evaluation/manifest.json",
            report_store=AcceptanceReportStore(tmp_path / ".state/reports"),
            evidence_root=tmp_path / "other-evidence",
            command_checks=(checks[0], checks[0]),
        )


def test_offline_openapi_matches_frozen_manifest_without_services() -> None:
    envelope = load_compatibility_manifest(
        Path("evaluation/m17-backend-compatibility-v1-1.json")
    )
    assert canonical_json_digest(offline_openapi_document()) == (
        envelope.manifest.openapi.document_sha256
    )


def test_offline_schema_operations_never_execute_work() -> None:
    operations = _OfflineSchemaOperations()
    operations.start({})
    operations.shutdown(wait=False)
    with pytest.raises(AssertionError, match="submit"):
        operations.submit()
    with pytest.raises(AssertionError, match="load"):
        operations.get("operation")
    with pytest.raises(AssertionError, match="list"):
        operations.list()
    with pytest.raises(AssertionError, match="cancel"):
        operations.cancel("operation")


def test_default_compatibility_path_uses_only_injected_offline_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner = FakeRunner([CommandOutcome(0, b"ok", b"")])
    value_harness = harness(
        tmp_path,
        runner,
        (CommandCheckSpec("offline", "Offline check.", ("tool",)),),
        compatibility_provider=None,
    )

    class Manifest:
        historical_exceptions = (object(),)

    class Envelope:
        manifest = Manifest()
        manifest_sha256 = DIGEST

    class Builder:
        def __init__(self, *_: object, **__: object) -> None:
            pass

        def build(self, _: str) -> object:
            return object()

    monkeypatch.setattr(
        "kri.acceptance_harness.load_compatibility_manifest", lambda _: Envelope()
    )
    monkeypatch.setattr("kri.acceptance_harness.ArtifactCatalogBuilder", Builder)
    monkeypatch.setattr(
        "kri.acceptance_harness.build_lineage_graph", lambda _: object()
    )
    monkeypatch.setattr(
        "kri.acceptance_harness.validate_compatibility",
        lambda *_: compatible()[0],
    )
    value = value_harness.run("default-compatibility")
    compatibility = next(
        item for item in value.report.checks if item.check_id == "compatibility"
    )
    assert compatibility.result is AcceptanceCheckResult.PASSED


def test_harness_rejects_evidence_write_escape_and_naive_clock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    checks = (CommandCheckSpec("offline", "Offline check.", ("tool",)),)
    write_harness = harness(
        tmp_path,
        FakeRunner([CommandOutcome(0, b"ok", b"")]),
        checks,
    )
    original_open = Path.open

    def fail_open(self: Path, *args: Any, **kwargs: Any) -> Any:
        if self.suffix == ".tmp":
            raise OSError("disk full")
        return original_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fail_open)
    with pytest.raises(AcceptanceHarnessError, match="persist acceptance evidence"):
        write_harness.run("write-failed")
    with pytest.raises(AcceptanceHarnessError, match="outside"):
        write_harness._relative_artifact_path(tmp_path.parent / "outside.json")

    naive_root = tmp_path / "naive"
    naive_root.mkdir()
    (naive_root / "evaluation").mkdir()
    (naive_root / "results").mkdir()
    (naive_root / "evaluation/manifest.json").write_text("{}")
    naive = OfflineAcceptanceHarness(
        project_root=naive_root,
        manifest_path=naive_root / "evaluation/manifest.json",
        report_store=AcceptanceReportStore(naive_root / ".state/reports"),
        evidence_root=naive_root / ".state/evidence",
        command_checks=checks,
        compatibility_provider=compatible,
        clock=lambda: datetime(2026, 11, 15),
    )
    with pytest.raises(AcceptanceHarnessError, match="naive"):
        naive.run("naive-clock")


def test_default_commands_are_fixed_and_external_free() -> None:
    checks = default_command_checks("python")
    assert [item.check_id for item in checks] == [
        "formatting",
        "linting",
        "strict_typing",
        "branch_covered_offline_tests",
        "artifact_replay",
        "deterministic_evaluation",
        "offline_reliability",
        "backend_safety",
        "repository_integrity",
    ]
    joined = " ".join(part for item in checks for part in item.command)
    assert all(name not in joined for name in ("kubectl", "ollama", "qdrant"))


def test_make_target_uses_project_python_without_running_harness() -> None:
    completed = subprocess.run(
        (
            "make",
            "--dry-run",
            "backend-acceptance-offline",
            "REPORT_ID=dry-run-only",
        ),
        capture_output=True,
        check=True,
        encoding="utf-8",
    )

    assert completed.stdout.strip() == (
        '.venv/bin/python scripts/run_backend_acceptance.py --report-id "dry-run-only"'
    )
    assert not Path(".kri-state/acceptance/reports/dry-run-only.json").exists()
    overridden = subprocess.run(
        (
            "make",
            "--dry-run",
            "backend-acceptance-offline",
            "REPORT_ID=dry-run-only",
            "M17_PYTHON=/configured/python",
        ),
        capture_output=True,
        check=True,
        encoding="utf-8",
    )
    assert overridden.stdout.startswith("/configured/python ")


def test_subprocess_runner_classifies_success_timeout_and_start_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MAKEFLAGS", "w --jobserver-auth=3,4")
    monkeypatch.setenv("MAKELEVEL", "1")
    monkeypatch.setenv("MFLAGS", "-w")
    runner = SubprocessCommandRunner()

    def success(*_: object, **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        assert kwargs.get("shell", False) is False
        assert kwargs["encoding"] == "utf-8"
        assert kwargs["errors"] == "replace"
        environment = kwargs["env"]
        assert isinstance(environment, dict)
        assert environment["RUN_EXTERNAL_OLLAMA"] == "0"
        assert environment["KRI_ACCEPTANCE_OFFLINE"] == "1"
        assert "MAKEFLAGS" not in environment
        assert "MAKELEVEL" not in environment
        assert "MFLAGS" not in environment
        return subprocess.CompletedProcess(("tool",), 0, b"ok", b"")

    monkeypatch.setattr(subprocess, "run", success)
    assert runner.run(("tool",), tmp_path, 1).exit_code == 0

    def timeout(*_: object, **__: object) -> Any:
        raise subprocess.TimeoutExpired(("tool",), 1, output="partial")

    monkeypatch.setattr(subprocess, "run", timeout)
    timed_out = runner.run(("tool",), tmp_path, 1)
    assert timed_out.exit_code == 124
    assert b"timed out" in timed_out.stderr

    def missing(*_: object, **__: object) -> Any:
        raise OSError("missing")

    monkeypatch.setattr(subprocess, "run", missing)
    assert runner.run(("tool",), tmp_path, 1).exit_code is None
