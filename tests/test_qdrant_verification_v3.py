"""Offline tests for verification-only Q1 V3."""

from __future__ import annotations

import hashlib
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from kri.knowledge import KnowledgeRepository
from kri.knowledge_index import VECTOR_DIMENSION, DeterministicKnowledgeChunker
from kri.qdrant_reconstruction import (
    CONTAINER_ID,
    IMAGE,
    M6_COLLECTION,
    TARGET_COLLECTION,
    VOLUME,
    CollectionSnapshot,
    ContainerIdentity,
    QdrantReconstructionError,
    StoredPoint,
    _sha256,
    _snapshot_digest,
)
from scripts import qdrant_verification_v3_core as v3

ROOT = Path(__file__).parents[1]


def approval(**updates: Any) -> v3.QdrantVerificationV3Approval:
    values = {
        "approval_id": v3.APPROVAL_ID,
        "q1_id": v3.Q1_ID,
        "plan_id": v3.PLAN_ID,
        "plan_sha256": v3.PLAN_SHA256,
        "gate": "Q1_V3",
        "a2_evidence_sha256": v3.A2_CANONICAL_SHA256,
        "v2_stop_evidence_sha256": v3.V2_CANONICAL_SHA256,
        "diagnostic_sha256": v3.DIAGNOSTIC_CANONICAL_SHA256,
        "runner_sha256": _sha256(ROOT / v3.CORE_PATH),
        "cli_sha256": v3.CLI_SHA256,
        "approver": "tester",
        "approved_at": datetime.now(UTC),
        "scope": v3.APPROVAL_SCOPE,
        **updates,
    }
    return v3.QdrantVerificationV3Approval.model_validate(values)


def target_snapshot() -> CollectionSnapshot:
    repository = KnowledgeRepository(ROOT / "knowledge")
    manifest = repository.load_manifest()
    chunks = DeterministicKnowledgeChunker().chunk(
        repository.load_all(), manifest.repository_version
    )
    vector = (1.0,) + (0.0,) * (VECTOR_DIMENSION - 1)
    return CollectionSnapshot(
        vector_size=VECTOR_DIMENSION,
        distance="Cosine",
        points=tuple(
            StoredPoint(
                point_id=str(chunk.point_id),
                vector=vector,
                payload={
                    "index_owner": "kubernetes-resource-intelligence",
                    "index_schema_version": "2.0",
                    **chunk.model_dump(mode="json"),
                },
            )
            for chunk in chunks
        ),
    )


class Backend:
    def __init__(self) -> None:
        self.readiness_attempts = 1
        self.calls: list[str] = []
        self.target = target_snapshot()
        self.m6 = CollectionSnapshot(
            vector_size=128,
            distance="Cosine",
            points=(),
        )
        self.cleanup = True

    def preflight(self) -> ContainerIdentity:
        self.calls.append("preflight")
        return ContainerIdentity(
            container_id=CONTAINER_ID,
            image=IMAGE,
            volume=VOLUME,
            status="exited",
        )

    def start(self) -> None:
        self.calls.append("start")

    def ready(self) -> None:
        self.calls.append("ready")

    def collection(self, name: str) -> CollectionSnapshot | None:
        self.calls.append(f"collection:{name}")
        return self.target if name == TARGET_COLLECTION else self.m6

    def stop(self) -> None:
        self.calls.append("stop")

    def cleanup_verified(self) -> bool:
        self.calls.append("cleanup")
        return self.cleanup


def configured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, backend: Backend
) -> v3.QdrantVerificationV3Runner:
    runner = v3.QdrantVerificationV3Runner(ROOT, backend)  # type: ignore[arg-type]
    runner.store = v3.QdrantVerificationV3Store(tmp_path / "evidence.json")
    monkeypatch.setattr(runner, "_load_approval", lambda _path: (approval(), "a" * 64))
    monkeypatch.setattr(runner, "_offline_preflight", lambda _approval: None)
    monkeypatch.setattr(v3, "TARGET_SNAPSHOT_SHA256", _snapshot_digest(backend.target))
    monkeypatch.setattr(v3, "M6_SNAPSHOT_SHA256", _snapshot_digest(backend.m6))
    return runner


def test_verification_passes_without_sync(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend = Backend()
    runner = configured(tmp_path, monkeypatch, backend)

    result = runner.run(tmp_path / "approval.json")

    assert result.evidence.status == "passed"
    assert result.evidence.sync_count == 0
    assert backend.calls == [
        "preflight",
        "start",
        "ready",
        f"collection:{TARGET_COLLECTION}",
        f"collection:{M6_COLLECTION}",
        "stop",
        "cleanup",
    ]


def test_verification_stops_and_cleans_up_on_target_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend = Backend()
    runner = configured(tmp_path, monkeypatch, backend)
    monkeypatch.setattr(v3, "TARGET_SNAPSHOT_SHA256", "0" * 64)

    with pytest.raises(QdrantReconstructionError, match="target snapshot"):
        runner.run(tmp_path / "approval.json")

    stored = v3.QdrantVerificationV3Store(tmp_path / "evidence.json")
    content = stored.path.read_bytes()
    assert hashlib.sha256(content).hexdigest()
    assert backend.calls[-2:] == ["stop", "cleanup"]


def test_real_offline_preflight_and_direct_cli_help(
    tmp_path: Path,
) -> None:
    runner = v3.QdrantVerificationV3Runner(ROOT, Backend())  # type: ignore[arg-type]
    runner.store = v3.QdrantVerificationV3Store(tmp_path / "absent.json")
    runner._offline_preflight(approval())

    completed = subprocess.run(
        [
            str(ROOT / ".venv/bin/python"),
            str(ROOT / v3.CLI_PATH),
            "--help",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "--approval" in completed.stdout
