"""Fail-closed HTTP and evidence safety boundaries used by M17."""

from __future__ import annotations

import re

from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from kri.contracts import ApiErrorResponse

MAX_HTTP_REQUEST_BODY_BYTES = 1024 * 1024
MUTATION_APPROVAL_HEADER = "X-KRI-Mutation-Approval"
MUTATION_APPROVAL_VALUE = "approved"

_SECRET_ASSIGNMENT = re.compile(
    r"(?i)\b(authorization|api[_-]?key|password|secret|token)"
    r"(\s*[:=]\s*)(?:bearer\s+)?([^\s,;]+)"
)
_URL_CREDENTIALS = re.compile(r"(?i)(https?://)([^/@\s:]+):([^/@\s]+)@")
_BODYLESS_METHODS = {"GET", "HEAD", "OPTIONS", "DELETE"}


def redact_sensitive_text(value: str) -> str:
    """Remove recognizable credential values while preserving useful context."""

    without_assignments = _SECRET_ASSIGNMENT.sub(
        lambda match: f"{match.group(1)}{match.group(2)}[REDACTED]", value
    )
    return _URL_CREDENTIALS.sub(r"\1[REDACTED]@", without_assignments)


class BoundedRequestBodyMiddleware:
    """Reject malformed or oversized HTTP bodies before component logic runs."""

    def __init__(
        self,
        app: ASGIApp,
        max_body_bytes: int = MAX_HTTP_REQUEST_BODY_BYTES,
    ) -> None:
        if max_body_bytes < 1:
            raise ValueError("HTTP request body limit must be positive")
        self.app = app
        self.max_body_bytes = max_body_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        content_lengths = [
            value.decode("latin-1").strip()
            for name, value in scope.get("headers", ())
            if name.lower() == b"content-length"
        ]
        has_transfer_encoding = any(
            name.lower() == b"transfer-encoding" for name, _ in scope.get("headers", ())
        )
        if len(content_lengths) > 1 or (
            content_lengths and not content_lengths[0].isdigit()
        ):
            await self._reject(
                scope,
                receive,
                send,
                400,
                "invalid_content_length",
                "Content-Length must be one nonnegative decimal value.",
            )
            return
        if content_lengths and int(content_lengths[0]) > self.max_body_bytes:
            await self._too_large(scope, receive, send)
            return
        if (
            scope.get("method") in _BODYLESS_METHODS
            and (not content_lengths or content_lengths == ["0"])
            and not has_transfer_encoding
        ):
            await self.app(scope, receive, send)
            return

        messages: list[Message] = []
        body_size = 0
        while True:
            message = await receive()
            messages.append(message)
            if message["type"] != "http.request":
                break
            body_size += len(message.get("body", b""))
            if body_size > self.max_body_bytes:
                await self._too_large(scope, receive, send)
                return
            if not message.get("more_body", False):
                break

        index = 0

        async def replay() -> Message:
            nonlocal index
            if index < len(messages):
                message = messages[index]
                index += 1
                return message
            return {"type": "http.disconnect"}

        await self.app(scope, replay, send)

    async def _too_large(self, scope: Scope, receive: Receive, send: Send) -> None:
        await self._reject(
            scope,
            receive,
            send,
            413,
            "request_body_too_large",
            f"Request body exceeds the {self.max_body_bytes}-byte limit.",
        )

    @staticmethod
    async def _reject(
        scope: Scope,
        receive: Receive,
        send: Send,
        status_code: int,
        code: str,
        message: str,
    ) -> None:
        payload = ApiErrorResponse(code=code, message=message)
        response = JSONResponse(
            status_code=status_code,
            content=payload.model_dump(mode="json"),
        )
        await response(scope, receive, send)
