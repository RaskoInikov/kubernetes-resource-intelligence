"""Versioned fail-closed redirect policy for a future M17 FastEmbed A1 run."""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Any
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request

from kri.model_acquisition_a1 import A1_FILE_SPECS, PINNED_COMMIT, REPOSITORY

REDIRECT_POLICY_VERSION = "1.1"
MAX_REDIRECTS = 3

_TRUSTED_HOSTS = frozenset(
    {
        "huggingface.co",
        "cdn-lfs.huggingface.co",
        "cdn-lfs-us-1.huggingface.co",
        "cdn-lfs-eu-1.huggingface.co",
        "cas-bridge.xethub.hf.co",
    }
)
_DNS_HOST = re.compile(
    r"(?=.{1,253}\Z)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+"
    r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\Z"
)
_PINNED_SOURCE_PATHS = frozenset(
    f"/{REPOSITORY}/resolve/{PINNED_COMMIT}/{quote(spec.path, safe='')}"
    for spec in A1_FILE_SPECS
)


class RedirectStopCode(StrEnum):
    SOURCE_MISMATCH = "redirect_source_mismatch"
    LIMIT_EXCEEDED = "redirect_limit_exceeded"
    NON_HTTPS = "redirect_target_not_https"
    HOST_MISSING = "redirect_target_host_missing"
    HOST_INVALID = "redirect_target_host_invalid"
    CREDENTIALS = "redirect_target_has_credentials"
    PORT = "redirect_target_port_not_allowed"
    FRAGMENT = "redirect_target_has_fragment"
    EXTERNAL_AUTHORIZATION = "redirect_external_authorization_present"
    HOST_TRANSITION = "redirect_host_transition_not_authorized"
    FINAL_HOST = "redirect_final_host_not_authorized"


class RedirectPolicyError(RuntimeError):
    """A redirect violates policy 1.1 without exposing its URL or hostname."""

    def __init__(self, code: RedirectStopCode) -> None:
        self.code = code
        super().__init__(code.value)


class RedirectDisposition(StrEnum):
    TRUSTED = "trusted_host"
    SIGNED_EXTERNAL = "signed_external_host"


@dataclass(frozen=True)
class RedirectDecision:
    disposition: RedirectDisposition
    redirect_count: int


class FastEmbedA1RedirectPolicy:
    """Authorize one bounded signed-content host without trusting its bytes."""

    def __init__(self) -> None:
        self.redirect_count = 0
        self.external_host: str | None = None

    def validate_redirect(
        self,
        source_url: str,
        target_url: str,
        *,
        authorization_present: bool = False,
    ) -> RedirectDecision:
        self.redirect_count += 1
        if self.redirect_count > MAX_REDIRECTS:
            raise RedirectPolicyError(RedirectStopCode.LIMIT_EXCEEDED)
        source_host = self._validate_url(source_url)
        if self.redirect_count == 1 and not self._is_exact_pinned_source(source_url):
            raise RedirectPolicyError(RedirectStopCode.SOURCE_MISMATCH)
        if self.redirect_count > 1 and not self._is_authorized_host(source_host):
            raise RedirectPolicyError(RedirectStopCode.SOURCE_MISMATCH)

        target_host = self._validate_url(target_url)
        if target_host in _TRUSTED_HOSTS:
            return RedirectDecision(RedirectDisposition.TRUSTED, self.redirect_count)
        if authorization_present:
            raise RedirectPolicyError(RedirectStopCode.EXTERNAL_AUTHORIZATION)
        if self.external_host is None and source_host in _TRUSTED_HOSTS:
            self.external_host = target_host
        elif target_host != self.external_host:
            raise RedirectPolicyError(RedirectStopCode.HOST_TRANSITION)
        return RedirectDecision(
            RedirectDisposition.SIGNED_EXTERNAL, self.redirect_count
        )

    def validate_final_url(self, url: str) -> RedirectDisposition:
        host = self._validate_url(url)
        if host in _TRUSTED_HOSTS:
            return RedirectDisposition.TRUSTED
        if self.external_host is not None and host == self.external_host:
            return RedirectDisposition.SIGNED_EXTERNAL
        raise RedirectPolicyError(RedirectStopCode.FINAL_HOST)

    def _is_authorized_host(self, host: str) -> bool:
        return host in _TRUSTED_HOSTS or host == self.external_host

    @staticmethod
    def _is_exact_pinned_source(url: str) -> bool:
        try:
            parsed = urlsplit(url)
            return (
                parsed.scheme == "https"
                and parsed.hostname == "huggingface.co"
                and parsed.port in (None, 443)
                and parsed.username is None
                and parsed.password is None
                and not parsed.fragment
                and parsed.path in _PINNED_SOURCE_PATHS
                and parsed.query == "download=true"
            )
        except ValueError:
            return False

    @staticmethod
    def _validate_url(url: str) -> str:
        parsed = urlsplit(url)
        if parsed.scheme != "https":
            raise RedirectPolicyError(RedirectStopCode.NON_HTTPS)
        if parsed.username is not None or parsed.password is not None:
            raise RedirectPolicyError(RedirectStopCode.CREDENTIALS)
        if parsed.fragment:
            raise RedirectPolicyError(RedirectStopCode.FRAGMENT)
        try:
            port = parsed.port
        except ValueError as error:
            raise RedirectPolicyError(RedirectStopCode.PORT) from error
        if port not in (None, 443):
            raise RedirectPolicyError(RedirectStopCode.PORT)
        host = parsed.hostname
        if host is None:
            raise RedirectPolicyError(RedirectStopCode.HOST_MISSING)
        try:
            ipaddress.ip_address(host)
        except ValueError:
            pass
        else:
            raise RedirectPolicyError(RedirectStopCode.HOST_INVALID)
        if _DNS_HOST.fullmatch(host) is None:
            raise RedirectPolicyError(RedirectStopCode.HOST_INVALID)
        return host


class RestrictedA1RedirectHandler(HTTPRedirectHandler):
    """urllib adapter for policy 1.1; it performs no request by itself."""

    def __init__(self, policy: FastEmbedA1RedirectPolicy | None = None) -> None:
        super().__init__()
        self.policy = policy or FastEmbedA1RedirectPolicy()

    def redirect_request(
        self, req: Request, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> Request | None:
        self.policy.validate_redirect(
            req.full_url,
            newurl,
            authorization_present=req.has_header("Authorization"),
        )
        return super().redirect_request(req, fp, code, msg, headers, newurl)
