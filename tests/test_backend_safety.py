"""Offline M17 acceptance tests for backend safety boundaries."""

import asyncio
import subprocess
from pathlib import Path
from typing import Any, cast

import pytest
from starlette.types import Message, Scope

from kri.collectors import CollectorError
from kri.safety import (
    MAX_HTTP_REQUEST_BODY_BYTES,
    BoundedRequestBodyMiddleware,
    redact_sensitive_text,
)
from kri.workload import KubectlClient
from tests.test_api import ApiClient, service_graph, workload_configuration


def test_http_body_limit_rejects_oversize_before_component_logic(
    tmp_path: Path,
) -> None:
    services, workload, kubernetes, prometheus = service_graph(tmp_path)
    response = ApiClient(create_safety_app(services)).post(
        "/api/v1/metrics/query",
        content=b"x" * (MAX_HTTP_REQUEST_BODY_BYTES + 1),
        headers={"content-type": "application/json"},
    )

    assert response.status_code == 413
    assert response.json()["code"] == "request_body_too_large"
    assert workload.deployments == []
    assert kubernetes.calls == 0
    assert prometheus.calls == []


def test_cors_default_does_not_authorize_cross_origin_requests(tmp_path: Path) -> None:
    services, *_ = service_graph(tmp_path)
    response = ApiClient(create_safety_app(services)).request(
        "OPTIONS",
        "/api/v1/workload",
        headers={
            "origin": "https://untrusted.example",
            "access-control-request-method": "PUT",
        },
    )

    assert response.status_code == 405
    assert "access-control-allow-origin" not in response.headers
    assert "access-control-allow-credentials" not in response.headers


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("PUT", "/api/v1/workload", workload_configuration().model_dump(mode="json")),
        ("DELETE", "/api/v1/workload", None),
        (
            "POST",
            "/api/v1/load-experiments",
            {
                "workload": workload_configuration().model_dump(mode="json"),
                "load": {
                    "workload_mode": "cpu",
                    "concurrency": 1,
                    "request_rate": 1,
                    "duration_seconds": 1,
                },
                "experiment_id": "safety-check",
            },
        ),
        ("POST", "/api/v1/load-experiments/safety-check/stop", None),
    ],
)
@pytest.mark.parametrize("approval", [None, "denied"])
def test_kubernetes_mutation_routes_fail_closed_without_exact_approval(
    tmp_path: Path,
    method: str,
    path: str,
    payload: dict[str, object] | None,
    approval: str | None,
) -> None:
    services, workload, kubernetes, prometheus = service_graph(tmp_path)
    headers = {} if approval is None else {"X-KRI-Mutation-Approval": approval}
    response = ApiClient(create_safety_app(services), approve_mutations=False).request(
        method, path, json=payload, headers=headers
    )

    assert response.status_code == 422
    assert response.json()["code"] == "request_validation_error"
    assert workload.deployments == []
    assert workload.started == []
    assert workload.deleted is False
    assert kubernetes.calls == 0
    assert prometheus.calls == []


def test_public_errors_and_safety_redaction_do_not_expose_secrets() -> None:
    from kri.api import _problem

    problem = _problem(
        CollectorError(
            "Authorization: Bearer top-secret password=hunter2 "
            "https://operator:credential@internal.example"
        )
    )
    serialized = problem.message

    assert problem.status_code == 502
    assert serialized.count("[REDACTED]") == 3
    assert all(
        secret not in serialized
        for secret in ("top-secret", "hunter2", "operator", "credential")
    )
    assert redact_sensitive_text("ordinary diagnostic text") == (
        "ordinary diagnostic text"
    )


def test_cleanup_client_rejects_foreign_resources_before_kubectl(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []

    def run(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        calls.append(command)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(subprocess, "run", run)
    client = KubectlClient("kind-test", "payments")
    client.delete("job", "kri-load-owned-cleanup")
    with pytest.raises(ValueError, match="outside"):
        client.delete("namespace", "payments")
    with pytest.raises(ValueError, match="outside"):
        client.delete("job", "foreign-job")

    assert len(calls) == 1
    assert calls[0][-4:] == [
        "delete",
        "job",
        "kri-load-owned-cleanup",
        "--ignore-not-found=true",
    ]


def test_body_middleware_rejects_malformed_and_chunked_overflow() -> None:
    called = False

    async def app(scope: Scope, receive: Any, send: Any) -> None:
        nonlocal called
        called = True

    async def exercise(headers: list[tuple[bytes, bytes]]) -> list[Message]:
        incoming = iter(
            [
                {
                    "type": "http.request",
                    "body": b"ab",
                    "more_body": True,
                },
                {"type": "http.request", "body": b"cd", "more_body": False},
            ]
        )
        sent: list[Message] = []

        async def receive() -> Message:
            return cast(Message, next(incoming))

        async def send(message: Message) -> None:
            sent.append(message)

        middleware = BoundedRequestBodyMiddleware(app, max_body_bytes=3)
        await middleware(
            cast(Scope, {"type": "http", "method": "POST", "headers": headers}),
            receive,
            send,
        )
        return sent

    malformed = asyncio.run(exercise([(b"content-length", b"invalid")]))
    duplicated = asyncio.run(
        exercise([(b"content-length", b"1"), (b"content-length", b"1")])
    )
    overflow = asyncio.run(exercise([]))

    assert [events[0]["status"] for events in (malformed, duplicated, overflow)] == [
        400,
        400,
        413,
    ]
    assert called is False


def test_body_middleware_replays_bounded_body_and_passes_non_http() -> None:
    received: list[Message] = []

    async def app(scope: Scope, receive: Any, send: Any) -> None:
        received.append(await receive())
        received.append(await receive())

    async def exercise(scope: Scope, first_message: Message | None = None) -> None:
        first = True

        async def receive() -> Message:
            nonlocal first
            if first:
                first = False
                return first_message or {
                    "type": "http.request",
                    "body": b"ok",
                    "more_body": False,
                }
            return {"type": "lifespan.startup"}

        async def send(_: Message) -> None:
            return None

        await BoundedRequestBodyMiddleware(app)(scope, receive, send)

    asyncio.run(
        exercise(
            cast(
                Scope,
                {"type": "http", "method": "POST", "headers": [(b"x", b"y")]},
            )
        )
    )
    assert received == [
        {"type": "http.request", "body": b"ok", "more_body": False},
        {"type": "http.disconnect"},
    ]

    received.clear()
    asyncio.run(exercise(cast(Scope, {"type": "lifespan"})))
    assert received[0]["type"] == "http.request"

    received.clear()
    asyncio.run(
        exercise(
            cast(Scope, {"type": "http", "method": "POST", "headers": []}),
            {"type": "http.disconnect"},
        )
    )
    assert [item["type"] for item in received] == [
        "http.disconnect",
        "http.disconnect",
    ]
    with pytest.raises(ValueError, match="positive"):
        BoundedRequestBodyMiddleware(app, max_body_bytes=0)


def create_safety_app(services: Any) -> Any:
    """Delay the API import helper to keep test intent compact."""

    from kri.api import create_app

    return create_app(services)
