"""Offline tests for the versioned M17 FastEmbed A1 V2 runner."""

from __future__ import annotations

import hashlib
import shutil
from datetime import UTC, datetime, timedelta
from email.message import Message
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request

import pytest
from pydantic import ValidationError

import kri.model_acquisition_a1 as v1
import kri.model_acquisition_a1_v2 as v2
from kri.model_acquisition import FINAL_CACHE_PATH, FastEmbedR1EvidenceStore
from kri.model_acquisition_a1 import (
    A1FileResult,
    A1FileSpec,
    A1FileStatus,
    IntegrityKind,
)
from kri.model_acquisition_redirect import (
    FastEmbedA1RedirectPolicy,
    RedirectPolicyError,
    RedirectStopCode,
    RestrictedA1RedirectHandler,
)

NOW = datetime(2026, 11, 26, 12, 0, tzinfo=UTC)
ROOT = Path(__file__).resolve().parents[1]


def approval() -> v2.FastEmbedA1V2Approval:
    return v2.FastEmbedA1V2Approval(
        approval_id=v2.A1_APPROVAL_ID,
        a1_id=v2.A1_ID,
        plan_id=v2.PLAN_ID,
        plan_sha256=v2.PLAN_SHA256,
        gate="A1_V2",
        repository=v1.REPOSITORY,
        commit=v1.PINNED_COMMIT,
        runner_sha256=v2.RUNNER_SHA256,
        redirect_policy_version="1.1",
        redirect_policy_sha256=v2.REDIRECT_POLICY_SHA256,
        r1_evidence_sha256=v1.R1_EVIDENCE_SHA256,
        r1_evidence_file_sha256=v1.R1_EVIDENCE_FILE_SHA256,
        v1_stop_evidence_sha256=v2.V1_EVIDENCE_SHA256,
        v1_stop_evidence_file_sha256=v2.V1_EVIDENCE_FILE_SHA256,
        file_count=len(v1.A1_FILE_SPECS),
        total_bytes=v1.MAX_A1_TOTAL_BYTES,
        approver="offline-test",
        approved_at=NOW,
        scope=v2.A1_SCOPE,
    )


def save_approval(root: Path, value: v2.FastEmbedA1V2Approval | None = None) -> Path:
    path = root / v2.A1_APPROVAL_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text((value or approval()).model_dump_json(indent=2) + "\n")
    return path


def completed(spec: A1FileSpec) -> A1FileResult:
    return A1FileResult(
        path=spec.path,
        expected_size=spec.size,
        integrity_kind=spec.integrity_kind,
        expected_upstream_identifier=spec.upstream_identifier,
        status=A1FileStatus.COMPLETED,
        bytes_written=spec.size,
        sha256=(
            spec.upstream_identifier
            if spec.integrity_kind is IntegrityKind.LFS_SHA256
            else "a" * 64
        ),
        git_blob_sha1=(
            spec.upstream_identifier
            if spec.integrity_kind is IntegrityKind.GIT_BLOB_SHA1
            else None
        ),
    )


def execution(*, reasons: tuple[str, ...] = ()) -> v2.A1V2Execution:
    return v2.A1V2Execution(
        started_at=NOW,
        ended_at=NOW + timedelta(seconds=1),
        staging_snapshot=v2.STAGING_SNAPSHOT_PATH.as_posix(),
        acquisition_count=1,
        file_request_count=len(v1.A1_FILE_SPECS),
        total_bytes_written=v1.MAX_A1_TOTAL_BYTES,
        files=tuple(completed(spec) for spec in v1.A1_FILE_SPECS),
        stop_reasons=reasons,
    )


class Backend:
    def __init__(self, root: Path, value: v2.A1V2Execution | None = None) -> None:
        self.root = root
        self.value = value or execution()

    def execute(self) -> v2.A1V2Execution:
        (self.root / v2.STAGING_SNAPSHOT_PATH).mkdir(parents=True)
        return self.value


@pytest.fixture
def project(tmp_path: Path) -> Path:
    for relative in map(Path, v2.FROZEN_INPUT_SHA256):
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / relative, target)
    snapshot = tmp_path / v2.V1_SNAPSHOT_PATH
    snapshot.mkdir(parents=True, exist_ok=True)
    return tmp_path


def test_runner_pass_and_stop_are_create_only(project: Path) -> None:
    path = save_approval(project)
    envelope = v2.FastEmbedA1V2Runner(
        project, Backend(project), default_cache_path=project / "default"
    ).run(path)
    assert envelope.evidence.status is v2.A1Status.PASSED
    assert envelope.evidence.execution.redirect_policy_version == "1.1"
    assert (
        v2.FastEmbedA1V2EvidenceStore(project / v2.A1_EVIDENCE_PATH).load() == envelope
    )
    with pytest.raises(v2.FastEmbedA1V2Error, match="paths absent"):
        v2.FastEmbedA1V2Runner(
            project, Backend(project), default_cache_path=project / "default"
        ).run(path)


def test_runner_persists_stop(project: Path) -> None:
    path = save_approval(project)
    stopped = execution(reasons=("A1 V2 redirect stopped: redirect_target_not_https",))
    envelope = v2.FastEmbedA1V2Runner(
        project, Backend(project, stopped), default_cache_path=project / "default"
    ).run(path)
    assert envelope.evidence.status is v2.A1Status.STOPPED


@pytest.mark.parametrize(
    "update",
    [
        {"approval_id": "wrong"},
        {"a1_id": "wrong"},
        {"plan_id": "wrong"},
        {"plan_sha256": "0" * 64},
        {"repository": "wrong/repo"},
        {"commit": "0" * 40},
        {"runner_sha256": "0" * 64},
        {"redirect_policy_sha256": "0" * 64},
        {"r1_evidence_sha256": "0" * 64},
        {"r1_evidence_file_sha256": "0" * 64},
        {"v1_stop_evidence_sha256": "0" * 64},
        {"v1_stop_evidence_file_sha256": "0" * 64},
        {"file_count": 4},
        {"total_bytes": 1},
        {"scope": "expanded"},
        {"approved_at": NOW.replace(tzinfo=None)},
    ],
)
def test_approval_rejects_drift(update: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        v2.FastEmbedA1V2Approval.model_validate({**approval().model_dump(), **update})


def test_execution_and_evidence_contract_failures() -> None:
    base = execution()
    for update, reason in (
        ({"started_at": NOW.replace(tzinfo=None)}, "timezone"),
        ({"ended_at": NOW - timedelta(seconds=1)}, "before"),
        ({"staging_snapshot": "wrong"}, "staging"),
        ({"files": base.files[:-1]}, "five files"),
        ({"total_bytes_written": 0}, "total bytes"),
        ({"stop_reasons": ("token=secret",)}, "redacted"),
    ):
        with pytest.raises(ValidationError, match=reason):
            v2.A1V2Execution.model_validate({**base.model_dump(), **update})
    evidence = v2.FastEmbedA1V2Evidence(
        approval_sha256="a" * 64, status=v2.A1Status.PASSED, execution=base
    )
    with pytest.raises(ValidationError, match="status"):
        v2.FastEmbedA1V2Evidence(
            approval_sha256="a" * 64,
            status=v2.A1Status.STOPPED,
            execution=base,
        )
    with pytest.raises(ValidationError, match="digest"):
        v2.FastEmbedA1V2Envelope(evidence_sha256="0" * 64, evidence=evidence)


def small_manifest(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[tuple[A1FileSpec, ...], dict[str, bytes]]:
    content = {
        "model.onnx": b"model",
        "tokenizer.json": b"tokenizer",
        "tokenizer_config.json": b"tokenizer-config",
        "config.json": b"config",
        "special_tokens_map.json": b"special",
    }
    specs = []
    for path, value in content.items():
        kind = (
            IntegrityKind.LFS_SHA256
            if path == "model.onnx"
            else IntegrityKind.GIT_BLOB_SHA1
        )
        identifier = (
            hashlib.sha256(value).hexdigest()
            if kind is IntegrityKind.LFS_SHA256
            else hashlib.sha1(
                f"blob {len(value)}\0".encode() + value, usedforsecurity=False
            ).hexdigest()
        )
        specs.append(
            A1FileSpec(
                path=path,
                size=len(value),
                integrity_kind=kind,
                upstream_identifier=identifier,
            )
        )
    frozen = tuple(specs)
    monkeypatch.setattr(v2, "A1_FILE_SPECS", frozen)
    monkeypatch.setattr(v2, "MAX_A1_TOTAL_BYTES", sum(map(len, content.values())))
    monkeypatch.setattr(v1, "A1_FILE_SPECS", frozen)
    monkeypatch.setattr(v1, "MAX_A1_TOTAL_BYTES", sum(map(len, content.values())))
    return frozen, content


class Response:
    def __init__(
        self,
        url: str,
        content: object,
        *,
        status: int = 200,
        content_length: str | None = None,
    ) -> None:
        self.url = url
        self.content = content
        self.status = status
        length = len(content) if isinstance(content, bytes) else 1
        self.headers = {"Content-Length": content_length or str(length)}
        self.offset = 0

    def __enter__(self) -> Response:
        return self

    def __exit__(self, *args: object) -> None:
        del args

    def geturl(self) -> str:
        return self.url

    def read(self, size: int) -> object:
        if not isinstance(self.content, bytes):
            return self.content
        value = self.content[self.offset : self.offset + size]
        self.offset += len(value)
        return value


class Opener:
    def __init__(self, responses: list[object]) -> None:
        self.responses = responses
        self.requests: list[Request] = []

    def __call__(
        self, request: Request, timeout: float
    ) -> tuple[Any, FastEmbedA1RedirectPolicy]:
        assert timeout == v1.DOWNLOAD_TIMEOUT_SECONDS
        self.requests.append(request)
        value = self.responses.pop(0)
        if isinstance(value, BaseException):
            raise value
        return value, FastEmbedA1RedirectPolicy()


def responses(content: dict[str, bytes]) -> list[object]:
    return [
        Response(
            f"https://huggingface.co/{v1.REPOSITORY}/resolve/"
            f"{v1.PINNED_COMMIT}/{path}?download=true",
            value,
        )
        for path, value in content.items()
    ]


def test_backend_passes_exact_small_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    specs, content = small_manifest(monkeypatch)
    opener = Opener(responses(content))
    result = v2.HuggingFaceA1V2Backend(
        tmp_path, opener=opener, clock=lambda: NOW
    ).execute()
    assert result.passed()
    assert len(opener.requests) == 5
    assert all(item.sha256 for item in result.files)
    for spec in specs:
        assert (
            tmp_path / v2.STAGING_SNAPSHOT_PATH / spec.path
        ).read_bytes() == content[spec.path]


@pytest.mark.parametrize(
    ("response", "reason"),
    [
        (Response("https://huggingface.co/x", b"model", status=500), "non-200"),
        (
            Response("https://huggingface.co/x", b"model", content_length="bad"),
            "content length",
        ),
        (
            Response("https://huggingface.co/x", "not-bytes", content_length="5"),
            "non-byte",
        ),
    ],
)
def test_backend_response_stops(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    response: Response,
    reason: str,
) -> None:
    small_manifest(monkeypatch)
    result = v2.HuggingFaceA1V2Backend(
        tmp_path, opener=Opener([response]), clock=lambda: NOW
    ).execute()
    assert reason in result.stop_reasons[0]


def test_backend_short_long_and_integrity_stops(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, content = small_manifest(monkeypatch)
    url = f"https://huggingface.co/{v1.REPOSITORY}/resolve/{v1.PINNED_COMMIT}/model.onnx?download=true"
    for name, value, reason in (
        ("short", b"mode", "shorter"),
        ("long", b"modelx", "exceeds"),
        ("wrong", b"wrong", "SHA-256"),
    ):
        response = Response(url, value)
        response.headers.pop("Content-Length")
        result = v2.HuggingFaceA1V2Backend(
            tmp_path / name, opener=Opener([response]), clock=lambda: NOW
        ).execute()
        assert reason in result.stop_reasons[0]

    items = responses(content)
    items[1] = Response(
        f"https://huggingface.co/{v1.REPOSITORY}/resolve/{v1.PINNED_COMMIT}/tokenizer.json?download=true",
        b"x" * len(content["tokenizer.json"]),
    )
    result = v2.HuggingFaceA1V2Backend(
        tmp_path / "git", opener=Opener(items), clock=lambda: NOW
    ).execute()
    assert "Git blob" in result.stop_reasons[0]


def test_backend_redirect_transport_http_and_existing_snapshot_stops(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    small_manifest(monkeypatch)
    errors: list[tuple[BaseException, str]] = [
        (RedirectPolicyError(RedirectStopCode.NON_HTTPS), "redirect_target_not_https"),
        (URLError("secret"), "transport or storage"),
        (TimeoutError(), "transport or storage"),
        (OSError("secret"), "transport or storage"),
        (HTTPError("https://x", 403, "x", Message(), None), "HTTP status 403"),
    ]
    for index, (error, reason) in enumerate(errors):
        result = v2.HuggingFaceA1V2Backend(
            tmp_path / str(index), opener=Opener([error]), clock=lambda: NOW
        ).execute()
        assert reason in result.stop_reasons[0]
    snapshot = tmp_path / "existing" / v2.STAGING_SNAPSHOT_PATH
    snapshot.mkdir(parents=True)
    result = v2.HuggingFaceA1V2Backend(
        tmp_path / "existing", opener=Opener([]), clock=lambda: NOW
    ).execute()
    assert "storage failed" in result.stop_reasons[0]


def test_store_boundaries(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    evidence = v2.FastEmbedA1V2Evidence(
        approval_sha256="a" * 64,
        status=v2.A1Status.PASSED,
        execution=execution(),
    )
    path = tmp_path / "evidence.json"
    store = v2.FastEmbedA1V2EvidenceStore(path)
    with pytest.raises(v2.FastEmbedA1V2Error, match="does not exist"):
        store.load()
    store.save(evidence)
    with pytest.raises(v2.FastEmbedA1V2Error, match="persist"):
        store.save(evidence)
    path.write_text("{}")
    with pytest.raises(v2.FastEmbedA1V2Error, match="invalid"):
        store.load()
    path.unlink()
    outside = tmp_path / "outside"
    outside.write_text("{}")
    path.symlink_to(outside)
    with pytest.raises(v2.FastEmbedA1V2Error, match="symlink"):
        store.load()
    path.unlink()
    monkeypatch.setattr(v2, "MAX_EVIDENCE_BYTES", 1)
    with pytest.raises(v2.FastEmbedA1V2Error, match="size"):
        store.save(evidence)
    path.write_text("{}")
    with pytest.raises(v2.FastEmbedA1V2Error, match="size"):
        store.load()


def test_store_rejects_symlinked_parent(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    parent = tmp_path / "evidence"
    parent.symlink_to(outside, target_is_directory=True)
    evidence = v2.FastEmbedA1V2Evidence(
        approval_sha256="a" * 64,
        status=v2.A1Status.PASSED,
        execution=execution(),
    )
    with pytest.raises(v2.FastEmbedA1V2Error, match="root cannot be a symlink"):
        v2.FastEmbedA1V2EvidenceStore(parent / "v2.json").save(evidence)


def test_runner_rejects_approval_frozen_v1_and_outputs(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runner = v2.FastEmbedA1V2Runner(
        project, Backend(project), default_cache_path=project / "default"
    )
    path = project / v2.A1_APPROVAL_PATH
    with pytest.raises(v2.FastEmbedA1V2Error, match="invalid"):
        runner.run(path)
    path = save_approval(project)
    wrong = project / "wrong.json"
    shutil.copy2(path, wrong)
    with pytest.raises(v2.FastEmbedA1V2Error, match="outside"):
        runner.run(wrong)
    frozen = project / v2.PLAN_PATH
    frozen.write_text("drift")
    with pytest.raises(v2.FastEmbedA1V2Error, match="changed"):
        runner.run(path)
    shutil.copy2(ROOT / v2.PLAN_PATH, frozen)
    (project / v2.V1_SNAPSHOT_PATH / "unexpected").write_text("x")
    with pytest.raises(v2.FastEmbedA1V2Error, match="no longer empty"):
        runner.run(path)
    (project / v2.V1_SNAPSHOT_PATH / "unexpected").unlink()
    (project / v2.STAGING_PATH).mkdir()
    with pytest.raises(v2.FastEmbedA1V2Error, match="paths absent"):
        runner.run(path)


def test_runner_rejects_approval_symlink_size_and_missing_frozen_input(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = save_approval(project)
    outside = project / "outside-approval"
    path.rename(outside)
    path.symlink_to(outside)
    runner = v2.FastEmbedA1V2Runner(
        project, Backend(project), default_cache_path=project / "default"
    )
    with pytest.raises(v2.FastEmbedA1V2Error, match="cannot be a symlink"):
        runner.run(path)
    path.unlink()
    shutil.copy2(outside, path)
    monkeypatch.setattr(v2, "MAX_APPROVAL_BYTES", 1)
    with pytest.raises(v2.FastEmbedA1V2Error, match="size limit"):
        runner.run(path)
    monkeypatch.setattr(v2, "MAX_APPROVAL_BYTES", 32 * 1024)
    frozen = project / v2.PLAN_PATH
    frozen.unlink()
    with pytest.raises(v2.FastEmbedA1V2Error, match="could not read"):
        runner.run(path)


def test_runner_rejects_invalid_r1_and_v1_snapshot(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = save_approval(project)
    original = FastEmbedR1EvidenceStore(project / v2.R1_EVIDENCE_PATH).load()
    invalid = original.model_copy(update={"evidence_sha256": "0" * 64})
    monkeypatch.setattr(FastEmbedR1EvidenceStore, "load", lambda _self: invalid)
    runner = v2.FastEmbedA1V2Runner(
        project, Backend(project), default_cache_path=project / "default"
    )
    with pytest.raises(v2.FastEmbedA1V2Error, match="does not authorize"):
        runner.run(path)
    monkeypatch.setattr(FastEmbedR1EvidenceStore, "load", lambda _self: original)
    snapshot = project / v2.V1_SNAPSHOT_PATH
    snapshot.rmdir()
    with pytest.raises(v2.FastEmbedA1V2Error, match="identity changed"):
        runner.run(path)


def test_runner_rejects_unreadable_v1_snapshot(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = save_approval(project)
    snapshot = project / v2.V1_SNAPSHOT_PATH
    original = Path.iterdir

    def broken(value: Path) -> Any:
        if value == snapshot:
            raise OSError("secret")
        return original(value)

    monkeypatch.setattr(Path, "iterdir", broken)
    with pytest.raises(v2.FastEmbedA1V2Error, match="cannot be read"):
        v2.FastEmbedA1V2Runner(
            project, Backend(project), default_cache_path=project / "default"
        ).run(path)


@pytest.mark.parametrize("condition", ["final", "default", "staging", "missing"])
def test_runner_rejects_postcondition_drift(project: Path, condition: str) -> None:
    path = save_approval(project)

    class PostBackend:
        def execute(self) -> v2.A1V2Execution:
            if condition == "final":
                (project / FINAL_CACHE_PATH).mkdir(parents=True)
            elif condition == "default":
                (project / "default").mkdir()
            elif condition == "staging":
                outside = project / "outside"
                outside.mkdir()
                (project / v2.STAGING_PATH).parent.mkdir(parents=True, exist_ok=True)
                (project / v2.STAGING_PATH).symlink_to(
                    outside, target_is_directory=True
                )
            return execution()

    expected = {
        "final": "admitted/default",
        "default": "admitted/default",
        "staging": "staging root",
        "missing": "lacks its exact snapshot",
    }[condition]
    with pytest.raises(v2.FastEmbedA1V2Error, match=expected):
        v2.FastEmbedA1V2Runner(
            project, PostBackend(), default_cache_path=project / "default"
        ).run(path)


def test_backend_snapshot_symlink_guard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    small_manifest(monkeypatch)
    expected = (tmp_path / v2.STAGING_SNAPSHOT_PATH).resolve()
    original = Path.is_symlink

    def reports(value: Path) -> bool:
        return value.resolve() == expected or original(value)

    monkeypatch.setattr(Path, "is_symlink", reports)
    result = v2.HuggingFaceA1V2Backend(
        tmp_path, opener=Opener([]), clock=lambda: NOW
    ).execute()
    assert result.stop_reasons == ("A1 V2 snapshot cannot be a symlink",)


def test_default_opener_builds_policy_adapter(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    class Built:
        def open(self, request: Request, *, timeout: float) -> str:
            captured.update(request=request, timeout=timeout)
            return "response"

    def build(handler: object) -> Built:
        captured["handler"] = handler
        return Built()

    monkeypatch.setattr(v2, "build_opener", build)
    response, policy = v2._open_restricted_v2(Request("https://x.example"), 3)
    assert response == "response"
    assert isinstance(policy, FastEmbedA1RedirectPolicy)
    assert isinstance(captured["handler"], RestrictedA1RedirectHandler)


def test_safe_reason_generic_and_storage() -> None:
    assert v2.HuggingFaceA1V2Backend._safe_reason(ValueError("token=x")) == (
        "A1 V2 acquisition failed"
    )
    assert v2.HuggingFaceA1V2Backend._safe_reason(OSError("token=x")) == (
        "A1 V2 acquisition storage failed"
    )
