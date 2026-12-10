"""Start and stop the existing local KRI development environment."""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
STATE_ROOT = ROOT / ".kri-state" / "dev"
STATE_PATH = STATE_ROOT / "environment.json"
PROMETHEUS_URL = "http://127.0.0.1:9090"
QDRANT_URL = "http://127.0.0.1:6334"
API_URL = "http://127.0.0.1:8000"
WEB_URL = "http://127.0.0.1:5173"
QDRANT_CONTAINER = "kic-m6-qdrant"
QDRANT_COLLECTION = "kubernetes_knowledge"
WORKLOAD_IMAGE = "kri-workload:m18-summary-20261130"
MODEL_CACHE = ROOT / ".kri-state" / "model-cache" / "fastembed-0.9.1"
MODEL_COMMIT = "d13954661f83248295ba75c1ed411eef3b7b936e"
MODEL_FILES = (
    "config.json",
    "model.onnx",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
)


class DevEnvironmentError(RuntimeError):
    """A bounded local startup or cleanup failure."""


def _run(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=ROOT,
        check=check,
        capture_output=True,
        text=True,
    )


def _json_get(url: str, *, timeout: float = 3.0) -> dict[str, Any]:
    request = Request(url, headers={"Accept": "application/json"})
    try:
        with urlopen(request, timeout=timeout) as response:
            data = response.read(1_048_576)
    except (HTTPError, URLError, TimeoutError, OSError) as error:
        raise DevEnvironmentError(f"GET {url} failed: {error}") from error
    value = json.loads(data)
    if not isinstance(value, dict):
        raise DevEnvironmentError(f"GET {url} returned a non-object response")
    return value


def _wait_json(url: str, *, timeout: float = 30.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    last_error = "not attempted"
    while time.monotonic() < deadline:
        try:
            return _json_get(url)
        except (DevEnvironmentError, json.JSONDecodeError) as error:
            last_error = str(error)
            time.sleep(0.25)
    raise DevEnvironmentError(f"timed out waiting for {url}: {last_error}")


def _wait_url(url: str, *, timeout: float = 30.0) -> None:
    deadline = time.monotonic() + timeout
    last_error = "not attempted"
    while time.monotonic() < deadline:
        try:
            request = Request(url, headers={"Accept": "text/html"})
            with urlopen(request, timeout=3) as response:
                response.read(1)
            return
        except (HTTPError, URLError, TimeoutError, OSError) as error:
            last_error = f"GET {url} failed: {error}"
            time.sleep(0.25)
    raise DevEnvironmentError(f"timed out waiting for {url}: {last_error}")


def _read_env() -> dict[str, str]:
    env_path = ROOT / ".env"
    if not env_path.is_file():
        raise DevEnvironmentError(".env is missing; copy .env.example first")
    values: dict[str, str] = {}
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip()
    expected = {
        "KRI_WORKLOAD_IMAGE": WORKLOAD_IMAGE,
        "KRI_PROMETHEUS_URL": PROMETHEUS_URL,
        "KRI_QDRANT_URL": QDRANT_URL,
        "KRI_QDRANT_COLLECTION": QDRANT_COLLECTION,
    }
    for key, value in expected.items():
        configured = values.get(key, "").replace("localhost", "127.0.0.1")
        if configured.rstrip("/") != value:
            raise DevEnvironmentError(f"{key} must be {value}, got {values.get(key)!r}")
    return values


def _verify_model_cache() -> None:
    model_root = MODEL_CACHE / "models--Qdrant--all-MiniLM-L6-v2-onnx"
    ref = model_root / "refs" / "main"
    if not ref.is_file() or ref.read_text(encoding="utf-8").strip() != MODEL_COMMIT:
        raise DevEnvironmentError(
            "the pinned FastEmbed cache ref is missing or invalid"
        )
    snapshot = model_root / "snapshots" / MODEL_COMMIT
    missing = [name for name in MODEL_FILES if not (snapshot / name).is_file()]
    if missing:
        raise DevEnvironmentError(f"FastEmbed cache files are missing: {missing}")


def _container_running() -> bool:
    result = _run(
        "docker",
        "inspect",
        "--format",
        '{{.State.Running}} {{(index (index .HostConfig.PortBindings "6333/tcp") '
        '0).HostIp}} {{(index (index .HostConfig.PortBindings "6333/tcp") '
        "0).HostPort}}",
        QDRANT_CONTAINER,
    )
    fields = result.stdout.strip().split()
    if len(fields) != 3 or fields[1:] != ["127.0.0.1", "6334"]:
        raise DevEnvironmentError("retained Qdrant container has an unexpected binding")
    return fields[0] == "true"


def _start_process(name: str, args: tuple[str, ...], env: dict[str, str]) -> int:
    log_path = STATE_ROOT / f"{name}.log"
    log = log_path.open("ab")
    try:
        process = subprocess.Popen(
            args,
            cwd=ROOT,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    finally:
        log.close()
    return process.pid


def _command(pid: int) -> tuple[str, ...]:
    try:
        raw = (Path("/proc") / str(pid) / "cmdline").read_bytes()
    except OSError:
        return ()
    return tuple(part.decode(errors="replace") for part in raw.split(b"\0") if part)


def _owned(pid: int, marker: str) -> bool:
    command = _command(pid)
    try:
        group_matches = os.getpgid(pid) == pid
    except ProcessLookupError:
        return False
    return group_matches and marker in command


def _stop_owned(pid: int, marker: str) -> None:
    if not _owned(pid, marker):
        if _command(pid):
            raise DevEnvironmentError(
                f"refusing to stop unowned PID {pid}: {_command(pid)}"
            )
        return
    os.killpg(pid, signal.SIGTERM)
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and _command(pid):
        time.sleep(0.1)
    if _command(pid):
        os.killpg(pid, signal.SIGKILL)


def _write_state(state: dict[str, Any]) -> None:
    temporary = STATE_PATH.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(state, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    temporary.replace(STATE_PATH)


def _validate_qdrant() -> None:
    _wait_url(f"{QDRANT_URL}/readyz")
    response = _json_get(f"{QDRANT_URL}/collections/{QDRANT_COLLECTION}")
    result = response.get("result")
    if not isinstance(result, dict) or result.get("points_count") != 26:
        raise DevEnvironmentError(
            "Qdrant collection does not contain exactly 26 points"
        )
    config = result.get("config")
    params = config.get("params") if isinstance(config, dict) else None
    vectors = params.get("vectors") if isinstance(params, dict) else None
    if not isinstance(vectors, dict) or vectors.get("size") != 384:
        raise DevEnvironmentError("Qdrant collection vector size is not 384")
    if str(vectors.get("distance", "")).lower() != "cosine":
        raise DevEnvironmentError("Qdrant collection distance is not Cosine")


def _validate_ollama(model: str) -> None:
    response = _json_get("http://127.0.0.1:11434/api/tags")
    models = response.get("models")
    if not isinstance(models, list):
        raise DevEnvironmentError("Ollama returned an invalid model list")
    names = {item.get("name") for item in models if isinstance(item, dict)}
    if model not in names:
        raise DevEnvironmentError(f"Ollama model {model!r} is not installed")


def _state_is_live(state: dict[str, Any]) -> bool:
    processes = state.get("processes")
    if not isinstance(processes, dict):
        return False
    expected = {"prometheus": "kubectl", "api": "make", "web": "make"}
    return all(
        isinstance(processes.get(name), int) and _owned(processes[name], marker)
        for name, marker in expected.items()
    )


def up() -> None:
    STATE_ROOT.mkdir(parents=True, exist_ok=True)
    if STATE_PATH.exists():
        state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
        if isinstance(state, dict) and _state_is_live(state):
            _wait_json(f"{API_URL}/readyz")
            _wait_url(WEB_URL)
            print(f"KRI development environment is already running at {WEB_URL}")
            return
        raise DevEnvironmentError("stale development state exists; run `make dev-down`")

    values = _read_env()
    _verify_model_cache()
    for executable in ("kubectl", "docker", "make", "npm"):
        if shutil.which(executable) is None:
            raise DevEnvironmentError(f"required executable is missing: {executable}")
    if not (ROOT / ".venv" / "bin" / "kri-api").is_file():
        raise DevEnvironmentError(".venv/bin/kri-api is missing")

    environment = os.environ.copy()
    environment["PATH"] = f"{ROOT / '.venv' / 'bin'}:{environment.get('PATH', '')}"
    environment["FASTEMBED_CACHE_PATH"] = str(MODEL_CACHE)
    environment["HF_HUB_OFFLINE"] = "1"
    environment["TRANSFORMERS_OFFLINE"] = "1"
    processes: dict[str, int] = {}
    qdrant_started = False
    try:
        if not _container_running():
            _run("docker", "start", QDRANT_CONTAINER)
            qdrant_started = True
        _validate_qdrant()
        _validate_ollama(values.get("KRI_OLLAMA_MODEL", ""))

        processes["prometheus"] = _start_process(
            "prometheus",
            (
                "kubectl",
                "--context",
                "kind-kube-optimizer",
                "--namespace",
                "kic-monitoring",
                "port-forward",
                "--address",
                "127.0.0.1",
                "service/prometheus",
                "9090:9090",
            ),
            environment,
        )
        _wait_url(f"{PROMETHEUS_URL}/-/ready")
        if not _owned(processes["prometheus"], "kubectl"):
            raise DevEnvironmentError("owned Prometheus port-forward exited")

        processes["api"] = _start_process("api", ("make", "dev-api"), environment)
        readiness = _wait_json(f"{API_URL}/readyz", timeout=60)
        if readiness.get("status") != "ready":
            raise DevEnvironmentError(f"FastAPI readiness failed: {readiness}")
        if not _owned(processes["api"], "make"):
            raise DevEnvironmentError("owned FastAPI launcher exited")

        processes["web"] = _start_process("web", ("make", "dev-web"), environment)
        _wait_url(WEB_URL)
        if not _owned(processes["web"], "make"):
            raise DevEnvironmentError("owned Vite launcher exited")
        state = {
            "schema_version": "1.0",
            "processes": processes,
            "qdrant_started": qdrant_started,
            "urls": {"api": API_URL, "web": WEB_URL},
        }
        _write_state(state)
    except Exception:
        for name, marker in (
            ("web", "make"),
            ("api", "make"),
            ("prometheus", "kubectl"),
        ):
            pid = processes.get(name)
            if pid is not None:
                _stop_owned(pid, marker)
        if qdrant_started:
            _run("docker", "stop", "--time", "10", QDRANT_CONTAINER, check=False)
        raise
    print(f"KRI development environment is ready at {WEB_URL}")
    print(f"FastAPI: {API_URL}; Prometheus: {PROMETHEUS_URL}; Qdrant: {QDRANT_URL}")


def down() -> None:
    if not STATE_PATH.exists():
        print("KRI development environment is not running")
        return
    state = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    if not isinstance(state, dict) or not isinstance(state.get("processes"), dict):
        raise DevEnvironmentError("development state is malformed")
    processes = state["processes"]
    failures: list[str] = []
    for name, marker in (("web", "make"), ("api", "make"), ("prometheus", "kubectl")):
        pid = processes.get(name)
        if not isinstance(pid, int):
            continue
        try:
            _stop_owned(pid, marker)
        except DevEnvironmentError as error:
            failures.append(str(error))
    if state.get("qdrant_started") is True:
        result = _run("docker", "stop", "--time", "10", QDRANT_CONTAINER, check=False)
        if result.returncode != 0:
            failures.append(result.stderr.strip() or "failed to stop Qdrant")
    if failures:
        raise DevEnvironmentError("; ".join(failures))
    STATE_PATH.unlink()
    print("KRI development processes stopped; retained data was preserved")


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in {"up", "down"}:
        print("usage: dev_environment.py {up|down}", file=sys.stderr)
        return 2
    try:
        up() if sys.argv[1] == "up" else down()
    except (
        DevEnvironmentError,
        json.JSONDecodeError,
        OSError,
        subprocess.SubprocessError,
    ) as error:
        print(f"dev environment error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
