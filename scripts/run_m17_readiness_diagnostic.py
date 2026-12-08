#!/usr/bin/env python3
"""Execute one explicitly approved M17 readiness diagnostic."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any, BinaryIO, cast
from urllib.error import HTTPError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from kri.config import Settings, load_settings
from kri.contracts import ApiHealthResponse, ApiReadinessResponse
from kri.operations import TERMINAL_STATUSES, OperationStore
from kri.readiness_diagnostic import (
    EXPECTED_CHECKS,
    MAX_DIAGNOSTIC_RESPONSE_BYTES,
    PRESERVED_FILE_SHA256,
    PROCEDURE_PATH,
    DiagnosticExecution,
    ReadinessCheckDiagnostic,
    ReadinessDiagnosticError,
    ReadinessDiagnosticRunner,
    SanitizedDiagnosticConfiguration,
    redacted_checks,
)
from kri.safety import redact_sensitive_text

if TYPE_CHECKING or __package__:
    from scripts import run_m17_real_acceptance as ownership
else:
    import run_m17_real_acceptance as ownership

ROOT = Path(__file__).resolve().parents[1]
API_URL = "http://127.0.0.1:8000"
API_COMMAND = (".venv/bin/kri-api",)


def _now() -> datetime:
    return datetime.now(UTC)


def _safe_url(value: object) -> str:
    parsed = urlsplit(str(value))
    host = parsed.hostname or ""
    if parsed.port is not None:
        host = f"{host}:{parsed.port}"
    return urlunsplit((parsed.scheme, host, parsed.path, "", ""))


def _configuration(settings: Settings) -> SanitizedDiagnosticConfiguration:
    return SanitizedDiagnosticConfiguration(
        k8s_context=settings.k8s_context,
        k8s_namespace=settings.k8s_namespace,
        workload_image=settings.workload_image,
        prometheus_url=_safe_url(settings.prometheus_url),
        qdrant_url=_safe_url(settings.qdrant_url),
        qdrant_collection=settings.qdrant_collection,
        ollama_url=_safe_url(settings.ollama_url),
        ollama_model=settings.ollama_model,
        ollama_model_digest=settings.ollama_model_digest,
    )


def _protected_inventory(root: Path) -> dict[str, str]:
    paths: set[Path] = set()
    for relative in ("results", "evaluation"):
        paths.update(path for path in (root / relative).rglob("*") if path.is_file())
    operations = root / ".kri-state/operations"
    if operations.exists():
        paths.update(path for path in operations.rglob("*") if path.is_file())
    paths.add(root / PROCEDURE_PATH)
    paths.update(root / relative for relative in PRESERVED_FILE_SHA256)
    inventory: dict[str, str] = {}
    for path in sorted(paths):
        if path.is_symlink():
            raise RuntimeError(f"protected path cannot be a symlink: {path}")
        inventory[path.relative_to(root).as_posix()] = hashlib.sha256(
            path.read_bytes()
        ).hexdigest()
    return inventory


def _read_bounded(stream: BinaryIO) -> bytes:
    content = stream.read(MAX_DIAGNOSTIC_RESPONSE_BYTES + 1)
    if len(content) > MAX_DIAGNOSTIC_RESPONSE_BYTES:
        raise RuntimeError("diagnostic HTTP response exceeds 64 KiB")
    return content


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        del args, kwargs
        return None


def _open(request: Request) -> Any:
    return build_opener(_NoRedirect).open(request, timeout=10)


def _request(path: str, allowed_statuses: frozenset[int]) -> tuple[int, bytes]:
    if path not in {"/healthz", "/readyz"}:
        raise RuntimeError("diagnostic HTTP path is outside the allowlist")
    request = Request(
        f"{API_URL}{path}",
        method="GET",
        headers={"Accept": "application/json"},
    )
    try:
        with _open(request) as response:
            status = response.status
            content = _read_bounded(cast(BinaryIO, response))
    except HTTPError as error:
        status = error.code
        content = _read_bounded(cast(BinaryIO, error))
    if status not in allowed_statuses:
        raise RuntimeError(f"unexpected diagnostic HTTP status {status} for {path}")
    return status, content


def _json_object(content: bytes) -> dict[str, Any]:
    try:
        value: object = json.loads(content.decode())
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise RuntimeError("diagnostic endpoint returned invalid JSON") from error
    if not isinstance(value, dict):
        raise RuntimeError("diagnostic endpoint returned non-object JSON")
    return cast(dict[str, Any], value)


class LiveReadinessDiagnostic:
    """Own one API process, issue the two fixed GETs, and always clean up."""

    def __init__(
        self,
        settings: Settings,
        *,
        root: Path = ROOT,
        clock: Callable[[], datetime] = _now,
    ) -> None:
        self.settings = settings
        self.root = root.resolve()
        self.clock = clock

    def execute(self) -> DiagnosticExecution:
        started_at = self._time()
        configuration = _configuration(self.settings)
        before: dict[str, str] | None = None
        process: subprocess.Popen[bytes] | None = None
        pid: int | None = None
        start_ticks: int | None = None
        listener_verified = False
        cleanup_verified = False
        health_count = 0
        readiness_count = 0
        health_status: int | None = None
        readiness_http_status: int | None = None
        health_bytes: int | None = None
        readiness_bytes: int | None = None
        readiness = None
        checks: tuple[ReadinessCheckDiagnostic, ...] = ()
        errors: list[str] = []
        try:
            self._preflight()
            before = _protected_inventory(self.root)
            process = subprocess.Popen(
                list(API_COMMAND),
                cwd=self.root,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            pid = process.pid
            start_ticks = ownership._process_start_ticks(pid)
            ownership.P1Lifecycle._wait_for_owned_listener(process, start_ticks)
            listener_verified = True

            health_count = 1
            health_status, health_content = _request("/healthz", frozenset({200}))
            health_bytes = len(health_content)
            ApiHealthResponse.model_validate(_json_object(health_content))

            readiness_count = 1
            readiness_http_status, readiness_content = _request(
                "/readyz", frozenset({200, 503})
            )
            readiness_bytes = len(readiness_content)
            response = ApiReadinessResponse.model_validate(
                _json_object(readiness_content)
            )
            names = [item.name for item in response.checks]
            if len(names) != len(set(names)) or set(names) != EXPECTED_CHECKS:
                raise RuntimeError(
                    "readiness response does not contain six unique checks"
                )
            readiness = response.status
            checks = redacted_checks(response)
        except Exception as error:
            errors.append(self._safe_error(error))
        finally:
            if process is not None and start_ticks is not None:
                try:
                    ownership.P1Lifecycle._stop_owned_process(process, start_ticks)
                    cleanup_verified = not ownership._p1_listener_inodes()
                    if not cleanup_verified:
                        raise RuntimeError(
                            "port 8000 still has a listener after cleanup"
                        )
                except Exception as error:
                    errors.append(self._safe_error(error))
            elif process is not None:
                try:
                    ownership.P1Lifecycle._stop_just_started_process(process)
                    cleanup_verified = not ownership._p1_listener_inodes()
                except Exception as error:
                    errors.append(self._safe_error(error))
            else:
                try:
                    cleanup_verified = not ownership._p1_listener_inodes()
                except Exception as error:
                    errors.append(self._safe_error(error))
            if before is not None:
                try:
                    if _protected_inventory(self.root) != before:
                        raise RuntimeError("diagnostic changed protected files")
                except Exception as error:
                    errors.append(self._safe_error(error))
        return DiagnosticExecution(
            started_at=started_at,
            ended_at=self._time(),
            configuration=configuration,
            pid=pid,
            process_start_ticks=start_ticks,
            listener_verified=listener_verified,
            cleanup_verified=cleanup_verified,
            health_request_count=health_count,
            readiness_request_count=readiness_count,
            health_http_status=health_status,
            readiness_http_status=readiness_http_status,
            health_response_bytes=health_bytes,
            readiness_response_bytes=readiness_bytes,
            readiness_status=readiness,
            checks=checks,
            stop_reasons=tuple(dict.fromkeys(errors)),
        )

    def _preflight(self) -> None:
        for relative in ("results", "evaluation", ".kri-state"):
            path = self.root / relative
            if path.is_symlink() or not path.is_dir():
                raise RuntimeError(f"required repository root is invalid: {relative}")
        executable = self.root / API_COMMAND[0]
        if (
            executable.is_symlink()
            or not executable.is_file()
            or not os.access(executable, os.X_OK)
        ):
            raise RuntimeError("approved .venv/bin/kri-api is not executable")
        shebang = executable.open(encoding="utf-8").readline().strip()
        expected_prefix = f"#!{(self.root / '.venv').as_posix()}/"
        if not shebang.startswith(expected_prefix):
            raise RuntimeError("FastAPI executable shebang is outside repository .venv")
        interpreter = Path(shebang[2:])
        if not interpreter.is_file() or not os.access(interpreter, os.X_OK):
            raise RuntimeError("FastAPI executable interpreter is unavailable")
        if ownership._p1_listener_inodes():
            raise RuntimeError("port 8000 already has a listener")
        if ownership._matching_p1_processes():
            raise RuntimeError("a matching FastAPI process already exists")
        operations = self.root / ".kri-state/operations"
        if operations.is_symlink():
            raise RuntimeError("operation store cannot be a symlink")
        if any(
            item.operation.status not in TERMINAL_STATUSES
            for item in OperationStore(operations).envelopes()
        ):
            raise RuntimeError("operation store contains nonterminal work")

    def _time(self) -> datetime:
        value = self.clock()
        if value.tzinfo is None:
            raise ReadinessDiagnosticError(
                "diagnostic clock returned a naive timestamp"
            )
        return value.astimezone(UTC)

    @staticmethod
    def _safe_error(error: Exception) -> str:
        return (f"{type(error).__name__}: {redact_sensitive_text(str(error))}")[:500]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approval", type=Path, required=True)
    arguments = parser.parse_args(argv)
    try:
        backend = LiveReadinessDiagnostic(load_settings())
        envelope = ReadinessDiagnosticRunner(ROOT, backend).run(arguments.approval)
    except (ReadinessDiagnosticError, OSError, ValueError) as error:
        print(f"STOP: {redact_sensitive_text(str(error))}", file=sys.stderr)
        return 1
    print(
        json.dumps(
            {
                "diagnostic_id": envelope.evidence.diagnostic_id,
                "evidence_sha256": envelope.evidence_sha256,
                "status": envelope.evidence.status.value,
                "not_ready": [
                    item.name
                    for item in envelope.evidence.execution.checks
                    if item.status.value == "not_ready"
                ],
            },
            sort_keys=True,
        )
    )
    return 0 if envelope.evidence.status.value == "completed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
