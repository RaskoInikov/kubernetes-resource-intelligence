"""Offline tests for the approval-gated M17 D1 restoration runner."""

from __future__ import annotations

import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from kri.qdrant_reconstruction import (
    CONTAINER_ID,
    IMAGE,
    VOLUME,
    ContainerIdentity,
    _sha256,
)
from scripts import run_m17_dependency_restoration_v2 as d1

ROOT = Path(__file__).parents[1]


def approval(**updates: Any) -> d1.D1Approval:
    values = {
        "approval_id": "m17-dependency-restoration-approval-20261129-v2-r4",
        "procedure_sha256": d1.PROCEDURE_SHA256,
        "q1_evidence_sha256": d1.Q1_CANONICAL_SHA256,
        "q1_evidence_file_sha256": d1.Q1_FILE_SHA256,
        "runner_sha256": _sha256(ROOT / d1.RUNNER_PATH),
        "approver": "tester",
        "approved_at": datetime.now(UTC),
        "scope": d1.SCOPE,
        **updates,
    }
    return d1.D1Approval.model_validate(values)


def kube_identity() -> d1.KubernetesIdentity:
    return d1.KubernetesIdentity(
        deployment_uid="deployment",
        deployment_resource_version="1",
        service_uid="service",
        service_resource_version="2",
        pod_name="prometheus-1",
        pod_uid="pod",
        pod_resource_version="3",
        pod_restart_count=0,
        endpoint="10.0.0.1:9090",
    )


class Process:
    pid = 12345

    def poll(self) -> int | None:
        return None


class Backend:
    def __init__(self) -> None:
        self.calls: list[str] = []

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

    def collection(self, name: str) -> object:
        self.calls.append(f"collection:{name}")
        return name


def configured(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[d1.D1Runner, Backend]:
    runner = d1.D1Runner(ROOT)
    runner.evidence_path = tmp_path / "evidence.json"
    backend = Backend()
    runner.backend = backend  # type: ignore[assignment]
    monkeypatch.setattr(runner, "_approval", lambda _path: (approval(), "a" * 64))
    monkeypatch.setattr(runner, "_offline_preflight", lambda _approval: None)
    monkeypatch.setattr(runner, "_kubernetes_identity", kube_identity)
    monkeypatch.setattr(runner, "_wait_for_listener", lambda *_args: None)
    monkeypatch.setattr(runner, "_wait_for_qdrant_port", lambda: None)
    monkeypatch.setattr(d1, "_process_start_ticks", lambda _pid: 99)
    monkeypatch.setattr(d1, "_port_open", lambda _port: False)
    monkeypatch.setattr(d1, "_get_once", lambda _url: None)
    monkeypatch.setattr(d1, "_snapshot_digest", lambda value: value)
    monkeypatch.setattr(
        subprocess,
        "Popen",
        lambda *_args, **_kwargs: Process(),
    )
    return runner, backend


def test_d1_pass_leaves_only_owned_dependencies_running(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner, backend = configured(tmp_path, monkeypatch)
    monkeypatch.setattr(d1, "TARGET_COLLECTION", d1.Q1_TARGET_SHA256)
    monkeypatch.setattr(d1, "M6_COLLECTION", d1.Q1_M6_SHA256)

    result = runner.run(tmp_path / "approval.json")

    assert result.evidence.status == "passed"
    assert result.evidence.dependencies_running is True
    assert result.evidence.cleanup_required is True
    assert result.evidence.cleanup_verified is False
    assert backend.calls == [
        "preflight",
        "start",
        f"collection:{d1.Q1_TARGET_SHA256}",
        f"collection:{d1.Q1_M6_SHA256}",
    ]


def test_d1_stop_performs_owned_cleanup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner, _backend = configured(tmp_path, monkeypatch)
    monkeypatch.setattr(
        d1, "_get_once", lambda _url: (_ for _ in ()).throw(OSError("down"))
    )
    monkeypatch.setattr(runner, "_cleanup", lambda *_args: True)

    with pytest.raises(RuntimeError, match="down"):
        runner.run(tmp_path / "approval.json")

    envelope = d1.D1Envelope.model_validate_json(runner.evidence_path.read_bytes())
    assert envelope.evidence.status == "stopped"
    assert envelope.evidence.cleanup_verified is True


def test_real_offline_preflight_and_cli_help(tmp_path: Path) -> None:
    runner = d1.D1Runner(ROOT)
    runner.evidence_path = tmp_path / "absent.json"
    runner._offline_preflight(approval())

    completed = subprocess.run(
        [
            str(ROOT / ".venv/bin/python"),
            str(ROOT / d1.RUNNER_PATH),
            "--help",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "--approval" in completed.stdout
