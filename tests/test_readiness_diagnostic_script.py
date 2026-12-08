"""Offline tests for the M17 readiness diagnostic live adapter."""

import json
import os
import shutil
import subprocess
from datetime import UTC, datetime, timedelta
from email.message import Message
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request

import pytest

from kri.config import load_settings
from kri.contracts import DependencyStatus
from kri.readiness_diagnostic import (
    EXPECTED_CHECKS,
    MAX_DIAGNOSTIC_RESPONSE_BYTES,
    PRESERVED_FILE_SHA256,
    PROCEDURE_PATH,
    ReadinessDiagnosticError,
)
from scripts import run_m17_readiness_diagnostic as command
from scripts import run_m17_real_acceptance as ownership

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 11, 24, 12, 0, tzinfo=UTC)


class Clock:
    def __init__(self) -> None:
        self.calls = 0

    def __call__(self) -> datetime:
        value = NOW + timedelta(seconds=self.calls)
        self.calls += 1
        return value


class Process:
    pid = 123


class Response:
    def __init__(self, status: int, content: bytes) -> None:
        self.status = status
        self.content = content

    def __enter__(self) -> "Response":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self, amount: int = -1) -> bytes:
        return self.content[:amount]


def readiness_payload(*, failed: str | None = "prometheus") -> bytes:
    checks = []
    for name in sorted(EXPECTED_CHECKS):
        not_ready = name == failed
        checks.append(
            {
                "name": name,
                "status": "not_ready" if not_ready else "ready",
                "checked_at": NOW.isoformat(),
                "message": (
                    "authorization: Bearer do-not-store"
                    if not_ready
                    else "dependency is ready"
                ),
            }
        )
    return json.dumps(
        {
            "schema_version": "1.0",
            "status": "not_ready" if failed else "ready",
            "checks": checks,
        }
    ).encode()


@pytest.fixture
def project(tmp_path: Path) -> Path:
    for relative in ("results", "evaluation", ".kri-state", ".venv/bin"):
        (tmp_path / relative).mkdir(parents=True)
    interpreter = tmp_path / ".venv/bin/python"
    interpreter.write_text("", encoding="utf-8")
    interpreter.chmod(0o755)
    executable = tmp_path / ".venv/bin/kri-api"
    executable.write_text(f"#!{interpreter}\n", encoding="utf-8")
    executable.chmod(0o755)
    for frozen_relative in (PROCEDURE_PATH, *map(Path, PRESERVED_FILE_SHA256)):
        target = tmp_path / frozen_relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / frozen_relative, target)
    return tmp_path


def patch_ownership(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    events: list[str] = []
    monkeypatch.setattr(ownership, "ROOT", command.ROOT)
    monkeypatch.setattr(ownership, "_p1_listener_inodes", lambda: set())
    monkeypatch.setattr(ownership, "_matching_p1_processes", lambda: set())
    monkeypatch.setattr(ownership, "_process_start_ticks", lambda _: 456)
    monkeypatch.setattr(
        ownership.P1Lifecycle,
        "_wait_for_owned_listener",
        lambda *_: events.append("listener"),
    )
    monkeypatch.setattr(
        ownership.P1Lifecycle,
        "_stop_owned_process",
        lambda *_: events.append("stop"),
    )
    return events


def test_live_adapter_issues_each_get_once_and_cleans_up(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(command, "ROOT", project)
    events = patch_ownership(monkeypatch)

    def popen(args: list[str], **kwargs: Any) -> Process:
        assert args == [".venv/bin/kri-api"]
        assert kwargs == {
            "cwd": project.resolve(),
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
            "start_new_session": True,
        }
        return Process()

    monkeypatch.setattr(subprocess, "Popen", popen)
    calls: list[str] = []

    def request(path: str, statuses: frozenset[int]) -> tuple[int, bytes]:
        calls.append(path)
        if path == "/healthz":
            assert statuses == frozenset({200})
            return 200, b'{"schema_version":"1.0","status":"ok","api_version":"v1"}'
        assert statuses == frozenset({200, 503})
        return 503, readiness_payload()

    monkeypatch.setattr(command, "_request", request)
    result = command.LiveReadinessDiagnostic(
        load_settings(), root=project, clock=Clock()
    ).execute()

    assert calls == ["/healthz", "/readyz"]
    assert events == ["listener", "stop"]
    assert result.cleanup_verified is True
    assert result.readiness_http_status == 503
    assert result.readiness_status is DependencyStatus.NOT_READY
    assert result.stop_reasons == ()
    assert "do-not-store" not in str(result.checks)


def test_live_adapter_stops_after_health_failure_and_still_cleans_up(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(command, "ROOT", project)
    events = patch_ownership(monkeypatch)
    monkeypatch.setattr(subprocess, "Popen", lambda *args, **kwargs: Process())
    calls: list[str] = []

    def request(path: str, _: frozenset[int]) -> tuple[int, bytes]:
        calls.append(path)
        raise RuntimeError("authorization: Bearer do-not-store")

    monkeypatch.setattr(command, "_request", request)
    result = command.LiveReadinessDiagnostic(
        load_settings(), root=project, clock=Clock()
    ).execute()

    assert calls == ["/healthz"]
    assert events == ["listener", "stop"]
    assert result.health_request_count == 1
    assert result.readiness_request_count == 0
    assert result.cleanup_verified is True
    assert "do-not-store" not in result.stop_reasons[0]


def test_live_adapter_cleans_just_started_process_without_start_ticks(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(command, "ROOT", project)
    events = patch_ownership(monkeypatch)
    monkeypatch.setattr(subprocess, "Popen", lambda *args, **kwargs: Process())
    monkeypatch.setattr(
        ownership,
        "_process_start_ticks",
        lambda _: (_ for _ in ()).throw(RuntimeError("stat failed")),
    )
    monkeypatch.setattr(
        ownership.P1Lifecycle,
        "_stop_just_started_process",
        lambda *_: events.append("early-stop"),
    )
    result = command.LiveReadinessDiagnostic(
        load_settings(), root=project, clock=Clock()
    ).execute()

    assert events == ["early-stop"]
    assert result.cleanup_verified is True
    assert result.stop_reasons == ("RuntimeError: stat failed",)


def test_cleanup_failure_and_inventory_drift_are_stops(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(command, "ROOT", project)
    patch_ownership(monkeypatch)
    monkeypatch.setattr(subprocess, "Popen", lambda *args, **kwargs: Process())
    monkeypatch.setattr(
        ownership.P1Lifecycle,
        "_stop_owned_process",
        lambda *_: (_ for _ in ()).throw(RuntimeError("cleanup failed")),
    )
    monkeypatch.setattr(
        command,
        "_request",
        lambda path, _: (
            (200, b'{"schema_version":"1.0","status":"ok","api_version":"v1"}')
            if path == "/healthz"
            else (503, readiness_payload())
        ),
    )
    original = command._protected_inventory
    calls = 0

    def inventory(root: Path) -> dict[str, str]:
        nonlocal calls
        calls += 1
        value = original(root)
        if calls > 1:
            value["drift"] = "1"
        return value

    monkeypatch.setattr(command, "_protected_inventory", inventory)
    result = command.LiveReadinessDiagnostic(
        load_settings(), root=project, clock=Clock()
    ).execute()

    assert any("cleanup failed" in item for item in result.stop_reasons)
    assert any("protected files" in item for item in result.stop_reasons)


def test_preflight_rejects_invalid_roots_executable_listener_process_and_state(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    backend = command.LiveReadinessDiagnostic(load_settings(), root=project)
    patch_ownership(monkeypatch)
    (project / "results").rename(project / "results-old")
    with pytest.raises(RuntimeError, match="repository root"):
        backend._preflight()
    (project / "results-old").rename(project / "results")

    executable = project / ".venv/bin/kri-api"
    executable.chmod(0o644)
    with pytest.raises(RuntimeError, match="not executable"):
        backend._preflight()
    executable.chmod(0o755)
    executable.write_text("#!/outside/python\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="outside repository"):
        backend._preflight()
    executable.write_text(f"#!{project / '.venv/bin/missing'}\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="interpreter is unavailable"):
        backend._preflight()
    executable.write_text(f"#!{project / '.venv/bin/python'}\n", encoding="utf-8")

    monkeypatch.setattr(ownership, "_p1_listener_inodes", lambda: {"1"})
    with pytest.raises(RuntimeError, match="already has a listener"):
        backend._preflight()
    monkeypatch.setattr(ownership, "_p1_listener_inodes", lambda: set())
    monkeypatch.setattr(ownership, "_matching_p1_processes", lambda: {1})
    with pytest.raises(RuntimeError, match="process already exists"):
        backend._preflight()


def test_http_helpers_are_bounded_allowlisted_and_parse_objects(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_open = command._open
    calls: list[str] = []

    def open_request(request: Any) -> Response:
        calls.append(request.full_url)
        assert request.method == "GET"
        return Response(200, b'{"ok":true}')

    monkeypatch.setattr(command, "_open", open_request)
    assert command._request("/healthz", frozenset({200})) == (
        200,
        b'{"ok":true}',
    )
    assert calls == ["http://127.0.0.1:8000/healthz"]
    with pytest.raises(RuntimeError, match="allowlist"):
        command._request("/api/v1/workload", frozenset({200}))

    error = HTTPError(
        "http://127.0.0.1:8000/readyz",
        503,
        "unavailable",
        Message(),
        BytesIO(b'{"status":"not_ready"}'),
    )
    monkeypatch.setattr(command, "_open", lambda _: (_ for _ in ()).throw(error))
    assert command._request("/readyz", frozenset({200, 503}))[0] == 503
    with pytest.raises(RuntimeError, match="unexpected"):
        command._request("/readyz", frozenset({200}))

    monkeypatch.setattr(
        command,
        "_open",
        lambda _: Response(200, b"x" * (MAX_DIAGNOSTIC_RESPONSE_BYTES + 1)),
    )
    with pytest.raises(RuntimeError, match="64 KiB"):
        command._request("/healthz", frozenset({200}))
    with pytest.raises(RuntimeError, match="invalid JSON"):
        command._json_object(b"{")
    with pytest.raises(RuntimeError, match="non-object"):
        command._json_object(b"[]")

    opened: list[object] = []

    class Opener:
        def open(self, request: object, *, timeout: float) -> str:
            opened.extend((request, timeout))
            return "response"

    handlers: list[object] = []

    def build_opener(handler: object) -> Opener:
        handlers.append(handler)
        return Opener()

    monkeypatch.setattr(command, "build_opener", build_opener)
    request = Request("http://127.0.0.1:8000/healthz")
    assert real_open(request) == "response"
    assert handlers[0] is command._NoRedirect
    assert opened == [request, 10]
    handler = command._NoRedirect()
    handler.redirect_request("ignored")


def test_configuration_and_inventory_are_sanitized_and_reject_symlink(
    project: Path,
) -> None:
    value = command._configuration(load_settings())
    assert value.qdrant_url == "http://localhost:6333/"
    assert "@" not in command._safe_url("http://user:secret@localhost:1/path")
    inventory = command._protected_inventory(project)
    assert PROCEDURE_PATH.as_posix() in inventory
    target = project / "results/target"
    target.write_text("x", encoding="utf-8")
    link = project / "results/link"
    link.symlink_to(target)
    with pytest.raises(RuntimeError, match="symlink"):
        command._protected_inventory(project)


def test_naive_clock_is_rejected(project: Path) -> None:
    backend = command.LiveReadinessDiagnostic(
        load_settings(), root=project, clock=lambda: NOW.replace(tzinfo=None)
    )
    with pytest.raises(ReadinessDiagnosticError, match="naive"):
        backend.execute()


def test_main_uses_runner_without_live_calls(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    class Runner:
        def __init__(self, root: Path, backend: object) -> None:
            del root, backend

        def run(self, path: Path) -> Any:
            del path
            return SimpleNamespace(
                evidence_sha256="a" * 64,
                evidence=SimpleNamespace(
                    diagnostic_id="diagnostic-main",
                    status=SimpleNamespace(value="completed"),
                    execution=SimpleNamespace(
                        checks=(
                            SimpleNamespace(
                                name="prometheus",
                                status=SimpleNamespace(value="not_ready"),
                            ),
                        )
                    ),
                ),
            )

    monkeypatch.setattr(command, "ReadinessDiagnosticRunner", Runner)
    assert command.main(["--approval", str(tmp_path / "approval.json")]) == 0
    assert '"not_ready": ["prometheus"]' in capsys.readouterr().out

    class FailedRunner(Runner):
        def run(self, path: Path) -> Any:
            del path
            raise ReadinessDiagnosticError("token=do-not-store")

    monkeypatch.setattr(command, "ReadinessDiagnosticRunner", FailedRunner)
    assert command.main(["--approval", str(tmp_path / "approval.json")]) == 1
    error = capsys.readouterr().err
    assert "do-not-store" not in error
    assert "[REDACTED]" in error


def test_direct_script_bootstrap_without_pythonpath(tmp_path: Path) -> None:
    environment = os.environ.copy()
    environment.pop("PYTHONPATH", None)
    result = subprocess.run(
        [
            ".venv/bin/python",
            "scripts/run_m17_readiness_diagnostic.py",
            "--approval",
            str(tmp_path / "missing-approval.json"),
        ],
        cwd=ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 1
    assert result.stdout == ""
    assert "STOP: invalid diagnostic approval" in result.stderr
    assert "ModuleNotFoundError" not in result.stderr
