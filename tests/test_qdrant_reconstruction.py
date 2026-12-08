"""Offline tests for the approval-gated M17 Qdrant reconstruction runner."""

from __future__ import annotations

import hashlib
import io
import json
import shutil
import subprocess
from datetime import UTC, datetime, timedelta
from email.message import Message
from pathlib import Path
from typing import Any, cast
from urllib.error import HTTPError, URLError

import pytest
from pydantic import ValidationError

from kri import qdrant_reconstruction as q1
from kri.compatibility import canonical_json_digest
from kri.contracts import KnowledgeIndexSummary
from kri.knowledge import KnowledgeRepository
from kri.knowledge_index import (
    DISTANCE,
    INDEX_OWNER,
    INDEX_SCHEMA_VERSION,
    VECTOR_DIMENSION,
    DeterministicKnowledgeChunker,
)
from kri.model_acquisition_a2 import (
    A2File,
    FastEmbedA2Evidence,
    FastEmbedA2EvidenceStore,
)

ROOT = Path(__file__).parents[1]


def approval(**updates: Any) -> q1.QdrantReconstructionApproval:
    values = {
        "approval_id": q1.APPROVAL_ID,
        "q1_id": q1.Q1_ID,
        "plan_id": q1.PLAN_ID,
        "plan_sha256": q1.PLAN_SHA256,
        "gate": "Q1",
        "a2_evidence_sha256": "a" * 64,
        "a2_evidence_file_sha256": "b" * 64,
        "runner_sha256": q1._sha256(ROOT / q1.CORE_PATH),
        "cli_sha256": q1.CLI_SHA256,
        "container_id": q1.CONTAINER_ID,
        "image": q1.IMAGE,
        "volume": q1.VOLUME,
        "source_manifest_sha256": q1.FROZEN_SOURCE_SHA256["knowledge/manifest.json"],
        "point_manifest_sha256": q1.POINT_MANIFEST_SHA256,
        "point_count": 26,
        "approver": "tester",
        "approved_at": datetime.now(UTC),
        "scope": q1.APPROVAL_SCOPE,
        **updates,
    }
    return q1.QdrantReconstructionApproval.model_validate(values)


def target_snapshot() -> q1.CollectionSnapshot:
    repository = KnowledgeRepository(ROOT / "knowledge")
    manifest = repository.load_manifest()
    chunks = DeterministicKnowledgeChunker().chunk(
        repository.load_all(), manifest.repository_version
    )
    vector = (1.0,) + (0.0,) * (VECTOR_DIMENSION - 1)
    return q1.CollectionSnapshot(
        vector_size=VECTOR_DIMENSION,
        distance=DISTANCE,
        points=tuple(
            q1.StoredPoint(
                point_id=str(chunk.point_id),
                vector=vector,
                payload={
                    "index_owner": INDEX_OWNER,
                    "index_schema_version": INDEX_SCHEMA_VERSION,
                    **chunk.model_dump(mode="json"),
                },
            )
            for chunk in chunks
        ),
    )


def m6_snapshot(value: float = 1.0) -> q1.CollectionSnapshot:
    return q1.CollectionSnapshot(
        vector_size=3,
        distance="Cosine",
        points=(q1.StoredPoint(point_id="m6", vector=(value, 0, 0), payload={}),),
    )


class Backend:
    def __init__(self) -> None:
        self.calls: list[str] = []
        self.target_reads = 0
        self.m6_reads = 0
        self.target: q1.CollectionSnapshot | None = target_snapshot()
        self.m6: q1.CollectionSnapshot | None = m6_snapshot()
        self.cleanup = True
        self.stop_error: Exception | None = None

    def preflight(self) -> q1.ContainerIdentity:
        self.calls.append("preflight")
        return q1.ContainerIdentity(
            container_id=q1.CONTAINER_ID,
            image=q1.IMAGE,
            volume=q1.VOLUME,
            status="exited",
        )

    def start(self) -> None:
        self.calls.append("start")

    def ready(self) -> None:
        self.calls.append("ready")

    def collection(self, name: str) -> q1.CollectionSnapshot | None:
        self.calls.append(f"collection:{name}")
        if name == q1.TARGET_COLLECTION:
            self.target_reads += 1
            return None if self.target_reads == 1 else self.target
        self.m6_reads += 1
        return self.m6

    def sync(self, _cache_root: Path) -> q1.SyncSummary:
        self.calls.append("sync")
        return q1.SyncSummary(
            collection_name=q1.TARGET_COLLECTION,
            repository_version="1.0.0",
            document_count=6,
            chunk_count=26,
            upserted_point_count=26,
            deleted_stale_point_count=0,
        )

    def stop(self) -> None:
        self.calls.append("stop")
        if self.stop_error:
            raise self.stop_error

    def cleanup_verified(self) -> bool:
        self.calls.append("cleanup")
        return self.cleanup


def configured_runner(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, backend: Backend
) -> tuple[q1.QdrantReconstructionRunner, q1.QdrantReconstructionApproval]:
    runner = q1.QdrantReconstructionRunner(ROOT, backend)
    runner.store = q1.QdrantReconstructionEvidenceStore(tmp_path / "evidence.json")
    value = approval()
    monkeypatch.setattr(runner, "_load_approval", lambda _path: (value, "c" * 64))
    monkeypatch.setattr(runner, "_offline_preflight", lambda _approval: None)
    return runner, value


def test_reconstruction_passes_exact_sequence_and_preserves_m6(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend = Backend()
    runner, _ = configured_runner(tmp_path, monkeypatch, backend)
    result = runner.run(tmp_path / "approval.json")
    assert result.evidence.status == "passed"
    assert result.evidence.sync_count == 1
    assert result.evidence.m6_before_sha256 == result.evidence.m6_after_sha256
    assert result.evidence.target_sha256
    assert backend.calls == [
        "preflight",
        "start",
        "ready",
        f"collection:{q1.TARGET_COLLECTION}",
        f"collection:{q1.M6_COLLECTION}",
        "sync",
        f"collection:{q1.TARGET_COLLECTION}",
        f"collection:{q1.M6_COLLECTION}",
        "stop",
        "cleanup",
    ]
    assert (
        q1.QdrantReconstructionEvidenceStore(tmp_path / "evidence.json").load()
        == result
    )


@pytest.mark.parametrize(
    "mode", ["target_exists", "m6_absent", "target_absent", "cleanup"]
)
def test_reconstruction_stops_and_cleans_up(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    mode: str,
) -> None:
    backend = Backend()
    if mode == "target_exists":
        backend.target_reads = 1
    elif mode == "m6_absent":
        backend.m6 = None
    elif mode == "target_absent":
        backend.target = None
    else:
        backend.cleanup = False
    runner, _ = configured_runner(tmp_path, monkeypatch, backend)
    with pytest.raises(q1.QdrantReconstructionError):
        runner.run(tmp_path / "approval.json")
    evidence = (
        q1.QdrantReconstructionEvidenceStore(tmp_path / "evidence.json").load().evidence
    )
    assert evidence.status == "stopped"
    assert backend.calls[-1] == "cleanup"


def test_reconstruction_stop_failure_is_retained(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend = Backend()
    backend.stop_error = q1.QdrantReconstructionError("stop failed")
    runner, _ = configured_runner(tmp_path, monkeypatch, backend)
    with pytest.raises(q1.QdrantReconstructionError, match="stop failed"):
        runner.run(tmp_path / "approval.json")
    evidence = (
        q1.QdrantReconstructionEvidenceStore(tmp_path / "evidence.json").load().evidence
    )
    assert not evidence.cleanup_verified


def test_target_validation_rejects_schema_identity_vector_and_payload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner, _ = configured_runner(tmp_path, monkeypatch, Backend())
    valid = target_snapshot()
    assert len(runner._validate_target(valid)) == 64
    bad_schema = valid.model_copy(update={"vector_size": 1})
    with pytest.raises(q1.QdrantReconstructionError, match="schema"):
        runner._validate_target(bad_schema)
    with pytest.raises(q1.QdrantReconstructionError, match="schema"):
        runner._validate_target(valid.model_copy(update={"distance": "Dot"}))
    with pytest.raises(q1.QdrantReconstructionError, match="identity set"):
        runner._validate_target(valid.model_copy(update={"points": valid.points[:-1]}))
    point = valid.points[0]
    bad_vector = point.model_copy(update={"vector": (float("nan"),) * VECTOR_DIMENSION})
    with pytest.raises(q1.QdrantReconstructionError, match="vector is invalid"):
        runner._validate_target(
            valid.model_copy(update={"points": (bad_vector, *valid.points[1:])})
        )
    zero = point.model_copy(update={"vector": (0.0,) * VECTOR_DIMENSION})
    with pytest.raises(q1.QdrantReconstructionError, match="not normalized"):
        runner._validate_target(
            valid.model_copy(update={"points": (zero, *valid.points[1:])})
        )
    bad_payload = point.model_copy(update={"payload": {}})
    with pytest.raises(q1.QdrantReconstructionError, match="payload"):
        runner._validate_target(
            valid.model_copy(update={"points": (bad_payload, *valid.points[1:])})
        )


def test_reconstruction_approval_and_evidence_contracts() -> None:
    value = approval()
    with pytest.raises(ValidationError, match="exact frozen Q1 scope"):
        q1.QdrantReconstructionApproval.model_validate(
            {**value.model_dump(), "scope": "broad"}
        )
    with pytest.raises(ValidationError, match="timezone"):
        q1.QdrantReconstructionApproval.model_validate(
            {**value.model_dump(), "approved_at": datetime.now()}
        )
    now = datetime.now(UTC)
    stopped = q1.QdrantReconstructionEvidence(
        approval_sha256="a" * 64,
        a2_evidence_sha256="b" * 64,
        status="stopped",
        started_at=now,
        ended_at=now,
        container_started=False,
        sync_count=0,
        cleanup_verified=False,
        stop_reasons=("stop",),
    )
    envelope = q1.QdrantReconstructionEnvelope(
        evidence_sha256=canonical_json_digest(stopped), evidence=stopped
    )
    assert envelope.evidence.status == "stopped"
    with pytest.raises(ValidationError, match="digest"):
        q1.QdrantReconstructionEnvelope(evidence_sha256="0" * 64, evidence=stopped)
    with pytest.raises(ValidationError, match="timestamps"):
        q1.QdrantReconstructionEvidence(
            **{
                **stopped.model_dump(),
                "ended_at": now - timedelta(seconds=1),
            }
        )
    with pytest.raises(ValidationError, match="needs a reason"):
        q1.QdrantReconstructionEvidence(**{**stopped.model_dump(), "stop_reasons": ()})
    with pytest.raises(ValidationError, match="incomplete"):
        q1.QdrantReconstructionEvidence(
            **{**stopped.model_dump(), "status": "passed", "stop_reasons": ()}
        )


def test_offline_preflight_binds_a2_sources_and_point_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for relative in [q1.PLAN_PATH, *map(Path, q1.FROZEN_SOURCE_SHA256)]:
        source = ROOT / relative
        destination = tmp_path / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
    for relative in (q1.CORE_PATH, q1.CLI_PATH):
        destination = tmp_path / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, destination)
    content = b"model"
    file_sha = hashlib.sha256(content).hexdigest()
    snapshot = (
        tmp_path
        / q1.FINAL_CACHE_PATH
        / "models--Qdrant--all-MiniLM-L6-v2-onnx/snapshots/"
        "d13954661f83248295ba75c1ed411eef3b7b936e"
    )
    snapshot.mkdir(parents=True)
    (snapshot / "model.onnx").write_bytes(content)
    a2_evidence = FastEmbedA2Evidence(
        approval_sha256="a" * 64,
        runner_sha256="runner",
        cli_sha256="cli",
        status="passed",
        started_at=datetime.now(UTC),
        ended_at=datetime.now(UTC),
        atomic_rename_completed=True,
        files=(A2File(path="model.onnx", size=len(content), sha256=file_sha),),
    )
    a2_path = tmp_path / q1.A2_EVIDENCE_PATH
    envelope = FastEmbedA2EvidenceStore(a2_path).save(a2_evidence)
    a2_file_sha = hashlib.sha256(a2_path.read_bytes()).hexdigest()
    backend = Backend()
    runner = q1.QdrantReconstructionRunner(tmp_path, backend)
    runner.store = q1.QdrantReconstructionEvidenceStore(tmp_path / "q1.json")
    value = approval(
        a2_evidence_sha256=envelope.evidence_sha256,
        a2_evidence_file_sha256=a2_file_sha,
    )
    runner._offline_preflight(value)
    (tmp_path / "knowledge/manifest.json").write_text("changed")
    with pytest.raises(q1.QdrantReconstructionError, match="frozen Q1 input"):
        runner._offline_preflight(value)


def test_helpers_freeze_point_manifest_m8_summary_and_reason() -> None:
    repository = KnowledgeRepository(ROOT / "knowledge")
    manifest = repository.load_manifest()
    chunks = DeterministicKnowledgeChunker().chunk(
        repository.load_all(), manifest.repository_version
    )
    assert q1._point_manifest_digest(chunks) == q1.POINT_MANIFEST_SHA256
    assert len(q1._m8_chunk_ids(ROOT / "evaluation/m8-retrieval-v1.json")) == 18
    good = Backend().sync(ROOT)
    q1._validate_summary(good)
    with pytest.raises(q1.QdrantReconstructionError, match="summary"):
        q1._validate_summary(good.model_copy(update={"chunk_count": 25}))
    assert q1._bounded_reason(Exception()) == "Exception"
    assert q1._bounded_reason(Exception("x" * 600)) == "x" * 500


def test_q1_store_and_approval_loader_reject_invalid_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = q1.QdrantReconstructionEvidenceStore(tmp_path / "missing.json")
    with pytest.raises(q1.QdrantReconstructionError, match="does not exist"):
        store.load()
    (tmp_path / "missing.json").write_text("bad")
    with pytest.raises(q1.QdrantReconstructionError, match="invalid"):
        store.load()
    runner = q1.QdrantReconstructionRunner(ROOT, Backend())
    monkeypatch.setattr(q1, "APPROVAL_PATH", Path("expected.json"))
    wrong = tmp_path / "wrong.json"
    wrong.write_text("{}")
    with pytest.raises(q1.QdrantReconstructionError, match="outside"):
        runner._load_approval(wrong)


def test_runner_rejects_identity_m6_drift_and_preexisting_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend = Backend()
    runner, _ = configured_runner(tmp_path, monkeypatch, backend)
    monkeypatch.setattr(
        backend,
        "preflight",
        lambda: q1.ContainerIdentity(
            container_id="changed", image=q1.IMAGE, volume=q1.VOLUME, status="exited"
        ),
    )
    with pytest.raises(q1.QdrantReconstructionError, match="identity changed"):
        runner.run(tmp_path / "approval.json")
    assert "stop" not in backend.calls

    backend = Backend()
    original_collection = backend.collection

    def changed_m6(name: str) -> q1.CollectionSnapshot | None:
        value = original_collection(name)
        if name == q1.M6_COLLECTION and backend.m6_reads == 2:
            return m6_snapshot(2.0)
        return value

    monkeypatch.setattr(backend, "collection", changed_m6)
    runner, _ = configured_runner(tmp_path / "second", monkeypatch, backend)
    with pytest.raises(q1.QdrantReconstructionError, match="M6 collection changed"):
        runner.run(tmp_path / "approval.json")


def test_runner_retains_original_failure_when_cleanup_also_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend = Backend()
    backend.target_reads = 1
    backend.stop_error = q1.QdrantReconstructionError("secondary stop failure")
    runner, _ = configured_runner(tmp_path, monkeypatch, backend)
    with pytest.raises(q1.QdrantReconstructionError, match="already exists"):
        runner.run(tmp_path / "approval.json")


def test_q1_store_size_collision_symlink_and_approval_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = datetime.now(UTC)
    evidence = q1.QdrantReconstructionEvidence(
        approval_sha256="a" * 64,
        a2_evidence_sha256="b" * 64,
        status="stopped",
        started_at=now,
        ended_at=now,
        container_started=False,
        sync_count=0,
        cleanup_verified=False,
        stop_reasons=("stop",),
    )
    monkeypatch.setattr(q1, "MAX_EVIDENCE_BYTES", 1)
    with pytest.raises(q1.QdrantReconstructionError, match="size"):
        q1.QdrantReconstructionEvidenceStore(tmp_path / "large.json").save(evidence)
    monkeypatch.setattr(q1, "MAX_EVIDENCE_BYTES", 256 * 1024)
    collision = tmp_path / "collision.json"
    collision.write_text("x")
    with pytest.raises(q1.QdrantReconstructionError, match="persist"):
        q1.QdrantReconstructionEvidenceStore(collision).save(evidence)
    target = tmp_path / "target"
    target.write_text("x")
    link = tmp_path / "link"
    link.symlink_to(target)
    with pytest.raises(q1.QdrantReconstructionError, match="unsafe"):
        q1.QdrantReconstructionEvidenceStore(link).load()

    runner = q1.QdrantReconstructionRunner(tmp_path, Backend())
    approval_path = tmp_path / q1.APPROVAL_PATH
    approval_path.parent.mkdir(parents=True)
    expected_approval = approval()
    approval_path.write_text(expected_approval.model_dump_json())
    loaded, file_sha = runner._load_approval(approval_path)
    assert loaded == expected_approval
    assert file_sha == hashlib.sha256(approval_path.read_bytes()).hexdigest()
    approval_path.write_bytes(b"x" * (q1.MAX_APPROVAL_BYTES + 1))
    with pytest.raises(q1.QdrantReconstructionError, match="size"):
        runner._load_approval(approval_path)
    approval_path.write_text("bad")
    with pytest.raises(q1.QdrantReconstructionError, match="invalid"):
        runner._load_approval(approval_path)


def test_live_backend_preflight_start_stop_and_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend = q1.DockerQdrantReconstructionBackend(tmp_path)
    monkeypatch.setattr(q1, "_port_open", lambda _port: False)
    container = {
        "Id": q1.CONTAINER_ID,
        "Image": "sha256:image",
        "Mounts": [{"Type": "volume", "Name": q1.VOLUME}],
        "HostConfig": {
            "PortBindings": {"6333/tcp": [{"HostIp": "127.0.0.1", "HostPort": "6334"}]}
        },
        "State": {"Status": "exited"},
    }

    def docker(*args: str) -> str:
        if args[:2] == ("image", "inspect"):
            return json.dumps([{"RepoDigests": [q1.IMAGE]}])
        if args[0] == "start":
            return q1.CONTAINER_NAME + "\n"
        if args[0] == "stop":
            return q1.CONTAINER_NAME + "\n"
        return json.dumps([container])

    monkeypatch.setattr(backend, "_docker", docker)
    assert backend.preflight().container_id == q1.CONTAINER_ID
    backend.start()
    assert backend.started
    backend.stop()
    assert not backend.started
    assert backend.cleanup_verified()
    with pytest.raises(q1.QdrantReconstructionError, match="not owned"):
        backend.stop()
    monkeypatch.setattr(q1, "_port_open", lambda port: port == 6333)
    with pytest.raises(q1.QdrantReconstructionError, match="already in use"):
        backend.preflight()


def test_live_backend_rejects_inspect_port_and_start_drift(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend = q1.DockerQdrantReconstructionBackend(tmp_path)
    monkeypatch.setattr(q1, "_port_open", lambda _port: False)
    monkeypatch.setattr(backend, "_docker", lambda *_args: "[]")
    with pytest.raises(q1.QdrantReconstructionError, match="inspect response"):
        backend.preflight()
    container = {
        "Id": q1.CONTAINER_ID,
        "Image": "image",
        "Mounts": [],
        "HostConfig": {"PortBindings": {}},
        "State": {"Status": "exited"},
    }
    monkeypatch.setattr(
        backend,
        "_docker",
        lambda *args: (
            json.dumps([{"RepoDigests": []}])
            if args[0] == "image"
            else json.dumps([container])
        ),
    )
    with pytest.raises(q1.QdrantReconstructionError, match="port binding"):
        backend.preflight()
    monkeypatch.setattr(backend, "_docker", lambda *_args: "other")
    with pytest.raises(q1.QdrantReconstructionError, match="unexpected container"):
        backend.start()


class Response:
    def __init__(self, value: Any) -> None:
        self.value = value

    def __enter__(self) -> Response:
        return self

    def __exit__(self, *_args: Any) -> None:
        return None

    def read(self, _limit: int | None = None) -> bytes:
        if isinstance(self.value, bytes):
            return self.value
        return json.dumps(self.value).encode()


def test_live_backend_ready_request_and_timeout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend = q1.DockerQdrantReconstructionBackend(tmp_path)
    states = iter([False, True])
    monkeypatch.setattr(q1, "_port_open", lambda _port: next(states))
    time_module = cast(Any, q1).time
    monkeypatch.setattr(time_module, "sleep", lambda _value: None)
    monkeypatch.setattr(q1, "urlopen", lambda *_args, **_kwargs: Response(b"ready"))
    backend.ready()
    monkeypatch.setattr(q1, "_port_open", lambda _port: False)
    times = iter([0.0, 31.0])
    monkeypatch.setattr(time_module, "monotonic", lambda: next(times))
    with pytest.raises(q1.QdrantReconstructionError, match="did not become ready"):
        backend.ready()
    monkeypatch.setattr(q1, "_port_open", lambda _port: True)
    monkeypatch.setattr(time_module, "monotonic", lambda: 0.0)
    monkeypatch.setattr(
        q1,
        "urlopen",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(URLError("no")),
    )
    with pytest.raises(q1.QdrantReconstructionError, match="readiness request"):
        backend.ready()


def test_live_backend_collection_pagination_absence_and_malformed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend = q1.DockerQdrantReconstructionBackend(tmp_path)
    metadata: dict[str, Any] = {
        "result": {"config": {"params": {"vectors": {"size": 3, "distance": "Cosine"}}}}
    }
    pages = iter(
        [
            {
                "result": {
                    "points": [{"id": "1", "vector": [1, 0, 0], "payload": {}}],
                    "next_page_offset": 2,
                }
            },
            {"result": {"points": [], "next_page_offset": None}},
        ]
    )
    monkeypatch.setattr(
        backend,
        "_request",
        lambda method, _path, _payload=None: (
            metadata if method == "GET" else next(pages)
        ),
    )
    result = backend.collection("collection")
    assert result and result.points[0].point_id == "1"
    monkeypatch.setattr(
        backend,
        "_request",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            q1.QdrantReconstructionError("Qdrant HTTP 404")
        ),
    )
    assert backend.collection("missing") is None
    monkeypatch.setattr(
        backend,
        "_request",
        lambda method, _path, _payload=None: (
            metadata if method == "GET" else {"result": {"points": "bad"}}
        ),
    )
    with pytest.raises(q1.QdrantReconstructionError, match="point page"):
        backend.collection("bad")
    monkeypatch.setattr(
        backend,
        "_request",
        lambda method, _path, _payload=None: (
            metadata if method == "GET" else {"result": {"points": [{}]}}
        ),
    )
    with pytest.raises(q1.QdrantReconstructionError, match="stored point"):
        backend.collection("bad-point")


def test_live_backend_sync_docker_request_and_port_helpers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend = q1.DockerQdrantReconstructionBackend(tmp_path)
    summary = Backend().sync(tmp_path)
    completed = subprocess.CompletedProcess(
        [], 0, stdout=summary.model_dump_json(), stderr=""
    )
    subprocess_module = cast(Any, q1).subprocess
    monkeypatch.setattr(subprocess_module, "run", lambda *_args, **_kwargs: completed)
    assert backend.sync(tmp_path) == summary


def test_live_backend_accepts_the_complete_knowledge_index_summary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend = q1.DockerQdrantReconstructionBackend(tmp_path)
    index_summary = KnowledgeIndexSummary(
        collection_name=q1.TARGET_COLLECTION,
        repository_version="1.0.0",
        document_count=6,
        chunk_count=26,
        upserted_point_count=26,
        deleted_stale_point_count=0,
    )
    completed = subprocess.CompletedProcess(
        [], 0, stdout=index_summary.model_dump_json(), stderr=""
    )
    subprocess_module = cast(Any, q1).subprocess
    monkeypatch.setattr(subprocess_module, "run", lambda *_args, **_kwargs: completed)

    result = backend.sync(tmp_path)

    assert result.model_dump(mode="json") == index_summary.model_dump(mode="json")
    docker_result = subprocess.CompletedProcess([], 0, stdout="ok", stderr="")
    monkeypatch.setattr(
        subprocess_module, "run", lambda *_args, **_kwargs: docker_result
    )
    assert backend._docker("inspect") == "ok"
    monkeypatch.setattr(
        subprocess_module,
        "run",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError("bad")),
    )
    with pytest.raises(q1.QdrantReconstructionError, match="knowledge sync"):
        backend.sync(tmp_path)
    with pytest.raises(q1.QdrantReconstructionError, match="Docker command"):
        backend._docker("inspect")

    monkeypatch.setattr(q1, "urlopen", lambda *_args, **_kwargs: Response({"ok": True}))
    assert backend._request("GET", "/x") == {"ok": True}
    assert backend._request("POST", "/x", {"x": 1}) == {"ok": True}
    monkeypatch.setattr(q1, "urlopen", lambda *_args, **_kwargs: Response([]))
    with pytest.raises(q1.QdrantReconstructionError, match="not an object"):
        backend._request("GET", "/x")
    http = HTTPError("url", 404, "missing", Message(), io.BytesIO())
    monkeypatch.setattr(
        q1, "urlopen", lambda *_args, **_kwargs: (_ for _ in ()).throw(http)
    )
    with pytest.raises(q1.QdrantReconstructionError, match="HTTP 404"):
        backend._request("GET", "/x")
    monkeypatch.setattr(q1, "urlopen", lambda *_args, **_kwargs: Response(b"bad"))
    with pytest.raises(q1.QdrantReconstructionError, match="request failed"):
        backend._request("GET", "/x")

    class Socket:
        def __enter__(self) -> Socket:
            return self

        def __exit__(self, *_args: Any) -> None:
            return None

        def settimeout(self, _value: float) -> None:
            pass

        def connect_ex(self, _address: Any) -> int:
            return 0

    socket_module = cast(Any, q1).socket
    monkeypatch.setattr(socket_module, "socket", lambda *_args: Socket())
    assert q1._port_open(6334)


def build_offline_project(
    tmp_path: Path,
) -> tuple[
    q1.QdrantReconstructionRunner,
    q1.QdrantReconstructionApproval,
    Path,
    Path,
]:
    for relative in [q1.PLAN_PATH, *map(Path, q1.FROZEN_SOURCE_SHA256)]:
        source = ROOT / relative
        destination = tmp_path / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
    for relative in (q1.CORE_PATH, q1.CLI_PATH):
        destination = tmp_path / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / relative, destination)
    content = b"model"
    file_sha = hashlib.sha256(content).hexdigest()
    snapshot = (
        tmp_path
        / q1.FINAL_CACHE_PATH
        / "models--Qdrant--all-MiniLM-L6-v2-onnx/snapshots/"
        "d13954661f83248295ba75c1ed411eef3b7b936e"
    )
    snapshot.mkdir(parents=True)
    model = snapshot / "model.onnx"
    model.write_bytes(content)
    now = datetime.now(UTC)
    a2_evidence = FastEmbedA2Evidence(
        approval_sha256="a" * 64,
        runner_sha256="runner",
        cli_sha256="cli",
        status="passed",
        started_at=now,
        ended_at=now,
        atomic_rename_completed=True,
        files=(A2File(path="model.onnx", size=len(content), sha256=file_sha),),
    )
    a2_path = tmp_path / q1.A2_EVIDENCE_PATH
    envelope = FastEmbedA2EvidenceStore(a2_path).save(a2_evidence)
    value = approval(
        a2_evidence_sha256=envelope.evidence_sha256,
        a2_evidence_file_sha256=hashlib.sha256(a2_path.read_bytes()).hexdigest(),
    )
    runner = q1.QdrantReconstructionRunner(tmp_path, Backend())
    runner.store = q1.QdrantReconstructionEvidenceStore(tmp_path / "q1.json")
    return runner, value, a2_path, model


def test_offline_preflight_rejects_each_lineage_boundary(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner, value, a2_path, model = build_offline_project(tmp_path)
    runner.store.path.write_text("existing")
    with pytest.raises(q1.QdrantReconstructionError, match="already exists"):
        runner._offline_preflight(value)
    runner.store.path.unlink()
    with pytest.raises(q1.QdrantReconstructionError, match="runner identity"):
        runner._offline_preflight(value.model_copy(update={"runner_sha256": "0" * 64}))
    cli = tmp_path / q1.CLI_PATH
    original_cli = cli.read_bytes()
    cli.write_text("changed")
    with pytest.raises(q1.QdrantReconstructionError, match="CLI identity"):
        runner._offline_preflight(value)
    cli.write_bytes(original_cli)
    with pytest.raises(q1.QdrantReconstructionError, match="file identity"):
        runner._offline_preflight(
            value.model_copy(update={"a2_evidence_file_sha256": "0" * 64})
        )
    with pytest.raises(q1.QdrantReconstructionError, match="does not authorize"):
        runner._offline_preflight(
            value.model_copy(update={"a2_evidence_sha256": "0" * 64})
        )
    cache = tmp_path / q1.FINAL_CACHE_PATH
    moved = tmp_path / "cache-moved"
    cache.rename(moved)
    with pytest.raises(q1.QdrantReconstructionError, match="unsafe or absent"):
        runner._offline_preflight(value)
    moved.rename(cache)
    model.write_bytes(b"bad")
    with pytest.raises(q1.QdrantReconstructionError, match="admitted cache changed"):
        runner._offline_preflight(value)
    model.write_bytes(b"model")
    monkeypatch.setattr(q1, "POINT_MANIFEST_SHA256", "0" * 64)
    with pytest.raises(q1.QdrantReconstructionError, match="26-point"):
        runner._offline_preflight(value)
    monkeypatch.setattr(
        q1,
        "POINT_MANIFEST_SHA256",
        "d3eac6e3132690b8eb349b2d6333d9c02d954c35e6b6d4be1d0b4c7ee40ff6b1",
    )
    monkeypatch.setattr(q1, "M8_DATASET_SHA256", "0" * 64)
    with pytest.raises(q1.QdrantReconstructionError, match="M8 canonical"):
        runner._offline_preflight(value)
    assert a2_path.exists()


def test_target_missing_judgment_and_m6_after_absent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend = Backend()
    runner, _ = configured_runner(tmp_path, monkeypatch, backend)
    original_m8 = q1._m8_chunk_ids
    monkeypatch.setattr(q1, "_m8_chunk_ids", lambda _path: {"missing"})
    with pytest.raises(q1.QdrantReconstructionError, match="judgment"):
        runner._validate_target(target_snapshot())
    monkeypatch.setattr(q1, "_m8_chunk_ids", original_m8)

    backend = Backend()
    original = backend.collection

    def missing_after(name: str) -> q1.CollectionSnapshot | None:
        value = original(name)
        if name == q1.M6_COLLECTION and backend.m6_reads == 2:
            return None
        return value

    monkeypatch.setattr(backend, "collection", missing_after)
    runner, _ = configured_runner(tmp_path / "run", monkeypatch, backend)
    with pytest.raises(q1.QdrantReconstructionError, match="disappeared"):
        runner.run(tmp_path / "approval.json")


def test_q1_evidence_store_symlink_parent_and_collection_non_404(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "target"
    target.mkdir()
    parent = tmp_path / "parent"
    parent.symlink_to(target, target_is_directory=True)
    now = datetime.now(UTC)
    evidence = q1.QdrantReconstructionEvidence(
        approval_sha256="a" * 64,
        a2_evidence_sha256="b" * 64,
        status="stopped",
        started_at=now,
        ended_at=now,
        container_started=False,
        sync_count=0,
        cleanup_verified=False,
        stop_reasons=("stop",),
    )
    with pytest.raises(q1.QdrantReconstructionError, match="root cannot be a symlink"):
        q1.QdrantReconstructionEvidenceStore(parent / "evidence.json").save(evidence)
    backend = q1.DockerQdrantReconstructionBackend(tmp_path)
    monkeypatch.setattr(
        backend,
        "_request",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(
            q1.QdrantReconstructionError("other")
        ),
    )
    with pytest.raises(q1.QdrantReconstructionError, match="other"):
        backend.collection("x")
