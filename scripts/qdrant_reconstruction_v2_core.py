"""Versioned Q1 reconstruction with bounded HTTP readiness stabilization."""

from __future__ import annotations

import hashlib
import json
import os
import time
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4

from pydantic import Field, ValidationError, model_validator

from kri import qdrant_reconstruction as v1
from kri.compatibility import canonical_json_digest
from kri.knowledge import KnowledgeRepository
from kri.knowledge_index import DeterministicKnowledgeChunker
from kri.model_acquisition import StrictModel
from kri.model_acquisition_a2 import FastEmbedA2EvidenceStore
from kri.safety import redact_sensitive_text

PLAN_ID = "m17-qdrant-knowledge-reconstruction-20261126-v2"
PLAN_PATH = Path("docs/M17_QDRANT_KNOWLEDGE_RECONSTRUCTION_PLAN_V2.md")
PLAN_SHA256 = "e080ba6602b2a6dc69b4080f3abcb0612eb6aae676599322161d29c8c4fee835"
Q1_ID = "m17-qdrant-reconstruction-20261126-v2"
APPROVAL_ID = "m17-qdrant-reconstruction-approval-20261126-v2"
APPROVAL_PATH = Path(".kri-state/qdrant-reconstruction/approvals") / f"{Q1_ID}.json"
EVIDENCE_PATH = Path(".kri-state/qdrant-reconstruction/evidence") / f"{Q1_ID}.json"
V1_APPROVAL_PATH = Path(
    ".kri-state/qdrant-reconstruction/approvals/"
    "m17-qdrant-reconstruction-20261126-v1.json"
)
V1_EVIDENCE_PATH = Path(
    ".kri-state/qdrant-reconstruction/evidence/"
    "m17-qdrant-reconstruction-20261126-v1.json"
)
DIAGNOSTIC_PATH = Path(
    ".kri-state/qdrant-reconstruction/diagnostics/"
    "m17-qdrant-q1-readiness-diagnostic-20261126-v1.json"
)
V1_APPROVAL_FILE_SHA256 = (
    "8a9fe8167b9810b77435fded74a5da03bb43448ce986904d7db238ba2a8eed34"
)
V1_EVIDENCE_FILE_SHA256 = (
    "45ab92e416d8fb786a616f44d4692ae9659eec4cba792274b71ec5bb74529030"
)
V1_EVIDENCE_SHA256 = "0c22280737212ded0504fc2f25c3bd0a3092b456d011eb2b491c29f4c64c18ce"
DIAGNOSTIC_FILE_SHA256 = (
    "7b47933bcfdbe488009df4129fee13ba77030c68ff0f3c12c3ad0e62a3f67b97"
)
DIAGNOSTIC_SHA256 = "80d0dbc398a38c4ee21442af01d7866bf2683b4e81184084d1c6d79bbfcd0ea8"
V1_CORE_SHA256 = "fb2d6022872f6991713f4cb72b1a0aff16839752b3c84c995d8d0e79c003266f"
V1_CLI_SHA256 = "a665a504d35cf6abbd618e7d1793062897be2c481e3a648a7d588cd360011945"
CORE_PATH = Path("scripts/qdrant_reconstruction_v2_core.py")
CLI_PATH = Path("scripts/run_m17_qdrant_reconstruction_v2.py")
CLI_SHA256 = "02a998688b74b28c4f5205d6f7cd0ef577def193455677cfe67dd125acb004e7"
A2_EVIDENCE_SHA256 = "e1f73b45b74023e8fac0c6f42cf41bbf3274dacacace386c9f092143960c24da"
A2_EVIDENCE_FILE_SHA256 = (
    "08d1a37c7bdcae0cc8d524afc9f655a945241913f6a86efa620b3dcd1c6d6cfc"
)
MAX_APPROVAL_BYTES = 48 * 1024
MAX_EVIDENCE_BYTES = 256 * 1024
READINESS_TIMEOUT_SECONDS = 30.0
READINESS_INTERVAL_SECONDS = 0.5
READINESS_MAX_ATTEMPTS = 60
READINESS_MAX_BODY_BYTES = 4096
APPROVAL_SCOPE = (
    "Q1 V2: revalidate the passing A2 cache, consumed V1 STOP, diagnostic, and "
    "frozen 26-point source identity; start only the retained kic-m6-qdrant "
    "container on 127.0.0.1:6334; apply readiness policy 2.0; require "
    "kubernetes_knowledge absent; inventory kubernetes_incident_knowledge_m6; "
    "run scripts/sync_knowledge.py exactly once offline for "
    "kubernetes_knowledge; verify the exact target schema, points, vectors, "
    "payloads, and M8 references; prove the M6 inventory unchanged; stop only "
    "the owned container; persist one bounded create-only V2 record; stop "
    "without retry, repair, deletion, service restoration, acceptance, "
    "Kubernetes access, or cleanup of retained data."
)


class QdrantReconstructionV2Approval(StrictModel):
    schema_version: Literal["2.0"] = "2.0"
    approval_id: str
    q1_id: str
    plan_id: str
    plan_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    gate: Literal["Q1_V2"]
    a2_evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    a2_evidence_file_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    v1_stop_evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    diagnostic_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    runner_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    cli_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    container_id: str
    image: str
    volume: str
    source_manifest_sha256: str
    point_manifest_sha256: str
    point_count: Literal[26]
    approver: str = Field(min_length=1, max_length=200)
    approved_at: datetime
    scope: str = Field(max_length=2400)

    @model_validator(mode="after")
    def exact_scope(self) -> QdrantReconstructionV2Approval:
        if (
            self.approval_id != APPROVAL_ID
            or self.q1_id != Q1_ID
            or self.plan_id != PLAN_ID
            or self.plan_sha256 != PLAN_SHA256
            or self.gate != "Q1_V2"
            or self.a2_evidence_sha256 != A2_EVIDENCE_SHA256
            or self.a2_evidence_file_sha256 != A2_EVIDENCE_FILE_SHA256
            or self.v1_stop_evidence_sha256 != V1_EVIDENCE_SHA256
            or self.diagnostic_sha256 != DIAGNOSTIC_SHA256
            or self.cli_sha256 != CLI_SHA256
            or self.container_id != v1.CONTAINER_ID
            or self.image != v1.IMAGE
            or self.volume != v1.VOLUME
            or self.source_manifest_sha256
            != v1.FROZEN_SOURCE_SHA256["knowledge/manifest.json"]
            or self.point_manifest_sha256 != v1.POINT_MANIFEST_SHA256
            or self.scope != APPROVAL_SCOPE
        ):
            raise ValueError("approval does not bind the exact frozen Q1 V2 scope")
        if self.approved_at.tzinfo is None:
            raise ValueError("approval timestamp must include a timezone")
        return self


class QdrantReconstructionV2Evidence(StrictModel):
    schema_version: Literal["2.0"] = "2.0"
    q1_id: Literal["m17-qdrant-reconstruction-20261126-v2"] = (
        "m17-qdrant-reconstruction-20261126-v2"
    )
    plan_sha256: Literal[
        "e080ba6602b2a6dc69b4080f3abcb0612eb6aae676599322161d29c8c4fee835"
    ] = "e080ba6602b2a6dc69b4080f3abcb0612eb6aae676599322161d29c8c4fee835"
    approval_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    a2_evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    v1_stop_evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    diagnostic_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    status: Literal["passed", "stopped"]
    started_at: datetime
    ended_at: datetime
    container_started: bool
    readiness_attempts: int = Field(ge=0, le=READINESS_MAX_ATTEMPTS)
    readiness_last_error: str | None = Field(default=None, max_length=500)
    sync_count: int = Field(ge=0, le=1)
    cleanup_verified: bool
    m6_before_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    m6_after_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    target_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    summary: v1.SyncSummary | None = None
    stop_reasons: tuple[str, ...] = ()

    @model_validator(mode="after")
    def consistent(self) -> QdrantReconstructionV2Evidence:
        if self.ended_at < self.started_at:
            raise ValueError("Q1 V2 timestamps are reversed")
        complete = (
            self.readiness_attempts >= 1
            and self.sync_count == 1
            and self.cleanup_verified
            and self.m6_before_sha256 is not None
            and self.m6_before_sha256 == self.m6_after_sha256
            and self.target_sha256 is not None
            and self.summary is not None
        )
        if self.status == "passed" and (not complete or self.stop_reasons):
            raise ValueError("passing Q1 V2 evidence is incomplete")
        if self.status == "stopped" and not self.stop_reasons:
            raise ValueError("stopped Q1 V2 evidence needs a reason")
        return self


class QdrantReconstructionV2Envelope(StrictModel):
    schema_version: Literal["2.0"] = "2.0"
    evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    evidence: QdrantReconstructionV2Evidence

    @model_validator(mode="after")
    def digest_matches(self) -> QdrantReconstructionV2Envelope:
        if canonical_json_digest(self.evidence) != self.evidence_sha256:
            raise ValueError("Q1 V2 evidence digest does not match")
        return self


class QdrantReconstructionV2EvidenceStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def save(
        self, evidence: QdrantReconstructionV2Evidence
    ) -> QdrantReconstructionV2Envelope:
        envelope = QdrantReconstructionV2Envelope(
            evidence_sha256=canonical_json_digest(evidence), evidence=evidence
        )
        content = envelope.model_dump_json(indent=2) + "\n"
        if len(content.encode()) > MAX_EVIDENCE_BYTES:
            raise v1.QdrantReconstructionError("Q1 V2 evidence exceeds size limit")
        temporary = self.path.with_name(f".{self.path.name}.{uuid4().hex}.tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.parent.is_symlink():
                raise v1.QdrantReconstructionError(
                    "Q1 V2 evidence root cannot be a symlink"
                )
            with temporary.open("x", encoding="utf-8") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.link(temporary, self.path)
            temporary.unlink()
        except OSError as error:
            with suppress(OSError):
                temporary.unlink(missing_ok=True)
            raise v1.QdrantReconstructionError(
                "could not persist create-only Q1 V2 evidence"
            ) from error
        return envelope

    def load(self) -> QdrantReconstructionV2Envelope:
        try:
            if self.path.is_symlink() or self.path.stat().st_size > MAX_EVIDENCE_BYTES:
                raise v1.QdrantReconstructionError("unsafe Q1 V2 evidence")
            return QdrantReconstructionV2Envelope.model_validate_json(
                self.path.read_bytes()
            )
        except FileNotFoundError as error:
            raise v1.QdrantReconstructionError(
                "Q1 V2 evidence does not exist"
            ) from error
        except (OSError, ValidationError) as error:
            raise v1.QdrantReconstructionError("invalid Q1 V2 evidence") from error


class DockerQdrantReconstructionBackendV2(v1.DockerQdrantReconstructionBackend):
    """V1 Docker boundary with bounded HTTP-readiness stabilization."""

    def __init__(self, project_root: Path) -> None:
        super().__init__(project_root)
        self.readiness_attempts = 0
        self.readiness_last_error: str | None = None

    def ready(self) -> None:
        deadline = time.monotonic() + READINESS_TIMEOUT_SECONDS
        while self.readiness_attempts < READINESS_MAX_ATTEMPTS:
            if time.monotonic() >= deadline:
                break
            if not v1._port_open(6334):
                self.readiness_last_error = "port 6334 is not accepting connections"
                time.sleep(READINESS_INTERVAL_SECONDS)
                continue
            self.readiness_attempts += 1
            try:
                request = Request(f"{v1.QDRANT_URL}/readyz", method="GET")
                with urlopen(request, timeout=5) as response:
                    body = response.read(READINESS_MAX_BODY_BYTES + 1)
                if len(body) > READINESS_MAX_BODY_BYTES:
                    raise v1.QdrantReconstructionError(
                        "Qdrant readiness response exceeds size limit"
                    )
                self.readiness_last_error = None
                return
            except HTTPError as error:
                if error.code != 503:
                    raise v1.QdrantReconstructionError(
                        f"Qdrant readiness returned permanent HTTP {error.code}"
                    ) from error
                self.readiness_last_error = "HTTP 503"
            except (OSError, URLError) as error:
                self.readiness_last_error = type(error).__name__
            time.sleep(READINESS_INTERVAL_SECONDS)
        detail = self.readiness_last_error or "readiness deadline elapsed"
        raise v1.QdrantReconstructionError(
            "Qdrant readiness failed after "
            f"{self.readiness_attempts} attempts: {detail}"
        )


class QdrantReconstructionRunnerV2(v1.QdrantReconstructionRunner):
    def __init__(self, project_root: Path, backend: v1.ReconstructionBackend) -> None:
        super().__init__(project_root, backend)
        self.store = QdrantReconstructionV2EvidenceStore(  # type: ignore[assignment]
            self.project_root / EVIDENCE_PATH
        )

    def _load_approval(  # type: ignore[override]
        self, path: Path
    ) -> tuple[QdrantReconstructionV2Approval, str]:
        expected = (self.project_root / APPROVAL_PATH).resolve()
        try:
            if path.resolve() != expected or path.is_symlink():
                raise v1.QdrantReconstructionError(
                    "Q1 V2 approval is outside its exact path"
                )
            content = path.read_bytes()
            if len(content) > MAX_APPROVAL_BYTES:
                raise v1.QdrantReconstructionError("Q1 V2 approval exceeds size limit")
            approval = QdrantReconstructionV2Approval.model_validate_json(content)
            return approval, hashlib.sha256(content).hexdigest()
        except (OSError, ValidationError) as error:
            raise v1.QdrantReconstructionError("invalid Q1 V2 approval") from error

    def _offline_preflight(  # type: ignore[override]
        self, approval: QdrantReconstructionV2Approval
    ) -> None:
        if self.store.path.exists():
            raise v1.QdrantReconstructionError("Q1 V2 evidence already exists")
        frozen = {
            PLAN_PATH.as_posix(): PLAN_SHA256,
            "docs/M17_QDRANT_KNOWLEDGE_RECONSTRUCTION_PLAN_V1.md": v1.PLAN_SHA256,
            "src/kri/qdrant_reconstruction.py": V1_CORE_SHA256,
            "scripts/run_m17_qdrant_reconstruction.py": V1_CLI_SHA256,
            V1_APPROVAL_PATH.as_posix(): V1_APPROVAL_FILE_SHA256,
            V1_EVIDENCE_PATH.as_posix(): V1_EVIDENCE_FILE_SHA256,
            DIAGNOSTIC_PATH.as_posix(): DIAGNOSTIC_FILE_SHA256,
            **v1.FROZEN_SOURCE_SHA256,
        }
        for relative, digest in frozen.items():
            if v1._sha256(self.project_root / relative) != digest:
                raise v1.QdrantReconstructionError(
                    f"frozen Q1 V2 input changed: {relative}"
                )
        if v1._sha256(self.project_root / CORE_PATH) != approval.runner_sha256:
            raise v1.QdrantReconstructionError("Q1 V2 runner identity changed")
        if v1._sha256(self.project_root / CLI_PATH) != CLI_SHA256:
            raise v1.QdrantReconstructionError("Q1 V2 CLI identity changed")
        diagnostic = _load_envelope(self.project_root / DIAGNOSTIC_PATH)
        if diagnostic.get("evidence_sha256") != DIAGNOSTIC_SHA256:
            raise v1.QdrantReconstructionError("Q1 diagnostic identity changed")
        v1_envelope = v1.QdrantReconstructionEvidenceStore(
            self.project_root / V1_EVIDENCE_PATH
        ).load()
        if (
            v1_envelope.evidence_sha256 != V1_EVIDENCE_SHA256
            or v1_envelope.evidence.status != "stopped"
            or v1_envelope.evidence.sync_count != 0
            or not v1_envelope.evidence.cleanup_verified
        ):
            raise v1.QdrantReconstructionError("V1 STOP evidence is invalid")
        a2_path = self.project_root / v1.A2_EVIDENCE_PATH
        if v1._sha256(a2_path) != approval.a2_evidence_file_sha256:
            raise v1.QdrantReconstructionError("A2 evidence file identity changed")
        a2 = FastEmbedA2EvidenceStore(a2_path).load()
        if (
            a2.evidence_sha256 != approval.a2_evidence_sha256
            or a2.evidence.status != "passed"
        ):
            raise v1.QdrantReconstructionError("A2 evidence does not authorize Q1 V2")
        cache = self.project_root / v1.FINAL_CACHE_PATH
        expected_files = {
            item.path: (item.size, item.sha256) for item in a2.evidence.files
        }
        snapshot = (
            cache
            / "models--Qdrant--all-MiniLM-L6-v2-onnx/snapshots"
            / a2.evidence.commit
        )
        if not snapshot.is_dir() or snapshot.is_symlink():
            raise v1.QdrantReconstructionError(
                "admitted cache snapshot is unsafe or absent"
            )
        for relative, (size, digest) in expected_files.items():
            path = snapshot / relative
            if (
                path.is_symlink()
                or path.stat().st_size != size
                or v1._sha256(path) != digest
            ):
                raise v1.QdrantReconstructionError(
                    f"admitted cache changed: {relative}"
                )
        repository = KnowledgeRepository(self.project_root / "knowledge")
        manifest = repository.load_manifest()
        chunks = DeterministicKnowledgeChunker().chunk(
            repository.load_all(), manifest.repository_version
        )
        if (
            len(chunks) != 26
            or v1._point_manifest_digest(chunks) != v1.POINT_MANIFEST_SHA256
        ):
            raise v1.QdrantReconstructionError("26-point source identity changed")
        m8 = json.loads(
            (self.project_root / "evaluation/m8-retrieval-v1.json").read_text()
        )
        if canonical_json_digest(m8) != v1.M8_DATASET_SHA256:
            raise v1.QdrantReconstructionError("M8 canonical dataset identity changed")

    def _evidence(  # type: ignore[override]
        self,
        approval: QdrantReconstructionV2Approval,
        approval_sha: str,
        started_at: datetime,
        status: Literal["passed", "stopped"],
        started: bool,
        sync_count: int,
        cleanup: bool,
        before: str | None,
        after: str | None,
        target: str | None,
        summary: v1.SyncSummary | None,
        reasons: tuple[str, ...],
    ) -> QdrantReconstructionV2Evidence:
        attempts = int(getattr(self.backend, "readiness_attempts", 0))
        last_error = getattr(self.backend, "readiness_last_error", None)
        if last_error is not None:
            last_error = redact_sensitive_text(str(last_error))[:500]
        return QdrantReconstructionV2Evidence(
            approval_sha256=approval_sha,
            a2_evidence_sha256=approval.a2_evidence_sha256,
            v1_stop_evidence_sha256=V1_EVIDENCE_SHA256,
            diagnostic_sha256=DIAGNOSTIC_SHA256,
            status=status,
            started_at=started_at,
            ended_at=datetime.now(UTC),
            container_started=started,
            readiness_attempts=attempts,
            readiness_last_error=last_error,
            sync_count=sync_count,
            cleanup_verified=cleanup,
            m6_before_sha256=before,
            m6_after_sha256=after,
            target_sha256=target,
            summary=summary,
            stop_reasons=reasons,
        )


def _load_envelope(path: Path) -> dict[str, object]:
    try:
        value = json.loads(path.read_text())
    except (OSError, ValueError) as error:
        raise v1.QdrantReconstructionError("invalid diagnostic envelope") from error
    if not isinstance(value, dict):
        raise v1.QdrantReconstructionError("invalid diagnostic envelope")
    return value
