"""Fail-closed, offline-only M17 backend acceptance harness."""

from __future__ import annotations

import hashlib
import os
import platform
import shlex
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol, cast
from uuid import uuid4

from kri.acceptance import AcceptanceReportStore
from kri.api import ApiServices, create_app
from kri.artifacts import ArtifactCatalogBuilder, build_lineage_graph
from kri.compatibility import load_compatibility_manifest, validate_compatibility
from kri.contracts import (
    OBSERVATION_ID_PATTERN,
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
    BackendOperation,
    CompatibilityValidationResult,
    OperationPage,
    OperationStatus,
    OperationType,
    VerificationStatus,
)
from kri.safety import redact_sensitive_text

ACCEPTANCE_SUITE_VERSION = "1.0.0"
MAX_CAPTURE_BYTES = 256 * 1024
DEFAULT_COMMAND_TIMEOUT_SECONDS = 900


class AcceptanceHarnessError(RuntimeError):
    """The offline harness could not safely produce its immutable report."""


@dataclass(frozen=True)
class CommandOutcome:
    """Raw bounded-command outcome before evidence classification."""

    exit_code: int | None
    stdout: bytes
    stderr: bytes


class CommandRunner(Protocol):
    """Injectable no-shell command boundary used by offline tests."""

    def run(
        self, command: Sequence[str], cwd: Path, timeout_seconds: int
    ) -> CommandOutcome: ...


class SubprocessCommandRunner:
    """Run one allowlisted local verification command without a shell."""

    def run(
        self, command: Sequence[str], cwd: Path, timeout_seconds: int
    ) -> CommandOutcome:
        environment = os.environ.copy()
        for inherited_make_variable in ("MAKEFLAGS", "MAKELEVEL", "MFLAGS"):
            environment.pop(inherited_make_variable, None)
        environment.update(
            {
                "RUN_EXTERNAL_OLLAMA": "0",
                "KRI_ACCEPTANCE_OFFLINE": "1",
            }
        )
        try:
            completed = subprocess.run(
                tuple(command),
                cwd=cwd,
                env=environment,
                capture_output=True,
                check=False,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_seconds,
            )
            return CommandOutcome(
                exit_code=completed.returncode,
                stdout=_timeout_bytes(completed.stdout),
                stderr=_timeout_bytes(completed.stderr),
            )
        except subprocess.TimeoutExpired as error:
            return CommandOutcome(
                exit_code=124,
                stdout=_timeout_bytes(error.stdout),
                stderr=_timeout_bytes(error.stderr) + b"\ncommand timed out",
            )
        except OSError as error:
            return CommandOutcome(
                exit_code=None,
                stdout=b"",
                stderr=str(error).encode(),
            )


@dataclass(frozen=True)
class CommandCheckSpec:
    check_id: str
    criterion: str
    command: tuple[str, ...]


@dataclass(frozen=True)
class AcceptanceHarnessResult:
    report: AcceptanceReport
    report_path: Path


class _OfflineSchemaOperations:
    """No-op operation boundary used only to assemble FastAPI OpenAPI."""

    def start(self, handlers: Mapping[OperationType, object]) -> None:
        del handlers

    def submit(self, **_: object) -> BackendOperation:
        raise AssertionError("OpenAPI generation cannot submit work")

    def get(self, operation_id: str) -> BackendOperation:
        raise AssertionError(f"OpenAPI generation cannot load {operation_id}")

    def list(
        self,
        *,
        operation_type: OperationType | None = None,
        status: OperationStatus | None = None,
        page_size: int = 50,
        cursor: str | None = None,
    ) -> OperationPage:
        del operation_type, status, page_size, cursor
        raise AssertionError("OpenAPI generation cannot list work")

    def cancel(self, operation_id: str) -> BackendOperation:
        raise AssertionError(f"OpenAPI generation cannot cancel {operation_id}")

    def shutdown(self, *, wait: bool = True) -> None:
        del wait


def offline_openapi_document() -> dict[str, Any]:
    """Build OpenAPI with inert dependencies and no service access."""

    unavailable = cast(Any, object())
    services = ApiServices(
        workload=unavailable,
        kubernetes=unavailable,
        prometheus=unavailable,
        observation_builder=unavailable,
        observations=unavailable,
        analyzer=unavailable,
        analyses=unavailable,
        evidence=unavailable,
        evidence_store=unavailable,
        llm_builder=unavailable,
        llm_inputs=unavailable,
        inference=unavailable,
        inference_store=unavailable,
        effectiveness=unavailable,
        effectiveness_store=unavailable,
        quality=unavailable,
        quality_store=unavailable,
        artifacts=unavailable,
        operations=_OfflineSchemaOperations(),
        readiness=unavailable,
    )
    return create_app(services).openapi()


def default_command_checks(
    python: str = sys.executable,
) -> tuple[CommandCheckSpec, ...]:
    """Return the fixed offline command allowlist in deterministic order."""

    return (
        CommandCheckSpec(
            "formatting",
            "Repository Python formatting is stable.",
            (python, "-m", "ruff", "format", "--check", "."),
        ),
        CommandCheckSpec(
            "linting",
            "Repository Python lint rules pass.",
            (python, "-m", "ruff", "check", "."),
        ),
        CommandCheckSpec(
            "strict_typing",
            "Strict Python typing passes for source, tests, and scripts.",
            (python, "-m", "mypy"),
        ),
        CommandCheckSpec(
            "branch_covered_offline_tests",
            "The complete offline suite satisfies its branch-coverage threshold.",
            (python, "-m", "pytest", "--cov=kri", "--cov-report=term-missing"),
        ),
        CommandCheckSpec(
            "artifact_replay",
            "Retained M12-M15 artifacts replay under their owning contracts.",
            (
                python,
                "-m",
                "pytest",
                "-q",
                "tests/test_inference.py",
                "tests/test_quality_evaluation.py",
                "tests/test_m14_v6_plan.py",
                "tests/test_artifacts.py",
            ),
        ),
        CommandCheckSpec(
            "deterministic_evaluation",
            (
                "M14 execution gates and effectiveness evaluation replay "
                "deterministically."
            ),
            (
                python,
                "-m",
                "pytest",
                "-q",
                "tests/test_effectiveness.py",
                "tests/test_m14_execution.py",
            ),
        ),
        CommandCheckSpec(
            "offline_reliability",
            "Offline API, operation, and workload reliability scenarios pass.",
            (
                python,
                "-m",
                "pytest",
                "-q",
                "tests/test_api.py",
                "tests/test_operations.py",
                "tests/test_workload.py",
            ),
        ),
        CommandCheckSpec(
            "backend_safety",
            (
                "HTTP limits, CORS, secret redaction, mutation approval, and "
                "owned-resource cleanup boundaries pass offline."
            ),
            (python, "-m", "pytest", "-q", "tests/test_backend_safety.py"),
        ),
        CommandCheckSpec(
            "repository_integrity",
            "The working diff contains no whitespace errors.",
            ("git", "diff", "--check"),
        ),
    )


class OfflineAcceptanceHarness:
    """Run every offline criterion, retain evidence, and save one report."""

    def __init__(
        self,
        project_root: Path,
        manifest_path: Path,
        report_store: AcceptanceReportStore,
        evidence_root: Path,
        *,
        command_runner: CommandRunner | None = None,
        command_checks: tuple[CommandCheckSpec, ...] | None = None,
        openapi_provider: Callable[[], dict[str, Any]] = offline_openapi_document,
        compatibility_provider: Callable[
            [], tuple[CompatibilityValidationResult, str, int]
        ]
        | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        timeout_seconds: int = DEFAULT_COMMAND_TIMEOUT_SECONDS,
    ) -> None:
        self.project_root = project_root.resolve()
        self.manifest_path = manifest_path
        self.report_store = report_store
        self.evidence_root = evidence_root
        self.command_runner = command_runner or SubprocessCommandRunner()
        self.command_checks = command_checks or default_command_checks()
        self.openapi_provider = openapi_provider
        self.compatibility_provider = compatibility_provider
        self.clock = clock
        self.timeout_seconds = timeout_seconds
        if timeout_seconds < 1:
            raise AcceptanceHarnessError("acceptance command timeout must be positive")
        if len({item.check_id for item in self.command_checks}) != len(
            self.command_checks
        ):
            raise AcceptanceHarnessError("acceptance command check IDs must be unique")
        contained_paths = {
            "manifest": self.manifest_path,
            "report root": self.report_store.directory,
            "evidence root": self.evidence_root,
        }
        for label, path in contained_paths.items():
            if not path.resolve().is_relative_to(self.project_root):
                raise AcceptanceHarnessError(f"acceptance {label} must be contained")

    def run(self, report_id: str) -> AcceptanceHarnessResult:
        """Run all offline checks without short-circuiting and persist the report."""

        if OBSERVATION_ID_PATTERN.fullmatch(report_id) is None:
            raise AcceptanceHarnessError("invalid acceptance report ID")
        evidence_directory = self.evidence_root / report_id
        try:
            evidence_directory.mkdir(parents=True, exist_ok=False)
        except FileExistsError as error:
            raise AcceptanceHarnessError(
                f"acceptance evidence already exists: {report_id}"
            ) from error
        started_at = self._now()
        checks: list[AcceptanceCheck] = []
        for specification in self.command_checks:
            checks.append(self._run_command(specification, evidence_directory))
        compatibility_check, manifest_sha256, historical_count = (
            self._run_compatibility(evidence_directory)
        )
        checks.append(compatibility_check)
        checks.extend(self._unverified_checks())
        limitation_evidence: tuple[AcceptanceArtifactEvidence, ...]
        try:
            manifest_content = self.manifest_path.read_bytes()
            limitation_evidence = (
                AcceptanceArtifactEvidence(
                    artifact_path=self._relative_artifact_path(self.manifest_path),
                    artifact_sha256=hashlib.sha256(manifest_content).hexdigest(),
                ),
            )
        except OSError:
            limitation_evidence = ()
        limitations = (
            AcceptanceLimitation(
                limitation_id="known_historical_lineage",
                kind=AcceptanceLimitationKind.KNOWN_HISTORICAL,
                summary=(
                    f"Compatibility manifest retains {historical_count} exact "
                    "nonblocking historical lineage exceptions."
                ),
                blocking=False,
                related_check_ids=("compatibility",),
                evidence=limitation_evidence,
            ),
        )
        report = AcceptanceReport(
            suite_version=ACCEPTANCE_SUITE_VERSION,
            report_id=report_id,
            started_at=started_at,
            ended_at=self._now(),
            environment={
                "mode": "offline-only",
                "platform": platform.platform(),
                "python": platform.python_version(),
            },
            dependencies=(
                AcceptanceDependencyIdentity(
                    identity_type="python",
                    name=Path(sys.executable).name,
                    version=platform.python_version(),
                ),
                AcceptanceDependencyIdentity(
                    identity_type="compatibility_manifest",
                    name="m17-backend-compatibility-v1-1",
                    version="1.1.0",
                    sha256=manifest_sha256 if manifest_sha256 != "0" * 64 else None,
                ),
            ),
            contract_versions={
                "acceptance_check_evidence": "1.0",
                "acceptance_report": "1.0",
                "compatibility_manifest": "1.0",
            },
            checks=tuple(checks),
            limitations=limitations,
            cleanup_status=VerificationStatus.NOT_VERIFIED,
            decision=AcceptanceDecision.NOT_ACCEPTED,
        )
        report_path = self.report_store.save(report)
        return AcceptanceHarnessResult(report=report, report_path=report_path)

    def _run_command(
        self, specification: CommandCheckSpec, evidence_directory: Path
    ) -> AcceptanceCheck:
        started_at = self._now()
        outcome = self.command_runner.run(
            specification.command, self.project_root, self.timeout_seconds
        )
        ended_at = self._now()
        result = _command_result(outcome)
        evidence = self._persist_evidence(
            evidence_directory,
            AcceptanceCheckEvidence(
                check_id=specification.check_id,
                started_at=started_at,
                ended_at=ended_at,
                command=specification.command,
                result=result,
                exit_code=outcome.exit_code,
                **_captured_output(outcome),
            ),
        )
        return AcceptanceCheck(
            check_id=specification.check_id,
            criterion=specification.criterion,
            mandatory=True,
            result=result,
            evidence_class=AcceptanceEvidenceClass.RECORDED,
            commands=(shlex.join(specification.command),),
            evidence=(evidence,),
            details=_result_detail(result, outcome.exit_code),
        )

    def _run_compatibility(
        self, evidence_directory: Path
    ) -> tuple[AcceptanceCheck, str, int]:
        started_at = self._now()
        command = ("internal", "validate-compatibility", str(self.manifest_path))
        try:
            if self.compatibility_provider is not None:
                validation, manifest_sha256, historical_count = (
                    self.compatibility_provider()
                )
            else:
                envelope = load_compatibility_manifest(self.manifest_path)
                catalog = ArtifactCatalogBuilder(
                    {
                        "evaluation": self.project_root / "evaluation",
                        "results": self.project_root / "results",
                    },
                    clock=self.clock,
                ).build("m17-offline-acceptance")
                graph = build_lineage_graph(catalog)
                validation = validate_compatibility(
                    envelope.manifest, self.openapi_provider(), catalog, graph
                )
                manifest_sha256 = envelope.manifest_sha256
                historical_count = len(envelope.manifest.historical_exceptions)
            outcome = CommandOutcome(
                exit_code=0 if validation.compatible else 1,
                stdout=(validation.model_dump_json(indent=2) + "\n").encode(),
                stderr=b"",
            )
        except Exception as error:
            outcome = CommandOutcome(
                exit_code=1,
                stdout=b"",
                stderr=f"{type(error).__name__}: {error}".encode(),
            )
            manifest_sha256 = "0" * 64
            historical_count = 0
        ended_at = self._now()
        result = _command_result(outcome)
        evidence = self._persist_evidence(
            evidence_directory,
            AcceptanceCheckEvidence(
                check_id="compatibility",
                started_at=started_at,
                ended_at=ended_at,
                command=command,
                result=result,
                exit_code=outcome.exit_code,
                **_captured_output(outcome),
            ),
        )
        return (
            AcceptanceCheck(
                check_id="compatibility",
                criterion=(
                    "Frozen OpenAPI, supported artifacts, and required lineage match."
                ),
                mandatory=True,
                result=result,
                evidence_class=AcceptanceEvidenceClass.RETAINED_REAL,
                commands=(shlex.join(command),),
                evidence=(evidence,),
                details=_result_detail(result, outcome.exit_code),
            ),
            manifest_sha256,
            historical_count,
        )

    @staticmethod
    def _unverified_checks() -> tuple[AcceptanceCheck, ...]:
        values = (
            (
                "real_service_suite",
                "Approved kind, Prometheus, Qdrant, and Qwen3 workflow passes.",
                "approval-gated real-service suite was not run",
            ),
            (
                "real_cleanup",
                "Real-service resources and contained artifact roots are cleaned up.",
                "real-service cleanup cannot be verified without the approved suite",
            ),
        )
        return tuple(
            AcceptanceCheck(
                check_id=check_id,
                criterion=criterion,
                mandatory=True,
                result=AcceptanceCheckResult.UNVERIFIED,
                evidence_class=AcceptanceEvidenceClass.FRESH_REAL,
                commands=(detail,),
                details=detail,
            )
            for check_id, criterion, detail in values
        )

    def _persist_evidence(
        self, directory: Path, evidence: AcceptanceCheckEvidence
    ) -> AcceptanceArtifactEvidence:
        path = directory / f"{evidence.check_id}.json"
        temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
        content = (evidence.model_dump_json(indent=2) + "\n").encode()
        try:
            with temporary.open("xb") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.link(temporary, path)
            temporary.unlink()
        except OSError as error:
            with suppress(OSError):
                temporary.unlink(missing_ok=True)
            raise AcceptanceHarnessError(
                f"could not persist acceptance evidence: {error}"
            ) from error
        return AcceptanceArtifactEvidence(
            artifact_path=self._relative_artifact_path(path),
            artifact_sha256=hashlib.sha256(content).hexdigest(),
        )

    def _relative_artifact_path(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.project_root).as_posix()
        except ValueError as error:
            raise AcceptanceHarnessError(
                "acceptance artifact is outside the project root"
            ) from error

    def _now(self) -> datetime:
        value = self.clock()
        if value.tzinfo is None:
            raise AcceptanceHarnessError("acceptance clock returned a naive timestamp")
        return value.astimezone(UTC)


def _timeout_bytes(value: bytes | str | None) -> bytes:
    if value is None:
        return b""
    return value if isinstance(value, bytes) else value.encode()


def _command_result(outcome: CommandOutcome) -> AcceptanceCheckResult:
    if outcome.exit_code is None:
        return AcceptanceCheckResult.UNVERIFIED
    if (
        len(outcome.stdout) > MAX_CAPTURE_BYTES
        or len(outcome.stderr) > MAX_CAPTURE_BYTES
    ):
        return AcceptanceCheckResult.INCONCLUSIVE
    return (
        AcceptanceCheckResult.PASSED
        if outcome.exit_code == 0
        else AcceptanceCheckResult.FAILED
    )


def _captured_output(outcome: CommandOutcome) -> dict[str, object]:
    stdout = redact_sensitive_text(
        outcome.stdout[:MAX_CAPTURE_BYTES].decode(errors="replace")
    ).encode()
    stderr = redact_sensitive_text(
        outcome.stderr[:MAX_CAPTURE_BYTES].decode(errors="replace")
    ).encode()
    truncated = (
        len(outcome.stdout) > MAX_CAPTURE_BYTES
        or len(outcome.stderr) > MAX_CAPTURE_BYTES
    )
    return {
        "stdout": stdout.decode(),
        "stderr": stderr.decode(),
        "stdout_bytes": len(outcome.stdout) if truncated else len(stdout),
        "stderr_bytes": len(outcome.stderr) if truncated else len(stderr),
        "stdout_sha256": hashlib.sha256(stdout).hexdigest(),
        "stderr_sha256": hashlib.sha256(stderr).hexdigest(),
        "output_truncated": truncated,
    }


def _result_detail(result: AcceptanceCheckResult, exit_code: int | None) -> str:
    if result is AcceptanceCheckResult.PASSED:
        return "Check passed with exit code 0."
    if result is AcceptanceCheckResult.UNVERIFIED:
        return "Check could not start and has no exit code."
    if result is AcceptanceCheckResult.INCONCLUSIVE:
        return "Check output exceeded the evidence capture bound."
    return f"Check failed with exit code {exit_code}."
