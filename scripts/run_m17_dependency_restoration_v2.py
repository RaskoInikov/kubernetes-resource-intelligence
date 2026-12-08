#!/usr/bin/env python3
"""Execute the separately approved M17 D1 dependency restoration gate."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import socket
import subprocess
import sys
import time
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal
from urllib.request import Request, urlopen
from uuid import uuid4

from pydantic import Field, ValidationError, model_validator

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from kri.compatibility import canonical_json_digest
from kri.model_acquisition import StrictModel
from kri.qdrant_reconstruction import (
    CONTAINER_ID,
    IMAGE,
    M6_COLLECTION,
    TARGET_COLLECTION,
    VOLUME,
    ContainerIdentity,
    DockerQdrantReconstructionBackend,
    QdrantReconstructionError,
    _sha256,
    _snapshot_digest,
)

ROOT = Path(__file__).resolve().parents[1]
PROCEDURE_PATH = Path("docs/M17_DEPENDENCY_RESTORATION_PROCEDURE_V2.md")
PROCEDURE_SHA256 = "3a6d42bcdcd0b9e0de95f42596a16c5394f3099c6006e2e7d8b5efc72d5ab056"
Q1_EVIDENCE_PATH = Path(
    ".kri-state/qdrant-reconstruction/evidence/m17-qdrant-verification-20261127-v3.json"
)
Q1_CANONICAL_SHA256 = "13033996918a1e0caa315123e6ef2c8594f530991a8eb625cacc960057770d55"
Q1_FILE_SHA256 = "e02b55bcf614f13af58e2dcaef5e9b1294f37ff1bd2794c45c1dd9c3dc96c867"
Q1_TARGET_SHA256 = "38fe34be3f93094753696c7efa640ac61c0941c930abab5b357018266d43ebf2"
Q1_M6_SHA256 = "efe659a2a141705004aee4a956e9e39fe8ff9344472761c6aee405fc60fa2a1d"
MANIFEST_PATH = Path("deploy/monitoring/prometheus.yaml")
MANIFEST_SHA256 = "4e789d0b0d9ff4b5eea92a6f2ebaf5313744e2df560f45bf04b9cc93a5530de3"
RUNNER_PATH = Path("scripts/run_m17_dependency_restoration_v2.py")
APPROVAL_PATH = Path(
    ".kri-state/dependency-restoration/approvals/"
    "m17-dependency-restoration-20261129-v2-r4.json"
)
EVIDENCE_PATH = Path(
    ".kri-state/dependency-restoration/evidence/"
    "m17-dependency-restoration-20261129-v2-r4.json"
)
CONTEXT = "kind-kube-optimizer"
NAMESPACE = "kri-monitoring"
PROMETHEUS_NAME = "kri-prometheus"
PROMETHEUS_IMAGE = (
    "prom/prometheus@sha256:"
    "8672a850efe2f9874702406c8318704edb363587f8c2ca88586b4c8fdb5cea24"
)
PORT_FORWARD_COMMAND = (
    "kubectl",
    "--context",
    CONTEXT,
    "--namespace",
    NAMESPACE,
    "port-forward",
    "--address",
    "127.0.0.1",
    "service/kri-prometheus",
    "9090:9090",
)
MAX_RECORD_BYTES = 65_536
MAX_HTTP_BYTES = 4096
SCOPE = (
    "D1: revalidate passing Q1 V3 and exact Prometheus/Qdrant identities; "
    "start one owned kubectl port-forward on 127.0.0.1:9090 and only retained "
    "kic-m6-qdrant on 127.0.0.1:6334; require one Prometheus and one Qdrant "
    "readiness GET plus exact target metadata and protected M6 inventory; "
    "persist one create-only ownership record; leave only those dependencies "
    "running after PASS for separately approved M17 acceptance; clean up both "
    "on STOP; no Kubernetes mutation, Qdrant write, inference, experiment, API "
    "startup, or M17 G1-G3."
)


class D1Approval(StrictModel):
    schema_version: Literal["2.0"] = "2.0"
    approval_id: str
    procedure_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    q1_evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    q1_evidence_file_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    runner_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    approver: str = Field(min_length=1, max_length=200)
    approved_at: datetime
    scope: str = Field(max_length=2500)

    @model_validator(mode="after")
    def exact_scope(self) -> D1Approval:
        if (
            self.approval_id != "m17-dependency-restoration-approval-20261129-v2-r4"
            or self.procedure_sha256 != PROCEDURE_SHA256
            or self.q1_evidence_sha256 != Q1_CANONICAL_SHA256
            or self.q1_evidence_file_sha256 != Q1_FILE_SHA256
            or self.scope != SCOPE
        ):
            raise ValueError("D1 approval does not bind the exact frozen scope")
        return self


class KubernetesIdentity(StrictModel):
    deployment_uid: str
    deployment_resource_version: str
    service_uid: str
    service_resource_version: str
    pod_name: str
    pod_uid: str
    pod_resource_version: str
    pod_restart_count: int = Field(ge=0)
    endpoint: str


class D1Evidence(StrictModel):
    schema_version: Literal["2.0"] = "2.0"
    d1_id: Literal["m17-dependency-restoration-20261129-v2-r2"] = (
        "m17-dependency-restoration-20261129-v2-r2"
    )
    approval_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    q1_evidence_sha256: str = Q1_CANONICAL_SHA256
    status: Literal["passed", "stopped"]
    started_at: datetime
    ended_at: datetime
    kubernetes: KubernetesIdentity | None = None
    port_forward_pid: int | None = Field(default=None, ge=1)
    port_forward_start_ticks: int | None = Field(default=None, ge=0)
    prometheus_ready: bool = False
    qdrant_started: bool = False
    qdrant_ready: bool = False
    target_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    m6_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    dependencies_running: bool = False
    cleanup_required: bool = False
    cleanup_verified: bool = False
    stop_reasons: tuple[str, ...] = Field(max_length=4)

    @model_validator(mode="after")
    def complete_outcome(self) -> D1Evidence:
        if self.ended_at < self.started_at:
            raise ValueError("D1 timestamps are reversed")
        if self.q1_evidence_sha256 != Q1_CANONICAL_SHA256:
            raise ValueError("D1 Q1 lineage changed")
        if self.status == "passed" and (
            self.kubernetes is None
            or self.port_forward_pid is None
            or self.port_forward_start_ticks is None
            or not self.prometheus_ready
            or not self.qdrant_started
            or not self.qdrant_ready
            or self.target_sha256 != Q1_TARGET_SHA256
            or self.m6_sha256 != Q1_M6_SHA256
            or not self.dependencies_running
            or not self.cleanup_required
            or self.cleanup_verified
            or self.stop_reasons
        ):
            raise ValueError("passing D1 evidence is incomplete")
        if self.status == "stopped" and (
            not self.stop_reasons or not self.cleanup_verified
        ):
            raise ValueError("stopped D1 evidence requires verified cleanup")
        return self


class D1Envelope(StrictModel):
    schema_version: Literal["2.0"] = "2.0"
    evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    evidence: D1Evidence

    @model_validator(mode="after")
    def exact_digest(self) -> D1Envelope:
        if self.evidence_sha256 != canonical_json_digest(self.evidence):
            raise ValueError("D1 evidence digest does not match")
        return self


def _process_start_ticks(pid: int) -> int:
    value = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    tail = value[value.rindex(")") + 2 :].split()
    return int(tail[19])


def _listener_inodes(port: int) -> set[str]:
    result: set[str] = set()
    lines = Path("/proc/net/tcp").read_text(encoding="utf-8").splitlines()[1:]
    for line in lines:
        columns = line.split()
        address, raw_port = columns[1].split(":", 1)
        if address == "0100007F" and int(raw_port, 16) == port and columns[3] == "0A":
            result.add(columns[9])
    return result


def _listener_owners(inodes: set[str]) -> set[int]:
    targets = {f"socket:[{inode}]" for inode in inodes}
    owners: set[int] = set()
    for process in Path("/proc").iterdir():
        if not process.name.isdigit():
            continue
        try:
            if any(os.readlink(fd) in targets for fd in (process / "fd").iterdir()):
                owners.add(int(process.name))
        except OSError:
            continue
    return owners


def _port_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.2)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def _get_once(url: str) -> None:
    request = Request(url, method="GET")
    with urlopen(request, timeout=10) as response:
        body = response.read(MAX_HTTP_BYTES + 1)
        if response.status != 200 or len(body) > MAX_HTTP_BYTES:
            raise RuntimeError("dependency readiness response is invalid")


class D1Runner:
    def __init__(self, root: Path = ROOT) -> None:
        self.root = root.resolve()
        self.evidence_path = self.root / EVIDENCE_PATH
        self.backend = DockerQdrantReconstructionBackend(self.root)

    def run(self, approval_path: Path) -> D1Envelope:
        started_at = datetime.now(UTC)
        approval, approval_sha = self._approval(approval_path)
        self._offline_preflight(approval)
        kube: KubernetesIdentity | None = None
        process: subprocess.Popen[bytes] | None = None
        ticks: int | None = None
        prometheus_ready = False
        qdrant_started = False
        qdrant_ready = False
        target_sha: str | None = None
        m6_sha: str | None = None
        failure: Exception | None = None
        cleanup_verified = False
        try:
            kube = self._kubernetes_identity()
            identity = self.backend.preflight()
            expected = ContainerIdentity(
                container_id=CONTAINER_ID,
                image=IMAGE,
                volume=VOLUME,
                status="exited",
            )
            if identity != expected or _port_open(9090):
                raise RuntimeError("dependency startup preconditions changed")
            process = subprocess.Popen(
                list(PORT_FORWARD_COMMAND),
                cwd=self.root,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            ticks = _process_start_ticks(process.pid)
            self._wait_for_listener(process, ticks)
            _get_once("http://127.0.0.1:9090/-/ready")
            prometheus_ready = True
            self.backend.start()
            qdrant_started = True
            self._wait_for_qdrant_port()
            _get_once("http://127.0.0.1:6334/readyz")
            qdrant_ready = True
            target = self.backend.collection(TARGET_COLLECTION)
            m6 = self.backend.collection(M6_COLLECTION)
            if target is None or m6 is None:
                raise RuntimeError("required Qdrant collection is absent")
            target_sha = _snapshot_digest(target)
            m6_sha = _snapshot_digest(m6)
            if target_sha != Q1_TARGET_SHA256 or m6_sha != Q1_M6_SHA256:
                raise RuntimeError("Qdrant collection identity changed")
        except Exception as error:
            failure = error
            cleanup_verified = self._cleanup(process, ticks, qdrant_started)
        status: Literal["passed", "stopped"] = (
            "passed" if failure is None else "stopped"
        )
        reason = None if failure is None else _bounded_reason(failure)
        evidence = D1Evidence(
            approval_sha256=approval_sha,
            status=status,
            started_at=started_at,
            ended_at=datetime.now(UTC),
            kubernetes=kube,
            port_forward_pid=None if process is None else process.pid,
            port_forward_start_ticks=ticks,
            prometheus_ready=prometheus_ready,
            qdrant_started=qdrant_started,
            qdrant_ready=qdrant_ready,
            target_sha256=target_sha,
            m6_sha256=m6_sha,
            dependencies_running=failure is None,
            cleanup_required=failure is None,
            cleanup_verified=cleanup_verified,
            stop_reasons=() if reason is None else (reason,),
        )
        envelope = self._save(evidence)
        if failure is not None:
            raise RuntimeError(reason or "D1 stopped") from failure
        return envelope

    def _offline_preflight(self, approval: D1Approval) -> None:
        frozen = {
            PROCEDURE_PATH: PROCEDURE_SHA256,
            Q1_EVIDENCE_PATH: Q1_FILE_SHA256,
            MANIFEST_PATH: MANIFEST_SHA256,
        }
        if self.evidence_path.exists():
            raise RuntimeError("D1 evidence already exists")
        for relative, digest in frozen.items():
            if _sha256(self.root / relative) != digest:
                raise RuntimeError(f"D1 frozen input changed: {relative}")
        if _sha256(self.root / RUNNER_PATH) != approval.runner_sha256:
            raise RuntimeError("D1 runner identity changed")
        q1 = json.loads((self.root / Q1_EVIDENCE_PATH).read_text())
        if (
            q1.get("evidence_sha256") != Q1_CANONICAL_SHA256
            or canonical_json_digest(q1.get("evidence")) != Q1_CANONICAL_SHA256
            or q1["evidence"].get("status") != "passed"
            or not q1["evidence"].get("cleanup_verified")
        ):
            raise RuntimeError("passing Q1 V3 evidence is invalid")

    def _approval(self, path: Path) -> tuple[D1Approval, str]:
        expected = (self.root / APPROVAL_PATH).resolve()
        try:
            if path.resolve() != expected or path.is_symlink():
                raise RuntimeError("D1 approval path is invalid")
            content = path.read_bytes()
            if len(content) > MAX_RECORD_BYTES:
                raise RuntimeError("D1 approval exceeds size limit")
            return D1Approval.model_validate_json(content), hashlib.sha256(
                content
            ).hexdigest()
        except (OSError, ValidationError) as error:
            raise RuntimeError("invalid D1 approval") from error

    def _kubernetes_identity(self) -> KubernetesIdentity:
        context = self._kubectl("config", "current-context").strip()
        if context != CONTEXT:
            raise RuntimeError("Kubernetes context changed")
        deployment = self._kubectl_json("get", "deployment", PROMETHEUS_NAME)
        service = self._kubectl_json("get", "service", PROMETHEUS_NAME)
        endpoints = self._kubectl_json("get", "endpoints", PROMETHEUS_NAME)
        pods = self._kubectl_json(
            "get", "pods", "-l", "app.kubernetes.io/name=kri-prometheus"
        )
        containers = deployment["spec"]["template"]["spec"]["containers"]
        if (
            deployment["metadata"]["name"] != PROMETHEUS_NAME
            or deployment["metadata"]["namespace"] != NAMESPACE
            or deployment["status"].get("readyReplicas") != 1
            or deployment["status"].get("availableReplicas") != 1
            or len(containers) != 1
            or containers[0].get("image") != PROMETHEUS_IMAGE
        ):
            raise RuntimeError("Prometheus Deployment identity or readiness changed")
        if (
            service["metadata"]["name"] != PROMETHEUS_NAME
            or service["metadata"]["namespace"] != NAMESPACE
        ):
            raise RuntimeError("Prometheus Service identity changed")
        ready_pods = [item for item in pods.get("items", []) if _pod_ready(item)]
        if len(ready_pods) != 1:
            raise RuntimeError("Prometheus Pod readiness is ambiguous")
        pod = ready_pods[0]
        statuses = pod["status"].get("containerStatuses", [])
        if len(statuses) != 1 or not isinstance(statuses[0].get("restartCount"), int):
            raise RuntimeError("Prometheus Pod restart count is invalid")
        subsets = endpoints.get("subsets", [])
        addresses = [
            f"{address['ip']}:{port['port']}"
            for subset in subsets
            for address in subset.get("addresses", [])
            for port in subset.get("ports", [])
            if port.get("port") == 9090
        ]
        if len(addresses) != 1:
            raise RuntimeError("Prometheus endpoint identity is ambiguous")
        return KubernetesIdentity(
            deployment_uid=deployment["metadata"]["uid"],
            deployment_resource_version=deployment["metadata"]["resourceVersion"],
            service_uid=service["metadata"]["uid"],
            service_resource_version=service["metadata"]["resourceVersion"],
            pod_name=pod["metadata"]["name"],
            pod_uid=pod["metadata"]["uid"],
            pod_resource_version=pod["metadata"]["resourceVersion"],
            pod_restart_count=statuses[0]["restartCount"],
            endpoint=addresses[0],
        )

    def _wait_for_listener(self, process: subprocess.Popen[bytes], ticks: int) -> None:
        for _ in range(100):
            if process.poll() is not None or _process_start_ticks(process.pid) != ticks:
                raise RuntimeError("owned Prometheus port-forward exited")
            inodes = _listener_inodes(9090)
            if inodes:
                if _listener_owners(inodes) != {process.pid}:
                    raise RuntimeError("Prometheus listener ownership is ambiguous")
                return
            time.sleep(0.1)
        raise RuntimeError("Prometheus port-forward did not bind")

    @staticmethod
    def _wait_for_qdrant_port() -> None:
        for _ in range(100):
            if _port_open(6334):
                time.sleep(1.0)
                return
            time.sleep(0.1)
        raise RuntimeError("Qdrant did not bind port 6334")

    def _cleanup(
        self,
        process: subprocess.Popen[bytes] | None,
        ticks: int | None,
        qdrant_started: bool,
    ) -> bool:
        ok = True
        if qdrant_started:
            try:
                self.backend.stop()
            except Exception:
                ok = False
        if process is not None and process.poll() is None:
            try:
                if ticks is None or _process_start_ticks(process.pid) != ticks:
                    raise RuntimeError("port-forward ownership changed")
                os.kill(process.pid, signal.SIGTERM)
                process.wait(timeout=10)
            except Exception:
                ok = False
        return ok and not _port_open(9090) and not _port_open(6334)

    def _save(self, evidence: D1Evidence) -> D1Envelope:
        envelope = D1Envelope(
            evidence_sha256=canonical_json_digest(evidence), evidence=evidence
        )
        content = envelope.model_dump_json(indent=2) + "\n"
        temporary = self.evidence_path.with_name(
            f".{self.evidence_path.name}.{uuid4().hex}.tmp"
        )
        if len(content.encode()) > MAX_RECORD_BYTES:
            raise RuntimeError("D1 evidence exceeds size limit")
        try:
            self.evidence_path.parent.mkdir(parents=True, exist_ok=True)
            if self.evidence_path.parent.is_symlink():
                raise RuntimeError("D1 evidence root is unsafe")
            with temporary.open("x", encoding="utf-8") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.link(temporary, self.evidence_path)
            temporary.unlink()
        except OSError as error:
            with suppress(OSError):
                temporary.unlink(missing_ok=True)
            raise RuntimeError("could not persist D1 evidence") from error
        return envelope

    @staticmethod
    def _kubectl(*args: str) -> str:
        command = ["kubectl"]
        if args[:2] != ("config", "current-context"):
            command.extend(("--context", CONTEXT, "--namespace", NAMESPACE))
        command.extend(args)
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=20,
            check=True,
        )
        return result.stdout

    def _kubectl_json(self, *args: str) -> dict[str, Any]:
        value = json.loads(self._kubectl(*args, "-o", "json"))
        if not isinstance(value, dict):
            raise RuntimeError("kubectl returned non-object JSON")
        return value


def _pod_ready(pod: dict[str, Any]) -> bool:
    return pod.get("status", {}).get("phase") == "Running" and any(
        condition.get("type") == "Ready" and condition.get("status") == "True"
        for condition in pod.get("status", {}).get("conditions", [])
    )


def _bounded_reason(error: Exception) -> str:
    return str(error).replace("\n", " ").strip()[:500] or type(error).__name__


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approval", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = D1Runner().run(args.approval)
    except (RuntimeError, QdrantReconstructionError) as error:
        print(json.dumps({"status": "stopped", "reason": str(error)}))
        return 1
    print(
        json.dumps(
            {
                "d1_id": result.evidence.d1_id,
                "status": result.evidence.status,
                "evidence_sha256": result.evidence_sha256,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
