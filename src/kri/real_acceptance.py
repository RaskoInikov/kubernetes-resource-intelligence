"""Approval-gated orchestration for the bounded M17 real-service plan."""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Callable, Mapping
from contextlib import suppress
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal, Protocol
from uuid import uuid4

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    ValidationError,
    model_validator,
)

from kri.acceptance import AcceptanceReportStore
from kri.compatibility import canonical_json_digest, load_compatibility_manifest
from kri.contracts import (
    OBSERVATION_ID_PATTERN,
    AcceptanceArtifactEvidence,
    AcceptanceCheck,
    AcceptanceCheckEvidence,
    AcceptanceCheckResult,
    AcceptanceDecision,
    AcceptanceEvidenceClass,
    AcceptanceReport,
    VerificationStatus,
)
from kri.safety import redact_sensitive_text

PLAN_ID = "m17-real-service-acceptance-20261129-v7"
PLAN_SHA256 = "268dac93ba5cb3027110a5f4082bc9c8ab39b053d1d3a4a4e5635cbe25f137b1"
PLAN_PATH = Path("docs/M17_REAL_SERVICE_ACCEPTANCE_SESSION_PLAN_V7.md")
OFFLINE_REPORT_ID = "m17-offline-20261119-02"
CONTAINED_ROOT = Path(".kri-state/acceptance-real") / PLAN_ID
MAX_GATE_FILE_BYTES = 2 * 1024 * 1024
STOP_DIAGNOSTIC_POLICY_VERSION = "1.1"
ACTION_DIAGNOSTICS_KEY = "_action_diagnostics"
MAX_ACTION_DIAGNOSTIC_MESSAGE_CHARS = 512
G1_APPROVAL_SCOPE = (
    "P1: start exactly one repository-root .venv/bin/kri-api process on "
    "127.0.0.1:8000; execute G1 once; stop only the owned process; stop before "
    "G2 or G3."
)

V1_PRESERVED_FILE_SHA256 = {
    "docs/M17_REAL_SERVICE_ACCEPTANCE_PLAN_V1.md": (
        "8bf6ffedd5374a4ccbf1daaac4459a7c95f1f4d658ca9738fe2dd8a7873edd8d"
    ),
    (
        ".kri-state/acceptance-real/"
        "m17-real-service-acceptance-20261119-v1/approvals/g1.json"
    ): "6a28b6354bc9ebaf4278f40b4cde842601492a4add10c2988f61948d333f53f4",
    (
        ".kri-state/acceptance-real/"
        "m17-real-service-acceptance-20261119-v1/evidence/g1.json"
    ): "9965a141901b73f41b65c23a998bee60ba01e7630065d0e8886af0819b61f48b",
    "docs/M17_G1_READ_ONLY_RESULT_V1.md": (
        "41d07f2fa1b1ab7ef953dee21b069fbf0303c556b31806a2d8f491e6369553ee"
    ),
    "docs/M17_REAL_SERVICE_ACCEPTANCE_PLAN_V2.md": (
        "58134428bac8a17b11cf189ab61d9944377ca178902b12372cb2c7fb38557a57"
    ),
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
    "docs/M17_P1_G1_RESULT_V2.md": (
        "99297936213964b9c54d85e3ee7f2543ce89464d6926bb0bbf744e1172801fb5"
    ),
    "docs/M17_REAL_SERVICE_ACCEPTANCE_RECOVERY_PLAN_V3.md": (
        "62be2feaa29a1c828e08d3cf55de49676a18487e830e584f7240cb6449fdb079"
    ),
    (
        ".kri-state/dependency-restoration/approvals/"
        "m17-dependency-restoration-20261127-v2.json"
    ): "86ebd1d8782b6d8543698c5b5a4798adf5cdae0c898861d4cc8dc05bdc129811",
    (
        ".kri-state/dependency-restoration/evidence/"
        "m17-dependency-restoration-20261127-v2.json"
    ): "1bcd91ff4059f3499f33afaf46f67022f5007df6caff4c52ab99db8ab537745e",
    (
        ".kri-state/acceptance-real/"
        "m17-real-service-acceptance-20261126-v3/approvals/g1.json"
    ): "89b9dca48ce87495b632316ea2728075e64f47d652974db156e5ec8175f1c7e9",
    (
        ".kri-state/acceptance-real/"
        "m17-real-service-acceptance-20261126-v3/evidence/g1.json"
    ): "e7537ebb40183965fe281a4637579f3d51b65f20b09602acb47f6e383cbda7c2",
    "docs/M17_REAL_SERVICE_ACCEPTANCE_RECOVERY_PLAN_V4.md": (
        "553a3233ca8f38fcdb4e7ecbf7336a4264c8c64cd006cd373d8aee4f04e2e2ad"
    ),
    (
        ".kri-state/dependency-restoration/approvals/"
        "m17-dependency-restoration-20261129-v2.json"
    ): "e7f802676584d5208347ebc2ae0eeae836565f30790e1c2f87751755a4a64b61",
    (
        ".kri-state/dependency-restoration/evidence/"
        "m17-dependency-restoration-20261129-v2.json"
    ): "76c8a94f4ff1a6039f0ae0ef1c8966871c0247db1a12ef7b61b6700072a9be5c",
    (
        ".kri-state/acceptance-real/"
        "m17-real-service-acceptance-20261129-v4/approvals/g1.json"
    ): "de57751d28f7b4fd55e001aa17fd464e5ba8e3bf7db155a02b7979c563f558b1",
    (
        ".kri-state/acceptance-real/"
        "m17-real-service-acceptance-20261129-v4/evidence/g1.json"
    ): "9bc54513ba4e6f9dfb105e678ab2c5e294cac724771be01159551754a9d2d218",
    (
        ".kri-state/acceptance-real/"
        "m17-real-service-acceptance-20261129-v4/approvals/g2.json"
    ): "018cb05892cb55deb6a974b849d100c9b6d550e0b58a75a5d95245521e4618be",
    (
        ".kri-state/acceptance-real/"
        "m17-real-service-acceptance-20261129-v4/evidence/g2.json"
    ): "07e2546f7e867370de0ca3c58ad14a60c5af66f89ed8434c91af6cbfa0604c2e",
    "docs/M17_REAL_SERVICE_ACCEPTANCE_SESSION_PLAN_V5.md": (
        "34ddd6326cec8b053fc9799f94ee2e97bfa61909a6a9077362e43901df8b361f"
    ),
    (
        ".kri-state/acceptance-real/"
        "m17-real-service-acceptance-20261129-v5/session-approval.json"
    ): "1ef95c8e675b9f6fe248fa76763dae6e1929168aa026e55262f4f3618f951d9d",
    (
        ".kri-state/dependency-restoration/approvals/"
        "m17-dependency-restoration-20261129-v2-r2.json"
    ): "5c39ff807b59c990bd837fa09faf2c2492194c7c4be20c20bb52c1aaae9184d9",
    (
        ".kri-state/dependency-restoration/evidence/"
        "m17-dependency-restoration-20261129-v2-r2.json"
    ): "25b5f851ea7b0d77333467f62c860aafef4942326556ed80d47251b9b4250bbe",
    (
        ".kri-state/acceptance-real/"
        "m17-real-service-acceptance-20261129-v5/approvals/g1.json"
    ): "795fb8b8d4b9b0175671ef15f3492091439b69ea003ba4263bc9b9a5aa4bde04",
    (
        ".kri-state/acceptance-real/"
        "m17-real-service-acceptance-20261129-v5/evidence/g1.json"
    ): "e53627d372b2fc011db2bfe2f94400601c77d8e6fc1962df8085813853408fc5",
    (
        ".kri-state/acceptance-real/"
        "m17-real-service-acceptance-20261129-v5/approvals/g2.json"
    ): "6ddb0f3f799ce67e7e9bfbca94324c3913844f1a5043d328f4e4fb20d625e09e",
    (
        ".kri-state/acceptance-real/"
        "m17-real-service-acceptance-20261129-v5/evidence/g2.json"
    ): "eec40a3b4e22da364c36ccb7df7a0b51149c24718f15b3a8c24051a402b11f41",
    "docs/M17_REAL_SERVICE_ACCEPTANCE_SESSION_PLAN_V6.md": (
        "d7c9486395f8eeb6ffea2695aa2275ab289a1004ed056e39d424cf0afdd2f634"
    ),
    (
        ".kri-state/acceptance-real/"
        "m17-real-service-acceptance-20261129-v6/session-approval.json"
    ): "1ce29d8596136d05e815477c4752b79cbc2e08270dbb8af917c8877823a6dd8e",
    (
        ".kri-state/dependency-restoration/approvals/"
        "m17-dependency-restoration-20261129-v2-r3.json"
    ): "8de8bc5d43e24ef9b602f935484de5f73c59136fec7837d4bc9c8dadd58267ff",
    (
        ".kri-state/dependency-restoration/evidence/"
        "m17-dependency-restoration-20261129-v2-r3.json"
    ): "468d324ff738bc38665caf913c647bfffcc6e404739bdc68e252f7e18874b450",
    (
        ".kri-state/acceptance-real/"
        "m17-real-service-acceptance-20261129-v6/approvals/g1.json"
    ): "6cb89c1f37e9b34a22044665b373c3f70b422272dfaa690f8ee0f4d59eaf54f8",
    (
        ".kri-state/acceptance-real/"
        "m17-real-service-acceptance-20261129-v6/evidence/g1.json"
    ): "631896d71aa1a8faa3af59d128fd336fb452be4aa287d401801f316b09a7b406",
    (
        ".kri-state/acceptance-real/"
        "m17-real-service-acceptance-20261129-v6/approvals/g2.json"
    ): "d45f5b2d899cf950d066dc260938efa0a37003bfc0af194c41b127099c46fd74",
    (
        ".kri-state/acceptance-real/"
        "m17-real-service-acceptance-20261129-v6/evidence/g2.json"
    ): "f582db4d6b4488a18425e3575a9388e8f2d62059c877d34617e1e7e31705054e",
}
V1_EVIDENCE_CANONICAL_SHA256 = (
    "955a798261e23b16e9481586f32550ea61eecc00b88aeeed48fcecfb8265b137"
)
Q1_V3_EVIDENCE_PATH = Path(
    ".kri-state/qdrant-reconstruction/evidence/m17-qdrant-verification-20261127-v3.json"
)
Q1_V3_EVIDENCE_SHA256 = (
    "13033996918a1e0caa315123e6ef2c8594f530991a8eb625cacc960057770d55"
)
Q1_V3_EVIDENCE_FILE_SHA256 = (
    "e02b55bcf614f13af58e2dcaef5e9b1294f37ff1bd2794c45c1dd9c3dc96c867"
)
D1_EVIDENCE_PATH = Path(
    ".kri-state/dependency-restoration/evidence/"
    "m17-dependency-restoration-20261129-v2.json"
)
D1_EVIDENCE_SHA256 = "419835066b53cb494dbb9f3d245af1f3911b8892c3e39a06da754eaccebf7a8e"
D1_EVIDENCE_FILE_SHA256 = (
    "76c8a94f4ff1a6039f0ae0ef1c8966871c0247db1a12ef7b61b6700072a9be5c"
)
REAL_RUNNER_PATH = Path("scripts/run_m17_real_acceptance.py")
REAL_RUNNER_SHA256 = "619288dfd8882bd4c996b2dcfc87563a94dca5f02b1249b4ea85f662ce955058"

FROZEN_FILE_SHA256 = {
    "results/m12-verification/m12-qwen3-4b-rag-off-20261103h.json": (
        "d6da769e360dc4bde18a6c60fb8fee0d6e006d056a465810ab76315816d235ef"
    ),
    "results/m13-evaluation/m13-final-20261105.json": (
        "640235f42e11da4ed781d1fe00054370d8a1a5037e91e5e086164f708a665c7f"
    ),
    "evaluation/m14-local-cpu-limit-report-v6-policy-1-1.json": (
        "fe256b953da80905530f44e702309356cb8e0dc65114824d58ed1f632de7136c"
    ),
    "results/effectiveness/m14-kri-workload-cpu-limit-20261109-v4-audited.json": (
        "6645be759284aecfcaa1ffd4fbff27d473c11be435a4fb46440a277af6065dd3"
    ),
}
COMPATIBILITY_SHA256 = (
    "c1f760c47e34edb459426205f4719b4a8e0f70dcf24df55298a5bb282bfb9a62"
)
OFFLINE_REPORT_SHA256 = (
    "8fff872bdd0ca3f1d65bfa3c845b6ce31e801917924b16cfa751d2bcc8bcc091"
)


class RealAcceptanceError(RuntimeError):
    """The real-service runner stopped before it could claim a passing gate."""


class RealAcceptanceGate(StrEnum):
    G1 = "g1"
    G2 = "g2"
    G3 = "g3"


class GateStatus(StrEnum):
    PASSED = "passed"
    STOPPED = "stopped"


class GateActionOutcome(StrEnum):
    COMPLETED = "completed"
    FAILED = "failed"


class P1Status(StrEnum):
    PASSED = "passed"
    STOPPED = "stopped"


class GateAction(StrEnum):
    FROZEN_EVIDENCE = "frozen_evidence"
    API_HEALTH = "api_health"
    API_READINESS = "api_readiness"
    KUBERNETES_BASELINE = "kubernetes_baseline"
    PROMETHEUS_READINESS = "prometheus_readiness"
    QDRANT_READINESS = "qdrant_readiness"
    QDRANT_COLLECTION = "qdrant_collection"
    OLLAMA_MODEL = "ollama_model"
    API_START = "api_start"
    WORKLOAD_READ = "workload_read"
    METRICS_RANGE_READ = "metrics_range_read"
    RAG_READ = "rag_read"
    ARTIFACT_READ = "artifact_read"
    LINEAGE_READ = "lineage_read"
    RECOVERY_SEED = "recovery_seed"
    API_RESTART = "api_restart"
    RECOVERY_READ_FIRST = "recovery_read_first"
    RECOVERY_READ_STABLE = "recovery_read_stable"
    API_STOP = "api_stop"
    KUBERNETES_CLEANUP_READ = "kubernetes_cleanup_read"
    QDRANT_CLEANUP_READ = "qdrant_cleanup_read"
    OLLAMA_CLEANUP_READ = "ollama_cleanup_read"
    ARTIFACT_CLEANUP_READ = "artifact_cleanup_read"
    DEPENDENCY_STOP = "dependency_stop"


ACTION_SEQUENCE: Mapping[RealAcceptanceGate, tuple[GateAction, ...]] = {
    RealAcceptanceGate.G1: (
        GateAction.FROZEN_EVIDENCE,
        GateAction.API_HEALTH,
        GateAction.API_READINESS,
        GateAction.KUBERNETES_BASELINE,
        GateAction.PROMETHEUS_READINESS,
        GateAction.QDRANT_READINESS,
        GateAction.QDRANT_COLLECTION,
        GateAction.OLLAMA_MODEL,
    ),
    RealAcceptanceGate.G2: (
        GateAction.FROZEN_EVIDENCE,
        GateAction.RECOVERY_SEED,
        GateAction.API_START,
        GateAction.API_HEALTH,
        GateAction.API_READINESS,
        GateAction.WORKLOAD_READ,
        GateAction.METRICS_RANGE_READ,
        GateAction.RAG_READ,
        GateAction.ARTIFACT_READ,
        GateAction.LINEAGE_READ,
        GateAction.RECOVERY_READ_FIRST,
        GateAction.API_RESTART,
        GateAction.RECOVERY_READ_STABLE,
        GateAction.KUBERNETES_BASELINE,
        GateAction.QDRANT_COLLECTION,
        GateAction.OLLAMA_MODEL,
    ),
    RealAcceptanceGate.G3: (
        GateAction.FROZEN_EVIDENCE,
        GateAction.API_STOP,
        GateAction.KUBERNETES_CLEANUP_READ,
        GateAction.QDRANT_CLEANUP_READ,
        GateAction.OLLAMA_CLEANUP_READ,
        GateAction.ARTIFACT_CLEANUP_READ,
        GateAction.DEPENDENCY_STOP,
    ),
}
ALLOWED_ACTIONS: Mapping[RealAcceptanceGate, frozenset[GateAction]] = {
    gate: frozenset(sequence) for gate, sequence in ACTION_SEQUENCE.items()
}

REQUIRED_CHECKS: Mapping[RealAcceptanceGate, frozenset[str]] = {
    RealAcceptanceGate.G1: frozenset(
        {
            "frozen_evidence_valid",
            "dependencies_ready",
            "workload_ready",
            "no_active_load_jobs",
            "identities_match",
            "secret_free",
        }
    ),
    RealAcceptanceGate.G2: frozenset(
        {
            "frozen_evidence_valid",
            "api_ready",
            "metrics_bounded",
            "rag_read_only",
            "artifacts_match",
            "recovery_reconciled",
            "terminal_stable",
            "no_external_mutation",
            "baseline_stable",
            "secret_free",
        }
    ),
    RealAcceptanceGate.G3: frozenset(
        {
            "frozen_evidence_valid",
            "process_stopped",
            "baseline_stable",
            "dependencies_unchanged",
            "artifact_set_unchanged",
            "no_external_mutation",
            "evidence_valid",
            "secret_free",
        }
    ),
}


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class RealAcceptanceApproval(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    approval_id: str
    gate: RealAcceptanceGate
    plan_id: str
    plan_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    prior_evidence_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    g1_evidence_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    approver: str = Field(min_length=1, max_length=200)
    approved_at: datetime
    report_id: str | None = None
    scope: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def approval_matches_gate(self) -> RealAcceptanceApproval:
        if self.plan_id != PLAN_ID or self.plan_sha256 != PLAN_SHA256:
            raise ValueError("approval does not bind the exact plan")
        if self.approved_at.tzinfo is None:
            raise ValueError("approval timestamp must include a timezone")
        if self.gate is RealAcceptanceGate.G1:
            if (
                self.prior_evidence_sha256 is not None
                or self.g1_evidence_sha256 is not None
                or self.report_id is not None
            ):
                raise ValueError("G1 approval cannot bind gate evidence or a report")
            if self.scope != G1_APPROVAL_SCOPE:
                raise ValueError("G1 approval does not authorize the exact P1 scope")
        elif self.prior_evidence_sha256 is None:
            raise ValueError("G2/G3 approval must bind prior evidence")
        if self.gate is RealAcceptanceGate.G3:
            if (
                self.g1_evidence_sha256 is None
                or self.g1_evidence_sha256 == self.prior_evidence_sha256
                or self.report_id is None
                or OBSERVATION_ID_PATTERN.fullmatch(self.report_id) is None
                or self.scope is not None
            ):
                raise ValueError(
                    "G3 approval requires distinct G1/G2 evidence and a safe report ID"
                )
        elif self.gate is RealAcceptanceGate.G2 and (
            self.g1_evidence_sha256 is not None
            or self.report_id is not None
            or self.scope is not None
        ):
            raise ValueError("only G3 approval may bind G1 and name the final report")
        return self


class P1StartupRecord(StrictModel):
    """Immutable outcome of the separately approved G1 startup precondition."""

    schema_version: Literal["1.0"] = "1.0"
    plan_id: str
    plan_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    approval_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    started_at: datetime
    ended_at: datetime
    command: tuple[str, ...]
    working_directory: str
    pid: int | None = Field(default=None, gt=0)
    process_start_ticks: int | None = Field(default=None, ge=0)
    listener_verified: bool
    cleanup_verified: bool
    stdout: str = Field(default="", max_length=4096)
    stderr: str = Field(default="", max_length=4096)
    status: P1Status
    stop_reasons: tuple[str, ...] = ()

    @model_validator(mode="after")
    def record_is_consistent(self) -> P1StartupRecord:
        if self.plan_id != PLAN_ID or self.plan_sha256 != PLAN_SHA256:
            raise ValueError("P1 record does not bind the exact plan")
        if self.started_at.tzinfo is None or self.ended_at.tzinfo is None:
            raise ValueError("P1 timestamps must include a timezone")
        if self.ended_at < self.started_at:
            raise ValueError("P1 cannot end before it starts")
        if self.command != (".venv/bin/kri-api",):
            raise ValueError("P1 command differs from the approved executable")
        passed = (
            self.pid is not None
            and self.process_start_ticks is not None
            and self.listener_verified
            and self.cleanup_verified
            and not self.stop_reasons
        )
        if (self.status is P1Status.PASSED) != passed:
            raise ValueError("P1 status does not match startup and cleanup evidence")
        return self


class P1StartupEnvelope(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    record_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    record: P1StartupRecord

    @model_validator(mode="after")
    def digest_matches(self) -> P1StartupEnvelope:
        if canonical_json_digest(self.record) != self.record_sha256:
            raise ValueError("P1 record digest does not match")
        return self


class GateActionDiagnostic(StrictModel):
    action: GateAction
    outcome: GateActionOutcome
    error_type: str | None = Field(default=None, max_length=100)
    message: str | None = Field(
        default=None, max_length=MAX_ACTION_DIAGNOSTIC_MESSAGE_CHARS
    )
    http_status: int | None = Field(default=None, ge=100, le=599)

    @model_validator(mode="after")
    def outcome_matches_error(self) -> GateActionDiagnostic:
        has_error = self.error_type is not None and self.message is not None
        if (self.outcome is GateActionOutcome.FAILED) != has_error:
            raise ValueError("failed action diagnostics require a bounded error")
        if self.outcome is GateActionOutcome.COMPLETED and self.http_status is not None:
            raise ValueError(
                "completed action diagnostics cannot have HTTP failure status"
            )
        return self


class GateExecution(StrictModel):
    actions: tuple[GateAction, ...]
    checks: dict[str, bool]
    observations: dict[str, JsonValue]
    diagnostics: tuple[GateActionDiagnostic, ...] = ()


class GateActionExecutionError(RealAcceptanceError):
    """Carry bounded partial action evidence across the backend boundary."""

    def __init__(
        self, execution: GateExecution, diagnostic: GateActionDiagnostic
    ) -> None:
        self.execution = execution
        self.diagnostic = diagnostic
        super().__init__(f"{diagnostic.error_type}: {diagnostic.message}")


class RealAcceptanceGateEvidence(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    plan_id: str
    plan_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    gate: RealAcceptanceGate
    approval_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    prior_evidence_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    g1_evidence_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    started_at: datetime
    ended_at: datetime
    status: GateStatus
    actions: tuple[GateAction, ...]
    checks: dict[str, bool]
    observations: dict[str, JsonValue]
    stop_reasons: tuple[str, ...] = ()

    @model_validator(mode="after")
    def evidence_is_consistent(self) -> RealAcceptanceGateEvidence:
        if self.plan_id != PLAN_ID or self.plan_sha256 != PLAN_SHA256:
            raise ValueError("gate evidence does not bind the exact plan")
        if self.gate is RealAcceptanceGate.G1 and (
            self.prior_evidence_sha256 is not None
            or self.g1_evidence_sha256 is not None
        ):
            raise ValueError("G1 evidence cannot bind earlier gates")
        if self.gate is RealAcceptanceGate.G2 and (
            self.prior_evidence_sha256 is None or self.g1_evidence_sha256 is not None
        ):
            raise ValueError("G2 evidence must bind only G1 as its prior gate")
        if self.gate is RealAcceptanceGate.G3 and (
            self.prior_evidence_sha256 is None
            or self.g1_evidence_sha256 is None
            or self.prior_evidence_sha256 == self.g1_evidence_sha256
        ):
            raise ValueError("G3 evidence must bind distinct G1 and G2 evidence")
        if self.started_at.tzinfo is None or self.ended_at.tzinfo is None:
            raise ValueError("gate evidence timestamps must include a timezone")
        if self.ended_at < self.started_at:
            raise ValueError("gate evidence cannot end before it starts")
        expected = REQUIRED_CHECKS[self.gate]
        passed = (
            set(self.checks) == expected
            and all(self.checks.values())
            and self.actions == ACTION_SEQUENCE[self.gate]
            and len(self.actions) == len(set(self.actions))
            and not self.stop_reasons
        )
        if (self.status is GateStatus.PASSED) != passed:
            raise ValueError("gate status does not match checks, actions, or stops")
        return self


class RealAcceptanceGateEnvelope(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    evidence: RealAcceptanceGateEvidence

    @model_validator(mode="after")
    def digest_matches(self) -> RealAcceptanceGateEnvelope:
        if canonical_json_digest(self.evidence) != self.evidence_sha256:
            raise ValueError("real-service evidence digest does not match")
        return self


class RealAcceptanceBackend(Protocol):
    def execute(
        self,
        gate: RealAcceptanceGate,
        prior: RealAcceptanceGateEvidence | None,
    ) -> GateExecution: ...


class GateActionResult(StrictModel):
    checks: dict[str, bool] = Field(default_factory=dict)
    observations: dict[str, JsonValue] = Field(default_factory=dict)


class RealServiceTransport(Protocol):
    """Narrow live boundary; implementations cannot select their own actions."""

    def perform(
        self,
        gate: RealAcceptanceGate,
        action: GateAction,
        prior: RealAcceptanceGateEvidence | None,
    ) -> GateActionResult: ...


class PlanGateBackend:
    """Execute exactly the plan's fixed action allowlist in stable order."""

    def __init__(self, transport: RealServiceTransport) -> None:
        self.transport = transport

    def execute(
        self,
        gate: RealAcceptanceGate,
        prior: RealAcceptanceGateEvidence | None,
    ) -> GateExecution:
        checks: dict[str, bool] = {}
        observations: dict[str, Any] = {}
        completed: list[GateAction] = []
        diagnostics: list[GateActionDiagnostic] = []
        for action in ACTION_SEQUENCE[gate]:
            try:
                result = self.transport.perform(gate, action, prior)
                overlap = set(checks) & set(result.checks)
                if overlap:
                    raise RealAcceptanceError(
                        "transport returned duplicate check evidence"
                    )
            except Exception as error:
                diagnostic = _failed_action_diagnostic(action, error)
                diagnostics.append(diagnostic)
                observations[ACTION_DIAGNOSTICS_KEY] = {
                    "policy_version": STOP_DIAGNOSTIC_POLICY_VERSION,
                    "records": [item.model_dump(mode="json") for item in diagnostics],
                }
                execution = GateExecution(
                    actions=tuple(completed),
                    checks=checks,
                    observations=observations,
                    diagnostics=tuple(diagnostics),
                )
                raise GateActionExecutionError(execution, diagnostic) from error
            checks.update(result.checks)
            observations[action.value] = result.observations
            completed.append(action)
            diagnostics.append(
                GateActionDiagnostic(
                    action=action,
                    outcome=GateActionOutcome.COMPLETED,
                )
            )
        return GateExecution(
            actions=tuple(completed),
            checks=checks,
            observations=observations,
            diagnostics=tuple(diagnostics),
        )


class RealAcceptanceEvidenceStore:
    """Create-only, digest-validating evidence for the three approved gates."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory

    def path(self, gate: RealAcceptanceGate) -> Path:
        return self.directory / f"{gate.value}.json"

    def save(self, evidence: RealAcceptanceGateEvidence) -> Path:
        envelope = RealAcceptanceGateEnvelope(
            evidence_sha256=canonical_json_digest(evidence), evidence=evidence
        )
        path = self.path(evidence.gate)
        temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
        content = envelope.model_dump_json(indent=2) + "\n"
        if len(content.encode()) > MAX_GATE_FILE_BYTES:
            raise RealAcceptanceError("real-service evidence exceeds the size limit")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with temporary.open("x", encoding="utf-8") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.link(temporary, path)
            temporary.unlink()
        except OSError as error:
            with suppress(OSError):
                temporary.unlink(missing_ok=True)
            raise RealAcceptanceError(
                f"could not persist gate evidence: {error}"
            ) from error
        return path

    def load(self, gate: RealAcceptanceGate) -> RealAcceptanceGateEnvelope:
        path = self.path(gate)
        try:
            if path.is_symlink():
                raise RealAcceptanceError("real-service evidence cannot be a symlink")
            if path.stat().st_size > MAX_GATE_FILE_BYTES:
                raise RealAcceptanceError(
                    "real-service evidence exceeds the size limit"
                )
            return RealAcceptanceGateEnvelope.model_validate_json(path.read_text())
        except FileNotFoundError as error:
            raise RealAcceptanceError(
                f"missing prior gate evidence: {gate.value}"
            ) from error
        except (OSError, ValidationError) as error:
            raise RealAcceptanceError(f"invalid gate evidence: {error}") from error


class P1StartupStore:
    """Create-only, digest-validating record for the V2 G1 precondition."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def save(self, record: P1StartupRecord) -> Path:
        envelope = P1StartupEnvelope(
            record_sha256=canonical_json_digest(record), record=record
        )
        temporary = self.path.with_name(f".{self.path.name}.{uuid4().hex}.tmp")
        content = envelope.model_dump_json(indent=2) + "\n"
        if len(content.encode()) > MAX_GATE_FILE_BYTES:
            raise RealAcceptanceError("P1 record exceeds the size limit")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with temporary.open("x", encoding="utf-8") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.link(temporary, self.path)
            temporary.unlink()
        except OSError as error:
            with suppress(OSError):
                temporary.unlink(missing_ok=True)
            raise RealAcceptanceError(
                f"could not persist P1 record: {error}"
            ) from error
        return self.path

    def load(self) -> P1StartupEnvelope:
        try:
            if self.path.is_symlink():
                raise RealAcceptanceError("P1 record cannot be a symlink")
            if self.path.stat().st_size > MAX_GATE_FILE_BYTES:
                raise RealAcceptanceError("P1 record exceeds the size limit")
            return P1StartupEnvelope.model_validate_json(self.path.read_text())
        except FileNotFoundError as error:
            raise RealAcceptanceError("missing P1 record") from error
        except (OSError, ValidationError) as error:
            raise RealAcceptanceError(f"invalid P1 record: {error}") from error


class RealAcceptanceRunner:
    """Validate approval/evidence chaining and execute one bounded gate."""

    def __init__(
        self,
        project_root: Path,
        backend: RealAcceptanceBackend,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        d1_evidence_path: Path = D1_EVIDENCE_PATH,
        d1_evidence_sha256: str = D1_EVIDENCE_SHA256,
        d1_evidence_file_sha256: str = D1_EVIDENCE_FILE_SHA256,
    ) -> None:
        self.project_root = project_root.resolve()
        self.backend = backend
        self.clock = clock
        self.d1_evidence_path = d1_evidence_path
        self.d1_evidence_sha256 = d1_evidence_sha256
        self.d1_evidence_file_sha256 = d1_evidence_file_sha256
        self.contained_root = (self.project_root / CONTAINED_ROOT).resolve()
        self.evidence_store = RealAcceptanceEvidenceStore(
            self.contained_root / "evidence"
        )
        self.report_store = AcceptanceReportStore(self.contained_root / "reports")

    def run(self, approval_path: Path) -> RealAcceptanceGateEnvelope:
        approval, approval_sha256 = self._load_approval(approval_path)
        started_at = self._now()
        try:
            self._validate_frozen_evidence()
            prior = self._prior_evidence(approval)
            execution = self.backend.execute(approval.gate, prior)
            checks = dict(execution.checks)
            checks["frozen_evidence_valid"] = True
            stop_reasons = self._stop_reasons(approval.gate, execution, checks)
            observations = _redacted_json(execution.observations)
        except GateActionExecutionError as error:
            execution = error.execution
            checks = {
                name: bool(execution.checks.get(name, False))
                for name in REQUIRED_CHECKS[approval.gate]
            }
            checks["frozen_evidence_valid"] = True
            action_failure = (
                f"{error.diagnostic.error_type}: {error.diagnostic.message}"
            )
            stop_reasons = tuple(
                dict.fromkeys(
                    (
                        action_failure,
                        *self._stop_reasons(approval.gate, execution, checks),
                    )
                )
            )
            observations = _redacted_json(execution.observations)
        except Exception as error:
            execution = GateExecution(actions=(), checks={}, observations={})
            checks = {
                name: name == "frozen_evidence_valid"
                for name in REQUIRED_CHECKS[approval.gate]
            }
            stop_reasons = (
                f"{type(error).__name__}: {redact_sensitive_text(str(error))}",
            )
            observations = {}
        evidence = RealAcceptanceGateEvidence(
            plan_id=PLAN_ID,
            plan_sha256=PLAN_SHA256,
            gate=approval.gate,
            approval_sha256=approval_sha256,
            prior_evidence_sha256=approval.prior_evidence_sha256,
            g1_evidence_sha256=approval.g1_evidence_sha256,
            started_at=started_at,
            ended_at=self._now(),
            status=GateStatus.STOPPED if stop_reasons else GateStatus.PASSED,
            actions=execution.actions,
            checks=checks,
            observations=observations,
            stop_reasons=stop_reasons,
        )
        self.evidence_store.save(evidence)
        envelope = self.evidence_store.load(approval.gate)
        if (
            evidence.status is GateStatus.PASSED
            and approval.gate is RealAcceptanceGate.G3
        ):
            assert approval.report_id is not None
            self._save_final_report(approval.report_id, envelope)
        return envelope

    def _load_approval(self, path: Path) -> tuple[RealAcceptanceApproval, str]:
        resolved = path.resolve()
        approval_root = (self.contained_root / "approvals").resolve()
        if not resolved.is_relative_to(approval_root) or path.is_symlink():
            raise RealAcceptanceError(
                "approval file must be in the contained approval root and not a symlink"
            )
        try:
            content = path.read_bytes()
            if len(content) > MAX_GATE_FILE_BYTES:
                raise RealAcceptanceError("approval file exceeds the size limit")
            approval = RealAcceptanceApproval.model_validate_json(content)
            expected = approval_root / f"{approval.gate.value}.json"
            if resolved != expected:
                raise RealAcceptanceError("approval filename does not match its gate")
            return approval, hashlib.sha256(content).hexdigest()
        except (OSError, ValidationError) as error:
            raise RealAcceptanceError(f"invalid approval file: {error}") from error

    def _validate_frozen_evidence(self) -> None:
        if _file_sha256(self.project_root / PLAN_PATH) != PLAN_SHA256:
            raise RealAcceptanceError("plan file digest changed")
        if _file_sha256(self.project_root / REAL_RUNNER_PATH) != REAL_RUNNER_SHA256:
            raise RealAcceptanceError("acceptance runner file digest changed")
        for relative, expected in V1_PRESERVED_FILE_SHA256.items():
            if _file_sha256(self.project_root / relative) != expected:
                raise RealAcceptanceError(
                    f"preserved historical evidence changed: {relative}"
                )
        self._validate_v1_stop_evidence()
        self._validate_dependency_evidence()
        for relative, expected in FROZEN_FILE_SHA256.items():
            if _file_sha256(self.project_root / relative) != expected:
                raise RealAcceptanceError(f"frozen artifact digest changed: {relative}")
        manifest = load_compatibility_manifest(
            self.project_root / "evaluation/m17-backend-compatibility-v1-1.json"
        )
        if manifest.manifest_sha256 != COMPATIBILITY_SHA256:
            raise RealAcceptanceError("compatibility manifest digest changed")
        offline = AcceptanceReportStore(
            self.project_root / ".kri-state/acceptance/reports"
        ).load_envelope(OFFLINE_REPORT_ID)
        if offline.report_sha256 != OFFLINE_REPORT_SHA256:
            raise RealAcceptanceError("offline acceptance report digest changed")
        for check in offline.report.checks:
            for reference in check.evidence:
                evidence_path = self.project_root / reference.artifact_path
                if _file_sha256(evidence_path) != reference.artifact_sha256:
                    raise RealAcceptanceError(
                        f"offline evidence digest changed: {reference.artifact_path}"
                    )
                try:
                    AcceptanceCheckEvidence.model_validate_json(
                        evidence_path.read_text(encoding="utf-8")
                    )
                except (OSError, ValidationError) as error:
                    raise RealAcceptanceError(
                        f"offline evidence is invalid: {reference.artifact_path}"
                    ) from error
        offline_checks = tuple(
            item
            for item in offline.report.checks
            if item.evidence_class is not AcceptanceEvidenceClass.FRESH_REAL
        )
        if not offline_checks or any(
            item.result is not AcceptanceCheckResult.PASSED for item in offline_checks
        ):
            raise RealAcceptanceError("offline acceptance criteria are not all passing")

    def _validate_v1_stop_evidence(self) -> None:
        relative = (
            ".kri-state/acceptance-real/"
            "m17-real-service-acceptance-20261119-v1/evidence/g1.json"
        )
        try:
            value = json.loads((self.project_root / relative).read_text())
            evidence = value["evidence"]
            if (
                value["evidence_sha256"] != V1_EVIDENCE_CANONICAL_SHA256
                or canonical_json_digest(evidence) != V1_EVIDENCE_CANONICAL_SHA256
                or evidence["plan_id"] != "m17-real-service-acceptance-20261119-v1"
                or evidence["plan_sha256"]
                != "8bf6ffedd5374a4ccbf1daaac4459a7c95f1f4d658ca9738fe2dd8a7873edd8d"
                or evidence["gate"] != "g1"
                or evidence["status"] != "stopped"
            ):
                raise RealAcceptanceError("preserved V1 STOP evidence is invalid")
        except (OSError, KeyError, TypeError, json.JSONDecodeError) as error:
            raise RealAcceptanceError(
                f"preserved V1 STOP evidence is invalid: {error}"
            ) from error

    def _validate_dependency_evidence(self) -> None:
        values = (
            (
                Q1_V3_EVIDENCE_PATH,
                Q1_V3_EVIDENCE_FILE_SHA256,
                Q1_V3_EVIDENCE_SHA256,
                {"status": "passed", "cleanup_verified": True},
            ),
            (
                self.d1_evidence_path,
                self.d1_evidence_file_sha256,
                self.d1_evidence_sha256,
                {
                    "status": "passed",
                    "dependencies_running": True,
                    "cleanup_required": True,
                },
            ),
        )
        for relative, file_digest, canonical_digest, required in values:
            try:
                path = self.project_root / relative
                if _file_sha256(path) != file_digest:
                    raise RealAcceptanceError(
                        f"dependency evidence file changed: {relative}"
                    )
                envelope = json.loads(path.read_text(encoding="utf-8"))
                evidence = envelope["evidence"]
                if (
                    envelope["evidence_sha256"] != canonical_digest
                    or canonical_json_digest(evidence) != canonical_digest
                    or any(
                        evidence.get(key) != expected
                        for key, expected in required.items()
                    )
                ):
                    raise RealAcceptanceError(
                        f"dependency evidence is invalid: {relative}"
                    )
            except (OSError, KeyError, TypeError, json.JSONDecodeError) as error:
                raise RealAcceptanceError(
                    f"dependency evidence is invalid: {relative}"
                ) from error

    def _prior_evidence(
        self, approval: RealAcceptanceApproval
    ) -> RealAcceptanceGateEvidence | None:
        if approval.gate is RealAcceptanceGate.G1:
            return None
        prior_gate = (
            RealAcceptanceGate.G1
            if approval.gate is RealAcceptanceGate.G2
            else RealAcceptanceGate.G2
        )
        envelope = self.evidence_store.load(prior_gate)
        if (
            approval.gate is RealAcceptanceGate.G2
            and envelope.evidence.status is not GateStatus.PASSED
        ):
            raise RealAcceptanceError("prior gate did not pass")
        if approval.prior_evidence_sha256 != envelope.evidence_sha256:
            raise RealAcceptanceError("approval does not bind exact prior evidence")
        if approval.gate is RealAcceptanceGate.G3:
            g1 = self.evidence_store.load(RealAcceptanceGate.G1)
            if g1.evidence.status is not GateStatus.PASSED:
                raise RealAcceptanceError("G1 evidence did not pass")
            if approval.g1_evidence_sha256 != g1.evidence_sha256:
                raise RealAcceptanceError("approval does not bind exact G1 evidence")
        return envelope.evidence

    @staticmethod
    def _stop_reasons(
        gate: RealAcceptanceGate,
        execution: GateExecution,
        checks: Mapping[str, bool],
    ) -> tuple[str, ...]:
        reasons: list[str] = []
        actions = set(execution.actions)
        if len(actions) != len(execution.actions):
            reasons.append("duplicate action recorded")
        unexpected_actions = actions - ALLOWED_ACTIONS[gate]
        missing_actions = ALLOWED_ACTIONS[gate] - actions
        if unexpected_actions:
            reasons.append("action outside approved allowlist")
        if missing_actions:
            reasons.append("approved action evidence is incomplete")
        if (
            not unexpected_actions
            and not missing_actions
            and execution.actions != ACTION_SEQUENCE[gate]
        ):
            reasons.append("approved action order differs")
        if set(checks) != REQUIRED_CHECKS[gate]:
            reasons.append("mandatory check set is incomplete or expanded")
        reasons.extend(
            f"mandatory check failed: {name}"
            for name, passed in sorted(checks.items())
            if not passed
        )
        return tuple(reasons)

    def _save_final_report(
        self, report_id: str, g3: RealAcceptanceGateEnvelope
    ) -> None:
        offline = AcceptanceReportStore(
            self.project_root / ".kri-state/acceptance/reports"
        ).load(OFFLINE_REPORT_ID)
        g1 = self.evidence_store.load(RealAcceptanceGate.G1)
        g2 = self.evidence_store.load(RealAcceptanceGate.G2)
        refs = tuple(self._gate_ref(item) for item in (g1, g2, g3))
        real_service_result = (
            AcceptanceCheckResult.PASSED
            if g1.evidence.status is GateStatus.PASSED
            and g2.evidence.status is GateStatus.PASSED
            else AcceptanceCheckResult.FAILED
        )
        checks = (
            *(
                item
                for item in offline.checks
                if item.check_id not in {"real_service_suite", "real_cleanup"}
            ),
            AcceptanceCheck(
                check_id="real_service_suite",
                criterion="Approved bounded real-service workflow passes.",
                mandatory=True,
                result=real_service_result,
                evidence_class=AcceptanceEvidenceClass.FRESH_REAL,
                commands=(f"m17-real-acceptance {PLAN_ID} g1+g2",),
                evidence=refs[:2],
                details=(
                    "G1 readiness and G2 integration/recovery passed."
                    if real_service_result is AcceptanceCheckResult.PASSED
                    else "G1 or G2 stopped; cleanup evidence does not repair it."
                ),
            ),
            AcceptanceCheck(
                check_id="real_cleanup",
                criterion=(
                    "Real-service process and external state cleanup is verified."
                ),
                mandatory=True,
                result=AcceptanceCheckResult.PASSED,
                evidence_class=AcceptanceEvidenceClass.FRESH_REAL,
                commands=(f"m17-real-acceptance {PLAN_ID} g3",),
                evidence=(refs[2],),
                details="G3 cleanup assertions passed.",
            ),
        )
        report = AcceptanceReport(
            suite_version=offline.suite_version,
            report_id=report_id,
            started_at=g1.evidence.started_at,
            ended_at=g3.evidence.ended_at,
            environment={**offline.environment, "mode": "approved-real-service"},
            dependencies=offline.dependencies,
            contract_versions={
                **offline.contract_versions,
                "real_acceptance_gate_evidence": "1.0",
            },
            checks=checks,
            limitations=offline.limitations,
            cleanup_status=VerificationStatus.VERIFIED,
            decision=(
                AcceptanceDecision.ACCEPTED
                if real_service_result is AcceptanceCheckResult.PASSED
                else AcceptanceDecision.NOT_ACCEPTED
            ),
        )
        self.report_store.save(report)

    def _gate_ref(
        self, envelope: RealAcceptanceGateEnvelope
    ) -> AcceptanceArtifactEvidence:
        path = self.evidence_store.path(envelope.evidence.gate)
        return AcceptanceArtifactEvidence(
            artifact_path=path.relative_to(self.project_root).as_posix(),
            artifact_sha256=_file_sha256(path),
        )

    def _now(self) -> datetime:
        value = self.clock()
        if value.tzinfo is None:
            raise RealAcceptanceError("real-service clock returned a naive timestamp")
        return value.astimezone(UTC)


def _failed_action_diagnostic(
    action: GateAction, error: Exception
) -> GateActionDiagnostic:
    message = redact_sensitive_text(str(error))[:MAX_ACTION_DIAGNOSTIC_MESSAGE_CHARS]
    raw_status = getattr(error, "code", None)
    http_status = (
        raw_status if type(raw_status) is int and 100 <= raw_status <= 599 else None
    )
    return GateActionDiagnostic(
        action=action,
        outcome=GateActionOutcome.FAILED,
        error_type=type(error).__name__[:100],
        message=message,
        http_status=http_status,
    )


def _file_sha256(path: Path) -> str:
    try:
        if path.is_symlink():
            raise RealAcceptanceError(f"artifact cannot be a symlink: {path}")
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError as error:
        raise RealAcceptanceError(f"could not read frozen artifact: {path}") from error


def _redacted_json(value: Mapping[str, JsonValue]) -> dict[str, JsonValue]:
    return {key: _redacted_value(item) for key, item in value.items()}


def _redacted_value(value: JsonValue) -> JsonValue:
    if isinstance(value, str):
        return redact_sensitive_text(value)
    if isinstance(value, list):
        return [_redacted_value(item) for item in value]
    if isinstance(value, dict):
        return {key: _redacted_mapping_item(key, item) for key, item in value.items()}
    return value


def _redacted_mapping_item(key: str, value: JsonValue) -> JsonValue:
    if isinstance(value, str):
        labeled = f"{key}: {value}"
        if redact_sensitive_text(labeled) != labeled:
            return "[REDACTED]"
    return _redacted_value(value)


def approval_digest(approval: RealAcceptanceApproval) -> str:
    """Return the canonical digest used by tooling that prepares approvals."""

    return canonical_json_digest(approval)
