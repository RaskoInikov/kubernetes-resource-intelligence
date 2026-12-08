"""Execute one separately approved M17 real-service acceptance gate."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Callable
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal, TypeVar, cast
from urllib.parse import quote, urlsplit, urlunsplit
from urllib.request import Request, urlopen

import uvicorn

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kri.api import build_services, create_app
from kri.collectors import (
    APPLICATION_CONTAINER,
    APPLICATION_NAME,
    POD_SELECTOR,
    KubectlReader,
    KubernetesCollector,
)
from kri.compatibility import (
    artifact_lineage_compatibility_issues,
    load_compatibility_manifest,
)
from kri.config import Settings, load_settings
from kri.contracts import (
    ApiHealthResponse,
    ApiReadinessResponse,
    ArtifactCatalog,
    ArtifactInspection,
    BackendOperation,
    EffectivenessEvaluationRequest,
    LineageGraph,
    OperationalEvidencePackage,
    OperationProgress,
    OperationStatus,
    OperationType,
    RawMetricsSnapshot,
    WorkloadSnapshot,
)
from kri.inference import OllamaClient
from kri.knowledge_index import QdrantHttpGateway
from kri.operations import TERMINAL_STATUSES, OperationStore, canonical_json_digest
from kri.real_acceptance import (
    ACTION_SEQUENCE,
    CONTAINED_ROOT,
    D1_EVIDENCE_PATH,
    FROZEN_FILE_SHA256,
    G1_APPROVAL_SCOPE,
    PLAN_ID,
    PLAN_PATH,
    PLAN_SHA256,
    REQUIRED_CHECKS,
    V1_PRESERVED_FILE_SHA256,
    GateAction,
    GateActionResult,
    GateExecution,
    GateStatus,
    P1StartupRecord,
    P1StartupStore,
    P1Status,
    PlanGateBackend,
    RealAcceptanceApproval,
    RealAcceptanceBackend,
    RealAcceptanceError,
    RealAcceptanceEvidenceStore,
    RealAcceptanceGate,
    RealAcceptanceGateEvidence,
    RealAcceptanceRunner,
    StrictModel,
)
from kri.workload import MANAGED_LABELS
from scripts.run_m17_dependency_restoration_v2 import (
    APPROVAL_PATH as D1_APPROVAL_PATH,
)
from scripts.run_m17_dependency_restoration_v2 import (
    EVIDENCE_PATH as SESSION_D1_EVIDENCE_PATH,
)
from scripts.run_m17_dependency_restoration_v2 import (
    PORT_FORWARD_COMMAND,
    Q1_CANONICAL_SHA256,
    Q1_FILE_SHA256,
    D1Approval,
    D1Envelope,
    D1Runner,
)
from scripts.run_m17_dependency_restoration_v2 import (
    PROCEDURE_SHA256 as D1_PROCEDURE_SHA256,
)
from scripts.run_m17_dependency_restoration_v2 import (
    RUNNER_PATH as D1_RUNNER_PATH,
)
from scripts.run_m17_dependency_restoration_v2 import (
    SCOPE as D1_SCOPE,
)

ROOT = Path(__file__).resolve().parents[1]
API_PORT = 18017
API_URL = f"http://127.0.0.1:{API_PORT}"
COMPATIBILITY_MANIFEST_FILE_SHA256 = (
    "0054595a4bdd66002ead0857cabb41b7fdacef306190a7a4cbf209459f3511b1"
)
P1_API_PORT = 8000
P1_COMMAND = (".venv/bin/kri-api",)
RECOVERY_OPERATION_ID = "m17-real-recovery-20261127-v3"
RETAINED_MODEL_DIGEST = (
    "359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7"
)
MAX_HTTP_RESPONSE_BYTES = 2 * 1024 * 1024
T = TypeVar("T")

SESSION_SCOPE = (
    "One bounded local M17 acceptance session: execute fresh D1 dependency "
    "startup, then conditionally execute G1, G2, and G3 only after each prior "
    "stage passes; derive create-only stage records from actual evidence hashes; "
    "persist one final AcceptanceReport; stop on any failure without retry; "
    "always clean up only session-owned API, Prometheus port-forward, and retained "
    "Qdrant processes; no Kubernetes mutation, experiment, inference, knowledge "
    "synchronization, acquisition, or unrelated infrastructure change."
)


class AcceptanceSessionApproval(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    session_id: Literal["m17-real-service-acceptance-20261129-v7"]
    plan_id: str
    plan_sha256: str
    d1_procedure_sha256: str
    d1_runner_sha256: str
    acceptance_runner_sha256: str
    approver: str
    approved_at: datetime
    report_id: str
    scope: str

    def validate_binding(self) -> None:
        if (
            self.plan_id != PLAN_ID
            or self.plan_sha256 != PLAN_SHA256
            or self.d1_procedure_sha256 != D1_PROCEDURE_SHA256
            or self.d1_runner_sha256 != _file_sha256(ROOT / D1_RUNNER_PATH)
            or self.acceptance_runner_sha256 != _file_sha256(Path(__file__))
            or self.scope != SESSION_SCOPE
            or not self.approver.strip()
        ):
            raise RuntimeError("session approval does not bind the exact workflow")


def _now() -> datetime:
    return datetime.now(UTC)


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _process_start_ticks(pid: int) -> int:
    try:
        value = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
        tail = value[value.rindex(")") + 2 :].split()
        return int(tail[19])
    except (OSError, ValueError, IndexError) as error:
        raise RuntimeError(
            f"cannot read process start identity for PID {pid}"
        ) from error


def _process_command(pid: int) -> tuple[str, ...]:
    try:
        value = Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError as error:
        raise RuntimeError(f"cannot read command identity for PID {pid}") from error
    return tuple(item.decode(errors="replace") for item in value.split(b"\0") if item)


def _is_p1_command(command: tuple[str, ...]) -> bool:
    expected = (ROOT / P1_COMMAND[0]).as_posix()
    return any(item in {P1_COMMAND[0], expected} for item in command)


def _matching_p1_processes() -> set[int]:
    matches: set[int] = set()
    for path in Path("/proc").iterdir():
        if not path.name.isdigit():
            continue
        try:
            if path.stat().st_uid != os.geteuid():
                continue
            if _is_p1_command(_process_command(int(path.name))):
                matches.add(int(path.name))
        except FileNotFoundError:
            continue  # Process exited between enumeration and inspection.
        except OSError as error:
            raise RuntimeError("cannot inspect same-user process identities") from error
    return matches


def _p1_listener_inodes() -> set[str]:
    inodes: set[str] = set()
    try:
        lines = Path("/proc/net/tcp").read_text(encoding="utf-8").splitlines()[1:]
    except OSError as error:
        raise RuntimeError("cannot inspect the local TCP listener table") from error
    for line in lines:
        columns = line.split()
        if len(columns) < 10:
            raise RuntimeError("local TCP listener table is malformed")
        address, port = columns[1].split(":", 1)
        if (
            address == "0100007F"
            and int(port, 16) == P1_API_PORT
            and columns[3] == "0A"
        ):
            inodes.add(columns[9])
    return inodes


def _listener_owner_pids(inodes: set[str]) -> set[int]:
    owners: set[int] = set()
    if not inodes:
        return owners
    targets = {f"socket:[{inode}]" for inode in inodes}
    for path in Path("/proc").iterdir():
        if not path.name.isdigit():
            continue
        try:
            descriptors = (path / "fd").iterdir()
            if any(os.readlink(item) in targets for item in descriptors):
                owners.add(int(path.name))
        except OSError:
            continue
    return owners


def _loopback_port_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.2)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def _validate_v3_settings(settings: Settings) -> None:
    expected = {
        "k8s_context": "kind-kube-optimizer",
        "k8s_namespace": "payments",
        "prometheus_url": "http://127.0.0.1:9090/",
        "qdrant_url": "http://127.0.0.1:6334/",
        "qdrant_collection": "kubernetes_knowledge",
    }
    actual = {
        "k8s_context": settings.k8s_context,
        "k8s_namespace": settings.k8s_namespace,
        "prometheus_url": str(settings.prometheus_url),
        "qdrant_url": str(settings.qdrant_url),
        "qdrant_collection": settings.qdrant_collection,
    }
    if actual != expected:
        raise RuntimeError("V3 dependency settings differ from the frozen binding")


def _validate_d1_runtime(evidence_path: Path = D1_EVIDENCE_PATH) -> None:
    envelope = D1Envelope.model_validate_json((ROOT / evidence_path).read_bytes())
    evidence = envelope.evidence
    if evidence.port_forward_pid is None or evidence.port_forward_start_ticks is None:
        raise RuntimeError("D1 ownership evidence is incomplete")
    command = _process_command(evidence.port_forward_pid)
    if (
        _process_start_ticks(evidence.port_forward_pid)
        != evidence.port_forward_start_ticks
        or not command
        or Path(command[0]).name != PORT_FORWARD_COMMAND[0]
        or command[1:] != PORT_FORWARD_COMMAND[1:]
        or not _loopback_port_open(9090)
        or not _loopback_port_open(6334)
    ):
        raise RuntimeError("D1 dependency ownership is no longer valid")
    inspected = subprocess.run(
        ["docker", "inspect", "kic-m6-qdrant"],
        capture_output=True,
        text=True,
        timeout=20,
        check=True,
    )
    container = json.loads(inspected.stdout)[0]
    if (
        container.get("Id")
        != "dfdc0fe2cd2dd49e2dba50945760c772ee58deab8f8a658f015c10e8aa24a79b"
        or container.get("State", {}).get("Status") != "running"
    ):
        raise RuntimeError("D1 Qdrant ownership is no longer valid")


def _stop_d1_dependencies(
    evidence_path: Path = D1_EVIDENCE_PATH,
) -> dict[str, Any]:
    envelope = D1Envelope.model_validate_json((ROOT / evidence_path).read_bytes())
    evidence = envelope.evidence
    if evidence.port_forward_pid is None or evidence.port_forward_start_ticks is None:
        raise RuntimeError("D1 ownership evidence is incomplete")
    pid = evidence.port_forward_pid
    ticks = evidence.port_forward_start_ticks
    expected_tail = PORT_FORWARD_COMMAND[1:]
    command = _process_command(pid)
    process_path = Path(f"/proc/{pid}")
    if process_path.exists():
        if (
            _process_start_ticks(pid) != ticks
            or not command
            or Path(command[0]).name != PORT_FORWARD_COMMAND[0]
            or command[1:] != expected_tail
        ):
            raise RuntimeError("refusing to stop changed D1 port-forward ownership")
        os.kill(pid, signal.SIGTERM)
        for _ in range(100):
            try:
                waited, _status = os.waitpid(pid, os.WNOHANG)
            except ChildProcessError:
                waited = 0
            if waited == pid or not process_path.exists():
                break
            time.sleep(0.1)
        else:
            if _process_start_ticks(pid) != ticks or _process_command(pid) != command:
                raise RuntimeError("D1 port-forward ownership changed during cleanup")
            os.kill(pid, signal.SIGKILL)
            with suppress(ChildProcessError):
                os.waitpid(pid, 0)
            if process_path.exists():
                raise RuntimeError("owned D1 port-forward did not stop")
    inspected = subprocess.run(
        ["docker", "inspect", "kic-m6-qdrant"],
        capture_output=True,
        text=True,
        timeout=20,
        check=True,
    )
    container = json.loads(inspected.stdout)[0]
    if container.get("Id") != (
        "dfdc0fe2cd2dd49e2dba50945760c772ee58deab8f8a658f015c10e8aa24a79b"
    ):
        raise RuntimeError("refusing to stop changed D1 Qdrant ownership")
    if container.get("State", {}).get("Status") == "running":
        subprocess.run(
            ["docker", "stop", "--time", "10", "kic-m6-qdrant"],
            capture_output=True,
            text=True,
            timeout=20,
            check=True,
        )
    if _loopback_port_open(9090) or _loopback_port_open(6334):
        raise RuntimeError("D1 dependency port remains open after cleanup")
    return {"stopped": True, "ports_free": [9090, 6334]}


def _protected_inventory(root: Path) -> dict[str, str]:
    paths: list[Path] = []
    for directory in (root / "results", root / "evaluation"):
        paths.extend(path for path in directory.rglob("*") if path.is_file())
    operations = root / ".kri-state/operations"
    if operations.exists():
        paths.extend(path for path in operations.rglob("*") if path.is_file())
    paths.append(root / PLAN_PATH)
    paths.extend(root / relative for relative in V1_PRESERVED_FILE_SHA256)
    inventory: dict[str, str] = {}
    for path in sorted(set(paths)):
        if path.is_symlink():
            raise RuntimeError(f"protected path cannot be a symlink: {path}")
        inventory[path.relative_to(root).as_posix()] = hashlib.sha256(
            path.read_bytes()
        ).hexdigest()
    return inventory


class P1Lifecycle:
    """Own one exact G1 FastAPI process and always perform bounded cleanup."""

    def __init__(
        self,
        approval_sha256: str,
        *,
        root: Path = ROOT,
        clock: Callable[[], datetime] = _now,
    ) -> None:
        self.approval_sha256 = approval_sha256
        self.root = root.resolve()
        self.clock = clock
        self.contained = self.root / CONTAINED_ROOT
        self.store = P1StartupStore(self.contained / "startup/p1.json")

    def execute(self, operation: Callable[[], T]) -> T:
        started_at = self._time()
        before: dict[str, str] | None = None
        process: subprocess.Popen[bytes] | None = None
        pid: int | None = None
        start_ticks: int | None = None
        listener_verified = False
        cleanup_verified = False
        p1_errors: list[str] = []
        operation_error: Exception | None = None
        result: T | None = None
        try:
            self._preflight()
            before = _protected_inventory(self.root)
            process = self._start()
            pid = process.pid
            start_ticks = _process_start_ticks(pid)
            self._wait_for_owned_listener(process, start_ticks)
            listener_verified = True
            try:
                result = operation()
            except Exception as error:
                operation_error = error
        except Exception as error:
            p1_errors.append(self._safe_error(error))
        finally:
            if process is not None and pid is not None and start_ticks is not None:
                try:
                    self._stop_owned_process(process, start_ticks)
                    cleanup_verified = not _p1_listener_inodes()
                    if not cleanup_verified:
                        raise RuntimeError(
                            "port 8000 still has a listener after cleanup"
                        )
                except Exception as error:
                    p1_errors.append(self._safe_error(error))
            elif process is not None:
                try:
                    self._stop_just_started_process(process)
                    cleanup_verified = not _p1_listener_inodes()
                except Exception as error:
                    p1_errors.append(self._safe_error(error))
            else:
                cleanup_verified = not _p1_listener_inodes()
            if before is not None:
                try:
                    if _protected_inventory(self.root) != before:
                        raise RuntimeError("startup changed protected files")
                except Exception as error:
                    p1_errors.append(self._safe_error(error))
            record = P1StartupRecord(
                plan_id=PLAN_ID,
                plan_sha256=PLAN_SHA256,
                approval_sha256=self.approval_sha256,
                started_at=started_at,
                ended_at=self._time(),
                command=P1_COMMAND,
                working_directory=self.root.as_posix(),
                pid=pid,
                process_start_ticks=start_ticks,
                listener_verified=listener_verified,
                cleanup_verified=cleanup_verified,
                stdout="",
                stderr="",
                status=P1Status.STOPPED if p1_errors else P1Status.PASSED,
                stop_reasons=tuple(p1_errors),
            )
            self.store.save(record)
        if p1_errors:
            raise RealAcceptanceError("; ".join(p1_errors))
        if operation_error is not None:
            raise operation_error
        return cast(T, result)

    def _preflight(self) -> None:
        prior_paths = (
            self.contained / "runtime",
            self.store.path,
            self.contained / "evidence/g1.json",
        )
        if any(path.exists() or path.is_symlink() for path in prior_paths):
            raise RuntimeError("P1 record already exists; retry is prohibited")
        for relative in ("results", "evaluation", ".kri-state"):
            path = self.root / relative
            if path.is_symlink() or not path.is_dir():
                raise RuntimeError(
                    f"required repository directory is invalid: {relative}"
                )
        executable = self.root / P1_COMMAND[0]
        if (
            executable.is_symlink()
            or not executable.is_file()
            or not os.access(executable, os.X_OK)
        ):
            raise RuntimeError("approved .venv/bin/kri-api is not executable")
        try:
            shebang = executable.open(encoding="utf-8").readline().strip()
        except OSError as error:
            raise RuntimeError("cannot read approved FastAPI executable") from error
        expected_prefix = f"#!{(self.root / '.venv').as_posix()}/"
        if not shebang.startswith(expected_prefix):
            raise RuntimeError("FastAPI executable shebang is outside repository .venv")
        interpreter = Path(shebang[2:])
        if not interpreter.is_file() or not os.access(interpreter, os.X_OK):
            raise RuntimeError("FastAPI executable interpreter is unavailable")
        if _p1_listener_inodes():
            raise RuntimeError("port 8000 already has a listener")
        if _matching_p1_processes():
            raise RuntimeError("a matching FastAPI process already exists")
        operations = self.root / ".kri-state/operations"
        if operations.is_symlink():
            raise RuntimeError("default operation store cannot be a symlink")
        envelopes = OperationStore(operations).envelopes()
        nonterminal = [
            item.operation.operation_id
            for item in envelopes
            if item.operation.status not in TERMINAL_STATUSES
        ]
        if nonterminal:
            raise RuntimeError("default operation store contains nonterminal work")

    def _start(self) -> subprocess.Popen[bytes]:
        runtime = self.contained / "runtime"
        runtime.mkdir(parents=True, exist_ok=True)
        return subprocess.Popen(
            list(P1_COMMAND),
            cwd=self.root,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )

    @staticmethod
    def _wait_for_owned_listener(
        process: subprocess.Popen[bytes], start_ticks: int
    ) -> None:
        for _ in range(50):
            if process.poll() is not None:
                raise RuntimeError("P1 FastAPI process exited before binding port 8000")
            if _process_start_ticks(process.pid) != start_ticks:
                raise RuntimeError("P1 process identity changed during startup")
            inodes = _p1_listener_inodes()
            if inodes:
                owners = _listener_owner_pids(inodes)
                if owners != {process.pid}:
                    raise RuntimeError("port 8000 listener ownership is ambiguous")
                return
            time.sleep(0.1)
        raise RuntimeError("P1 FastAPI process did not bind port 8000")

    @staticmethod
    def _stop_owned_process(process: subprocess.Popen[bytes], start_ticks: int) -> None:
        if process.poll() is not None:
            return
        if _process_start_ticks(process.pid) != start_ticks or not _is_p1_command(
            _process_command(process.pid)
        ):
            raise RuntimeError("refusing to stop a process with changed ownership")
        os.kill(process.pid, signal.SIGTERM)
        for _ in range(50):
            if process.poll() is not None:
                return
            time.sleep(0.1)
        if _process_start_ticks(process.pid) != start_ticks or not _is_p1_command(
            _process_command(process.pid)
        ):
            raise RuntimeError("refusing cleanup after process identity changed")
        os.kill(process.pid, signal.SIGKILL)
        for _ in range(50):
            if process.poll() is not None:
                return
            time.sleep(0.1)
        raise RuntimeError("owned P1 FastAPI process did not stop")

    @staticmethod
    def _stop_just_started_process(process: subprocess.Popen[bytes]) -> None:
        if process.poll() is not None:
            return
        if not _is_p1_command(_process_command(process.pid)):
            raise RuntimeError("refusing to stop an unverified startup process")
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=5)

    def _time(self) -> datetime:
        value = self.clock()
        if value.tzinfo is None:
            raise RealAcceptanceError("P1 clock returned a naive timestamp")
        return value.astimezone(UTC)

    @staticmethod
    def _safe_error(error: Exception) -> str:
        from kri.safety import redact_sensitive_text

        return f"{type(error).__name__}: {redact_sensitive_text(str(error))}"


class P1GateBackend:
    """Apply P1 exactly once around G1 without changing its action sequence."""

    def __init__(self, backend: RealAcceptanceBackend, lifecycle: P1Lifecycle) -> None:
        self.backend = backend
        self.lifecycle = lifecycle

    def execute(
        self,
        gate: RealAcceptanceGate,
        prior: RealAcceptanceGateEvidence | None,
    ) -> GateExecution:
        if gate is not RealAcceptanceGate.G1:
            return self.backend.execute(gate, prior)
        return self.lifecycle.execute(lambda: self.backend.execute(gate, prior))


def _mapping(value: object) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _metadata_matches(
    value: object,
    *,
    name: str,
    namespace: str,
    uid: str | None = None,
) -> bool:
    metadata = _mapping(value)
    actual_uid = metadata.get("uid")
    labels = _mapping(metadata.get("labels"))
    return (
        metadata.get("name") == name
        and metadata.get("namespace") == namespace
        and isinstance(actual_uid, str)
        and bool(actual_uid)
        and (uid is None or actual_uid == uid)
        and all(labels.get(key) == expected for key, expected in MANAGED_LABELS.items())
    )


def _service_identity_matches(service: dict[str, Any], namespace: str) -> bool:
    spec = _mapping(service.get("spec"))
    ports = spec.get("ports")
    port = _mapping(ports[0]) if isinstance(ports, list) and len(ports) == 1 else {}
    cluster_ip = spec.get("clusterIP")
    return (
        _metadata_matches(
            service.get("metadata"), name=APPLICATION_NAME, namespace=namespace
        )
        and spec.get("selector") == {"app.kubernetes.io/name": APPLICATION_NAME}
        and port.get("name") == "http"
        and port.get("port") == 8080
        and port.get("targetPort") == "http"
        and isinstance(cluster_ip, str)
        and cluster_ip not in {"", "None"}
    )


def _deployment_identity_matches(
    deployment: dict[str, Any],
    *,
    namespace: str,
    deployment_uid: str,
    workload_image: str,
) -> bool:
    spec = _mapping(deployment.get("spec"))
    template = _mapping(spec.get("template"))
    pod_spec = _mapping(template.get("spec"))
    containers = pod_spec.get("containers")
    if not isinstance(containers, list):
        return False
    application = [
        item
        for item in containers
        if isinstance(item, dict) and item.get("name") == APPLICATION_CONTAINER
    ]
    return (
        _metadata_matches(
            deployment.get("metadata"),
            name=APPLICATION_NAME,
            namespace=namespace,
            uid=deployment_uid,
        )
        and len(application) == 1
        and application[0].get("image") == workload_image
    )


def _pod_identities_and_restarts_are_valid(pods: list[dict[str, Any]]) -> bool:
    names = [item.get("name") for item in pods]
    uids = [item.get("uid") for item in pods]
    return (
        bool(pods)
        and all(isinstance(value, str) and bool(value) for value in (*names, *uids))
        and len(names) == len(set(names))
        and len(uids) == len(set(uids))
        and all(
            type(item.get("restart_count")) is int
            and cast(int, item["restart_count"]) >= 0
            for item in pods
        )
    )


def _json_request(
    method: str,
    url: str,
    payload: dict[str, Any] | None = None,
    *,
    timeout: float = 10,
) -> dict[str, Any]:
    parsed = urlsplit(url)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost"}:
        raise RuntimeError("real acceptance permits loopback HTTP only")
    headers = {"Content-Type": "application/json"}
    if any(name.lower() == "x-kri-mutation-approval" for name in headers):
        raise RuntimeError("mutation approval header is prohibited")
    body = None if payload is None else json.dumps(payload).encode()
    request = Request(url, data=body, headers=headers, method=method)
    with urlopen(request, timeout=timeout) as response:
        content = response.read(MAX_HTTP_RESPONSE_BYTES + 1)
    if len(content) > MAX_HTTP_RESPONSE_BYTES:
        raise RuntimeError("service response exceeds the acceptance size limit")
    value: object = json.loads(content.decode())
    if not isinstance(value, dict):
        raise RuntimeError("service returned a non-object JSON response")
    return cast(dict[str, Any], value)


def _kubectl_get(settings: Settings, resource: str) -> dict[str, Any]:
    if resource not in {"deployment/kri-workload", "service/kri-workload", "jobs"}:
        raise RuntimeError("kubectl action is outside the approved GET allowlist")
    command = [
        "kubectl",
        "--context",
        settings.k8s_context,
        "--namespace",
        settings.k8s_namespace,
        "get",
        resource,
        "--output",
        "json",
    ]
    completed = subprocess.run(
        command,
        capture_output=True,
        check=True,
        encoding="utf-8",
        timeout=10,
    )
    value: object = json.loads(completed.stdout)
    if not isinstance(value, dict):
        raise RuntimeError("kubectl returned a non-object JSON response")
    return cast(dict[str, Any], value)


def _artifact_inventory() -> dict[str, str]:
    inventory: dict[str, str] = {}
    for root_name in ("results", "evaluation"):
        for path in sorted((ROOT / root_name).rglob("*.json")):
            relative = path.relative_to(ROOT).as_posix()
            inventory[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    return inventory


def _safe_url_identity(value: object) -> str:
    parsed = urlsplit(str(value))
    host = parsed.hostname or ""
    if parsed.port is not None:
        host = f"{host}:{parsed.port}"
    return urlunsplit((parsed.scheme, host, parsed.path, "", ""))


def _git_identity() -> dict[str, Any]:
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
        capture_output=True,
        check=True,
        encoding="utf-8",
        timeout=10,
    ).stdout.strip()
    status = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=ROOT,
        capture_output=True,
        check=True,
        encoding="utf-8",
        timeout=10,
    ).stdout.splitlines()
    return {"commit": commit, "worktree_dirty": bool(status)}


class LiveTransport:
    """Fixed production adapter for only the actions enumerated by plan V2."""

    def __init__(
        self,
        settings: Settings,
        gate: RealAcceptanceGate,
        d1_evidence_path: Path = D1_EVIDENCE_PATH,
    ) -> None:
        self.settings = settings
        self.gate = gate
        self.state: dict[str, Any] = {}
        self.contained = ROOT / CONTAINED_ROOT
        self.pid_path = self.contained / "api.pid"
        self.d1_evidence_path = d1_evidence_path
        self._api_process: subprocess.Popen[bytes] | None = None

    def perform(
        self,
        gate: RealAcceptanceGate,
        action: GateAction,
        prior: RealAcceptanceGateEvidence | None,
    ) -> GateActionResult:
        if gate is not self.gate or action not in ACTION_SEQUENCE[gate]:
            raise RuntimeError("action is outside the approved gate")
        observation = self._perform(action, prior)
        checks: dict[str, bool] = {}
        if action is ACTION_SEQUENCE[gate][-1]:
            checks = {
                name: bool(self.state.get(name, False))
                for name in REQUIRED_CHECKS[gate]
                if name != "frozen_evidence_valid"
            }
        return GateActionResult(checks=checks, observations=observation)

    def _perform(
        self, action: GateAction, prior: RealAcceptanceGateEvidence | None
    ) -> dict[str, Any]:
        if action is GateAction.FROZEN_EVIDENCE:
            self.state["secret_free"] = True
            return {
                "validated_by_runner": True,
                "inventory": _artifact_inventory(),
                "runtime": {
                    "cluster_context": self.settings.k8s_context,
                    "namespace": self.settings.k8s_namespace,
                    "prometheus_url": _safe_url_identity(self.settings.prometheus_url),
                    "qdrant_url": _safe_url_identity(self.settings.qdrant_url),
                    "qdrant_collection": self.settings.qdrant_collection,
                    "ollama_url": _safe_url_identity(self.settings.ollama_url),
                    "ollama_model": self.settings.ollama_model,
                    "python": platform.python_version(),
                    "git": _git_identity(),
                    "recorded_at": datetime.now(UTC).isoformat(),
                },
            }
        if action is GateAction.API_HEALTH:
            health = ApiHealthResponse.model_validate(
                _json_request("GET", f"{self._api_url()}/healthz")
            )
            health_value = health.model_dump(mode="json")
            if self.gate is not RealAcceptanceGate.G1:
                prior_health = self._prior_observation(prior, "api_health")
                if health_value != prior_health:
                    raise RuntimeError("API health identity differs from G1")
            self.state["api_ready"] = health.status == "ok"
            return health_value
        if action is GateAction.API_READINESS:
            readiness = ApiReadinessResponse.model_validate(
                _json_request("GET", f"{self._api_url()}/readyz")
            )
            names = {
                item.name for item in readiness.checks if item.status.value == "ready"
            }
            required = {
                "kubernetes",
                "prometheus",
                "qdrant",
                "ollama_model",
                "artifact_stores",
                "knowledge_index",
            }
            ready = readiness.status.value == "ready" and names == required
            self.state["dependencies_ready"] = ready
            self.state["api_ready"] = self.state.get("api_ready", True) and ready
            return readiness.model_dump(mode="json")
        if action in {
            GateAction.KUBERNETES_BASELINE,
            GateAction.KUBERNETES_CLEANUP_READ,
        }:
            snapshot = self._kubernetes_snapshot()
            if self.gate is RealAcceptanceGate.G1:
                self.state.update(
                    {
                        "workload_ready": snapshot["workload_ready"],
                        "no_active_load_jobs": not snapshot["active_load_jobs"],
                        "identities_match": snapshot["identities_match"],
                    }
                )
            else:
                baseline = self._comparison_observation(prior, "kubernetes_baseline")
                stable = (
                    snapshot == baseline
                    and bool(snapshot["workload_ready"])
                    and not snapshot["active_load_jobs"]
                )
                self.state["baseline_stable"] = stable
                if self.gate is RealAcceptanceGate.G3:
                    self.state["no_external_mutation"] = (
                        stable and not snapshot["active_load_jobs"]
                    )
            return snapshot
        if action is GateAction.PROMETHEUS_READINESS:
            urlopen(
                f"{str(self.settings.prometheus_url).rstrip('/')}/-/ready", timeout=10
            ).read(1)
            return {"ready": True}
        if action is GateAction.QDRANT_READINESS:
            urlopen(
                f"{str(self.settings.qdrant_url).rstrip('/')}/readyz", timeout=10
            ).read(1)
            return {"ready": True}
        if action in {
            GateAction.QDRANT_COLLECTION,
            GateAction.QDRANT_CLEANUP_READ,
        }:
            gateway = QdrantHttpGateway(
                str(self.settings.qdrant_url), timeout_seconds=10
            )
            collection = gateway.get_collection(self.settings.qdrant_collection)
            if collection is None:
                raise RuntimeError("configured Qdrant collection is missing")
            collection_value = {
                "vector_size": collection.vector_size,
                "distance": collection.distance,
                "point_count": collection.point_count,
            }
            if self.gate is not RealAcceptanceGate.G1:
                unchanged = collection_value == self._prior_observation(
                    self._comparison_evidence(prior),
                    "qdrant_collection",
                )
                self.state["dependencies_unchanged"] = unchanged
                if not unchanged:
                    raise RuntimeError("Qdrant collection changed from prior gate")
            return collection_value
        if action in {GateAction.OLLAMA_MODEL, GateAction.OLLAMA_CLEANUP_READ}:
            digest = OllamaClient(
                str(self.settings.ollama_url), timeout_seconds=10
            ).model_digest(self.settings.ollama_model)
            if digest != RETAINED_MODEL_DIGEST:
                raise RuntimeError("configured model digest differs from retained M12")
            if self.gate is not RealAcceptanceGate.G1:
                unchanged = {"digest": digest} == self._prior_observation(
                    self._comparison_evidence(prior),
                    "ollama_model",
                )
                self.state["dependencies_unchanged"] = (
                    self.state.get("dependencies_unchanged", True) and unchanged
                )
                if not unchanged:
                    raise RuntimeError("Ollama model identity changed from prior gate")
            return {"digest": digest}
        if action is GateAction.DEPENDENCY_STOP:
            result = _stop_d1_dependencies(self.d1_evidence_path)
            self.state["process_stopped"] = (
                self.state.get("process_stopped", False) and result["stopped"]
            )
            return result
        if action is GateAction.RECOVERY_SEED:
            return self._seed_recovery()
        if action is GateAction.API_START:
            return self._start_api()
        if action is GateAction.WORKLOAD_READ:
            workload = WorkloadSnapshot.model_validate(
                _json_request("GET", f"{API_URL}/api/v1/workload")
            )
            return {
                "identity": workload.identity.model_dump(mode="json"),
                "pods": [item.model_dump(mode="json") for item in workload.pods],
            }
        if action is GateAction.METRICS_RANGE_READ:
            end = datetime.now(UTC)
            start = end - timedelta(seconds=60)
            metrics = RawMetricsSnapshot.model_validate(
                _json_request(
                    "POST",
                    f"{API_URL}/api/v1/metrics/query",
                    {
                        "interval_start": start.isoformat(),
                        "interval_end": end.isoformat(),
                        "step_seconds": 5,
                    },
                )
            )
            self.state["metrics_bounded"] = bool(metrics.series)
            return {"interval_seconds": 60, "step_seconds": 5}
        if action is GateAction.RAG_READ:
            analysis_path = (
                ROOT / "results/m9-verification/analysis-m9-pipeline-20261101.json"
            )
            analysis = json.loads(analysis_path.read_text())
            package = OperationalEvidencePackage.model_validate(
                _json_request(
                    "POST",
                    f"{API_URL}/api/v1/rag/evidence",
                    {"analysis": analysis, "limit_per_query": 3},
                    timeout=30,
                )
            )
            self.state["rag_read_only"] = package.analysis_id == (
                "analysis-m9-pipeline-20261101"
            )
            return {"analysis_id": package.analysis_id}
        if action is GateAction.ARTIFACT_READ:
            return self._read_pinned_artifacts()
        if action is GateAction.LINEAGE_READ:
            graph = LineageGraph.model_validate(
                _json_request("GET", f"{API_URL}/api/v1/lineage")
            )
            expected_keys = set(self.state.get("artifact_keys", ()))
            catalog = cast(ArtifactCatalog, self.state["artifact_catalog"])
            manifest = load_compatibility_manifest(
                ROOT / "evaluation/m17-backend-compatibility-v1-1.json"
            ).manifest
            issues = artifact_lineage_compatibility_issues(manifest, catalog, graph)
            self.state["artifacts_match"] = bool(expected_keys) and (
                catalog.source_scan_sha256 == graph.source_scan_sha256
                and expected_keys.issubset(graph.node_keys)
                and not issues
            )
            return {
                "edge_count": len(graph.edges),
                "compatible": not issues,
                "historical_issue_count": len(graph.issues),
            }
        if action is GateAction.RECOVERY_READ_FIRST:
            operation = self._recovery_read()
            self.state["recovery_reconciled"] = self._recovery_is_expected(operation)
            self.state["first_recovery"] = operation.model_dump(mode="json")
            return cast(dict[str, Any], self.state["first_recovery"])
        if action is GateAction.API_RESTART:
            self._stop_api()
            return self._start_api()
        if action is GateAction.RECOVERY_READ_STABLE:
            operation_value = self._recovery_read().model_dump(mode="json")
            first = cast(dict[str, Any], self.state["first_recovery"])
            self.state["terminal_stable"] = operation_value == first
            self.state["no_external_mutation"] = (
                _artifact_inventory()
                == (self._prior_observation(prior, "frozen_evidence")["inventory"])
            )
            return operation_value
        if action is GateAction.API_STOP:
            self._stop_api()
            self.state["process_stopped"] = not self.pid_path.exists()
            return {"stopped": self.state["process_stopped"]}
        if action is GateAction.ARTIFACT_CLEANUP_READ:
            current = _artifact_inventory()
            baseline = self._comparison_observation(prior, "frozen_evidence")[
                "inventory"
            ]
            self.state["artifact_set_unchanged"] = current == baseline
            self.state["evidence_valid"] = True
            return {"unchanged": current == baseline}
        raise RuntimeError(f"unimplemented approved action: {action.value}")

    def _api_url(self) -> str:
        if self.gate is RealAcceptanceGate.G1:
            return "http://127.0.0.1:8000"
        return API_URL

    def _kubernetes_snapshot(self) -> dict[str, Any]:
        snapshot = KubernetesCollector(
            KubectlReader(self.settings.k8s_context, self.settings.k8s_namespace)
        ).collect()
        deployment = _kubectl_get(self.settings, "deployment/kri-workload")
        service = _kubectl_get(self.settings, "service/kri-workload")
        jobs = _kubectl_get(self.settings, "jobs").get("items", [])
        active = sorted(
            cast(str, item.get("metadata", {}).get("name"))
            for item in jobs
            if item.get("metadata", {}).get("name", "").startswith("kri-load-")
            and int(item.get("status", {}).get("active", 0)) > 0
        )
        pods = [
            {
                "name": pod.name,
                "uid": pod.uid,
                "ready": pod.ready,
                "restart_count": pod.restart_count,
            }
            for pod in snapshot.pods
        ]
        deployment_spec = _mapping(deployment.get("spec"))
        template = _mapping(deployment_spec.get("template"))
        pod_spec = _mapping(template.get("spec"))
        raw_containers = pod_spec.get("containers")
        container_specs = raw_containers if isinstance(raw_containers, list) else []
        service_metadata = _mapping(service.get("metadata"))
        service_spec = _mapping(service.get("spec"))
        restart_counts_valid = _pod_identities_and_restarts_are_valid(pods)
        identities_match = (
            snapshot.identity.cluster == self.settings.k8s_context
            and snapshot.identity.namespace == self.settings.k8s_namespace
            and snapshot.identity.deployment_name == APPLICATION_NAME
            and _deployment_identity_matches(
                deployment,
                namespace=self.settings.k8s_namespace,
                deployment_uid=snapshot.identity.deployment_uid,
                workload_image=self.settings.workload_image,
            )
            and _service_identity_matches(service, self.settings.k8s_namespace)
            and restart_counts_valid
        )
        return {
            "cluster": snapshot.identity.cluster,
            "namespace": snapshot.identity.namespace,
            "deployment_name": snapshot.identity.deployment_name,
            "deployment_uid": snapshot.identity.deployment_uid,
            "deployment_resource_version": snapshot.deployment_resource_version,
            "configured_workload_image": self.settings.workload_image,
            "images": [
                {"name": item.get("name"), "image": item.get("image")}
                for item in container_specs
                if isinstance(item, dict)
            ],
            "resources": [
                item.model_dump(mode="json") for item in snapshot.container_resources
            ],
            "service_name": service_metadata.get("name"),
            "service_namespace": service_metadata.get("namespace"),
            "service_uid": service_metadata.get("uid"),
            "service_cluster_ip": service_spec.get("clusterIP"),
            "service_selector": service_spec.get("selector"),
            "service_ports": service_spec.get("ports"),
            "pod_selector": POD_SELECTOR,
            "pods": pods,
            "restart_counts_valid": restart_counts_valid,
            "identities_match": identities_match,
            "workload_ready": restart_counts_valid
            and all(item["ready"] is True for item in pods),
            "active_load_jobs": active,
            "missing_data": [
                item.model_dump(mode="json") for item in snapshot.missing_data
            ],
        }

    def _read_pinned_artifacts(self) -> dict[str, Any]:
        catalog = ArtifactCatalog.model_validate(
            _json_request("GET", f"{API_URL}/api/v1/artifacts/catalog")
        )
        by_path = {
            f"{entry.root_id}/{entry.relative_path}": entry for entry in catalog.entries
        }
        keys: list[str] = []
        pinned = {
            **FROZEN_FILE_SHA256,
            "evaluation/m17-backend-compatibility-v1-1.json": (
                COMPATIBILITY_MANIFEST_FILE_SHA256
            ),
        }
        for relative, expected_sha256 in pinned.items():
            entry = by_path.get(relative)
            if entry is None or entry.content_sha256 != expected_sha256:
                raise RuntimeError(f"pinned artifact missing or changed: {relative}")
            inspection = ArtifactInspection.model_validate(
                _json_request(
                    "GET",
                    f"{API_URL}/api/v1/artifacts/content?artifact_key="
                    f"{quote(entry.artifact_key, safe='')}",
                )
            )
            if inspection.entry != entry:
                raise RuntimeError(f"artifact inspection identity changed: {relative}")
            keys.append(entry.artifact_key)
        self.state["artifact_keys"] = tuple(keys)
        self.state["artifact_catalog"] = catalog
        return {
            "catalog_id": catalog.catalog_id,
            "source_scan_sha256": catalog.source_scan_sha256,
            "artifact_keys": keys,
        }

    @staticmethod
    def _recovery_is_expected(operation: BackendOperation) -> bool:
        result = operation.result
        return (
            operation.status is OperationStatus.SUCCEEDED
            and operation.revision == 2
            and operation.recovery_count == 1
            and result is not None
            and result.artifact_id == "m14-kri-workload-cpu-limit-20261109-v4-audited"
            and result.artifact_sha256
            == "9b5da27b6f9eb254e72a4623ae2fdffbb82f59f9858644f7fff90d1826090f10"
        )

    def _seed_recovery(self) -> dict[str, Any]:
        request = EffectivenessEvaluationRequest.model_validate(
            {
                "plan": json.loads(
                    (ROOT / "evaluation/m14-local-cpu-limit-plan-v4.json").read_text()
                ),
                "approval": json.loads(
                    (
                        ROOT / "evaluation/m14-local-cpu-limit-approval-v4.json"
                    ).read_text()
                ),
                "trials": json.loads(
                    (
                        ROOT / "evaluation/m14-local-cpu-limit-trials-v4-audited.json"
                    ).read_text()
                ),
                "report_id": "m14-kri-workload-cpu-limit-20261109-v4-audited",
                "rollback_status": "verified",
                "cleanup_status": "verified",
            }
        )
        payload = request.model_dump(mode="json")
        now = datetime.now(UTC)
        operation = BackendOperation(
            operation_id=RECOVERY_OPERATION_ID,
            idempotency_key=RECOVERY_OPERATION_ID,
            operation_type=OperationType.EFFECTIVENESS_EVALUATION,
            status=OperationStatus.RUNNING,
            created_at=now,
            started_at=now,
            deadline_at=now + timedelta(seconds=300),
            timeout_seconds=300,
            progress=OperationProgress(completed=0, total=1, message="interrupted"),
            request_sha256=canonical_json_digest(payload),
            revision=1,
        )
        state = self.contained / "operation-state/operations"
        OperationStore(state).create(operation, payload)
        return {
            "operation_id": RECOVERY_OPERATION_ID,
            "request_sha256": operation.request_sha256,
        }

    def _start_api(self) -> dict[str, Any]:
        self.contained.mkdir(parents=True, exist_ok=True)
        environment = os.environ.copy()
        environment.update(
            {
                "FASTEMBED_CACHE_PATH": str(
                    ROOT / ".kri-state/model-cache/fastembed-0.9.1"
                ),
                "HF_HUB_OFFLINE": "1",
                "TRANSFORMERS_OFFLINE": "1",
            }
        )
        with (
            (self.contained / "api.stdout").open("ab") as stdout,
            (self.contained / "api.stderr").open("ab") as stderr,
        ):
            process = subprocess.Popen(
                [
                    sys.executable,
                    str(Path(__file__).resolve()),
                    "--serve",
                    "--state-directory",
                    str(self.contained / "operation-state"),
                ],
                cwd=ROOT,
                env=environment,
                stdout=stdout,
                stderr=stderr,
                start_new_session=True,
            )
        self._api_process = process
        self.pid_path.write_text(f"{process.pid}\n")
        for _ in range(50):
            try:
                _json_request("GET", f"{API_URL}/healthz", timeout=1)
                return {"pid": process.pid, "url": API_URL}
            except Exception:
                time.sleep(0.1)
        raise RuntimeError("acceptance API did not become ready")

    def _stop_api(self) -> None:
        if not self.pid_path.exists():
            return
        pid = int(self.pid_path.read_text().strip())
        process_path = Path(f"/proc/{pid}")
        if not process_path.exists():
            self.pid_path.unlink()
            return
        command = process_path / "cmdline"
        if command.exists() and "run_m17_real_acceptance.py" not in command.read_text():
            raise RuntimeError("refusing to stop an unrelated process")
        process = self._api_process
        if process is not None and process.pid == pid:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        else:
            os.kill(pid, signal.SIGTERM)
            for _ in range(50):
                if not process_path.exists():
                    break
                time.sleep(0.1)
            else:
                raise RuntimeError("acceptance API did not stop")
        self._api_process = None
        self.pid_path.unlink()

    @staticmethod
    def _prior_observation(
        prior: RealAcceptanceGateEvidence | None, action: str
    ) -> dict[str, Any]:
        if prior is None:
            raise RuntimeError("prior gate observation is missing")
        value = prior.observations.get(action)
        if not isinstance(value, dict):
            raise RuntimeError(f"prior observation is missing: {action}")
        return cast(dict[str, Any], value)

    def _comparison_evidence(
        self, prior: RealAcceptanceGateEvidence | None
    ) -> RealAcceptanceGateEvidence | None:
        if self.gate is not RealAcceptanceGate.G3:
            return prior
        store = RealAcceptanceEvidenceStore(self.contained / "evidence")
        return store.load(RealAcceptanceGate.G1).evidence

    def _comparison_observation(
        self, prior: RealAcceptanceGateEvidence | None, action: str
    ) -> dict[str, Any]:
        return self._prior_observation(self._comparison_evidence(prior), action)

    @staticmethod
    def _recovery_read() -> BackendOperation:
        return BackendOperation.model_validate(
            _json_request("GET", f"{API_URL}/api/v1/operations/{RECOVERY_OPERATION_ID}")
        )


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(description=__doc__)
    value.add_argument("--approval", type=Path)
    value.add_argument("--session-approval", type=Path)
    value.add_argument("--serve", action="store_true")
    value.add_argument("--state-directory", type=Path)
    return value


def _save_create_only(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        handle.write(content)
        if not content.endswith("\n"):
            handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())


def _run_session_gate(
    approval: RealAcceptanceApproval,
    settings: Settings,
    d1_path: Path,
    d1_canonical_sha256: str,
    d1_file_sha256: str,
) -> tuple[Any, RealAcceptanceRunner]:
    approval_path = ROOT / CONTAINED_ROOT / "approvals" / f"{approval.gate.value}.json"
    _save_create_only(approval_path, approval.model_dump_json(indent=2))
    _validate_d1_runtime(d1_path)
    transport = LiveTransport(settings, approval.gate, d1_path)
    backend: RealAcceptanceBackend = PlanGateBackend(transport)
    if approval.gate is RealAcceptanceGate.G1:
        backend = P1GateBackend(
            backend,
            P1Lifecycle(_file_sha256(approval_path)),
        )
    runner = RealAcceptanceRunner(
        ROOT,
        backend,
        d1_evidence_path=d1_path,
        d1_evidence_sha256=d1_canonical_sha256,
        d1_evidence_file_sha256=d1_file_sha256,
    )
    try:
        result = runner.run(approval_path)
    finally:
        if approval.gate is not RealAcceptanceGate.G1:
            transport._stop_api()
    return result, runner


def _run_acceptance_session(path: Path) -> int:
    expected = (ROOT / CONTAINED_ROOT / "session-approval.json").resolve()
    if path.resolve() != expected or path.is_symlink():
        raise RuntimeError("session approval path is invalid")
    content = path.read_bytes()
    session = AcceptanceSessionApproval.model_validate_json(content)
    session.validate_binding()
    session_sha256 = hashlib.sha256(content).hexdigest()
    for output in (
        ROOT / D1_APPROVAL_PATH,
        ROOT / SESSION_D1_EVIDENCE_PATH,
        ROOT / CONTAINED_ROOT / "approvals",
        ROOT / CONTAINED_ROOT / "evidence",
        ROOT / CONTAINED_ROOT / "reports",
    ):
        if output.exists():
            raise RuntimeError(f"session output already exists: {output}")
    settings = load_settings()
    _validate_v3_settings(settings)
    d1_approval = D1Approval(
        approval_id="m17-dependency-restoration-approval-20261129-v2-r4",
        procedure_sha256=D1_PROCEDURE_SHA256,
        q1_evidence_sha256=Q1_CANONICAL_SHA256,
        q1_evidence_file_sha256=Q1_FILE_SHA256,
        runner_sha256=session.d1_runner_sha256,
        approver=f"session-authorization:{session_sha256}",
        approved_at=session.approved_at,
        scope=D1_SCOPE,
    )
    _save_create_only(ROOT / D1_APPROVAL_PATH, d1_approval.model_dump_json(indent=2))
    dependencies_started = False
    g3_passed = False
    try:
        d1 = D1Runner(ROOT).run(ROOT / D1_APPROVAL_PATH)
        dependencies_started = True
        d1_file_sha256 = _file_sha256(ROOT / SESSION_D1_EVIDENCE_PATH)
        prior_sha256: str | None = None
        g1_sha256: str | None = None
        for gate in (
            RealAcceptanceGate.G1,
            RealAcceptanceGate.G2,
            RealAcceptanceGate.G3,
        ):
            approval = RealAcceptanceApproval(
                approval_id=f"{session.session_id}-{gate.value}-derived",
                gate=gate,
                plan_id=PLAN_ID,
                plan_sha256=PLAN_SHA256,
                prior_evidence_sha256=prior_sha256,
                g1_evidence_sha256=(
                    g1_sha256 if gate is RealAcceptanceGate.G3 else None
                ),
                approver=f"session-authorization:{session_sha256}",
                approved_at=_now(),
                report_id=(
                    session.report_id if gate is RealAcceptanceGate.G3 else None
                ),
                scope=(G1_APPROVAL_SCOPE if gate is RealAcceptanceGate.G1 else None),
            )
            result, runner = _run_session_gate(
                approval,
                settings,
                SESSION_D1_EVIDENCE_PATH,
                d1.evidence_sha256,
                d1_file_sha256,
            )
            print(
                f"{gate.value}:{result.evidence.status.value}:{result.evidence_sha256}"
            )
            if result.evidence.status is not GateStatus.PASSED:
                return 1
            prior_sha256 = result.evidence_sha256
            if gate is RealAcceptanceGate.G1:
                g1_sha256 = result.evidence_sha256
            if gate is RealAcceptanceGate.G3:
                report = runner.report_store.load_envelope(session.report_id)
                print(f"report:{report.report.decision.value}:{report.report_sha256}")
                g3_passed = True
        return 0
    finally:
        if (
            dependencies_started
            and not g3_passed
            and (_loopback_port_open(9090) or _loopback_port_open(6334))
        ):
            _stop_d1_dependencies(SESSION_D1_EVIDENCE_PATH)


def main() -> int:
    args = parser().parse_args()
    if args.serve:
        if (
            args.approval is not None
            or args.session_approval is not None
            or args.state_directory is None
        ):
            raise SystemExit("--serve requires only --state-directory")
        state = args.state_directory.resolve()
        if not state.is_relative_to((ROOT / CONTAINED_ROOT).resolve()):
            raise SystemExit("state directory is outside the approved root")
        settings = load_settings()
        _validate_v3_settings(settings)
        services = build_services(settings, state_directory=state)
        uvicorn.run(create_app(services), host="127.0.0.1", port=API_PORT)
        return 0
    if args.session_approval is not None:
        if args.approval is not None or args.state_directory is not None:
            raise SystemExit("session execution requires only --session-approval")
        return _run_acceptance_session(args.session_approval)
    if args.approval is None or args.state_directory is not None:
        raise SystemExit("gate execution requires only --approval")
    approval_bytes = args.approval.read_bytes()
    approval = RealAcceptanceApproval.model_validate_json(approval_bytes)
    settings = load_settings()
    _validate_v3_settings(settings)
    _validate_d1_runtime()
    transport = LiveTransport(settings, approval.gate)
    backend: RealAcceptanceBackend = PlanGateBackend(transport)
    if approval.gate is RealAcceptanceGate.G1:
        backend = P1GateBackend(
            backend,
            P1Lifecycle(hashlib.sha256(approval_bytes).hexdigest()),
        )
    try:
        result = RealAcceptanceRunner(ROOT, backend).run(args.approval)
    finally:
        if approval.gate is not RealAcceptanceGate.G1:
            transport._stop_api()
    print(result.evidence_sha256)
    print(result.evidence.status.value)
    return 0 if result.evidence.status.value == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
