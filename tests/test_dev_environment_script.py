from __future__ import annotations

import json
from typing import Self

import pytest

from scripts import dev_environment


class _Response:
    def __init__(self, body: bytes) -> None:
        self.body = body

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def read(self, _limit: int) -> bytes:
        return self.body


def test_wait_url_retries_connection_reset(monkeypatch: pytest.MonkeyPatch) -> None:
    responses: list[object] = [ConnectionResetError(104, "reset"), _Response(b"ok")]

    def urlopen(*_args: object, **_kwargs: object) -> _Response:
        response = responses.pop(0)
        if isinstance(response, BaseException):
            raise response
        assert isinstance(response, _Response)
        return response

    monkeypatch.setattr(dev_environment, "urlopen", urlopen)
    monkeypatch.setattr("scripts.dev_environment.time.sleep", lambda _seconds: None)

    dev_environment._wait_url("http://127.0.0.1:6334/readyz", timeout=1)

    assert responses == []


def test_json_get_labels_connection_reset(monkeypatch: pytest.MonkeyPatch) -> None:
    def urlopen(*_args: object, **_kwargs: object) -> _Response:
        raise ConnectionResetError(104, "reset")

    monkeypatch.setattr(dev_environment, "urlopen", urlopen)

    with pytest.raises(
        dev_environment.DevEnvironmentError,
        match=r"GET http://127\.0\.0\.1:6334/collections/test failed",
    ):
        dev_environment._json_get("http://127.0.0.1:6334/collections/test")


def test_json_get_still_returns_object(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {"status": "ok"}
    monkeypatch.setattr(
        dev_environment,
        "urlopen",
        lambda *_args, **_kwargs: _Response(json.dumps(payload).encode()),
    )

    assert dev_environment._json_get("http://127.0.0.1/test") == payload
