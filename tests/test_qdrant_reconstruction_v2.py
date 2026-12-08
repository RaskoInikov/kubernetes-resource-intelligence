"""Offline regressions for Q1 V2 readiness stabilization and frozen lineage."""

from __future__ import annotations

import hashlib
import subprocess
import sys
from datetime import UTC, datetime
from email.message import Message
from pathlib import Path
from urllib.error import HTTPError, URLError

import pytest

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import qdrant_reconstruction_v2_core as v2  # type: ignore[import-not-found]  # noqa: E402


class Response:
    def __init__(self, body: bytes = b"health check passed") -> None:
        self.body = body

    def __enter__(self) -> Response:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def read(self, _limit: int) -> bytes:
        return self.body


def approval() -> v2.QdrantReconstructionV2Approval:
    core = hashlib.sha256((ROOT / v2.CORE_PATH).read_bytes()).hexdigest()
    return v2.QdrantReconstructionV2Approval(
        approval_id=v2.APPROVAL_ID,
        q1_id=v2.Q1_ID,
        plan_id=v2.PLAN_ID,
        plan_sha256=v2.PLAN_SHA256,
        gate="Q1_V2",
        a2_evidence_sha256=v2.A2_EVIDENCE_SHA256,
        a2_evidence_file_sha256=v2.A2_EVIDENCE_FILE_SHA256,
        v1_stop_evidence_sha256=v2.V1_EVIDENCE_SHA256,
        diagnostic_sha256=v2.DIAGNOSTIC_SHA256,
        runner_sha256=core,
        cli_sha256=v2.CLI_SHA256,
        container_id=v2.v1.CONTAINER_ID,
        image=v2.v1.IMAGE,
        volume=v2.v1.VOLUME,
        source_manifest_sha256=v2.v1.FROZEN_SOURCE_SHA256["knowledge/manifest.json"],
        point_manifest_sha256=v2.v1.POINT_MANIFEST_SHA256,
        point_count=26,
        approver="offline-test",
        approved_at=datetime.now(UTC),
        scope=v2.APPROVAL_SCOPE,
    )


def backend(monkeypatch: pytest.MonkeyPatch) -> v2.DockerQdrantReconstructionBackendV2:
    monkeypatch.setattr(v2.v1, "_port_open", lambda _port: True)
    monkeypatch.setattr(v2.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(v2.time, "monotonic", lambda: 0.0)
    return v2.DockerQdrantReconstructionBackendV2(ROOT)


def test_readiness_retries_transient_transport_then_passes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = backend(monkeypatch)
    responses: list[Response | Exception] = [URLError("starting"), Response()]

    def request(*_args: object, **_kwargs: object) -> Response:
        value = responses.pop(0)
        if isinstance(value, Exception):
            raise value
        return value

    monkeypatch.setattr(v2, "urlopen", request)
    target.ready()
    assert target.readiness_attempts == 2
    assert target.readiness_last_error is None


def test_readiness_retries_503_but_rejects_permanent_http(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = backend(monkeypatch)
    responses = [
        HTTPError("http://qdrant/readyz", 503, "starting", Message(), None),
        HTTPError("http://qdrant/readyz", 404, "missing", Message(), None),
    ]

    def request(*_args: object, **_kwargs: object) -> Response:
        raise responses.pop(0)

    monkeypatch.setattr(v2, "urlopen", request)
    with pytest.raises(v2.v1.QdrantReconstructionError, match="permanent HTTP 404"):
        target.ready()
    assert target.readiness_attempts == 2


def test_readiness_stops_at_attempt_limit_and_bounds_body(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = backend(monkeypatch)
    monkeypatch.setattr(v2, "READINESS_MAX_ATTEMPTS", 2)
    monkeypatch.setattr(
        v2, "urlopen", lambda *_args, **_kwargs: (_ for _ in ()).throw(URLError("no"))
    )
    with pytest.raises(v2.v1.QdrantReconstructionError, match="after 2 attempts"):
        target.ready()

    target = backend(monkeypatch)
    monkeypatch.setattr(v2, "urlopen", lambda *_args, **_kwargs: Response(b"x" * 4097))
    with pytest.raises(v2.v1.QdrantReconstructionError, match="size limit"):
        target.ready()


def test_real_consumed_evidence_remains_valid_and_fail_closed() -> None:
    envelope = v2.QdrantReconstructionV2EvidenceStore(ROOT / v2.EVIDENCE_PATH).load()
    assert envelope.evidence_sha256 == (
        "28292e5c5149fcffed85d5f6d6a65acbeb0b1d26ee27eaf1586dcc55718633e9"
    )
    assert envelope.evidence.status == "stopped"
    assert envelope.evidence.cleanup_verified is True


def test_direct_cli_help_uses_repository_bootstrap() -> None:
    completed = subprocess.run(
        [
            str(ROOT / ".venv/bin/python"),
            str(ROOT / "scripts/run_m17_qdrant_reconstruction_v2.py"),
            "--help",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "--approval" in completed.stdout
