"""Offline tests for the approval-gated FastEmbed R1 metadata runner."""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import UTC, datetime, timedelta
from email.message import Message
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request

import pytest
from pydantic import ValidationError

import kri.model_acquisition as acquisition
from kri.model_acquisition import (
    APPROVAL_ID,
    APPROVAL_PATH,
    APPROVAL_SCOPE,
    EVIDENCE_PATH,
    FROZEN_FILE_SHA256,
    MANDATORY_PATHS,
    MAX_RESPONSE_BYTES,
    MODEL_API_URL,
    PERMITTED_PATHS,
    PLAN_ID,
    PLAN_SHA256,
    R1_ID,
    REPOSITORY,
    TREE_API_PREFIX,
    FastEmbedR1Approval,
    FastEmbedR1Envelope,
    FastEmbedR1Error,
    FastEmbedR1Evidence,
    FastEmbedR1EvidenceStore,
    FastEmbedR1Runner,
    HuggingFaceR1MetadataBackend,
    R1Execution,
    R1PathMetadata,
    R1Status,
)

NOW = datetime(2026, 11, 25, 12, 0, tzinfo=UTC)
COMMIT = "a" * 40
ROOT = Path(__file__).resolve().parents[1]


def approval() -> FastEmbedR1Approval:
    return FastEmbedR1Approval(
        approval_id=APPROVAL_ID,
        r1_id=R1_ID,
        plan_id=PLAN_ID,
        plan_sha256=PLAN_SHA256,
        gate="R1",
        repository=REPOSITORY,
        approver="offline-test",
        approved_at=NOW,
        scope=APPROVAL_SCOPE,
    )


def save_approval(root: Path, value: FastEmbedR1Approval | None = None) -> Path:
    path = root / APPROVAL_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text((value or approval()).model_dump_json(indent=2) + "\n")
    return path


def present_paths() -> tuple[R1PathMetadata, ...]:
    return tuple(
        R1PathMetadata(
            path=path,
            present=True,
            size=index + 1,
            upstream_identifier="b" * 40,
        )
        for index, path in enumerate(PERMITTED_PATHS)
    )


def execution(*, stop_reasons: tuple[str, ...] = ()) -> R1Execution:
    return R1Execution(
        started_at=NOW,
        ended_at=NOW + timedelta(seconds=1),
        revision_resolution_count=1,
        tree_listing_count=1,
        commit=COMMIT,
        tree_entry_count=10,
        external_data_candidate_count=0,
        paths=present_paths(),
        stop_reasons=stop_reasons,
    )


class Backend:
    def __init__(self, value: R1Execution | None = None) -> None:
        self.value = value or execution()
        self.calls = 0

    def execute(self) -> R1Execution:
        self.calls += 1
        return self.value


@pytest.fixture
def project(tmp_path: Path) -> Path:
    for relative in map(Path, FROZEN_FILE_SHA256):
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / relative, target)
    return tmp_path


class Response:
    def __init__(
        self,
        url: str,
        payload: object = None,
        *,
        status: int = 200,
        content_type: str = "application/json",
        headers: dict[str, str] | None = None,
        raw: bytes | None = None,
        final_url: str | None = None,
    ) -> None:
        self.url = final_url or url
        self.status = status
        self.content = raw if raw is not None else json.dumps(payload).encode()
        self.headers = {
            "Content-Type": content_type,
            "Content-Length": str(len(self.content)),
            **(headers or {}),
        }

    def __enter__(self) -> Response:
        return self

    def __exit__(self, *args: object) -> None:
        del args

    def geturl(self) -> str:
        return self.url

    def read(self, limit: int) -> bytes:
        return self.content[:limit]


class Opener:
    def __init__(self, responses: list[object]) -> None:
        self.responses = responses
        self.requests: list[tuple[Request, float]] = []

    def __call__(self, request: Request, timeout: float) -> Any:
        self.requests.append((request, timeout))
        value = self.responses.pop(0)
        if isinstance(value, BaseException):
            raise value
        return value


def tree(*, missing: str | None = None, external: bool = False) -> list[object]:
    result: list[object] = [{"path": "README.md", "size": 5, "oid": "c" * 40}]
    for index, path in enumerate(PERMITTED_PATHS):
        if path == missing:
            continue
        item: dict[str, object] = {
            "path": path,
            "size": 100 + index,
            "oid": "d" * 40,
        }
        if path == "model.onnx":
            item["lfs"] = {"oid": f"sha256:{'e' * 64}", "size": 100}
        result.append(item)
    if external:
        result.append({"path": "model.onnx_data", "size": 2, "oid": "f" * 40})
    return result


def backend_for(
    model_payload: object = None,
    tree_payload: object = None,
    *,
    clock: Any = None,
) -> tuple[HuggingFaceR1MetadataBackend, Opener]:
    model_payload = {"sha": COMMIT} if model_payload is None else model_payload
    tree_payload = tree() if tree_payload is None else tree_payload
    tree_url = f"{TREE_API_PREFIX}{COMMIT}?recursive=true&expand=true"
    opener = Opener(
        [Response(MODEL_API_URL, model_payload), Response(tree_url, tree_payload)]
    )
    return (
        HuggingFaceR1MetadataBackend(opener=opener, clock=clock or (lambda: NOW)),
        opener,
    )


def test_live_adapter_makes_only_exact_metadata_requests_and_filters_paths() -> None:
    backend, opener = backend_for()
    result = backend.execute()

    assert result.passed()
    assert result.commit == COMMIT
    assert result.tree_entry_count == 7
    assert tuple(item.path for item in result.paths) == PERMITTED_PATHS
    assert result.paths[0].lfs_sha256 == "e" * 64
    assert [request.full_url for request, _ in opener.requests] == [
        MODEL_API_URL,
        f"{TREE_API_PREFIX}{COMMIT}?recursive=true&expand=true",
    ]
    assert all(request.method == "GET" for request, _ in opener.requests)
    assert all(
        request.get_header("Authorization") is None for request, _ in opener.requests
    )


def test_runner_persists_create_only_digest_evidence(project: Path) -> None:
    path = save_approval(project)
    backend = Backend()
    envelope = FastEmbedR1Runner(
        project, backend, default_cache_path=project / "default-cache"
    ).run(path)

    assert backend.calls == 1
    assert envelope.evidence.status is R1Status.PASSED
    assert (
        envelope.evidence.approval_sha256
        == hashlib.sha256(path.read_bytes()).hexdigest()
    )
    assert (project / EVIDENCE_PATH).exists()
    assert FastEmbedR1EvidenceStore(project / EVIDENCE_PATH).load() == envelope
    with pytest.raises(FastEmbedR1Error, match="already exists"):
        FastEmbedR1Runner(
            project, backend, default_cache_path=project / "default-cache"
        ).run(path)


def test_runner_persists_stopped_backend_evidence(project: Path) -> None:
    path = save_approval(project)
    stopped = execution(stop_reasons=("metadata request transport failed",))
    envelope = FastEmbedR1Runner(
        project, Backend(stopped), default_cache_path=project / "default-cache"
    ).run(path)
    assert envelope.evidence.status is R1Status.STOPPED
    assert envelope.evidence.execution.stop_reasons == stopped.stop_reasons


@pytest.mark.parametrize(
    ("model_payload", "tree_payload", "reason"),
    [
        ([], tree(), "JSON object"),
        ({}, tree(), "immutable commit"),
        ({"sha": "bad"}, tree(), "immutable commit"),
        ({"sha": COMMIT}, {}, "JSON array"),
        ({"sha": COMMIT}, [None], "JSON object"),
        ({"sha": COMMIT}, [{}], "lacks a path"),
        ({"sha": COMMIT}, tree(missing="model.onnx"), "mandatory"),
        ({"sha": COMMIT}, tree(external=True), "external-data"),
    ],
)
def test_live_adapter_stops_on_invalid_metadata(
    model_payload: object, tree_payload: object, reason: str
) -> None:
    backend, _ = backend_for(model_payload, tree_payload)
    result = backend.execute()
    assert not result.passed()
    assert reason in result.stop_reasons[0]


def test_live_adapter_rejects_tree_over_bound(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(acquisition, "MAX_TREE_ENTRIES", 2)
    backend, _ = backend_for()
    result = backend.execute()
    assert result.stop_reasons == ("tree metadata exceeds entry limit",)


@pytest.mark.parametrize(
    ("entry", "reason"),
    [
        ({"path": "model.onnx", "size": -1, "oid": "a" * 40}, "permitted path"),
        ({"path": "model.onnx", "size": True, "oid": "a" * 40}, "permitted path"),
        ({"path": "model.onnx", "size": 1}, "permitted path"),
        (
            {"path": "model.onnx", "size": 1, "oid": "token=secret"},
            "metadata operation failed",
        ),
    ],
)
def test_live_adapter_rejects_invalid_permitted_file_metadata(
    entry: object, reason: str
) -> None:
    values = tree(missing="model.onnx")
    values.append(entry)
    backend, _ = backend_for(tree_payload=values)
    assert reason in backend.execute().stop_reasons[0]


def test_live_adapter_rejects_duplicate_permitted_path() -> None:
    values = tree()
    values.append({"path": "model.onnx", "size": 1, "oid": "a" * 40})
    backend, _ = backend_for(tree_payload=values)
    assert "duplicates" in backend.execute().stop_reasons[0]


@pytest.mark.parametrize(
    ("response", "reason"),
    [
        (
            Response(MODEL_API_URL, {}, final_url="https://example.invalid"),
            "redirected",
        ),
        (Response(MODEL_API_URL, {}, status=500), "non-200"),
        (Response(MODEL_API_URL, {}, content_type="text/plain"), "not JSON"),
        (
            Response(MODEL_API_URL, {}, headers={"Link": "<next>; rel=next"}),
            "pagination",
        ),
        (
            Response(MODEL_API_URL, {}, headers={"Content-Length": "bad"}),
            "invalid size",
        ),
        (
            Response(
                MODEL_API_URL,
                {},
                headers={"Content-Length": str(MAX_RESPONSE_BYTES + 1)},
            ),
            "invalid size",
        ),
        (Response(MODEL_API_URL, raw=b"{"), "invalid JSON"),
    ],
)
def test_metadata_response_boundaries(response: Response, reason: str) -> None:
    backend = HuggingFaceR1MetadataBackend(opener=Opener([response]), clock=lambda: NOW)
    assert reason in backend.execute().stop_reasons[0]


def test_metadata_response_body_limit_and_transport_failures() -> None:
    oversized = Response(MODEL_API_URL, raw=b"x" * (MAX_RESPONSE_BYTES + 1))
    oversized.headers.pop("Content-Length")
    backend = HuggingFaceR1MetadataBackend(
        opener=Opener([oversized]), clock=lambda: NOW
    )
    assert "exceeds size" in backend.execute().stop_reasons[0]

    for error in (
        HTTPError(MODEL_API_URL, 429, "token=secret", Message(), None),
        URLError("password=secret"),
        TimeoutError(),
        OSError("api_key=secret"),
    ):
        backend = HuggingFaceR1MetadataBackend(
            opener=Opener([error]), clock=lambda: NOW
        )
        reason = backend.execute().stop_reasons[0]
        assert "secret" not in reason
        assert "metadata request" in reason


def test_private_url_guard_and_default_no_redirect_handler() -> None:
    backend = HuggingFaceR1MetadataBackend(clock=lambda: NOW)
    with pytest.raises(FastEmbedR1Error, match="allowlist"):
        backend._request_json("https://example.invalid/model.onnx")
    handler = acquisition._NoRedirect()
    handler.redirect_request("x")


def test_default_no_redirect_opener_wrapper(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    class BuiltOpener:
        def open(self, request: Request, *, timeout: float) -> str:
            captured.update(request=request, timeout=timeout)
            return "response"

    def build(handler: object) -> BuiltOpener:
        captured["handler"] = handler
        return BuiltOpener()

    monkeypatch.setattr(acquisition, "build_opener", build)
    request = Request(MODEL_API_URL)
    assert acquisition._open_no_redirect(request, 3) == "response"
    assert captured["handler"] is acquisition._NoRedirect
    assert captured["request"] is request
    assert captured["timeout"] == 3


@pytest.mark.parametrize(
    "update",
    [
        {"approval_id": "wrong"},
        {"r1_id": "wrong"},
        {"plan_id": "wrong"},
        {"plan_sha256": "0" * 64},
        {"repository": "other/repo"},
        {"scope": "expanded"},
        {"approved_at": NOW.replace(tzinfo=None)},
    ],
)
def test_approval_rejects_any_identity_or_scope_drift(
    update: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        FastEmbedR1Approval.model_validate({**approval().model_dump(), **update})


def test_path_execution_and_evidence_contract_failures() -> None:
    with pytest.raises(ValidationError, match="allowlist"):
        R1PathMetadata(path="README.md", present=False)
    with pytest.raises(ValidationError, match="lacks"):
        R1PathMetadata(path="model.onnx", present=True)
    with pytest.raises(ValidationError, match="identifier"):
        R1PathMetadata(
            path="model.onnx", present=True, size=1, upstream_identifier="token=secret"
        )
    with pytest.raises(ValidationError, match="absent"):
        R1PathMetadata(path="model.onnx", present=False, size=1)
    with pytest.raises(ValidationError, match="timezone"):
        execution().model_copy(
            update={"started_at": NOW.replace(tzinfo=None)}
        ).model_validate(
            {**execution().model_dump(), "started_at": NOW.replace(tzinfo=None)}
        )
    with pytest.raises(ValidationError, match="before"):
        R1Execution.model_validate(
            {**execution().model_dump(), "ended_at": NOW - timedelta(seconds=1)}
        )
    with pytest.raises(ValidationError, match="exactly once"):
        R1Execution.model_validate(
            {**execution().model_dump(), "paths": present_paths()[:-1]}
        )
    with pytest.raises(ValidationError, match="bounded"):
        R1Execution.model_validate(
            {**execution().model_dump(), "stop_reasons": ("token=secret",)}
        )
    evidence = FastEmbedR1Evidence(
        approval_sha256="a" * 64, status=R1Status.PASSED, execution=execution()
    )
    with pytest.raises(ValidationError, match="status"):
        FastEmbedR1Evidence(
            approval_sha256="a" * 64,
            status=R1Status.STOPPED,
            execution=execution(),
        )
    with pytest.raises(ValidationError, match="digest"):
        FastEmbedR1Envelope(evidence_sha256="0" * 64, evidence=evidence)


def test_execution_stops_for_incomplete_request_or_required_paths() -> None:
    base = execution()
    for update in (
        {"revision_resolution_count": 0},
        {"tree_listing_count": 0},
        {"commit": None},
        {"external_data_candidate_count": 1},
        {
            "paths": tuple(
                R1PathMetadata(path=item.path, present=False)
                if item.path in MANDATORY_PATHS
                else item
                for item in present_paths()
            )
        },
        {"stop_reasons": ("stopped",)},
    ):
        assert not R1Execution.model_validate({**base.model_dump(), **update}).passed()


def test_runner_rejects_approval_and_precondition_failures(project: Path) -> None:
    backend = Backend()
    missing = project / APPROVAL_PATH
    with pytest.raises(FastEmbedR1Error, match="invalid R1 approval"):
        FastEmbedR1Runner(project, backend, default_cache_path=project / "d").run(
            missing
        )

    path = save_approval(project)
    wrong = project / "wrong.json"
    shutil.copy2(path, wrong)
    with pytest.raises(FastEmbedR1Error, match="outside"):
        FastEmbedR1Runner(project, backend, default_cache_path=project / "d").run(wrong)

    path.write_text("{}")
    with pytest.raises(FastEmbedR1Error, match="invalid R1 approval"):
        FastEmbedR1Runner(project, backend, default_cache_path=project / "d").run(path)


def test_runner_rejects_symlinks_oversize_drift_and_cache(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = save_approval(project)
    outside = project / "outside.json"
    outside.write_bytes(path.read_bytes())
    path.unlink()
    path.symlink_to(outside)
    with pytest.raises(FastEmbedR1Error, match="symlink"):
        FastEmbedR1Runner(project, Backend(), default_cache_path=project / "d").run(
            path
        )
    path.unlink()
    path.write_bytes(b"x" * 10)
    monkeypatch.setattr(acquisition, "MAX_APPROVAL_BYTES", 5)
    with pytest.raises(FastEmbedR1Error, match="exceeds"):
        FastEmbedR1Runner(project, Backend(), default_cache_path=project / "d").run(
            path
        )
    monkeypatch.setattr(acquisition, "MAX_APPROVAL_BYTES", 32 * 1024)
    save_approval(project)

    frozen = project / next(iter(FROZEN_FILE_SHA256))
    frozen.write_text("drift")
    with pytest.raises(FastEmbedR1Error, match="changed"):
        FastEmbedR1Runner(project, Backend(), default_cache_path=project / "d").run(
            path
        )
    shutil.copy2(ROOT / next(iter(FROZEN_FILE_SHA256)), frozen)
    frozen.unlink()
    with pytest.raises(FastEmbedR1Error, match="could not read"):
        FastEmbedR1Runner(project, Backend(), default_cache_path=project / "d").run(
            path
        )


@pytest.mark.parametrize("cache_kind", ["staging", "final", "default"])
def test_runner_rejects_any_existing_cache(project: Path, cache_kind: str) -> None:
    path = save_approval(project)
    paths = {
        "staging": project / acquisition.STAGING_PATH,
        "final": project / acquisition.FINAL_CACHE_PATH,
        "default": project / "default-cache",
    }
    paths[cache_kind].mkdir(parents=True)
    with pytest.raises(FastEmbedR1Error, match="cache path"):
        FastEmbedR1Runner(
            project, Backend(), default_cache_path=project / "default-cache"
        ).run(path)


def test_runner_rejects_symlinked_roots_and_post_backend_drift(project: Path) -> None:
    path = save_approval(project)
    evidence_root = project / acquisition.R1_ROOT / "evidence"
    outside = project / "outside"
    outside.mkdir()
    evidence_root.symlink_to(outside, target_is_directory=True)
    with pytest.raises(FastEmbedR1Error, match="evidence roots"):
        FastEmbedR1Runner(project, Backend(), default_cache_path=project / "d").run(
            path
        )
    evidence_root.unlink()

    frozen = project / next(iter(FROZEN_FILE_SHA256))

    class DriftingBackend(Backend):
        def execute(self) -> R1Execution:
            frozen.write_text("drift")
            return super().execute()

    with pytest.raises(FastEmbedR1Error, match="changed"):
        FastEmbedR1Runner(
            project, DriftingBackend(), default_cache_path=project / "d"
        ).run(path)
    assert not (project / EVIDENCE_PATH).exists()


def test_runner_rejects_symlinked_approval_root(project: Path) -> None:
    owned_root = project / acquisition.R1_ROOT
    outside = project / "outside-acquisition"
    approval_path = outside / "approvals" / f"{R1_ID}.json"
    approval_path.parent.mkdir(parents=True)
    approval_path.write_text(approval().model_dump_json())
    owned_root.parent.mkdir(parents=True, exist_ok=True)
    owned_root.symlink_to(outside, target_is_directory=True)
    presented = project / APPROVAL_PATH
    with pytest.raises(FastEmbedR1Error, match="approval roots"):
        FastEmbedR1Runner(project, Backend(), default_cache_path=project / "d").run(
            presented
        )


def test_store_rejects_duplicate_missing_invalid_symlink_and_oversize(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    evidence = FastEmbedR1Evidence(
        approval_sha256="a" * 64, status=R1Status.PASSED, execution=execution()
    )
    path = tmp_path / "evidence.json"
    store = FastEmbedR1EvidenceStore(path)
    with pytest.raises(FastEmbedR1Error, match="does not exist"):
        store.load()
    store.save(evidence)
    with pytest.raises(FastEmbedR1Error, match="persist"):
        store.save(evidence)
    path.write_text("{}")
    with pytest.raises(FastEmbedR1Error, match="invalid"):
        store.load()
    path.unlink()
    outside = tmp_path / "outside.json"
    outside.write_text("{}")
    path.symlink_to(outside)
    with pytest.raises(FastEmbedR1Error, match="symlink"):
        store.load()
    path.unlink()
    monkeypatch.setattr(acquisition, "MAX_EVIDENCE_BYTES", 1)
    with pytest.raises(FastEmbedR1Error, match="exceeds"):
        store.save(evidence)


def test_store_rejects_oversized_existing_evidence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "evidence.json"
    path.write_text("{}")
    monkeypatch.setattr(acquisition, "MAX_EVIDENCE_BYTES", 1)
    with pytest.raises(FastEmbedR1Error, match="exceeds"):
        FastEmbedR1EvidenceStore(path).load()


def test_store_rejects_symlinked_parent(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    parent = tmp_path / "evidence"
    parent.symlink_to(outside, target_is_directory=True)
    evidence = FastEmbedR1Evidence(
        approval_sha256="a" * 64, status=R1Status.PASSED, execution=execution()
    )
    with pytest.raises(FastEmbedR1Error, match="root cannot be a symlink"):
        FastEmbedR1EvidenceStore(parent / "r1.json").save(evidence)


def test_lfs_metadata_branches_and_generic_safe_reason() -> None:
    base = tree(missing="model.onnx")
    base.append(
        {
            "path": "model.onnx",
            "size": 1,
            "oid": "a" * 40,
            "lfs": {"oid": 1},
        }
    )
    paths, _ = HuggingFaceR1MetadataBackend._path_metadata(base)
    assert paths[0].upstream_identifier == "a" * 40
    assert paths[0].lfs_sha256 is None

    base[-1] = {
        "path": "model.onnx",
        "size": 1,
        "oid": "a" * 40,
        "lfs": {"oid": "b" * 40},
    }
    paths, _ = HuggingFaceR1MetadataBackend._path_metadata(base)
    assert paths[0].upstream_identifier == "b" * 40
    assert paths[0].lfs_sha256 is None
    assert (
        HuggingFaceR1MetadataBackend._safe_reason(ValueError("token=secret"))
        == "metadata operation failed"
    )
