"""Offline regressions for M17 FastEmbed A1 redirect policy 1.1."""

from __future__ import annotations

import hashlib
import io
from email.message import Message
from pathlib import Path
from urllib.request import Request

import pytest

from kri.model_acquisition_a1 import PINNED_COMMIT, REPOSITORY
from kri.model_acquisition_redirect import (
    MAX_REDIRECTS,
    REDIRECT_POLICY_VERSION,
    FastEmbedA1RedirectPolicy,
    RedirectDisposition,
    RedirectPolicyError,
    RedirectStopCode,
    RestrictedA1RedirectHandler,
)

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (
    f"https://huggingface.co/{REPOSITORY}/resolve/{PINNED_COMMIT}/"
    "model.onnx?download=true"
)


def assert_stop(
    policy: FastEmbedA1RedirectPolicy,
    target: str,
    code: RedirectStopCode,
    *,
    source: str = SOURCE,
    authorization_present: bool = False,
) -> None:
    with pytest.raises(RedirectPolicyError) as captured:
        policy.validate_redirect(
            source, target, authorization_present=authorization_present
        )
    assert captured.value.code is code
    assert str(captured.value) == code.value
    assert target not in str(captured.value)


def test_policy_identity_and_historical_artifacts_are_immutable() -> None:
    assert REDIRECT_POLICY_VERSION == "1.1"
    identities = {
        "src/kri/model_acquisition_a1.py": (
            "3f336531733023b28102d2ec6ef6ab394d8e0921c019337057cc2d96d463bf9e"
        ),
        "scripts/run_m17_fastembed_a1.py": (
            "a65dc65ed882a24b9c21ba6b3022b4e5fcfd0f99fe1006c0a298cd24a510f896"
        ),
        (
            ".kri-state/model-acquisition/evidence/m17-fastembed-a1-20261126-v1.json"
        ): "8fa5eef22224c4eaf06caaa02e1a1e53f9843b5a1fe346dc847ce0be4e7243be",
    }
    for relative, expected in identities.items():
        assert hashlib.sha256((ROOT / relative).read_bytes()).hexdigest() == expected


def test_exact_pinned_source_can_select_one_external_signed_host() -> None:
    policy = FastEmbedA1RedirectPolicy()
    target = "https://objects.vendor.example/signed?token=not-retained"
    decision = policy.validate_redirect(SOURCE, target)
    assert decision.disposition is RedirectDisposition.SIGNED_EXTERNAL
    assert decision.redirect_count == 1
    assert policy.external_host == "objects.vendor.example"
    assert policy.validate_final_url(target) is RedirectDisposition.SIGNED_EXTERNAL

    second = "https://objects.vendor.example/next?signature=other"
    assert (
        policy.validate_redirect(target, second).disposition
        is RedirectDisposition.SIGNED_EXTERNAL
    )
    hub = "https://huggingface.co/final"
    assert (
        policy.validate_redirect(second, hub).disposition is RedirectDisposition.TRUSTED
    )
    assert policy.validate_final_url(hub) is RedirectDisposition.TRUSTED


def test_trusted_normalization_can_precede_external_selection() -> None:
    policy = FastEmbedA1RedirectPolicy()
    normalized = "https://cdn-lfs.huggingface.co/object"
    assert (
        policy.validate_redirect(SOURCE, normalized).disposition
        is RedirectDisposition.TRUSTED
    )
    external = "https://signed.storage.example/object"
    assert (
        policy.validate_redirect(normalized, external).disposition
        is RedirectDisposition.SIGNED_EXTERNAL
    )


def test_unknown_second_external_host_stops() -> None:
    policy = FastEmbedA1RedirectPolicy()
    first = "https://signed.storage.example/object"
    policy.validate_redirect(SOURCE, first)
    assert_stop(
        policy,
        "https://different.storage.example/object",
        RedirectStopCode.HOST_TRANSITION,
        source=first,
    )


def test_first_and_later_sources_must_be_authorized() -> None:
    assert_stop(
        FastEmbedA1RedirectPolicy(),
        "https://cdn-lfs.huggingface.co/object",
        RedirectStopCode.SOURCE_MISMATCH,
        source="https://huggingface.co/wrong?download=true",
    )
    policy = FastEmbedA1RedirectPolicy()
    trusted = "https://cdn-lfs.huggingface.co/object"
    policy.validate_redirect(SOURCE, trusted)
    assert_stop(
        policy,
        "https://huggingface.co/final",
        RedirectStopCode.SOURCE_MISMATCH,
        source="https://unselected.storage.example/object",
    )


def test_redirect_limit_remains_three() -> None:
    policy = FastEmbedA1RedirectPolicy()
    source = SOURCE
    for index in range(MAX_REDIRECTS):
        target = f"https://huggingface.co/redirect-{index}"
        policy.validate_redirect(source, target)
        source = target
    assert_stop(
        policy,
        "https://huggingface.co/fourth",
        RedirectStopCode.LIMIT_EXCEEDED,
        source=source,
    )


@pytest.mark.parametrize(
    ("target", "code"),
    [
        ("http://signed.storage.example/object", RedirectStopCode.NON_HTTPS),
        (
            "https://user:secret@signed.storage.example/object",
            RedirectStopCode.CREDENTIALS,
        ),
        (
            "https://signed.storage.example/object#fragment",
            RedirectStopCode.FRAGMENT,
        ),
        ("https://signed.storage.example:444/object", RedirectStopCode.PORT),
        ("https://signed.storage.example:bad/object", RedirectStopCode.PORT),
        ("https:///object", RedirectStopCode.HOST_MISSING),
        ("https://127.0.0.1/object", RedirectStopCode.HOST_INVALID),
        ("https://localhost/object", RedirectStopCode.HOST_INVALID),
        ("https://bad_host.example/object", RedirectStopCode.HOST_INVALID),
    ],
)
def test_structurally_unsafe_target_stops(target: str, code: RedirectStopCode) -> None:
    assert_stop(FastEmbedA1RedirectPolicy(), target, code)


def test_authorization_cannot_cross_external_boundary() -> None:
    assert_stop(
        FastEmbedA1RedirectPolicy(),
        "https://signed.storage.example/object",
        RedirectStopCode.EXTERNAL_AUTHORIZATION,
        authorization_present=True,
    )


def test_unselected_final_host_stops() -> None:
    policy = FastEmbedA1RedirectPolicy()
    with pytest.raises(RedirectPolicyError) as captured:
        policy.validate_final_url("https://signed.storage.example/object")
    assert captured.value.code is RedirectStopCode.FINAL_HOST


def test_exact_source_validation_is_fail_closed() -> None:
    assert FastEmbedA1RedirectPolicy._is_exact_pinned_source(SOURCE)
    assert not FastEmbedA1RedirectPolicy._is_exact_pinned_source(
        SOURCE.replace("download=true", "download=false")
    )
    assert not FastEmbedA1RedirectPolicy._is_exact_pinned_source(
        SOURCE.replace("huggingface.co", "huggingface.co:bad")
    )


def test_urllib_handler_applies_policy_without_network() -> None:
    policy = FastEmbedA1RedirectPolicy()
    handler = RestrictedA1RedirectHandler(policy)
    redirected = handler.redirect_request(
        Request(SOURCE),
        io.BytesIO(),
        302,
        "Found",
        Message(),
        "https://signed.storage.example/object",
    )
    assert redirected is not None
    assert policy.external_host == "signed.storage.example"
    default_handler = RestrictedA1RedirectHandler()
    assert isinstance(default_handler.policy, FastEmbedA1RedirectPolicy)

    authorized = Request(SOURCE, headers={"Authorization": "Bearer secret"})
    with pytest.raises(RedirectPolicyError) as captured:
        RestrictedA1RedirectHandler().redirect_request(
            authorized,
            io.BytesIO(),
            302,
            "Found",
            Message(),
            "https://signed.storage.example/object",
        )
    assert captured.value.code is RedirectStopCode.EXTERNAL_AUTHORIZATION
