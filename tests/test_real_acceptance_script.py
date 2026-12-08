"""Offline safety tests for the M17 real-service operator adapter."""

import hashlib
import json
import os
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from kri.artifacts import ArtifactHistory
from kri.config import load_settings
from kri.contracts import ArtifactIssue, OperationStatus
from kri.real_acceptance import (
    CONTAINED_ROOT,
    D1_EVIDENCE_PATH,
    G1_APPROVAL_SCOPE,
    PLAN_ID,
    PLAN_SHA256,
    GateAction,
    GateStatus,
    P1StartupStore,
    P1Status,
    RealAcceptanceApproval,
    RealAcceptanceGate,
)
from scripts import run_m17_real_acceptance as command
from scripts.run_m17_dependency_restoration_v2 import (
    APPROVAL_PATH as SESSION_D1_APPROVAL_PATH,
)
from scripts.run_m17_dependency_restoration_v2 import (
    EVIDENCE_PATH as SESSION_D1_EVIDENCE_PATH,
)
from scripts.run_m17_dependency_restoration_v2 import (
    PORT_FORWARD_COMMAND,
    D1Envelope,
)
from scripts.run_m17_dependency_restoration_v2 import (
    PROCEDURE_SHA256 as D1_PROCEDURE_SHA256,
)
from scripts.run_m17_dependency_restoration_v2 import RUNNER_PATH as D1_RUNNER_PATH


class Response:
    def __init__(self, value: object) -> None:
        self.value = value

    def __enter__(self) -> "Response":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self, amount: int = -1) -> bytes:
        return json.dumps(self.value).encode()[:amount]


def deployment() -> dict[str, Any]:
    return {
        "metadata": {
            "name": "kri-workload",
            "namespace": "payments",
            "uid": "deployment-uid",
            "labels": {
                "app.kubernetes.io/name": "kri-workload",
                "app.kubernetes.io/managed-by": "kri-workload-controller",
            },
        },
        "spec": {
            "template": {
                "spec": {
                    "containers": [
                        {"name": "application", "image": "kri-workload:local"}
                    ]
                }
            }
        },
    }


def service() -> dict[str, Any]:
    return {
        "metadata": {
            "name": "kri-workload",
            "namespace": "payments",
            "uid": "service-uid",
            "labels": {
                "app.kubernetes.io/name": "kri-workload",
                "app.kubernetes.io/managed-by": "kri-workload-controller",
            },
        },
        "spec": {
            "clusterIP": "10.96.0.10",
            "selector": {"app.kubernetes.io/name": "kri-workload"},
            "ports": [{"name": "http", "port": 8080, "targetPort": "http"}],
        },
    }


def test_http_boundary_is_loopback_only_and_requires_object_json(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called: list[tuple[str, str, bytes | None]] = []

    def fake_urlopen(request: Any, *, timeout: float) -> Response:
        called.append((request.method, request.full_url, request.data))
        assert timeout == 10
        return Response({"ok": True})

    monkeypatch.setattr(command, "urlopen", fake_urlopen)
    assert command._json_request(
        "POST", "http://127.0.0.1:18017/read", {"value": 1}
    ) == {"ok": True}
    assert called == [("POST", "http://127.0.0.1:18017/read", b'{"value": 1}')]

    with pytest.raises(RuntimeError, match="loopback"):
        command._json_request("GET", "https://example.invalid/read")
    with pytest.raises(RuntimeError, match="loopback"):
        command._json_request("GET", "http://localhost:80@example.invalid/read")

    monkeypatch.setattr(command, "urlopen", lambda *args, **kwargs: Response([]))
    with pytest.raises(RuntimeError, match="non-object"):
        command._json_request("GET", "http://localhost:18017/read")

    class LargeResponse(Response):
        def read(self, amount: int = -1) -> bytes:
            return (b"x" * (command.MAX_HTTP_RESPONSE_BYTES + 1))[:amount]

    monkeypatch.setattr(command, "urlopen", lambda *args, **kwargs: LargeResponse({}))
    with pytest.raises(RuntimeError, match="size limit"):
        command._json_request("GET", "http://localhost:18017/read")


def test_kubectl_boundary_allows_only_fixed_gets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []

    def fake_run(command_line: list[str], **kwargs: Any) -> SimpleNamespace:
        calls.append(command_line)
        assert kwargs == {
            "capture_output": True,
            "check": True,
            "encoding": "utf-8",
            "timeout": 10,
        }
        return SimpleNamespace(stdout="{}")

    monkeypatch.setattr(subprocess, "run", fake_run)
    settings = load_settings()
    assert command._kubectl_get(settings, "service/kri-workload") == {}
    assert calls[0][5:] == ["get", "service/kri-workload", "--output", "json"]
    with pytest.raises(RuntimeError, match="GET allowlist"):
        command._kubectl_get(settings, "pods/delete")
    assert len(calls) == 1


def test_local_identities_are_redacted_and_content_addressed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "results").mkdir()
    artifact = tmp_path / "results/evidence.json"
    artifact.write_text('{"value": 1}', encoding="utf-8")
    monkeypatch.setattr(command, "ROOT", tmp_path)

    assert (
        command._safe_url_identity(
            "http://user:secret@localhost:6333/path?token=secret#fragment"
        )
        == "http://localhost:6333/path"
    )
    assert command._artifact_inventory() == {
        "results/evidence.json": hashlib.sha256(artifact.read_bytes()).hexdigest()
    }


def test_pinned_deployment_and_service_identities_pass() -> None:
    assert command._deployment_identity_matches(
        deployment(),
        namespace="payments",
        deployment_uid="deployment-uid",
        workload_image="kri-workload:local",
    )
    assert command._service_identity_matches(service(), "payments")


@pytest.mark.parametrize(
    "mutate",
    [
        lambda value: value["metadata"].update(name="other"),
        lambda value: value["metadata"].update(namespace="other"),
        lambda value: value["metadata"].update(uid="other-uid"),
        lambda value: value["metadata"]["labels"].update(
            {"app.kubernetes.io/managed-by": "other"}
        ),
        lambda value: value["spec"]["template"]["spec"]["containers"][0].update(
            image="other:latest"
        ),
        lambda value: value["spec"]["template"]["spec"]["containers"].append(
            {"name": "application", "image": "kri-workload:local"}
        ),
    ],
)
def test_deployment_identity_or_pinned_image_drift_fails_closed(
    mutate: Any,
) -> None:
    value = deployment()
    mutate(value)
    assert not command._deployment_identity_matches(
        value,
        namespace="payments",
        deployment_uid="deployment-uid",
        workload_image="kri-workload:local",
    )


@pytest.mark.parametrize(
    "mutate",
    [
        lambda value: value["metadata"].update(name="other"),
        lambda value: value["metadata"].update(namespace="other"),
        lambda value: value["metadata"].update(uid=""),
        lambda value: value["metadata"]["labels"].update(
            {"app.kubernetes.io/name": "other"}
        ),
        lambda value: value["spec"].update(selector={"app": "other"}),
        lambda value: value["spec"].update(clusterIP=""),
        lambda value: value["spec"].update(clusterIP="None"),
        lambda value: value["spec"]["ports"][0].update(port=9090),
        lambda value: value["spec"]["ports"].append(
            {"name": "other", "port": 9090, "targetPort": "other"}
        ),
    ],
)
def test_service_identity_drift_fails_closed(mutate: Any) -> None:
    value = service()
    mutate(value)
    assert not command._service_identity_matches(value, "payments")


@pytest.mark.parametrize(
    "pods",
    [
        [{"name": "pod-a", "uid": "uid-a", "restart_count": None}],
        [{"name": "pod-a", "uid": "uid-a", "restart_count": -1}],
        [{"name": "pod-a", "uid": "uid-a", "restart_count": True}],
        [{"name": "pod-a", "uid": "uid-a", "restart_count": "0"}],
        [
            {"name": "pod-a", "uid": "same", "restart_count": 0},
            {"name": "pod-b", "uid": "same", "restart_count": 0},
        ],
        [],
    ],
)
def test_missing_invalid_or_ambiguous_restart_evidence_fails_closed(
    pods: list[dict[str, Any]],
) -> None:
    assert not command._pod_identities_and_restarts_are_valid(pods)


def test_kubernetes_snapshot_binds_identities_and_restart_counts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = load_settings()
    recorded = SimpleNamespace(
        identity=SimpleNamespace(
            cluster=settings.k8s_context,
            namespace=settings.k8s_namespace,
            deployment_name="kri-workload",
            deployment_uid="deployment-uid",
        ),
        deployment_resource_version="42",
        pods=(
            SimpleNamespace(name="pod-a", uid="pod-uid", ready=True, restart_count=0),
        ),
        container_resources=(),
        missing_data=(),
    )

    class Collector:
        def __init__(self, reader: object) -> None:
            del reader

        def collect(self) -> SimpleNamespace:
            return recorded

    values = {
        "deployment/kri-workload": deployment(),
        "service/kri-workload": service(),
        "jobs": {"items": []},
    }
    monkeypatch.setattr(command, "KubectlReader", lambda *args, **kwargs: object())
    monkeypatch.setattr(command, "KubernetesCollector", Collector)
    monkeypatch.setattr(
        command, "_kubectl_get", lambda settings, resource: values[resource]
    )

    transport = command.LiveTransport(settings, RealAcceptanceGate.G1)
    snapshot = transport._kubernetes_snapshot()
    assert snapshot["configured_workload_image"] == "kri-workload:local"
    assert snapshot["service_uid"] == "service-uid"
    assert snapshot["restart_counts_valid"] is True
    assert snapshot["identities_match"] is True
    assert snapshot["workload_ready"] is True

    recorded.pods = (
        SimpleNamespace(name="pod-a", uid="pod-uid", ready=True, restart_count=None),
    )
    missing = transport._kubernetes_snapshot()
    assert missing["restart_counts_valid"] is False
    assert missing["identities_match"] is False
    assert missing["workload_ready"] is False

    recorded.pods = (
        SimpleNamespace(name="pod-a", uid="pod-uid", ready=True, restart_count=0),
    )
    drifted_values = deepcopy(values)
    drifted_values["service/kri-workload"]["spec"]["selector"] = {"app": "other"}
    monkeypatch.setattr(
        command,
        "_kubectl_get",
        lambda settings, resource: drifted_values[resource],
    )
    drifted = transport._kubernetes_snapshot()
    assert drifted["identities_match"] is False
    assert drifted["workload_ready"] is True


def test_adapter_rejects_unapproved_gate_action() -> None:
    transport = command.LiveTransport(load_settings(), RealAcceptanceGate.G1)
    with pytest.raises(RuntimeError, match="outside the approved gate"):
        transport.perform(RealAcceptanceGate.G2, GateAction.API_START, None)
    with pytest.raises(RuntimeError, match="outside the approved gate"):
        transport.perform(RealAcceptanceGate.G1, GateAction.API_START, None)


def test_v3_settings_and_d1_runtime_are_fail_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    valid_settings = SimpleNamespace(
        k8s_context="kind-kube-optimizer",
        k8s_namespace="payments",
        prometheus_url="http://127.0.0.1:9090/",
        qdrant_url="http://127.0.0.1:6334/",
        qdrant_collection="kubernetes_knowledge",
    )
    command._validate_v3_settings(cast(Any, valid_settings))
    valid_settings.qdrant_url = "http://127.0.0.1:6333/"
    with pytest.raises(RuntimeError, match="frozen binding"):
        command._validate_v3_settings(cast(Any, valid_settings))

    evidence = SimpleNamespace(port_forward_pid=2147483647, port_forward_start_ticks=7)
    monkeypatch.setattr(
        D1Envelope,
        "model_validate_json",
        lambda _value: SimpleNamespace(evidence=evidence),
    )
    monkeypatch.setattr(command, "ROOT", tmp_path)
    path = tmp_path / D1_EVIDENCE_PATH
    path.parent.mkdir(parents=True)
    path.write_text("{}")
    monkeypatch.setattr(command, "_process_start_ticks", lambda _pid: 7)
    monkeypatch.setattr(
        command,
        "_process_command",
        lambda _pid: PORT_FORWARD_COMMAND,
    )
    monkeypatch.setattr(command, "_loopback_port_open", lambda _port: True)
    inspected = subprocess.CompletedProcess(
        [],
        0,
        stdout=json.dumps(
            [
                {
                    "Id": (
                        "dfdc0fe2cd2dd49e2dba50945760c772ee58deab8f8a658f015c10e8aa24a79b"
                    ),
                    "State": {"Status": "running"},
                }
            ]
        ),
        stderr="",
    )
    monkeypatch.setattr(subprocess, "run", lambda *_args, **_kwargs: inspected)
    command._validate_d1_runtime()
    monkeypatch.setattr(command, "_process_start_ticks", lambda _pid: 8)
    with pytest.raises(RuntimeError, match="ownership"):
        command._validate_d1_runtime()


def test_g3_dependency_cleanup_uses_exact_d1_ownership(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pid = 2147483647
    evidence = SimpleNamespace(port_forward_pid=pid, port_forward_start_ticks=7)
    monkeypatch.setattr(
        D1Envelope,
        "model_validate_json",
        lambda _value: SimpleNamespace(evidence=evidence),
    )
    monkeypatch.setattr(command, "ROOT", tmp_path)
    path = tmp_path / D1_EVIDENCE_PATH
    path.parent.mkdir(parents=True)
    path.write_text("{}")
    monkeypatch.setattr(command, "_process_start_ticks", lambda _pid: 7)
    monkeypatch.setattr(
        command,
        "_process_command",
        lambda _pid: PORT_FORWARD_COMMAND,
    )
    monkeypatch.setattr(os, "kill", lambda *_args: None)
    monkeypatch.setattr(command, "_loopback_port_open", lambda _port: False)
    calls: list[list[str]] = []

    def run(args: list[str], **_kwargs: Any) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        return subprocess.CompletedProcess(
            args,
            0,
            stdout=json.dumps(
                [
                    {
                        "Id": (
                            "dfdc0fe2cd2dd49e2dba50945760c772ee58deab8f8a658f015c10e8aa24a79b"
                        ),
                        "State": {"Status": "running"},
                    }
                ]
            ),
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", run)
    assert command._stop_d1_dependencies()["stopped"] is True
    assert calls == [
        ["docker", "inspect", "kic-m6-qdrant"],
        ["docker", "stop", "--time", "10", "kic-m6-qdrant"],
    ]

    evidence.port_forward_pid = os.getpid()
    monkeypatch.setattr(command, "_process_start_ticks", lambda _pid: 8)
    with pytest.raises(RuntimeError, match="refusing"):
        command._stop_d1_dependencies()


def test_g3_dependency_stop_updates_mandatory_process_check(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport = command.LiveTransport(load_settings(), RealAcceptanceGate.G3)
    transport.state["process_stopped"] = True
    monkeypatch.setattr(
        command,
        "_stop_d1_dependencies",
        lambda _path: {"stopped": True, "ports_free": [9090, 6334]},
    )
    result = transport._perform(GateAction.DEPENDENCY_STOP, None)
    assert result["stopped"] is True
    assert transport.state["process_stopped"] is True


def test_cleanup_refuses_to_signal_unowned_process(tmp_path: Path) -> None:
    transport = command.LiveTransport(load_settings(), RealAcceptanceGate.G3)
    transport.contained = tmp_path
    transport.pid_path = tmp_path / "api.pid"
    transport.pid_path.write_text(f"{os.getpid()}\n", encoding="utf-8")

    with pytest.raises(RuntimeError, match="unrelated process"):
        transport._stop_api()
    assert transport.pid_path.exists()


def test_cleanup_removes_stale_owned_pid_metadata(tmp_path: Path) -> None:
    transport = command.LiveTransport(load_settings(), RealAcceptanceGate.G3)
    transport.contained = tmp_path
    transport.pid_path = tmp_path / "api.pid"
    transport.pid_path.write_text("2147483647\n", encoding="utf-8")

    transport._stop_api()
    assert not transport.pid_path.exists()


def test_cleanup_waits_for_owned_api_child(tmp_path: Path) -> None:
    process = subprocess.Popen(
        [
            sys.executable,
            "-c",
            "import time; time.sleep(60)",
            "run_m17_real_acceptance.py",
        ],
        start_new_session=True,
    )
    transport = command.LiveTransport(load_settings(), RealAcceptanceGate.G2)
    transport.contained = tmp_path
    transport.pid_path = tmp_path / "api.pid"
    transport.pid_path.write_text(f"{process.pid}\n", encoding="utf-8")
    transport._api_process = process

    transport._stop_api()

    assert process.poll() is not None
    assert not transport.pid_path.exists()


def test_compatibility_catalog_pin_uses_file_identity() -> None:
    path = command.ROOT / "evaluation/m17-backend-compatibility-v1-1.json"
    assert command._file_sha256(path) == command.COMPATIBILITY_MANIFEST_FILE_SHA256


def test_live_lineage_accepts_only_exact_historical_exceptions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    history = ArtifactHistory(
        {"evaluation": command.ROOT / "evaluation", "results": command.ROOT / "results"}
    )
    catalog = history.catalog()
    graph = history.graph()
    transport = command.LiveTransport(load_settings(), RealAcceptanceGate.G2)
    transport.state["artifact_catalog"] = catalog
    transport.state["artifact_keys"] = (catalog.entries[0].artifact_key,)
    monkeypatch.setattr(command, "_json_request", lambda *_args, **_kwargs: graph)

    result = transport._perform(GateAction.LINEAGE_READ, None)

    assert graph.valid is False
    assert result == {
        "edge_count": len(graph.edges),
        "compatible": False,
        "historical_issue_count": 17,
    }
    assert transport.state["artifacts_match"] is False

    changed = graph.model_copy(
        update={
            "issues": (
                *graph.issues,
                ArtifactIssue(code="lineage_missing", message="undeclared"),
            )
        }
    )
    monkeypatch.setattr(command, "_json_request", lambda *_args, **_kwargs: changed)
    transport._perform(GateAction.LINEAGE_READ, None)
    assert transport.state["artifacts_match"] is False


def test_serve_mode_enforces_contained_state_before_starting_api(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    called = False

    def forbidden_build(*args: object, **kwargs: object) -> None:
        nonlocal called
        called = True

    monkeypatch.setattr(command, "build_services", forbidden_build)
    monkeypatch.setattr(
        sys,
        "argv",
        ["runner", "--serve", "--state-directory", str(tmp_path)],
    )
    with pytest.raises(SystemExit, match="outside the approved root"):
        command.main()
    assert not called


def test_gate_mode_parses_exact_approval_then_delegates_without_live_calls(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    approval = RealAcceptanceApproval(
        approval_id="approval-g1-offline-test",
        gate=RealAcceptanceGate.G1,
        plan_id=PLAN_ID,
        plan_sha256=PLAN_SHA256,
        approver="offline-test",
        approved_at="2026-11-19T12:00:00Z",
        scope=G1_APPROVAL_SCOPE,
    )
    approval_path = tmp_path / "approval.json"
    approval_path.write_text(approval.model_dump_json(), encoding="utf-8")
    created: list[RealAcceptanceGate] = []

    class FakeTransport:
        def __init__(self, settings: object, gate: RealAcceptanceGate) -> None:
            del settings
            created.append(gate)

    class FakeRunner:
        def __init__(self, root: Path, backend: object) -> None:
            assert root == command.ROOT
            assert backend is not None

        def run(self, path: Path) -> SimpleNamespace:
            assert path == approval_path
            return SimpleNamespace(
                evidence_sha256="a" * 64,
                evidence=SimpleNamespace(status=SimpleNamespace(value="passed")),
            )

    monkeypatch.setattr(command, "LiveTransport", FakeTransport)
    monkeypatch.setattr(command, "RealAcceptanceRunner", FakeRunner)
    monkeypatch.setattr(command, "_validate_v3_settings", lambda _settings: None)
    monkeypatch.setattr(command, "_validate_d1_runtime", lambda: None)
    monkeypatch.setattr(sys, "argv", ["runner", "--approval", str(approval_path)])

    assert command.main() == 0
    assert created == [RealAcceptanceGate.G1]


def test_gate_mode_always_stops_non_g1_api_after_stop_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    approval = RealAcceptanceApproval(
        approval_id="approval-g2-offline-test",
        gate=RealAcceptanceGate.G2,
        plan_id=PLAN_ID,
        plan_sha256=PLAN_SHA256,
        prior_evidence_sha256="a" * 64,
        approver="offline-test",
        approved_at="2026-11-29T12:00:00Z",
    )
    approval_path = tmp_path / "approval.json"
    approval_path.write_text(approval.model_dump_json(), encoding="utf-8")
    stopped: list[bool] = []

    class FakeTransport:
        def __init__(self, settings: object, gate: RealAcceptanceGate) -> None:
            del settings
            assert gate is RealAcceptanceGate.G2

        def _stop_api(self) -> None:
            stopped.append(True)

    class FakeRunner:
        def __init__(self, root: Path, backend: object) -> None:
            assert root == command.ROOT
            assert backend is not None

        def run(self, path: Path) -> SimpleNamespace:
            assert path == approval_path
            return SimpleNamespace(
                evidence_sha256="b" * 64,
                evidence=SimpleNamespace(status=SimpleNamespace(value="stopped")),
            )

    monkeypatch.setattr(command, "LiveTransport", FakeTransport)
    monkeypatch.setattr(command, "RealAcceptanceRunner", FakeRunner)
    monkeypatch.setattr(command, "_validate_v3_settings", lambda _settings: None)
    monkeypatch.setattr(command, "_validate_d1_runtime", lambda: None)
    monkeypatch.setattr(sys, "argv", ["runner", "--approval", str(approval_path)])

    assert command.main() == 1
    assert stopped == [True]


def test_recovery_api_uses_only_admitted_cache_and_offline_model_resolution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    captured: dict[str, Any] = {}
    process = cast(subprocess.Popen[bytes], SimpleNamespace(pid=123))

    def fake_popen(argv: list[str], **kwargs: Any) -> subprocess.Popen[bytes]:
        captured.update(argv=argv, kwargs=kwargs)
        return process

    monkeypatch.setattr(command, "ROOT", tmp_path)
    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    monkeypatch.setattr(command, "_json_request", lambda *args, **kwargs: {})
    transport = command.LiveTransport(load_settings(), RealAcceptanceGate.G2)
    result = transport._start_api()

    environment = captured["kwargs"]["env"]
    assert result["pid"] == 123
    assert environment["FASTEMBED_CACHE_PATH"] == str(
        tmp_path / ".kri-state/model-cache/fastembed-0.9.1"
    )
    assert environment["HF_HUB_OFFLINE"] == "1"
    assert environment["TRANSFORMERS_OFFLINE"] == "1"


def test_p1_start_uses_only_the_exact_approved_command(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    captured: dict[str, Any] = {}
    expected = cast(subprocess.Popen[bytes], SimpleNamespace(pid=123))

    def fake_popen(argv: list[str], **kwargs: Any) -> subprocess.Popen[bytes]:
        captured.update(argv=argv, kwargs=kwargs)
        return expected

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    lifecycle = command.P1Lifecycle("a" * 64, root=tmp_path)
    assert lifecycle._start() is expected
    assert captured["argv"] == [".venv/bin/kri-api"]
    assert captured["kwargs"] == {
        "cwd": tmp_path,
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "start_new_session": True,
    }


def test_p1_preflight_fails_closed_on_port_process_and_nonterminal_work(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for relative in ("results", "evaluation", ".kri-state", ".venv/bin"):
        (tmp_path / relative).mkdir(parents=True, exist_ok=True)
    interpreter = tmp_path / ".venv/bin/python"
    interpreter.write_text("python", encoding="utf-8")
    executable = tmp_path / ".venv/bin/kri-api"
    executable.write_text(f"#!{interpreter}\n", encoding="utf-8")
    interpreter.chmod(0o755)
    executable.chmod(0o755)
    lifecycle = command.P1Lifecycle("a" * 64, root=tmp_path)

    monkeypatch.setattr(command, "_p1_listener_inodes", lambda: {"socket"})
    with pytest.raises(RuntimeError, match="already has a listener"):
        lifecycle._preflight()

    monkeypatch.setattr(command, "_p1_listener_inodes", lambda: set())
    monkeypatch.setattr(command, "_matching_p1_processes", lambda: {123})
    with pytest.raises(RuntimeError, match="already exists"):
        lifecycle._preflight()

    monkeypatch.setattr(command, "_matching_p1_processes", lambda: set())
    monkeypatch.setattr(
        command,
        "OperationStore",
        lambda path: SimpleNamespace(
            envelopes=lambda: (
                SimpleNamespace(
                    operation=SimpleNamespace(
                        operation_id="pending", status=OperationStatus.RUNNING
                    )
                ),
            )
        ),
    )
    with pytest.raises(RuntimeError, match="nonterminal"):
        lifecycle._preflight()


def test_p1_lifecycle_cleans_up_after_g1_pass_and_g1_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    process = cast(subprocess.Popen[bytes], SimpleNamespace(pid=123))
    events: list[str] = []
    monkeypatch.setattr(command, "_protected_inventory", lambda root: {"same": "x"})
    monkeypatch.setattr(command, "_process_start_ticks", lambda pid: 77)
    monkeypatch.setattr(command, "_p1_listener_inodes", lambda: set())

    def lifecycle() -> command.P1Lifecycle:
        value = command.P1Lifecycle("a" * 64, root=tmp_path)
        monkeypatch.setattr(value, "_preflight", lambda: events.append("preflight"))
        monkeypatch.setattr(value, "_start", lambda: process)
        monkeypatch.setattr(
            value,
            "_wait_for_owned_listener",
            lambda started, ticks: events.append(f"listen:{started.pid}:{ticks}"),
        )
        monkeypatch.setattr(
            value,
            "_stop_owned_process",
            lambda started, ticks: events.append(f"stop:{started.pid}:{ticks}"),
        )
        return value

    passed = lifecycle()
    assert passed.execute(lambda: "g1-pass") == "g1-pass"
    assert passed.store.load().record.status is P1Status.PASSED
    assert events[-1] == "stop:123:77"

    failed = lifecycle()
    failed.store = P1StartupStore(tmp_path / "second/p1.json")
    with pytest.raises(RuntimeError, match="G1 failed"):
        failed.execute(lambda: (_ for _ in ()).throw(RuntimeError("G1 failed")))
    assert failed.store.load().record.status is P1Status.PASSED
    assert events[-1] == "stop:123:77"


def test_p1_cleanup_failure_is_a_durable_stop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    process = cast(subprocess.Popen[bytes], SimpleNamespace(pid=123))
    lifecycle = command.P1Lifecycle("a" * 64, root=tmp_path)
    monkeypatch.setattr(lifecycle, "_preflight", lambda: None)
    monkeypatch.setattr(lifecycle, "_start", lambda: process)
    monkeypatch.setattr(command, "_protected_inventory", lambda root: {})
    monkeypatch.setattr(command, "_process_start_ticks", lambda pid: 77)
    monkeypatch.setattr(command, "_p1_listener_inodes", lambda: set())
    monkeypatch.setattr(lifecycle, "_wait_for_owned_listener", lambda *args: None)
    monkeypatch.setattr(
        lifecycle,
        "_stop_owned_process",
        lambda *args: (_ for _ in ()).throw(RuntimeError("cleanup failed")),
    )

    with pytest.raises(Exception, match="cleanup failed"):
        lifecycle.execute(lambda: "g1-pass")
    record = lifecycle.store.load().record
    assert record.status is P1Status.STOPPED
    assert record.cleanup_verified is False
    assert "cleanup failed" in record.stop_reasons[0]


def test_p1_listener_must_be_owned_by_the_exact_started_pid(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = cast(subprocess.Popen[bytes], SimpleNamespace(pid=123, poll=lambda: None))
    monkeypatch.setattr(command, "_process_start_ticks", lambda pid: 77)
    monkeypatch.setattr(command, "_p1_listener_inodes", lambda: {"inode"})
    monkeypatch.setattr(command, "_listener_owner_pids", lambda inodes: {999})
    with pytest.raises(RuntimeError, match="ownership is ambiguous"):
        command.P1Lifecycle._wait_for_owned_listener(process, 77)


def test_p1_cleanup_refuses_changed_process_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = cast(subprocess.Popen[bytes], SimpleNamespace(pid=123, poll=lambda: None))
    monkeypatch.setattr(command, "_process_start_ticks", lambda pid: 78)
    signalled: list[tuple[int, int]] = []
    monkeypatch.setattr(os, "kill", lambda pid, sig: signalled.append((pid, sig)))
    with pytest.raises(RuntimeError, match="changed ownership"):
        command.P1Lifecycle._stop_owned_process(process, 77)
    assert signalled == []


def test_session_coordinator_derives_hash_bound_gates_in_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(command, "ROOT", tmp_path)
    session_path = tmp_path / CONTAINED_ROOT / "session-approval.json"
    session_path.parent.mkdir(parents=True)
    session = command.AcceptanceSessionApproval(
        session_id=PLAN_ID,
        plan_id=PLAN_ID,
        plan_sha256=PLAN_SHA256,
        d1_procedure_sha256=D1_PROCEDURE_SHA256,
        d1_runner_sha256="a" * 64,
        acceptance_runner_sha256="b" * 64,
        approver="tester",
        approved_at="2026-11-29T12:00:00Z",
        report_id=PLAN_ID,
        scope=command.SESSION_SCOPE,
    )
    session_path.write_text(session.model_dump_json(), encoding="utf-8")
    monkeypatch.setattr(
        command.AcceptanceSessionApproval, "validate_binding", lambda self: None
    )
    monkeypatch.setattr(command, "_validate_v3_settings", lambda _settings: None)
    monkeypatch.setattr(command, "_loopback_port_open", lambda _port: False)

    class FakeD1Runner:
        def __init__(self, root: Path) -> None:
            assert root == tmp_path

        def run(self, path: Path) -> SimpleNamespace:
            assert path == tmp_path / SESSION_D1_APPROVAL_PATH
            evidence = tmp_path / SESSION_D1_EVIDENCE_PATH
            evidence.parent.mkdir(parents=True)
            evidence.write_text("{}", encoding="utf-8")
            return SimpleNamespace(evidence_sha256="d" * 64)

    observed: list[RealAcceptanceApproval] = []

    def fake_gate(
        approval: RealAcceptanceApproval,
        settings: object,
        d1_path: Path,
        d1_canonical: str,
        d1_file: str,
    ) -> tuple[SimpleNamespace, SimpleNamespace]:
        del settings, d1_path, d1_file
        assert d1_canonical == "d" * 64
        observed.append(approval)
        digest = {"g1": "1" * 64, "g2": "2" * 64, "g3": "3" * 64}[approval.gate.value]
        result = SimpleNamespace(
            evidence=SimpleNamespace(status=GateStatus.PASSED),
            evidence_sha256=digest,
        )
        report = SimpleNamespace(
            report=SimpleNamespace(decision=SimpleNamespace(value="accepted")),
            report_sha256="4" * 64,
        )
        runner = SimpleNamespace(
            report_store=SimpleNamespace(load_envelope=lambda _report_id: report)
        )
        return result, runner

    monkeypatch.setattr(command, "D1Runner", FakeD1Runner)
    monkeypatch.setattr(command, "_run_session_gate", fake_gate)

    assert command._run_acceptance_session(session_path) == 0
    assert [item.gate for item in observed] == [
        RealAcceptanceGate.G1,
        RealAcceptanceGate.G2,
        RealAcceptanceGate.G3,
    ]
    assert observed[1].prior_evidence_sha256 == "1" * 64
    assert observed[2].prior_evidence_sha256 == "2" * 64
    assert observed[2].g1_evidence_sha256 == "1" * 64
    assert observed[2].report_id == session.report_id


def test_session_authorization_binds_current_plan_scope_and_runners() -> None:
    session = command.AcceptanceSessionApproval(
        session_id=PLAN_ID,
        plan_id=PLAN_ID,
        plan_sha256=PLAN_SHA256,
        d1_procedure_sha256=D1_PROCEDURE_SHA256,
        d1_runner_sha256=command._file_sha256(command.ROOT / D1_RUNNER_PATH),
        acceptance_runner_sha256=command._file_sha256(Path(command.__file__)),
        approver="tester",
        approved_at="2026-11-29T12:00:00Z",
        report_id=PLAN_ID,
        scope=command.SESSION_SCOPE,
    )
    session.validate_binding()


def test_session_stop_prevents_later_gates_and_cleans_owned_dependencies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(command, "ROOT", tmp_path)
    session_path = tmp_path / CONTAINED_ROOT / "session-approval.json"
    session_path.parent.mkdir(parents=True)
    session = command.AcceptanceSessionApproval(
        session_id=PLAN_ID,
        plan_id=PLAN_ID,
        plan_sha256=PLAN_SHA256,
        d1_procedure_sha256=D1_PROCEDURE_SHA256,
        d1_runner_sha256="a" * 64,
        acceptance_runner_sha256="b" * 64,
        approver="tester",
        approved_at="2026-11-29T12:00:00Z",
        report_id=PLAN_ID,
        scope=command.SESSION_SCOPE,
    )
    session_path.write_text(session.model_dump_json(), encoding="utf-8")
    monkeypatch.setattr(
        command.AcceptanceSessionApproval, "validate_binding", lambda self: None
    )
    monkeypatch.setattr(command, "_validate_v3_settings", lambda _settings: None)

    class FakeD1Runner:
        def __init__(self, root: Path) -> None:
            del root

        def run(self, path: Path) -> SimpleNamespace:
            del path
            evidence = tmp_path / SESSION_D1_EVIDENCE_PATH
            evidence.parent.mkdir(parents=True)
            evidence.write_text("{}", encoding="utf-8")
            return SimpleNamespace(evidence_sha256="d" * 64)

    gates: list[RealAcceptanceGate] = []

    def stopped_gate(*args: Any) -> tuple[SimpleNamespace, SimpleNamespace]:
        approval = cast(RealAcceptanceApproval, args[0])
        gates.append(approval.gate)
        return (
            SimpleNamespace(
                evidence=SimpleNamespace(status=GateStatus.STOPPED),
                evidence_sha256="1" * 64,
            ),
            SimpleNamespace(),
        )

    cleaned: list[Path] = []

    def cleanup(path: Path) -> dict[str, bool]:
        cleaned.append(path)
        return {"stopped": True}

    monkeypatch.setattr(command, "D1Runner", FakeD1Runner)
    monkeypatch.setattr(command, "_run_session_gate", stopped_gate)
    monkeypatch.setattr(command, "_loopback_port_open", lambda _port: True)
    monkeypatch.setattr(
        command,
        "_stop_d1_dependencies",
        cleanup,
    )

    assert command._run_acceptance_session(session_path) == 1
    assert gates == [RealAcceptanceGate.G1]
    assert cleaned == [SESSION_D1_EVIDENCE_PATH]
