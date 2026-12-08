"""Approval-gated M17 reconstruction of the derived Qdrant knowledge collection."""

from __future__ import annotations

import hashlib
import json
import math
import os
import socket
import subprocess
import time
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import uuid4

from pydantic import Field, ValidationError, model_validator

from kri.compatibility import canonical_json_digest
from kri.knowledge import KnowledgeRepository
from kri.knowledge_index import (
    DISTANCE,
    INDEX_OWNER,
    INDEX_SCHEMA_VERSION,
    VECTOR_DIMENSION,
    DeterministicKnowledgeChunker,
    KnowledgeIndexer,
)
from kri.model_acquisition import FINAL_CACHE_PATH, StrictModel
from kri.model_acquisition_a2 import (
    EVIDENCE_PATH as A2_EVIDENCE_PATH,
)
from kri.model_acquisition_a2 import (
    FastEmbedA2EvidenceStore,
)

__all__ = ["A2_EVIDENCE_PATH", "FINAL_CACHE_PATH"]

PLAN_ID = "m17-qdrant-knowledge-reconstruction-20261125-v1"
PLAN_PATH = Path("docs/M17_QDRANT_KNOWLEDGE_RECONSTRUCTION_PLAN_V1.md")
PLAN_SHA256 = "28c794f3aa4d8fbaaef9f08f05e51bf24ee6e91b2980911b6f1019ba428de1a9"
Q1_ID = "m17-qdrant-reconstruction-20261126-v1"
APPROVAL_ID = "m17-qdrant-reconstruction-approval-20261126-v1"
APPROVAL_PATH = Path(".kri-state/qdrant-reconstruction/approvals") / f"{Q1_ID}.json"
EVIDENCE_PATH = Path(".kri-state/qdrant-reconstruction/evidence") / f"{Q1_ID}.json"
TARGET_COLLECTION = "kubernetes_knowledge"
M6_COLLECTION = "kubernetes_incident_knowledge_m6"
CONTAINER_NAME = "kic-m6-qdrant"
CONTAINER_ID = "dfdc0fe2cd2dd49e2dba50945760c772ee58deab8f8a658f015c10e8aa24a79b"
IMAGE = (
    "qdrant/qdrant@sha256:"
    "12364fe851b9f17356fc88189fc06d1b521262e04659ec7345975b00c9246a10"
)
VOLUME = "kic_m6_qdrant_data"
QDRANT_URL = "http://127.0.0.1:6334"
POINT_MANIFEST_SHA256 = (
    "d3eac6e3132690b8eb349b2d6333d9c02d954c35e6b6d4be1d0b4c7ee40ff6b1"
)
M8_DATASET_SHA256 = "1e8d153027cd6447dde11e5b6fde62d173c0867f5a8a8db284346a942da4fc17"
CORE_PATH = Path("src/kri/qdrant_reconstruction.py")
CLI_PATH = Path("scripts/run_m17_qdrant_reconstruction.py")
CLI_SHA256 = "a665a504d35cf6abbd618e7d1793062897be2c481e3a648a7d588cd360011945"
MAX_APPROVAL_BYTES = 48 * 1024
MAX_EVIDENCE_BYTES = 256 * 1024

FROZEN_SOURCE_SHA256 = {
    "knowledge/manifest.json": (
        "d7326db8e9208ae432439d33dbdf273ed105e6651b1a5c10f13e382b6fe40759"
    ),
    "knowledge/documents/incident-m3-collector-boundaries.md": (
        "70010338b226fc6bc90caa2bd0d0ab470c472e49866a528f2fbb01744a3146b3"
    ),
    "knowledge/documents/incident-m5-counter-cadence.md": (
        "51c6799f1fbc7cea5325ddd979a6fb5eeb06200c7bc8bf0f0d5aba3da4f349bf"
    ),
    "knowledge/documents/kubernetes-resource-metrics.md": (
        "c42251193884613d3f8bb930ccdb790fd38ebb37682bd932dd13d0aa67cb3a32"
    ),
    "knowledge/documents/kubernetes-resource-requests-and-limits.md": (
        "f14c611f2426a6bb83b9da7b99e3ace2c0d122671fdc0b40f39f3ad7c0ce04f1"
    ),
    "knowledge/documents/runbook-cpu-throttling.md": (
        "52faca293ab0cc3052786491d17e8f0cb462e2e9e81afb16e0a8159f74531c00"
    ),
    "knowledge/documents/runbook-memory-sizing.md": (
        "191a7954a8859b98978b89f025ff191991f8c390d4cd35a990c64163bf8e3c39"
    ),
    "evaluation/m8-retrieval-v1.json": (
        "84a8203f2ff06f62259e38eb7bde3d6dbc752ce853b8ea6744f60b7f8c94ccfc"
    ),
    "src/kri/knowledge.py": (
        "70b268d8826347902683fa66ddfcab07c9016a65a1a3636c302d73ae622f7b15"
    ),
    "src/kri/knowledge_index.py": (
        "b57886980efd002227e6440b24abb27dc969edc26b6245005719633132cd99a8"
    ),
    "scripts/sync_knowledge.py": (
        "b9c78dd2b1ea4bce417534f86381c79962e9df41a49478074472e5f41df57279"
    ),
}
APPROVAL_SCOPE = (
    "Q1: revalidate the passing A2 cache and frozen 26-point source identity; "
    "start only the retained kic-m6-qdrant container on 127.0.0.1:6334; require "
    "kubernetes_knowledge absent; inventory kubernetes_incident_knowledge_m6; "
    "run scripts/sync_knowledge.py exactly once offline for kubernetes_knowledge; "
    "verify the exact target schema, points, vectors, payloads, and M8 references; "
    "prove the M6 inventory unchanged; stop only the owned container; persist one "
    "bounded create-only record; stop without retry, repair, deletion, service "
    "restoration, acceptance, Kubernetes access, or cleanup of retained data."
)


class QdrantReconstructionError(RuntimeError):
    """Q1 cannot safely reconstruct or verify the derived collection."""


class ContainerIdentity(StrictModel):
    container_id: str
    image: str
    volume: str
    status: Literal["exited"]
    host_port: Literal[6334] = 6334


class StoredPoint(StrictModel):
    point_id: str
    vector: tuple[float, ...]
    payload: dict[str, Any]


class CollectionSnapshot(StrictModel):
    vector_size: int = Field(ge=1)
    distance: str
    points: tuple[StoredPoint, ...]


class SyncSummary(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    collection_name: str
    repository_version: str
    index_schema_version: Literal["2.0"] = "2.0"
    chunker_version: Literal["1.0"] = "1.0"
    embedder_version: Literal["2.0"] = "2.0"
    embedding_model: Literal["sentence-transformers/all-MiniLM-L6-v2"] = (
        "sentence-transformers/all-MiniLM-L6-v2"
    )
    vector_dimension: Literal[384] = 384
    distance: Literal["Cosine"] = "Cosine"
    document_count: int
    chunk_count: int
    upserted_point_count: int
    deleted_stale_point_count: int


class QdrantReconstructionApproval(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    approval_id: str
    q1_id: str
    plan_id: str
    plan_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    gate: Literal["Q1"]
    a2_evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    a2_evidence_file_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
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
    scope: str = Field(max_length=2000)

    @model_validator(mode="after")
    def exact_scope(self) -> QdrantReconstructionApproval:
        if (
            self.approval_id != APPROVAL_ID
            or self.q1_id != Q1_ID
            or self.plan_id != PLAN_ID
            or self.plan_sha256 != PLAN_SHA256
            or self.cli_sha256 != CLI_SHA256
            or self.container_id != CONTAINER_ID
            or self.image != IMAGE
            or self.volume != VOLUME
            or self.source_manifest_sha256
            != FROZEN_SOURCE_SHA256["knowledge/manifest.json"]
            or self.point_manifest_sha256 != POINT_MANIFEST_SHA256
            or self.scope != APPROVAL_SCOPE
        ):
            raise ValueError("approval does not bind the exact frozen Q1 scope")
        if self.approved_at.tzinfo is None:
            raise ValueError("approval timestamp must include a timezone")
        return self


class QdrantReconstructionEvidence(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    q1_id: Literal["m17-qdrant-reconstruction-20261126-v1"] = (
        "m17-qdrant-reconstruction-20261126-v1"
    )
    plan_sha256: Literal[
        "28c794f3aa4d8fbaaef9f08f05e51bf24ee6e91b2980911b6f1019ba428de1a9"
    ] = "28c794f3aa4d8fbaaef9f08f05e51bf24ee6e91b2980911b6f1019ba428de1a9"
    approval_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    a2_evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    status: Literal["passed", "stopped"]
    started_at: datetime
    ended_at: datetime
    container_started: bool
    sync_count: int = Field(ge=0, le=1)
    cleanup_verified: bool
    m6_before_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    m6_after_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    target_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    summary: SyncSummary | None = None
    stop_reasons: tuple[str, ...] = ()

    @model_validator(mode="after")
    def consistent(self) -> QdrantReconstructionEvidence:
        if self.ended_at < self.started_at:
            raise ValueError("Q1 timestamps are reversed")
        complete = (
            self.sync_count == 1
            and self.cleanup_verified
            and self.m6_before_sha256 is not None
            and self.m6_before_sha256 == self.m6_after_sha256
            and self.target_sha256 is not None
            and self.summary is not None
        )
        if self.status == "passed" and (not complete or self.stop_reasons):
            raise ValueError("passing Q1 evidence is incomplete")
        if self.status == "stopped" and not self.stop_reasons:
            raise ValueError("stopped Q1 evidence needs a reason")
        return self


class QdrantReconstructionEnvelope(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    evidence: QdrantReconstructionEvidence

    @model_validator(mode="after")
    def digest_matches(self) -> QdrantReconstructionEnvelope:
        if canonical_json_digest(self.evidence) != self.evidence_sha256:
            raise ValueError("Q1 evidence digest does not match")
        return self


class QdrantReconstructionEvidenceStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def save(
        self, evidence: QdrantReconstructionEvidence
    ) -> QdrantReconstructionEnvelope:
        envelope = QdrantReconstructionEnvelope(
            evidence_sha256=canonical_json_digest(evidence), evidence=evidence
        )
        content = envelope.model_dump_json(indent=2) + "\n"
        if len(content.encode()) > MAX_EVIDENCE_BYTES:
            raise QdrantReconstructionError("Q1 evidence exceeds size limit")
        temporary = self.path.with_name(f".{self.path.name}.{uuid4().hex}.tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.parent.is_symlink():
                raise QdrantReconstructionError("Q1 evidence root cannot be a symlink")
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
                "could not persist create-only Q1 evidence"
            ) from error
        return envelope

    def load(self) -> QdrantReconstructionEnvelope:
        try:
            if self.path.is_symlink() or self.path.stat().st_size > MAX_EVIDENCE_BYTES:
                raise QdrantReconstructionError("unsafe Q1 evidence")
            return QdrantReconstructionEnvelope.model_validate_json(
                self.path.read_bytes()
            )
        except FileNotFoundError as error:
            raise QdrantReconstructionError("Q1 evidence does not exist") from error
        except (OSError, ValidationError) as error:
            raise QdrantReconstructionError("invalid Q1 evidence") from error


class ReconstructionBackend(Protocol):
    def preflight(self) -> ContainerIdentity: ...

    def start(self) -> None: ...

    def ready(self) -> None: ...

    def collection(self, name: str) -> CollectionSnapshot | None: ...

    def sync(self, cache_root: Path) -> SyncSummary: ...

    def stop(self) -> None: ...

    def cleanup_verified(self) -> bool: ...


class QdrantReconstructionRunner:
    def __init__(self, project_root: Path, backend: ReconstructionBackend) -> None:
        self.project_root = project_root.resolve()
        self.backend = backend
        self.store = QdrantReconstructionEvidenceStore(
            self.project_root / EVIDENCE_PATH
        )

    def run(self, approval_path: Path) -> QdrantReconstructionEnvelope:
        started_at = datetime.now(UTC)
        approval, approval_sha = self._load_approval(approval_path)
        self._offline_preflight(approval)
        started = False
        sync_count = 0
        cleanup = False
        before: str | None = None
        after: str | None = None
        target: str | None = None
        summary: SyncSummary | None = None
        failure: Exception | None = None
        try:
            identity = self.backend.preflight()
            if identity != ContainerIdentity(
                container_id=CONTAINER_ID,
                image=IMAGE,
                volume=VOLUME,
                status="exited",
            ):
                raise QdrantReconstructionError("Qdrant container identity changed")
            self.backend.start()
            started = True
            self.backend.ready()
            if self.backend.collection(TARGET_COLLECTION) is not None:
                raise QdrantReconstructionError("target collection already exists")
            m6_before = self.backend.collection(M6_COLLECTION)
            if m6_before is None:
                raise QdrantReconstructionError("historical M6 collection is absent")
            before = _snapshot_digest(m6_before)
            summary = self.backend.sync(self.project_root / FINAL_CACHE_PATH)
            sync_count = 1
            _validate_summary(summary)
            target_snapshot = self.backend.collection(TARGET_COLLECTION)
            if target_snapshot is None:
                raise QdrantReconstructionError("target collection was not created")
            target = self._validate_target(target_snapshot)
            m6_after = self.backend.collection(M6_COLLECTION)
            if m6_after is None:
                raise QdrantReconstructionError("historical M6 collection disappeared")
            after = _snapshot_digest(m6_after)
            if before != after:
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
                            "owned Qdrant process cleanup was not verified"
                        )
                except Exception as error:
                    cleanup = False
                    if failure is None:
                        failure = error
        if failure is not None:
            reason = _bounded_reason(failure)
            self.store.save(
                self._evidence(
                    approval,
                    approval_sha,
                    started_at,
                    "stopped",
                    started,
                    sync_count,
                    cleanup,
                    before,
                    after,
                    target,
                    summary,
                    (reason,),
                )
            )
            raise QdrantReconstructionError(reason) from failure
        return self.store.save(
            self._evidence(
                approval,
                approval_sha,
                started_at,
                "passed",
                started,
                sync_count,
                cleanup,
                before,
                after,
                target,
                summary,
                (),
            )
        )

    def _load_approval(self, path: Path) -> tuple[QdrantReconstructionApproval, str]:
        expected = (self.project_root / APPROVAL_PATH).resolve()
        try:
            if path.resolve() != expected or path.is_symlink():
                raise QdrantReconstructionError("Q1 approval is outside its exact path")
            content = path.read_bytes()
            if len(content) > MAX_APPROVAL_BYTES:
                raise QdrantReconstructionError("Q1 approval exceeds size limit")
            approval = QdrantReconstructionApproval.model_validate_json(content)
            return approval, hashlib.sha256(content).hexdigest()
        except (OSError, ValidationError) as error:
            raise QdrantReconstructionError("invalid Q1 approval") from error

    def _offline_preflight(self, approval: QdrantReconstructionApproval) -> None:
        if self.store.path.exists():
            raise QdrantReconstructionError("Q1 evidence already exists")
        frozen = {PLAN_PATH.as_posix(): PLAN_SHA256, **FROZEN_SOURCE_SHA256}
        for relative, digest in frozen.items():
            if _sha256(self.project_root / relative) != digest:
                raise QdrantReconstructionError(f"frozen Q1 input changed: {relative}")
        if _sha256(self.project_root / CORE_PATH) != approval.runner_sha256:
            raise QdrantReconstructionError("Q1 runner identity changed")
        if _sha256(self.project_root / CLI_PATH) != CLI_SHA256:
            raise QdrantReconstructionError("Q1 CLI identity changed")
        a2_path = self.project_root / A2_EVIDENCE_PATH
        if _sha256(a2_path) != approval.a2_evidence_file_sha256:
            raise QdrantReconstructionError("A2 evidence file identity changed")
        a2 = FastEmbedA2EvidenceStore(a2_path).load()
        if (
            a2.evidence_sha256 != approval.a2_evidence_sha256
            or a2.evidence.status != "passed"
        ):
            raise QdrantReconstructionError("A2 evidence does not authorize Q1")
        cache = self.project_root / FINAL_CACHE_PATH
        expected_files = {
            item.path: (item.size, item.sha256) for item in a2.evidence.files
        }
        snapshot = (
            cache
            / "models--Qdrant--all-MiniLM-L6-v2-onnx/snapshots"
            / a2.evidence.commit
        )
        if not snapshot.is_dir() or snapshot.is_symlink():
            raise QdrantReconstructionError(
                "admitted cache snapshot is unsafe or absent"
            )
        for relative, (size, digest) in expected_files.items():
            path = snapshot / relative
            if (
                path.is_symlink()
                or path.stat().st_size != size
                or _sha256(path) != digest
            ):
                raise QdrantReconstructionError(f"admitted cache changed: {relative}")
        repository = KnowledgeRepository(self.project_root / "knowledge")
        manifest = repository.load_manifest()
        chunks = DeterministicKnowledgeChunker().chunk(
            repository.load_all(), manifest.repository_version
        )
        if len(chunks) != 26 or _point_manifest_digest(chunks) != POINT_MANIFEST_SHA256:
            raise QdrantReconstructionError("26-point source identity changed")
        m8 = json.loads(
            (self.project_root / "evaluation/m8-retrieval-v1.json").read_text()
        )
        if canonical_json_digest(m8) != M8_DATASET_SHA256:
            raise QdrantReconstructionError("M8 canonical dataset identity changed")

    def _validate_target(self, snapshot: CollectionSnapshot) -> str:
        if snapshot.vector_size != VECTOR_DIMENSION or snapshot.distance != DISTANCE:
            raise QdrantReconstructionError("target collection schema is invalid")
        repository = KnowledgeRepository(self.project_root / "knowledge")
        manifest = repository.load_manifest()
        chunks = DeterministicKnowledgeChunker().chunk(
            repository.load_all(), manifest.repository_version
        )
        expected = {str(chunk.point_id): chunk for chunk in chunks}
        actual = {point.point_id: point for point in snapshot.points}
        if len(actual) != 26 or set(actual) != set(expected):
            raise QdrantReconstructionError("target point identity set is invalid")
        for point_id, chunk in expected.items():
            point = actual[point_id]
            if len(point.vector) != VECTOR_DIMENSION or not all(
                math.isfinite(value) for value in point.vector
            ):
                raise QdrantReconstructionError("target vector is invalid")
            norm = math.sqrt(sum(value * value for value in point.vector))
            if not math.isclose(norm, 1.0, rel_tol=1e-5, abs_tol=1e-5):
                raise QdrantReconstructionError("target vector is not normalized")
            expected_payload = {
                "index_owner": INDEX_OWNER,
                "index_schema_version": INDEX_SCHEMA_VERSION,
                **chunk.model_dump(mode="json"),
            }
            if point.payload != expected_payload:
                raise QdrantReconstructionError("target payload contract is invalid")
        judged = _m8_chunk_ids(self.project_root / "evaluation/m8-retrieval-v1.json")
        chunk_ids = {str(point.payload["chunk_id"]) for point in snapshot.points}
        if not judged.issubset(chunk_ids):
            raise QdrantReconstructionError("target omits an M8 judgment reference")
        return _snapshot_digest(snapshot)

    @staticmethod
    def _evidence(
        approval: QdrantReconstructionApproval,
        approval_sha: str,
        started_at: datetime,
        status: Literal["passed", "stopped"],
        started: bool,
        sync_count: int,
        cleanup: bool,
        before: str | None,
        after: str | None,
        target: str | None,
        summary: SyncSummary | None,
        reasons: tuple[str, ...],
    ) -> QdrantReconstructionEvidence:
        return QdrantReconstructionEvidence(
            approval_sha256=approval_sha,
            a2_evidence_sha256=approval.a2_evidence_sha256,
            status=status,
            started_at=started_at,
            ended_at=datetime.now(UTC),
            container_started=started,
            sync_count=sync_count,
            cleanup_verified=cleanup,
            m6_before_sha256=before,
            m6_after_sha256=after,
            target_sha256=target,
            summary=summary,
            stop_reasons=reasons,
        )


class DockerQdrantReconstructionBackend:
    """Bounded live backend; construction performs no external operation."""

    def __init__(self, project_root: Path) -> None:
        self.project_root = project_root.resolve()
        self.started = False

    def preflight(self) -> ContainerIdentity:
        if _port_open(6333) or _port_open(6334):
            raise QdrantReconstructionError(
                "Qdrant port 6333 or 6334 is already in use"
            )
        raw = self._docker("inspect", CONTAINER_NAME)
        parsed = json.loads(raw)
        if not isinstance(parsed, list) or len(parsed) != 1:
            raise QdrantReconstructionError("unexpected Docker inspect response")
        item = parsed[0]
        mounts = item.get("Mounts", [])
        volumes = [
            mount.get("Name") for mount in mounts if mount.get("Type") == "volume"
        ]
        image_id = str(item.get("Image", ""))
        image_items = json.loads(self._docker("image", "inspect", image_id))
        repo_digests = image_items[0].get("RepoDigests", []) if image_items else []
        ports = item.get("HostConfig", {}).get("PortBindings", {}).get("6333/tcp", [])
        if ports != [{"HostIp": "127.0.0.1", "HostPort": "6334"}]:
            raise QdrantReconstructionError("Qdrant port binding changed")
        return ContainerIdentity(
            container_id=str(item.get("Id", "")),
            image=IMAGE if IMAGE in repo_digests else "",
            volume=volumes[0] if len(volumes) == 1 else "",
            status=str(item.get("State", {}).get("Status", "")),
        )

    def start(self) -> None:
        result = self._docker("start", CONTAINER_NAME).strip()
        if result != CONTAINER_NAME:
            raise QdrantReconstructionError("Docker started an unexpected container")
        self.started = True

    def ready(self) -> None:
        deadline = time.monotonic() + 30
        while not _port_open(6334):
            if time.monotonic() >= deadline:
                raise QdrantReconstructionError("Qdrant port did not become ready")
            time.sleep(0.25)
        request = Request(f"{QDRANT_URL}/readyz", method="GET")
        try:
            with urlopen(request, timeout=15) as response:
                response.read(4096)
        except (OSError, URLError) as error:
            raise QdrantReconstructionError(
                "Qdrant readiness request failed"
            ) from error

    def collection(self, name: str) -> CollectionSnapshot | None:
        try:
            metadata = self._request("GET", f"/collections/{name}")
        except QdrantReconstructionError as error:
            if str(error) == "Qdrant HTTP 404":
                return None
            raise
        result = metadata.get("result", {})
        vectors = result.get("config", {}).get("params", {}).get("vectors", {})
        points: list[StoredPoint] = []
        offset: str | int | None = None
        while True:
            body: dict[str, Any] = {
                "limit": 100,
                "with_payload": True,
                "with_vector": True,
            }
            if offset is not None:
                body["offset"] = offset
            page = self._request(
                "POST", f"/collections/{name}/points/scroll", body
            ).get("result", {})
            raw_points = page.get("points", [])
            if not isinstance(raw_points, list):
                raise QdrantReconstructionError("malformed Qdrant point page")
            try:
                points.extend(
                    StoredPoint.model_validate(
                        {
                            "point_id": point["id"],
                            "vector": point["vector"],
                            "payload": point["payload"],
                        }
                    )
                    for point in raw_points
                )
            except (KeyError, TypeError, ValidationError) as error:
                raise QdrantReconstructionError(
                    "malformed Qdrant stored point"
                ) from error
            offset = page.get("next_page_offset")
            if offset is None:
                break
        return CollectionSnapshot(
            vector_size=vectors.get("size"),
            distance=vectors.get("distance"),
            points=tuple(points),
        )

    def sync(self, cache_root: Path) -> SyncSummary:
        environment = {
            **os.environ,
            "KRI_QDRANT_URL": QDRANT_URL,
            "KRI_QDRANT_COLLECTION": TARGET_COLLECTION,
            "FASTEMBED_CACHE_PATH": str(cache_root),
            "HF_HUB_OFFLINE": "1",
        }
        try:
            result = subprocess.run(
                [
                    str(self.project_root / ".venv/bin/python"),
                    str(self.project_root / "scripts/sync_knowledge.py"),
                ],
                cwd=self.project_root,
                env=environment,
                capture_output=True,
                text=True,
                timeout=300,
                check=True,
            )
            return SyncSummary.model_validate_json(result.stdout)
        except (OSError, subprocess.SubprocessError, ValidationError) as error:
            raise QdrantReconstructionError("knowledge sync failed") from error

    def stop(self) -> None:
        if not self.started:
            raise QdrantReconstructionError(
                "Qdrant process is not owned by this runner"
            )
        self._docker("stop", "--time", "10", CONTAINER_NAME)
        self.started = False

    def cleanup_verified(self) -> bool:
        raw = self._docker("inspect", CONTAINER_NAME)
        item = json.loads(raw)[0]
        return (
            item.get("State", {}).get("Status") == "exited"
            and not _port_open(6333)
            and not _port_open(6334)
        )

    @staticmethod
    def _docker(*arguments: str) -> str:
        try:
            result = subprocess.run(
                ["docker", *arguments],
                capture_output=True,
                text=True,
                timeout=30,
                check=True,
            )
            return result.stdout
        except (OSError, subprocess.SubprocessError) as error:
            raise QdrantReconstructionError("bounded Docker command failed") from error

    @staticmethod
    def _request(
        method: str, path: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        data = None if payload is None else json.dumps(payload).encode()
        request = Request(
            f"{QDRANT_URL}{path}",
            data=data,
            headers={"Content-Type": "application/json"},
            method=method,
        )
        try:
            with urlopen(request, timeout=15) as response:
                parsed = json.loads(response.read())
        except HTTPError as error:
            raise QdrantReconstructionError(f"Qdrant HTTP {error.code}") from error
        except (OSError, URLError, json.JSONDecodeError) as error:
            raise QdrantReconstructionError("bounded Qdrant request failed") from error
        if not isinstance(parsed, dict):
            raise QdrantReconstructionError("Qdrant response is not an object")
        return parsed


def _point_manifest_digest(chunks: tuple[Any, ...]) -> str:
    manifest = [
        {
            "chunk_id": chunk.chunk_id,
            "point_id": str(chunk.point_id),
            "content_sha256": chunk.content_sha256,
            "embedding_input_sha256": hashlib.sha256(
                KnowledgeIndexer._embedding_text(chunk).encode()
            ).hexdigest(),
        }
        for chunk in chunks
    ]
    return canonical_json_digest(manifest)


def _snapshot_digest(snapshot: CollectionSnapshot) -> str:
    ordered = snapshot.model_dump(mode="json")
    ordered["points"] = sorted(ordered["points"], key=lambda point: point["point_id"])
    return canonical_json_digest(ordered)


def _m8_chunk_ids(path: Path) -> set[str]:
    value = json.loads(path.read_text())
    result: set[str] = set()
    for case in value["cases"]:
        result.update(judgment["chunk_id"] for judgment in case["judgments"])
    return result


def _validate_summary(summary: SyncSummary) -> None:
    if summary != SyncSummary(
        collection_name=TARGET_COLLECTION,
        repository_version="1.0.0",
        document_count=6,
        chunk_count=26,
        upserted_point_count=26,
        deleted_stale_point_count=0,
    ):
        raise QdrantReconstructionError("knowledge sync summary is invalid")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _port_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.2)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def _bounded_reason(error: Exception) -> str:
    text = str(error).replace("\n", " ").strip()
    return (text or error.__class__.__name__)[:500]
