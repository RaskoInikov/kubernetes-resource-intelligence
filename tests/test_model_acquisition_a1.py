"""Offline tests for the approval-gated FastEmbed A1 acquisition runner."""

from __future__ import annotations

import hashlib
import io
import shutil
from datetime import UTC, datetime, timedelta
from email.message import Message
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request

import pytest
from pydantic import ValidationError

import kri.model_acquisition_a1 as a1
from kri.model_acquisition import (
    FINAL_CACHE_PATH,
    PLAN_ID,
    PLAN_SHA256,
    R1_ROOT,
    STAGING_PATH,
    FastEmbedR1EvidenceStore,
)
from kri.model_acquisition_a1 import (
    A1_APPROVAL_ID,
    A1_APPROVAL_PATH,
    A1_EVIDENCE_PATH,
    A1_FILE_SPECS,
    A1_ID,
    A1_RUNNER_SHA256,
    A1_SCOPE,
    FROZEN_A1_FILE_SHA256,
    MAX_A1_TOTAL_BYTES,
    PINNED_COMMIT,
    R1_EVIDENCE_FILE_SHA256,
    R1_EVIDENCE_SHA256,
    REPOSITORY,
    STAGING_SNAPSHOT_PATH,
    A1Execution,
    A1FileResult,
    A1FileSpec,
    A1FileStatus,
    A1Status,
    FastEmbedA1Approval,
    FastEmbedA1Envelope,
    FastEmbedA1Error,
    FastEmbedA1Evidence,
    FastEmbedA1EvidenceStore,
    FastEmbedA1Runner,
    HuggingFaceA1Backend,
    IntegrityKind,
)

NOW = datetime(2026, 11, 26, 10, 0, tzinfo=UTC)
ROOT = Path(__file__).resolve().parents[1]


def approval() -> FastEmbedA1Approval:
    return FastEmbedA1Approval(
        approval_id=A1_APPROVAL_ID,
        a1_id=A1_ID,
        plan_id=PLAN_ID,
        plan_sha256=PLAN_SHA256,
        gate="A1",
        repository=REPOSITORY,
        commit=PINNED_COMMIT,
        runner_sha256=A1_RUNNER_SHA256,
        r1_evidence_sha256=R1_EVIDENCE_SHA256,
        r1_evidence_file_sha256=R1_EVIDENCE_FILE_SHA256,
        file_count=len(A1_FILE_SPECS),
        total_bytes=MAX_A1_TOTAL_BYTES,
        approver="offline-test",
        approved_at=NOW,
        scope=A1_SCOPE,
    )


def save_approval(root: Path, value: FastEmbedA1Approval | None = None) -> Path:
    path = root / A1_APPROVAL_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text((value or approval()).model_dump_json(indent=2) + "\n")
    return path


def completed_result(spec: A1FileSpec) -> A1FileResult:
    sha256 = (
        spec.upstream_identifier
        if spec.integrity_kind is IntegrityKind.LFS_SHA256
        else "c" * 64
    )
    return A1FileResult(
        path=spec.path,
        expected_size=spec.size,
        integrity_kind=spec.integrity_kind,
        expected_upstream_identifier=spec.upstream_identifier,
        status=A1FileStatus.COMPLETED,
        bytes_written=spec.size,
        sha256=sha256,
        git_blob_sha1=(
            spec.upstream_identifier
            if spec.integrity_kind is IntegrityKind.GIT_BLOB_SHA1
            else None
        ),
    )


def execution(*, stop_reasons: tuple[str, ...] = ()) -> A1Execution:
    return A1Execution(
        started_at=NOW,
        ended_at=NOW + timedelta(seconds=1),
        staging_snapshot=STAGING_SNAPSHOT_PATH.as_posix(),
        acquisition_count=1,
        file_request_count=len(A1_FILE_SPECS),
        total_bytes_written=MAX_A1_TOTAL_BYTES,
        files=tuple(completed_result(spec) for spec in A1_FILE_SPECS),
        stop_reasons=stop_reasons,
    )


class Backend:
    def __init__(self, root: Path, value: A1Execution | None = None) -> None:
        self.root = root
        self.value = value or execution()
        self.calls = 0

    def execute(self) -> A1Execution:
        self.calls += 1
        (self.root / STAGING_SNAPSHOT_PATH).mkdir(parents=True, exist_ok=False)
        return self.value


@pytest.fixture
def project(tmp_path: Path) -> Path:
    for relative in map(Path, FROZEN_A1_FILE_SHA256):
        target = tmp_path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / relative, target)
    return tmp_path


def test_exact_manifest_and_preprocessor_is_optional() -> None:
    assert len(A1_FILE_SPECS) == 5
    assert sum(item.size for item in A1_FILE_SPECS) == 91_102_036
    assert "preprocessor_config.json" not in {item.path for item in A1_FILE_SPECS}
    source = (
        ROOT
        / ".venv/lib/python3.13/site-packages/fastembed/common/preprocessor_utils.py"
    ).read_text()
    tokenizer_section = source.split("def load_tokenizer", 1)[1].split(
        "def load_preprocessor", 1
    )[0]
    assert "preprocessor_config" not in tokenizer_section
    assert "tokenizer.json" in tokenizer_section
    assert "tokenizer_config.json" in tokenizer_section


def test_runner_persists_passing_create_only_manifest(project: Path) -> None:
    path = save_approval(project)
    backend = Backend(project)
    envelope = FastEmbedA1Runner(
        project, backend, default_cache_path=project / "default-cache"
    ).run(path)
    assert backend.calls == 1
    assert envelope.evidence.status is A1Status.PASSED
    assert (
        envelope.evidence.approval_sha256
        == hashlib.sha256(path.read_bytes()).hexdigest()
    )
    assert FastEmbedA1EvidenceStore(project / A1_EVIDENCE_PATH).load() == envelope
    with pytest.raises(FastEmbedA1Error, match="paths absent"):
        FastEmbedA1Runner(
            project, backend, default_cache_path=project / "default-cache"
        ).run(path)


def test_runner_persists_stopped_manifest(project: Path) -> None:
    path = save_approval(project)
    stopped = execution(stop_reasons=("A1 download transport or storage failed",))
    envelope = FastEmbedA1Runner(
        project, Backend(project, stopped), default_cache_path=project / "default-cache"
    ).run(path)
    assert envelope.evidence.status is A1Status.STOPPED


@pytest.mark.parametrize(
    "update",
    [
        {"approval_id": "wrong"},
        {"a1_id": "wrong"},
        {"plan_id": "wrong"},
        {"plan_sha256": "0" * 64},
        {"repository": "other/repo"},
        {"commit": "0" * 40},
        {"runner_sha256": "0" * 64},
        {"r1_evidence_sha256": "0" * 64},
        {"r1_evidence_file_sha256": "0" * 64},
        {"file_count": 4},
        {"total_bytes": 1},
        {"scope": "expanded"},
        {"approved_at": NOW.replace(tzinfo=None)},
    ],
)
def test_approval_rejects_identity_scope_or_time_drift(
    update: dict[str, object],
) -> None:
    with pytest.raises(ValidationError):
        FastEmbedA1Approval.model_validate({**approval().model_dump(), **update})


def test_file_result_contract_rejects_manifest_and_digest_drift() -> None:
    model = A1_FILE_SPECS[0]
    small = A1_FILE_SPECS[1]
    with pytest.raises(ValidationError, match="frozen manifest"):
        A1FileResult.model_validate(
            {**completed_result(model).model_dump(), "expected_size": model.size - 1}
        )
    with pytest.raises(ValidationError, match="byte bound"):
        A1FileResult.model_validate(
            {
                **completed_result(model).model_dump(),
                "status": "failed",
                "bytes_written": model.size + 1,
                "sha256": None,
            }
        )
    with pytest.raises(ValidationError, match="exact bytes"):
        A1FileResult.model_validate(
            {**completed_result(model).model_dump(), "sha256": None}
        )
    with pytest.raises(ValidationError, match="Git blob"):
        A1FileResult.model_validate(
            {**completed_result(small).model_dump(), "git_blob_sha1": "0" * 40}
        )
    with pytest.raises(ValidationError, match="LFS"):
        A1FileResult.model_validate(
            {**completed_result(model).model_dump(), "sha256": "0" * 64}
        )
    with pytest.raises(ValidationError, match="incomplete"):
        A1FileResult.model_validate(
            {**completed_result(model).model_dump(), "status": "failed"}
        )


def test_execution_and_evidence_contract_failures() -> None:
    base = execution()
    with pytest.raises(ValidationError, match="timezone"):
        A1Execution.model_validate(
            {**base.model_dump(), "started_at": NOW.replace(tzinfo=None)}
        )
    with pytest.raises(ValidationError, match="before"):
        A1Execution.model_validate(
            {**base.model_dump(), "ended_at": NOW - timedelta(seconds=1)}
        )
    with pytest.raises(ValidationError, match="staging"):
        A1Execution.model_validate({**base.model_dump(), "staging_snapshot": "other"})
    with pytest.raises(ValidationError, match="exactly once"):
        A1Execution.model_validate({**base.model_dump(), "files": base.files[:-1]})
    with pytest.raises(ValidationError, match="total bytes"):
        A1Execution.model_validate({**base.model_dump(), "total_bytes_written": 0})
    with pytest.raises(ValidationError, match="redacted"):
        A1Execution.model_validate(
            {**base.model_dump(), "stop_reasons": ("token=secret",)}
        )
    evidence = FastEmbedA1Evidence(
        approval_sha256="a" * 64, status=A1Status.PASSED, execution=base
    )
    with pytest.raises(ValidationError, match="status"):
        FastEmbedA1Evidence(
            approval_sha256="a" * 64, status=A1Status.STOPPED, execution=base
        )
    with pytest.raises(ValidationError, match="digest"):
        FastEmbedA1Envelope(evidence_sha256="0" * 64, evidence=evidence)


def test_execution_pass_requires_every_gate() -> None:
    base = execution()
    pending = a1.HuggingFaceA1Backend._pending(A1_FILE_SPECS[0])
    for update in (
        {"acquisition_count": 0},
        {"file_request_count": 4},
        {
            "total_bytes_written": MAX_A1_TOTAL_BYTES - A1_FILE_SPECS[0].size,
            "files": (pending, *base.files[1:]),
        },
        {"stop_reasons": ("stopped",)},
    ):
        assert not A1Execution.model_validate({**base.model_dump(), **update}).passed()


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
    specs: list[A1FileSpec] = []
    for path, value in content.items():
        if path == "model.onnx":
            kind = IntegrityKind.LFS_SHA256
            identifier = hashlib.sha256(value).hexdigest()
        else:
            kind = IntegrityKind.GIT_BLOB_SHA1
            identifier = hashlib.sha1(
                f"blob {len(value)}\0".encode() + value, usedforsecurity=False
            ).hexdigest()
        specs.append(
            A1FileSpec(
                path=path,
                size=len(value),
                integrity_kind=kind,
                upstream_identifier=identifier,
            )
        )
    frozen = tuple(specs)
    monkeypatch.setattr(a1, "A1_FILE_SPECS", frozen)
    monkeypatch.setattr(a1, "MAX_A1_TOTAL_BYTES", sum(map(len, content.values())))
    return frozen, content


class Response:
    def __init__(
        self,
        url: str,
        content: object,
        *,
        status: int = 200,
        final_url: str | None = None,
        content_length: str | None = None,
    ) -> None:
        self.url = final_url or url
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
        self.requests: list[tuple[Request, float]] = []

    def __call__(self, request: Request, timeout: float) -> Any:
        self.requests.append((request, timeout))
        value = self.responses.pop(0)
        if isinstance(value, BaseException):
            raise value
        return value


def responses_for(content: dict[str, bytes]) -> list[object]:
    return [
        Response(
            f"https://huggingface.co/{REPOSITORY}/resolve/{PINNED_COMMIT}/{path}?download=true",
            value,
        )
        for path, value in content.items()
    ]


def test_backend_streams_exact_small_manifest_offline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    specs, content = small_manifest(monkeypatch)
    opener = Opener(responses_for(content))
    result = HuggingFaceA1Backend(tmp_path, opener=opener, clock=lambda: NOW).execute()
    assert result.passed()
    assert result.file_request_count == 5
    assert all(item.sha256 for item in result.files)
    assert result.files[0].git_blob_sha1 is None
    assert all(item.git_blob_sha1 for item in result.files[1:])
    for spec in specs:
        assert (tmp_path / STAGING_SNAPSHOT_PATH / spec.path).read_bytes() == content[
            spec.path
        ]
    assert all(request.method == "GET" for request, _ in opener.requests)
    assert all(
        request.get_header("Authorization") is None for request, _ in opener.requests
    )


@pytest.mark.parametrize(
    ("response_factory", "reason"),
    [
        (lambda url, data: Response(url, data, status=500), "non-200"),
        (
            lambda url, data: Response(
                url, data, final_url="https://example.invalid/x"
            ),
            "outside the allowlist",
        ),
        (lambda url, data: Response(url, data, content_length="bad"), "content length"),
        (
            lambda url, data: Response(url, "not-bytes", content_length=str(len(data))),
            "non-byte",
        ),
    ],
)
def test_backend_stops_on_response_boundary(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    response_factory: Any,
    reason: str,
) -> None:
    _, content = small_manifest(monkeypatch)
    path, data = next(iter(content.items()))
    url = f"https://huggingface.co/{REPOSITORY}/resolve/{PINNED_COMMIT}/{path}?download=true"
    result = HuggingFaceA1Backend(
        tmp_path, opener=Opener([response_factory(url, data)]), clock=lambda: NOW
    ).execute()
    assert not result.passed()
    assert reason in result.stop_reasons[0]
    assert result.file_request_count == 1


def test_backend_stops_on_short_long_and_integrity_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, content = small_manifest(monkeypatch)
    first = next(iter(content.values()))
    url = f"https://huggingface.co/{REPOSITORY}/resolve/{PINNED_COMMIT}/model.onnx?download=true"
    short = Response(url, first[:-1], content_length=None)
    short.headers.pop("Content-Length")
    result = HuggingFaceA1Backend(
        tmp_path / "short", opener=Opener([short]), clock=lambda: NOW
    ).execute()
    assert "shorter" in result.stop_reasons[0]

    long = Response(url, first + b"x", content_length=None)
    long.headers.pop("Content-Length")
    result = HuggingFaceA1Backend(
        tmp_path / "long", opener=Opener([long]), clock=lambda: NOW
    ).execute()
    assert "exceeds" in result.stop_reasons[0]

    wrong = Response(url, b"wrong")
    result = HuggingFaceA1Backend(
        tmp_path / "wrong", opener=Opener([wrong]), clock=lambda: NOW
    ).execute()
    assert "SHA-256" in result.stop_reasons[0]


def test_backend_stops_on_small_git_identity_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, content = small_manifest(monkeypatch)
    responses = responses_for(content)
    tokenizer = content["tokenizer.json"]
    responses[1] = Response(
        f"https://huggingface.co/{REPOSITORY}/resolve/{PINNED_COMMIT}/tokenizer.json?download=true",
        b"x" * len(tokenizer),
    )
    result = HuggingFaceA1Backend(
        tmp_path, opener=Opener(responses), clock=lambda: NOW
    ).execute()
    assert "Git blob" in result.stop_reasons[0]
    assert result.file_request_count == 2


def test_snapshot_rescan_rejects_extra_size_digest_and_file_type(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    specs, content = small_manifest(monkeypatch)

    def make_snapshot(name: str) -> tuple[Path, list[A1FileResult]]:
        snapshot = tmp_path / name
        snapshot.mkdir()
        for spec in specs:
            (snapshot / spec.path).write_bytes(content[spec.path])
        return snapshot, [completed_result(spec) for spec in specs]

    snapshot, results = make_snapshot("extra")
    (snapshot / "extra").write_text("x")
    with pytest.raises(FastEmbedA1Error, match="missing or extra"):
        HuggingFaceA1Backend._validate_snapshot(snapshot, results)

    snapshot, results = make_snapshot("size")
    (snapshot / specs[0].path).write_bytes(b"x")
    with pytest.raises(FastEmbedA1Error, match="size changed"):
        HuggingFaceA1Backend._validate_snapshot(snapshot, results)

    snapshot, results = make_snapshot("digest")
    (snapshot / specs[0].path).write_bytes(b"wrong")
    with pytest.raises(FastEmbedA1Error, match="SHA-256 changed"):
        HuggingFaceA1Backend._validate_snapshot(snapshot, results)

    snapshot, results = make_snapshot("directory")
    target = snapshot / specs[0].path
    target.unlink()
    target.mkdir()
    with pytest.raises(FastEmbedA1Error, match="contained regular"):
        HuggingFaceA1Backend._validate_snapshot(snapshot, results)


def test_snapshot_rescan_rejects_symlink_escape_and_io_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    specs, content = small_manifest(monkeypatch)
    snapshot = tmp_path / "snapshot"
    snapshot.mkdir()
    for spec in specs:
        (snapshot / spec.path).write_bytes(content[spec.path])
    results = [completed_result(spec) for spec in specs]
    outside = tmp_path / "outside"
    outside.write_bytes(content[specs[0].path])
    target = snapshot / specs[0].path
    target.unlink()
    target.symlink_to(outside)
    with pytest.raises(FastEmbedA1Error, match="contained regular"):
        HuggingFaceA1Backend._validate_snapshot(snapshot, results)

    original_is_symlink = Path.is_symlink
    monkeypatch.setattr(
        Path,
        "is_symlink",
        lambda value: False if value == target else original_is_symlink(value),
    )
    with pytest.raises(FastEmbedA1Error, match="contained regular"):
        HuggingFaceA1Backend._validate_snapshot(snapshot, results)
    monkeypatch.setattr(Path, "is_symlink", original_is_symlink)

    original_iterdir = Path.iterdir

    def broken_iterdir(value: Path) -> Any:
        if value == snapshot:
            raise OSError("secret")
        return original_iterdir(value)

    monkeypatch.setattr(Path, "iterdir", broken_iterdir)
    with pytest.raises(FastEmbedA1Error, match="cannot be inspected"):
        HuggingFaceA1Backend._validate_snapshot(snapshot, results)
    monkeypatch.setattr(Path, "iterdir", original_iterdir)

    original_stat = Path.stat

    def broken_stat(value: Path, *, follow_symlinks: bool = True) -> Any:
        if value == target:
            raise OSError("secret")
        return original_stat(value, follow_symlinks=follow_symlinks)

    target.unlink()
    target.write_bytes(content[specs[0].path])
    monkeypatch.setattr(Path, "stat", broken_stat)
    with pytest.raises(FastEmbedA1Error, match="cannot be verified"):
        HuggingFaceA1Backend._validate_snapshot(snapshot, results)


def test_backend_stops_on_transport_and_existing_snapshot(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    small_manifest(monkeypatch)
    for error in (URLError("token=secret"), TimeoutError(), OSError("secret")):
        result = HuggingFaceA1Backend(
            tmp_path / type(error).__name__, opener=Opener([error]), clock=lambda: NOW
        ).execute()
        assert result.stop_reasons == ("A1 download transport or storage failed",)
    snapshot = tmp_path / "exists" / STAGING_SNAPSHOT_PATH
    snapshot.mkdir(parents=True)
    result = HuggingFaceA1Backend(
        tmp_path / "exists", opener=Opener([]), clock=lambda: NOW
    ).execute()
    assert "storage failed" in result.stop_reasons[0]
    assert result.file_request_count == 0


def test_backend_stops_on_http_error_and_snapshot_symlink_guard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    small_manifest(monkeypatch)
    error = HTTPError("https://huggingface.co/file", 403, "secret", Message(), None)
    result = HuggingFaceA1Backend(
        tmp_path / "http", opener=Opener([error]), clock=lambda: NOW
    ).execute()
    assert result.stop_reasons == ("A1 download returned HTTP status 403",)

    root = tmp_path / "symlink-guard"
    snapshot = (root / STAGING_SNAPSHOT_PATH).resolve()
    original = Path.is_symlink

    def reports_snapshot_symlink(value: Path) -> bool:
        return value.resolve() == snapshot or original(value)

    monkeypatch.setattr(Path, "is_symlink", reports_snapshot_symlink)
    result = HuggingFaceA1Backend(root, opener=Opener([]), clock=lambda: NOW).execute()
    assert result.stop_reasons == ("A1 snapshot cannot be a symlink",)
    assert result.file_request_count == 0


def test_redirect_and_default_opener_boundaries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    handler = a1._RestrictedRedirect()
    request = Request("https://huggingface.co/source")
    headers = Message()
    redirected = handler.redirect_request(
        request,
        io.BytesIO(),
        302,
        "Found",
        headers,
        "https://cas-bridge.xethub.hf.co/object",
    )
    assert redirected is not None
    for _ in range(2):
        handler.redirect_request(
            request,
            io.BytesIO(),
            302,
            "Found",
            headers,
            "https://huggingface.co/object",
        )
    with pytest.raises(FastEmbedA1Error, match="redirect"):
        handler.redirect_request(
            request,
            io.BytesIO(),
            302,
            "Found",
            headers,
            "https://huggingface.co/fourth",
        )
    with pytest.raises(FastEmbedA1Error, match="redirect"):
        a1._RestrictedRedirect().redirect_request(
            request,
            io.BytesIO(),
            302,
            "Found",
            headers,
            "http://example.invalid/object",
        )

    captured: dict[str, object] = {}

    class BuiltOpener:
        def open(self, value: Request, *, timeout: float) -> str:
            captured.update(request=value, timeout=timeout)
            return "response"

    def build(value: object) -> BuiltOpener:
        captured["handler"] = value
        return BuiltOpener()

    monkeypatch.setattr(a1, "build_opener", build)
    assert a1._open_restricted(request, 3) == "response"
    assert isinstance(captured["handler"], a1._RestrictedRedirect)


def test_runner_rejects_approval_frozen_and_path_failures(project: Path) -> None:
    runner = FastEmbedA1Runner(
        project, Backend(project), default_cache_path=project / "default-cache"
    )
    missing = project / A1_APPROVAL_PATH
    with pytest.raises(FastEmbedA1Error, match="invalid A1 approval"):
        runner.run(missing)
    path = save_approval(project)
    wrong = project / "wrong.json"
    shutil.copy2(path, wrong)
    with pytest.raises(FastEmbedA1Error, match="outside"):
        runner.run(wrong)
    frozen = project / next(iter(FROZEN_A1_FILE_SHA256))
    frozen.write_text("drift")
    with pytest.raises(FastEmbedA1Error, match="changed"):
        runner.run(path)
    frozen.unlink()
    with pytest.raises(FastEmbedA1Error, match="could not read"):
        runner.run(path)


def test_runner_rejects_approval_symlink_size_and_symlinked_roots(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = save_approval(project)
    outside = project / "outside-approval.json"
    path.rename(outside)
    path.symlink_to(outside)
    runner = FastEmbedA1Runner(
        project, Backend(project), default_cache_path=project / "default-cache"
    )
    with pytest.raises(FastEmbedA1Error, match="cannot be a symlink"):
        runner.run(path)
    path.unlink()
    shutil.copy2(outside, path)
    monkeypatch.setattr(a1, "MAX_A1_APPROVAL_BYTES", 1)
    with pytest.raises(FastEmbedA1Error, match="size limit"):
        runner.run(path)
    monkeypatch.setattr(a1, "MAX_A1_APPROVAL_BYTES", 32 * 1024)
    approvals = path.parent
    moved = project / "moved-approvals"
    approvals.rename(moved)
    approvals.symlink_to(moved, target_is_directory=True)
    with pytest.raises(FastEmbedA1Error, match="roots cannot be symlinks"):
        runner.run(path)


def test_runner_rejects_r1_identity_manifest_and_optional_status(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = save_approval(project)
    store = FastEmbedR1EvidenceStore(project / a1.R1_EVIDENCE_PATH)
    original = store.load()
    runner = FastEmbedA1Runner(
        project, Backend(project), default_cache_path=project / "default-cache"
    )

    monkeypatch.setattr(
        FastEmbedR1EvidenceStore,
        "load",
        lambda _self: original.model_copy(update={"evidence_sha256": "0" * 64}),
    )
    with pytest.raises(FastEmbedA1Error, match="does not authorize"):
        runner.run(path)

    execution_value = original.evidence.execution
    paths = list(execution_value.paths)
    assert paths[0].size is not None
    paths[0] = paths[0].model_copy(update={"size": paths[0].size + 1})
    changed_execution = execution_value.model_copy(update={"paths": tuple(paths)})
    changed_evidence = original.evidence.model_copy(
        update={"execution": changed_execution}
    )
    changed = original.model_copy(update={"evidence": changed_evidence})
    monkeypatch.setattr(FastEmbedR1EvidenceStore, "load", lambda _self: changed)
    with pytest.raises(FastEmbedA1Error, match="path metadata"):
        runner.run(path)

    paths = list(execution_value.paths)
    paths[-1] = paths[-1].model_copy(update={"present": True})
    changed_execution = execution_value.model_copy(update={"paths": tuple(paths)})
    changed_evidence = original.evidence.model_copy(
        update={"execution": changed_execution}
    )
    changed = original.model_copy(update={"evidence": changed_evidence})
    monkeypatch.setattr(FastEmbedR1EvidenceStore, "load", lambda _self: changed)
    with pytest.raises(FastEmbedA1Error, match="optional absence"):
        runner.run(path)


@pytest.mark.parametrize("kind", ["staging", "final", "default", "evidence"])
def test_runner_rejects_existing_output_or_cache(project: Path, kind: str) -> None:
    path = save_approval(project)
    paths = {
        "staging": project / STAGING_PATH,
        "final": project / FINAL_CACHE_PATH,
        "default": project / "default-cache",
        "evidence": project / A1_EVIDENCE_PATH,
    }
    target = paths[kind]
    target.parent.mkdir(parents=True, exist_ok=True)
    if kind == "evidence":
        target.write_text("{}")
    else:
        target.mkdir()
    with pytest.raises(FastEmbedA1Error, match="paths absent"):
        FastEmbedA1Runner(
            project, Backend(project), default_cache_path=project / "default-cache"
        ).run(path)


def test_runner_rejects_symlinked_contained_root(project: Path) -> None:
    path = save_approval(project)
    staging_parent = project / R1_ROOT / "staging"
    outside = project / "outside-staging"
    outside.mkdir()
    staging_parent.symlink_to(outside, target_is_directory=True)
    with pytest.raises(FastEmbedA1Error, match="contained roots"):
        FastEmbedA1Runner(
            project, Backend(project), default_cache_path=project / "default-cache"
        ).run(path)


@pytest.mark.parametrize(
    "postcondition", ["final", "default", "staging-symlink", "missing"]
)
def test_runner_rejects_backend_postcondition_drift(
    project: Path, postcondition: str
) -> None:
    path = save_approval(project)

    class PostconditionBackend:
        def execute(self) -> A1Execution:
            if postcondition == "final":
                (project / FINAL_CACHE_PATH).mkdir(parents=True)
            elif postcondition == "default":
                (project / "default-cache").mkdir()
            elif postcondition == "staging-symlink":
                outside = project / "outside"
                outside.mkdir()
                (project / STAGING_PATH).parent.mkdir(parents=True, exist_ok=True)
                (project / STAGING_PATH).symlink_to(outside, target_is_directory=True)
            return execution()

    message = {
        "final": "admitted/default cache",
        "default": "admitted/default cache",
        "staging-symlink": "staging root",
        "missing": "did not create",
    }[postcondition]
    with pytest.raises(FastEmbedA1Error, match=message):
        FastEmbedA1Runner(
            project,
            PostconditionBackend(),
            default_cache_path=project / "default-cache",
        ).run(path)


def test_store_rejects_duplicate_missing_invalid_symlink_and_size(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    evidence = FastEmbedA1Evidence(
        approval_sha256="a" * 64, status=A1Status.PASSED, execution=execution()
    )
    path = tmp_path / "evidence.json"
    store = FastEmbedA1EvidenceStore(path)
    with pytest.raises(FastEmbedA1Error, match="does not exist"):
        store.load()
    store.save(evidence)
    with pytest.raises(FastEmbedA1Error, match="persist"):
        store.save(evidence)
    path.write_text("{}")
    with pytest.raises(FastEmbedA1Error, match="invalid"):
        store.load()
    path.unlink()
    outside = tmp_path / "outside.json"
    outside.write_text("{}")
    path.symlink_to(outside)
    with pytest.raises(FastEmbedA1Error, match="symlink"):
        store.load()
    path.unlink()
    monkeypatch.setattr(a1, "MAX_A1_EVIDENCE_BYTES", 1)
    with pytest.raises(FastEmbedA1Error, match="exceeds"):
        store.save(evidence)
    path.write_text("{}")
    with pytest.raises(FastEmbedA1Error, match="exceeds"):
        store.load()


def test_store_rejects_symlinked_parent(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    parent = tmp_path / "evidence"
    parent.symlink_to(outside, target_is_directory=True)
    evidence = FastEmbedA1Evidence(
        approval_sha256="a" * 64, status=A1Status.PASSED, execution=execution()
    )
    with pytest.raises(FastEmbedA1Error, match="root cannot be a symlink"):
        FastEmbedA1EvidenceStore(parent / "a1.json").save(evidence)


def test_generic_safe_reason_is_redacted() -> None:
    assert HuggingFaceA1Backend._safe_reason(ValueError("token=secret")) == (
        "A1 acquisition failed"
    )
    assert HuggingFaceA1Backend._safe_reason(OSError("token=secret")) == (
        "A1 acquisition storage failed"
    )
