"""Fail-closed, verification-only Q1 V3 core."""

from __future__ import annotations

import hashlib
import json
import os
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import Field, ValidationError, model_validator

from kri.compatibility import canonical_json_digest
from kri.knowledge import KnowledgeRepository
from kri.knowledge_index import DeterministicKnowledgeChunker
from kri.model_acquisition import StrictModel
from kri.model_acquisition_a2 import (
    FastEmbedA2EvidenceStore,
    FastEmbedCacheLayoutValidator,
)
from kri.qdrant_reconstruction import (
    A2_EVIDENCE_PATH,
    CONTAINER_ID,
    FINAL_CACHE_PATH,
    FROZEN_SOURCE_SHA256,
    IMAGE,
    M6_COLLECTION,
    POINT_MANIFEST_SHA256,
    TARGET_COLLECTION,
    VOLUME,
    ContainerIdentity,
    QdrantReconstructionError,
    QdrantReconstructionRunner,
    _point_manifest_digest,
    _sha256,
    _snapshot_digest,
)
from scripts.qdrant_reconstruction_v2_core import (
    DockerQdrantReconstructionBackendV2,
)

PLAN_ID = "m17-qdrant-knowledge-verification-20261127-v3"
Q1_ID = "m17-qdrant-verification-20261127-v3"
APPROVAL_ID = "m17-qdrant-verification-approval-20261127-v3"
PLAN_PATH = Path("docs/M17_QDRANT_Q1_V3_VERIFICATION_PLAN.md")
PLAN_SHA256 = "32d945643d4ac30989f50ce9d9e812e8890888c986bc3e00a01223abd3d8cd43"
CORE_PATH = Path("scripts/qdrant_verification_v3_core.py")
CLI_PATH = Path("scripts/run_m17_qdrant_verification_v3.py")
CLI_SHA256 = "a7e44a32f5002296d1bf0cb4a5bd99e1c5379c7fe0545cd4a5e17447da60df9b"
APPROVAL_PATH = Path(
    ".kri-state/qdrant-reconstruction/approvals/"
    "m17-qdrant-verification-20261127-v3.json"
)
EVIDENCE_PATH = Path(
    ".kri-state/qdrant-reconstruction/evidence/m17-qdrant-verification-20261127-v3.json"
)
V2_EVIDENCE_PATH = Path(
    ".kri-state/qdrant-reconstruction/evidence/"
    "m17-qdrant-reconstruction-20261126-v2.json"
)
DIAGNOSTIC_PATH = Path(
    ".kri-state/qdrant-reconstruction/diagnostics/"
    "m17-qdrant-sync-stop-diagnostic-20261127-v1.json"
)
A2_CANONICAL_SHA256 = "e1f73b45b74023e8fac0c6f42cf41bbf3274dacacace386c9f092143960c24da"
A2_FILE_SHA256 = "08d1a37c7bdcae0cc8d524afc9f655a945241913f6a86efa620b3dcd1c6d6cfc"
V2_CANONICAL_SHA256 = "28292e5c5149fcffed85d5f6d6a65acbeb0b1d26ee27eaf1586dcc55718633e9"
V2_FILE_SHA256 = "ca08f98bb6459e0ddba5bde3388b13b882fc33f8230f9c42d67f68e6d5d95e46"
DIAGNOSTIC_CANONICAL_SHA256 = (
    "333c77093da87014a411c8bb8305e54c2d54069ddc664fb5dbe904c6accdf3f7"
)
DIAGNOSTIC_FILE_SHA256 = (
    "66ff59c699331c6154ff6deef0470ad1e3abc8cf2ea7bbae4e62a465ce591e5d"
)
TARGET_SNAPSHOT_SHA256 = (
    "38fe34be3f93094753696c7efa640ac61c0941c930abab5b357018266d43ebf2"
)
M6_SNAPSHOT_SHA256 = "efe659a2a141705004aee4a956e9e39fe8ff9344472761c6aee405fc60fa2a1d"
MAX_RECORD_BYTES = 32_768
APPROVAL_SCOPE = (
    "Q1 V3: revalidate A2, the consumed Q1 V2 STOP, the passing diagnostic, "
    "and frozen 26-point sources; start only retained kic-m6-qdrant; apply "
    "readiness policy 2.0; verify the existing kubernetes_knowledge collection "
    "and protected kubernetes_incident_knowledge_m6 snapshots exactly; stop "
    "only the owned container; persist one create-only record; stop without "
    "embedding, synchronization, repair, retry, deletion, service restoration, "
    "Kubernetes or Prometheus access, D1, or M17 G1-G3."
)


class QdrantVerificationV3Approval(StrictModel):
    schema_version: Literal["3.0"] = "3.0"
    approval_id: str
    q1_id: str
    plan_id: str
    plan_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    gate: Literal["Q1_V3"]
    a2_evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    v2_stop_evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    diagnostic_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    runner_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    cli_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    approver: str = Field(min_length=1, max_length=200)
    approved_at: datetime
    scope: str = Field(max_length=2000)

    @model_validator(mode="after")
    def exact_identity(self) -> QdrantVerificationV3Approval:
        if (
            self.approval_id != APPROVAL_ID
            or self.q1_id != Q1_ID
            or self.plan_id != PLAN_ID
            or self.plan_sha256 != PLAN_SHA256
            or self.a2_evidence_sha256 != A2_CANONICAL_SHA256
            or self.v2_stop_evidence_sha256 != V2_CANONICAL_SHA256
            or self.diagnostic_sha256 != DIAGNOSTIC_CANONICAL_SHA256
            or self.cli_sha256 != CLI_SHA256
            or self.scope != APPROVAL_SCOPE
        ):
            raise ValueError("Q1 V3 approval does not bind the frozen scope")
        return self


class QdrantVerificationV3Evidence(StrictModel):
    schema_version: Literal["3.0"] = "3.0"
    q1_id: str = Q1_ID
    plan_sha256: str = PLAN_SHA256
    approval_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    status: Literal["passed", "stopped"]
    started_at: datetime
    ended_at: datetime
    container_started: bool
    readiness_attempts: int = Field(ge=0)
    target_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    m6_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    cleanup_verified: bool
    sync_count: Literal[0] = 0
    stop_reasons: tuple[str, ...] = Field(max_length=4)

    @model_validator(mode="after")
    def complete_outcome(self) -> QdrantVerificationV3Evidence:
        if self.ended_at < self.started_at:
            raise ValueError("Q1 V3 timestamps are reversed")
        if self.q1_id != Q1_ID or self.plan_sha256 != PLAN_SHA256:
            raise ValueError("Q1 V3 evidence identity changed")
        if self.status == "passed" and (
            self.target_sha256 != TARGET_SNAPSHOT_SHA256
            or self.m6_sha256 != M6_SNAPSHOT_SHA256
            or not self.cleanup_verified
            or self.stop_reasons
        ):
            raise ValueError("passing Q1 V3 evidence is incomplete")
        if self.status == "stopped" and not self.stop_reasons:
            raise ValueError("stopped Q1 V3 evidence requires a reason")
        return self


class QdrantVerificationV3Envelope(StrictModel):
    schema_version: Literal["3.0"] = "3.0"
    evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    evidence: QdrantVerificationV3Evidence

    @model_validator(mode="after")
    def exact_digest(self) -> QdrantVerificationV3Envelope:
        if self.evidence_sha256 != canonical_json_digest(self.evidence):
            raise ValueError("Q1 V3 evidence digest does not match")
        return self


class QdrantVerificationV3Store:
    def __init__(self, path: Path) -> None:
        self.path = path

    def save(
        self, evidence: QdrantVerificationV3Evidence
    ) -> QdrantVerificationV3Envelope:
        envelope = QdrantVerificationV3Envelope(
            evidence_sha256=canonical_json_digest(evidence), evidence=evidence
        )
        content = envelope.model_dump_json(indent=2) + "\n"
        if len(content.encode()) > MAX_RECORD_BYTES:
            raise QdrantReconstructionError("Q1 V3 evidence exceeds size limit")
        temporary = self.path.with_name(f".{self.path.name}.{uuid4().hex}.tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.parent.is_symlink():
                raise QdrantReconstructionError("Q1 V3 evidence root is unsafe")
            with temporary.open("x", encoding="utf-8") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.link(temporary, self.path)
            temporary.unlink()
        except OSError as error:
            with suppress(OSError):
                temporary.unlink(missing_ok=True)
            raise QdrantReconstructionError(
                "could not persist Q1 V3 evidence"
            ) from error
        return envelope


class QdrantVerificationV3Runner:
    def __init__(
        self,
        project_root: Path,
        backend: DockerQdrantReconstructionBackendV2,
    ) -> None:
        self.project_root = project_root.resolve()
        self.backend = backend
        self.store = QdrantVerificationV3Store(self.project_root / EVIDENCE_PATH)

    def run(self, approval_path: Path) -> QdrantVerificationV3Envelope:
        started_at = datetime.now(UTC)
        approval, approval_sha256 = self._load_approval(approval_path)
        self._offline_preflight(approval)
        started = False
        cleanup = False
        target_sha: str | None = None
        m6_sha: str | None = None
        failure: Exception | None = None
        try:
            identity = self.backend.preflight()
            expected = ContainerIdentity(
                container_id=CONTAINER_ID,
                image=IMAGE,
                volume=VOLUME,
                status="exited",
            )
            if identity != expected:
                raise QdrantReconstructionError("Qdrant container identity changed")
            self.backend.start()
            started = True
            self.backend.ready()
            target = self.backend.collection(TARGET_COLLECTION)
            if target is None:
                raise QdrantReconstructionError("verified target collection is absent")
            validator = QdrantReconstructionRunner(self.project_root, self.backend)
            target_sha = validator._validate_target(target)
            if target_sha != TARGET_SNAPSHOT_SHA256:
                raise QdrantReconstructionError("target snapshot identity changed")
            m6 = self.backend.collection(M6_COLLECTION)
            if m6 is None:
                raise QdrantReconstructionError("historical M6 collection is absent")
            m6_sha = _snapshot_digest(m6)
            if m6_sha != M6_SNAPSHOT_SHA256:
                raise QdrantReconstructionError("historical M6 collection changed")
        except Exception as error:
            failure = error
        finally:
            if started:
                try:
                    self.backend.stop()
                    cleanup = self.backend.cleanup_verified()
                    if not cleanup and failure is None:
                        failure = QdrantReconstructionError(
                            "owned Qdrant cleanup was not verified"
                        )
                except Exception as error:
                    cleanup = False
                    if failure is None:
                        failure = error
        status: Literal["passed", "stopped"] = "stopped" if failure else "passed"
        reason = None if failure is None else _bounded_reason(failure)
        reasons = () if reason is None else (reason,)
        evidence = QdrantVerificationV3Evidence(
            approval_sha256=approval_sha256,
            status=status,
            started_at=started_at,
            ended_at=datetime.now(UTC),
            container_started=started,
            readiness_attempts=self.backend.readiness_attempts,
            target_sha256=target_sha,
            m6_sha256=m6_sha,
            cleanup_verified=cleanup,
            stop_reasons=reasons,
        )
        envelope = self.store.save(evidence)
        if failure is not None:
            raise QdrantReconstructionError(reason or "Q1 V3 stopped") from failure
        return envelope

    def _load_approval(self, path: Path) -> tuple[QdrantVerificationV3Approval, str]:
        expected = (self.project_root / APPROVAL_PATH).resolve()
        try:
            if path.resolve() != expected or path.is_symlink():
                raise QdrantReconstructionError("Q1 V3 approval path is invalid")
            content = path.read_bytes()
            if len(content) > MAX_RECORD_BYTES:
                raise QdrantReconstructionError("Q1 V3 approval exceeds size limit")
            return QdrantVerificationV3Approval.model_validate_json(
                content
            ), hashlib.sha256(content).hexdigest()
        except (OSError, ValidationError) as error:
            raise QdrantReconstructionError("invalid Q1 V3 approval") from error

    def _offline_preflight(self, approval: QdrantVerificationV3Approval) -> None:
        if self.store.path.exists():
            raise QdrantReconstructionError("Q1 V3 evidence already exists")
        frozen = {
            PLAN_PATH.as_posix(): PLAN_SHA256,
            V2_EVIDENCE_PATH.as_posix(): V2_FILE_SHA256,
            DIAGNOSTIC_PATH.as_posix(): DIAGNOSTIC_FILE_SHA256,
            A2_EVIDENCE_PATH.as_posix(): A2_FILE_SHA256,
            **FROZEN_SOURCE_SHA256,
        }
        for relative, digest in frozen.items():
            if _sha256(self.project_root / relative) != digest:
                raise QdrantReconstructionError(
                    f"Q1 V3 frozen input changed: {relative}"
                )
        if _sha256(self.project_root / CORE_PATH) != approval.runner_sha256:
            raise QdrantReconstructionError("Q1 V3 runner identity changed")
        if _sha256(self.project_root / CLI_PATH) != approval.cli_sha256:
            raise QdrantReconstructionError("Q1 V3 CLI identity changed")
        self._validate_envelope(V2_EVIDENCE_PATH, V2_CANONICAL_SHA256, "stopped")
        self._validate_envelope(DIAGNOSTIC_PATH, DIAGNOSTIC_CANONICAL_SHA256, "passed")
        a2 = FastEmbedA2EvidenceStore(self.project_root / A2_EVIDENCE_PATH).load()
        if a2.evidence_sha256 != A2_CANONICAL_SHA256 or a2.evidence.status != "passed":
            raise QdrantReconstructionError("A2 evidence is invalid")
        FastEmbedCacheLayoutValidator(self.project_root).validate(
            self.project_root / FINAL_CACHE_PATH
        )
        repository = KnowledgeRepository(self.project_root / "knowledge")
        manifest = repository.load_manifest()
        chunks = DeterministicKnowledgeChunker().chunk(
            repository.load_all(), manifest.repository_version
        )
        if len(chunks) != 26 or _point_manifest_digest(chunks) != POINT_MANIFEST_SHA256:
            raise QdrantReconstructionError("26-point source identity changed")

    def _validate_envelope(
        self, relative: Path, expected_digest: str, expected_status: str
    ) -> None:
        try:
            envelope = json.loads((self.project_root / relative).read_text())
            evidence = envelope["evidence"]
            if (
                envelope["evidence_sha256"] != expected_digest
                or canonical_json_digest(evidence) != expected_digest
                or evidence["status"] != expected_status
            ):
                raise QdrantReconstructionError("Q1 V3 lineage evidence is invalid")
        except (OSError, KeyError, TypeError, json.JSONDecodeError) as error:
            raise QdrantReconstructionError(
                "Q1 V3 lineage evidence is invalid"
            ) from error


def _bounded_reason(error: Exception) -> str:
    return str(error).replace("\n", " ").strip()[:500] or type(error).__name__


def live_runner(project_root: Path) -> QdrantVerificationV3Runner:
    backend = DockerQdrantReconstructionBackendV2(project_root)
    return QdrantVerificationV3Runner(project_root, backend)


__all__ = [
    "APPROVAL_PATH",
    "EVIDENCE_PATH",
    "QdrantVerificationV3Approval",
    "QdrantVerificationV3Envelope",
    "QdrantVerificationV3Runner",
    "QdrantVerificationV3Store",
    "live_runner",
]
