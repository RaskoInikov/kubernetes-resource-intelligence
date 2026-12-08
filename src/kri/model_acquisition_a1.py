"""Approval-gated M17 FastEmbed A1 isolated model acquisition."""

from __future__ import annotations

import hashlib
import os
from collections.abc import Callable
from contextlib import suppress
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal, Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from kri.compatibility import canonical_json_digest
from kri.model_acquisition import (
    DEFAULT_CACHE_PATH,
    FINAL_CACHE_PATH,
    PLAN_ID,
    PLAN_PATH,
    PLAN_SHA256,
    R1_ROOT,
    STAGING_PATH,
    FastEmbedR1EvidenceStore,
)
from kri.safety import redact_sensitive_text

A1_ID = "m17-fastembed-a1-20261126-v1"
A1_APPROVAL_ID = "m17-fastembed-a1-approval-20261126-v1"
A1_APPROVAL_PATH = R1_ROOT / "approvals" / f"{A1_ID}.json"
A1_EVIDENCE_PATH = R1_ROOT / "evidence" / f"{A1_ID}.json"
R1_APPROVAL_PATH = R1_ROOT / "approvals/m17-fastembed-r1-20261125-v1.json"
R1_EVIDENCE_PATH = R1_ROOT / "evidence/m17-fastembed-r1-20261125-v1.json"
R1_APPROVAL_FILE_SHA256 = (
    "dab44a4891872f2e0a9ad7697e7cc4be5249f4726f273bd8f28a36a738ec814b"
)
R1_EVIDENCE_FILE_SHA256 = (
    "ff4dfe546097cf196ad1e2ab2db41cf09e455c09d46928aafdd2657345cd8c5f"
)
R1_EVIDENCE_SHA256 = "adedbe9a3af6c5ac1ec6fdd184eb4d616a5d4e5d64c8ddeaff0f1825a0d50e7b"
PINNED_COMMIT = "d13954661f83248295ba75c1ed411eef3b7b936e"
REPOSITORY = "Qdrant/all-MiniLM-L6-v2-onnx"
A1_RUNNER_SHA256 = "a65dc65ed882a24b9c21ba6b3022b4e5fcfd0f99fe1006c0a298cd24a510f896"
STAGING_SNAPSHOT_PATH = (
    STAGING_PATH / "models--Qdrant--all-MiniLM-L6-v2-onnx" / "snapshots" / PINNED_COMMIT
)
MAX_A1_APPROVAL_BYTES = 32 * 1024
MAX_A1_EVIDENCE_BYTES = 128 * 1024
MAX_A1_TOTAL_BYTES = 91_102_036
MAX_DOWNLOAD_REQUESTS = 5
DOWNLOAD_CHUNK_BYTES = 1024 * 1024
DOWNLOAD_TIMEOUT_SECONDS = 120

A1_SCOPE = (
    "A1: acquire exactly model.onnx, tokenizer.json, tokenizer_config.json, "
    "config.json, and special_tokens_map.json once from pinned commit "
    "d13954661f83248295ba75c1ed411eef3b7b936e into the exact isolated staging "
    "root; enforce the R1 sizes and upstream identities, compute SHA-256 for "
    "all five files, persist one bounded create-only A1 manifest, and stop "
    "without preprocessor_config.json, cache admission, refs/main, FastEmbed or "
    "ONNX initialization, A2, or reconstruction."
)

FROZEN_A1_FILE_SHA256 = {
    PLAN_PATH.as_posix(): PLAN_SHA256,
    R1_APPROVAL_PATH.as_posix(): R1_APPROVAL_FILE_SHA256,
    R1_EVIDENCE_PATH.as_posix(): R1_EVIDENCE_FILE_SHA256,
    (
        ".venv/lib/python3.13/site-packages/fastembed/common/preprocessor_utils.py"
    ): "9961a4ca6ef2b0f29425df3b9cbf7f4d82a1d6534c2b363eac8af589a07b4f8f",
    (
        ".venv/lib/python3.13/site-packages/fastembed/text/onnx_text_model.py"
    ): "1d2cf326a32127177cc50290a03ca19727f6551f44b9ec691ed4e926e7dbc5a0",
}

_ALLOWED_REDIRECT_HOSTS = frozenset(
    {
        "huggingface.co",
        "cdn-lfs.huggingface.co",
        "cdn-lfs-us-1.huggingface.co",
        "cdn-lfs-eu-1.huggingface.co",
        "cas-bridge.xethub.hf.co",
    }
)


class FastEmbedA1Error(RuntimeError):
    """A1 cannot safely acquire or persist the pinned model files."""


class IntegrityKind(StrEnum):
    LFS_SHA256 = "lfs_sha256"
    GIT_BLOB_SHA1 = "git_blob_sha1"


class A1FileStatus(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"


class A1Status(StrEnum):
    PASSED = "passed"
    STOPPED = "stopped"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class A1FileSpec(StrictModel):
    path: str
    size: int = Field(gt=0)
    integrity_kind: IntegrityKind
    upstream_identifier: str


A1_FILE_SPECS = (
    A1FileSpec(
        path="model.onnx",
        size=90_387_630,
        integrity_kind=IntegrityKind.LFS_SHA256,
        upstream_identifier=(
            "bbd7b466f6d58e646fdc2bd5fd67b2f5e93c0b687011bd4548c420f7bd46f0c5"
        ),
    ),
    A1FileSpec(
        path="tokenizer.json",
        size=711_649,
        integrity_kind=IntegrityKind.GIT_BLOB_SHA1,
        upstream_identifier="4eade387f6f3ade6a663a25642ed27843081a772",
    ),
    A1FileSpec(
        path="tokenizer_config.json",
        size=1_412,
        integrity_kind=IntegrityKind.GIT_BLOB_SHA1,
        upstream_identifier="954add25cc0792a2226b11d8ed5c9c39578084f0",
    ),
    A1FileSpec(
        path="config.json",
        size=650,
        integrity_kind=IntegrityKind.GIT_BLOB_SHA1,
        upstream_identifier="56c8c186de9040d4fea8daac2ca110f9d412bf04",
    ),
    A1FileSpec(
        path="special_tokens_map.json",
        size=695,
        integrity_kind=IntegrityKind.GIT_BLOB_SHA1,
        upstream_identifier="9bbecc17cabbcbd3112c14d6982b51403b264bfa",
    ),
)


class FastEmbedA1Approval(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    approval_id: str
    a1_id: str
    plan_id: str
    plan_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    gate: Literal["A1"]
    repository: str
    commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    runner_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    r1_evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    r1_evidence_file_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    file_count: int
    total_bytes: int
    approver: str = Field(min_length=1, max_length=200)
    approved_at: datetime
    scope: str = Field(max_length=1500)

    @model_validator(mode="after")
    def binds_exact_a1(self) -> FastEmbedA1Approval:
        if (
            self.approval_id != A1_APPROVAL_ID
            or self.a1_id != A1_ID
            or self.plan_id != PLAN_ID
            or self.plan_sha256 != PLAN_SHA256
            or self.repository != REPOSITORY
            or self.commit != PINNED_COMMIT
            or self.runner_sha256 != A1_RUNNER_SHA256
            or self.r1_evidence_sha256 != R1_EVIDENCE_SHA256
            or self.r1_evidence_file_sha256 != R1_EVIDENCE_FILE_SHA256
            or self.file_count != len(A1_FILE_SPECS)
            or self.total_bytes != MAX_A1_TOTAL_BYTES
            or self.scope != A1_SCOPE
        ):
            raise ValueError("approval does not bind the exact frozen A1 scope")
        if self.approved_at.tzinfo is None:
            raise ValueError("A1 approval timestamp must include a timezone")
        return self


class A1FileResult(StrictModel):
    path: str
    expected_size: int = Field(gt=0)
    integrity_kind: IntegrityKind
    expected_upstream_identifier: str
    status: A1FileStatus
    bytes_written: int = Field(ge=0)
    sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    git_blob_sha1: str | None = Field(default=None, pattern=r"^[0-9a-f]{40}$")

    @model_validator(mode="after")
    def result_is_consistent(self) -> A1FileResult:
        spec = next((item for item in A1_FILE_SPECS if item.path == self.path), None)
        if (
            spec is None
            or self.expected_size != spec.size
            or self.integrity_kind is not spec.integrity_kind
            or self.expected_upstream_identifier != spec.upstream_identifier
        ):
            raise ValueError("A1 file result differs from the frozen manifest")
        if self.bytes_written > self.expected_size:
            raise ValueError("A1 file exceeds its exact byte bound")
        if self.status is A1FileStatus.COMPLETED:
            if self.bytes_written != self.expected_size or self.sha256 is None:
                raise ValueError("completed A1 file lacks exact bytes or SHA-256")
            if self.integrity_kind is IntegrityKind.GIT_BLOB_SHA1:
                if self.git_blob_sha1 != self.expected_upstream_identifier:
                    raise ValueError("completed A1 file has wrong Git blob identity")
            elif self.sha256 != self.expected_upstream_identifier:
                raise ValueError("completed A1 file has wrong LFS SHA-256")
        elif self.sha256 is not None or self.git_blob_sha1 is not None:
            raise ValueError("incomplete A1 file cannot carry accepted digests")
        return self


class A1Execution(StrictModel):
    started_at: datetime
    ended_at: datetime
    repository: Literal["Qdrant/all-MiniLM-L6-v2-onnx"] = "Qdrant/all-MiniLM-L6-v2-onnx"
    commit: Literal["d13954661f83248295ba75c1ed411eef3b7b936e"] = (
        "d13954661f83248295ba75c1ed411eef3b7b936e"
    )
    staging_snapshot: str
    acquisition_count: int = Field(ge=0, le=1)
    file_request_count: int = Field(ge=0, le=MAX_DOWNLOAD_REQUESTS)
    total_bytes_written: int = Field(ge=0, le=MAX_A1_TOTAL_BYTES)
    preprocessor_config_optional: Literal[True] = True
    cleanup_status: Literal["staging_retained_no_cleanup_authority"] = (
        "staging_retained_no_cleanup_authority"
    )
    files: tuple[A1FileResult, ...]
    stop_reasons: tuple[str, ...] = ()

    @model_validator(mode="after")
    def execution_is_bounded(self) -> A1Execution:
        if self.started_at.tzinfo is None or self.ended_at.tzinfo is None:
            raise ValueError("A1 timestamps must include a timezone")
        if self.ended_at < self.started_at:
            raise ValueError("A1 cannot end before it starts")
        if self.staging_snapshot != STAGING_SNAPSHOT_PATH.as_posix():
            raise ValueError("A1 staging snapshot differs from the frozen path")
        if tuple(item.path for item in self.files) != tuple(
            item.path for item in A1_FILE_SPECS
        ):
            raise ValueError("A1 must record all five files exactly once in order")
        if self.total_bytes_written != sum(item.bytes_written for item in self.files):
            raise ValueError("A1 total bytes do not match file results")
        for reason in self.stop_reasons:
            if (
                not reason
                or len(reason) > 500
                or redact_sensitive_text(reason) != reason
            ):
                raise ValueError("A1 stop reason is not bounded and redacted")
        return self

    def passed(self) -> bool:
        return (
            self.acquisition_count == 1
            and self.file_request_count == len(A1_FILE_SPECS)
            and self.total_bytes_written == MAX_A1_TOTAL_BYTES
            and all(item.status is A1FileStatus.COMPLETED for item in self.files)
            and not self.stop_reasons
        )


class FastEmbedA1Evidence(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    a1_id: Literal["m17-fastembed-a1-20261126-v1"] = "m17-fastembed-a1-20261126-v1"
    plan_id: Literal["m17-fastembed-model-acquisition-20261125-v1"] = (
        "m17-fastembed-model-acquisition-20261125-v1"
    )
    plan_sha256: Literal[
        "6c67442889170cad5481e1a5d656f39e03cc0462352f4081308375e036bd7569"
    ] = "6c67442889170cad5481e1a5d656f39e03cc0462352f4081308375e036bd7569"
    r1_evidence_sha256: Literal[
        "adedbe9a3af6c5ac1ec6fdd184eb4d616a5d4e5d64c8ddeaff0f1825a0d50e7b"
    ] = "adedbe9a3af6c5ac1ec6fdd184eb4d616a5d4e5d64c8ddeaff0f1825a0d50e7b"
    r1_evidence_file_sha256: Literal[
        "ff4dfe546097cf196ad1e2ab2db41cf09e455c09d46928aafdd2657345cd8c5f"
    ] = "ff4dfe546097cf196ad1e2ab2db41cf09e455c09d46928aafdd2657345cd8c5f"
    runner_sha256: Literal[
        "a65dc65ed882a24b9c21ba6b3022b4e5fcfd0f99fe1006c0a298cd24a510f896"
    ] = "a65dc65ed882a24b9c21ba6b3022b4e5fcfd0f99fe1006c0a298cd24a510f896"
    fastembed_version: Literal["0.9.1"] = "0.9.1"
    approval_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    status: A1Status
    execution: A1Execution

    @model_validator(mode="after")
    def evidence_is_consistent(self) -> FastEmbedA1Evidence:
        if (self.status is A1Status.PASSED) != self.execution.passed():
            raise ValueError("A1 status does not match acquisition execution")
        return self


class FastEmbedA1Envelope(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    evidence: FastEmbedA1Evidence

    @model_validator(mode="after")
    def digest_matches(self) -> FastEmbedA1Envelope:
        if canonical_json_digest(self.evidence) != self.evidence_sha256:
            raise ValueError("A1 evidence digest does not match")
        return self


class A1Backend(Protocol):
    def execute(self) -> A1Execution: ...


class FastEmbedA1EvidenceStore:
    """Create-only, bounded storage for one A1 acquisition manifest."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def save(self, evidence: FastEmbedA1Evidence) -> Path:
        envelope = FastEmbedA1Envelope(
            evidence_sha256=canonical_json_digest(evidence), evidence=evidence
        )
        content = envelope.model_dump_json(indent=2) + "\n"
        if len(content.encode()) > MAX_A1_EVIDENCE_BYTES:
            raise FastEmbedA1Error("A1 evidence exceeds size limit")
        temporary = self.path.with_name(f".{self.path.name}.{uuid4().hex}.tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.parent.is_symlink():
                raise FastEmbedA1Error("A1 evidence root cannot be a symlink")
            with temporary.open("x", encoding="utf-8") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.link(temporary, self.path)
            temporary.unlink()
            directory = os.open(self.path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        except OSError as error:
            with suppress(OSError):
                temporary.unlink(missing_ok=True)
            raise FastEmbedA1Error(
                "could not persist create-only A1 evidence"
            ) from error
        return self.path

    def load(self) -> FastEmbedA1Envelope:
        try:
            if self.path.is_symlink():
                raise FastEmbedA1Error("A1 evidence cannot be a symlink")
            if self.path.stat().st_size > MAX_A1_EVIDENCE_BYTES:
                raise FastEmbedA1Error("A1 evidence exceeds size limit")
            return FastEmbedA1Envelope.model_validate_json(
                self.path.read_text(encoding="utf-8")
            )
        except FileNotFoundError as error:
            raise FastEmbedA1Error("A1 evidence does not exist") from error
        except (OSError, ValidationError) as error:
            raise FastEmbedA1Error("invalid A1 evidence") from error


class FastEmbedA1Runner:
    """Validate exact A1 approval and R1 evidence, then persist one manifest."""

    def __init__(
        self,
        project_root: Path,
        backend: A1Backend,
        *,
        default_cache_path: Path = DEFAULT_CACHE_PATH,
    ) -> None:
        self.project_root = project_root.resolve()
        self.backend = backend
        self.default_cache_path = default_cache_path

    def run(self, approval_path: Path) -> FastEmbedA1Envelope:
        approval, approval_sha256 = self._load_approval(approval_path)
        del approval
        self._validate_frozen_inputs()
        self._validate_preconditions()
        execution = self.backend.execute()
        self._validate_frozen_inputs()
        self._validate_postconditions(execution)
        evidence = FastEmbedA1Evidence(
            approval_sha256=approval_sha256,
            status=A1Status.PASSED if execution.passed() else A1Status.STOPPED,
            execution=execution,
        )
        store = FastEmbedA1EvidenceStore(self.project_root / A1_EVIDENCE_PATH)
        store.save(evidence)
        return store.load()

    def _load_approval(self, path: Path) -> tuple[FastEmbedA1Approval, str]:
        try:
            if path.is_symlink():
                raise FastEmbedA1Error("A1 approval cannot be a symlink")
            content = path.read_bytes()
            if len(content) > MAX_A1_APPROVAL_BYTES:
                raise FastEmbedA1Error("A1 approval exceeds size limit")
            approval = FastEmbedA1Approval.model_validate_json(content)
            expected = self.project_root / A1_APPROVAL_PATH
            approval_root = self.project_root / R1_ROOT / "approvals"
            if (self.project_root / R1_ROOT).is_symlink() or approval_root.is_symlink():
                raise FastEmbedA1Error("A1 approval roots cannot be symlinks")
            if path.absolute() != expected.absolute():
                raise FastEmbedA1Error("A1 approval is outside its exact path")
            return approval, hashlib.sha256(content).hexdigest()
        except (OSError, ValidationError) as error:
            raise FastEmbedA1Error("invalid A1 approval") from error

    def _validate_frozen_inputs(self) -> None:
        for relative, digest in FROZEN_A1_FILE_SHA256.items():
            path = self.project_root / relative
            try:
                if (
                    path.is_symlink()
                    or hashlib.sha256(path.read_bytes()).hexdigest() != digest
                ):
                    raise FastEmbedA1Error(f"frozen A1 input changed: {relative}")
            except OSError as error:
                raise FastEmbedA1Error(
                    f"could not read frozen A1 input: {relative}"
                ) from error
        r1 = FastEmbedR1EvidenceStore(self.project_root / R1_EVIDENCE_PATH).load()
        if (
            r1.evidence_sha256 != R1_EVIDENCE_SHA256
            or r1.evidence.status.value != "passed"
            or r1.evidence.execution.commit != PINNED_COMMIT
            or r1.evidence.execution.external_data_candidate_count != 0
        ):
            raise FastEmbedA1Error("R1 evidence does not authorize the frozen A1 input")
        by_path = {item.path: item for item in r1.evidence.execution.paths}
        for spec in A1_FILE_SPECS:
            item = by_path.get(spec.path)
            if (
                item is None
                or not item.present
                or item.size != spec.size
                or item.upstream_identifier != spec.upstream_identifier
            ):
                raise FastEmbedA1Error("R1 path metadata differs from the A1 manifest")
        preprocessor = by_path.get("preprocessor_config.json")
        if preprocessor is None or preprocessor.present:
            raise FastEmbedA1Error(
                "R1 preprocessor status differs from optional absence"
            )

    def _validate_preconditions(self) -> None:
        for path in (
            self.project_root / STAGING_PATH,
            self.project_root / FINAL_CACHE_PATH,
            self.default_cache_path,
            self.project_root / A1_EVIDENCE_PATH,
        ):
            if path.exists() or path.is_symlink():
                raise FastEmbedA1Error(
                    "A1 requires staging, cache, and evidence paths absent"
                )
        for path in (
            self.project_root / R1_ROOT,
            self.project_root / R1_ROOT / "evidence",
            self.project_root / R1_ROOT / "staging",
        ):
            if path.is_symlink():
                raise FastEmbedA1Error("A1 contained roots cannot be symlinks")

    def _validate_postconditions(self, execution: A1Execution) -> None:
        for path in (self.project_root / FINAL_CACHE_PATH, self.default_cache_path):
            if path.exists() or path.is_symlink():
                raise FastEmbedA1Error(
                    "A1 created or changed an admitted/default cache"
                )
        staging = self.project_root / STAGING_PATH
        if staging.is_symlink():
            raise FastEmbedA1Error("A1 staging root cannot be a symlink")
        if (
            execution.passed()
            and not (self.project_root / STAGING_SNAPSHOT_PATH).is_dir()
        ):
            raise FastEmbedA1Error(
                "passing A1 did not create its exact staging snapshot"
            )


class _RestrictedRedirect(HTTPRedirectHandler):
    def __init__(self) -> None:
        super().__init__()
        self.redirect_count = 0

    def redirect_request(
        self, req: Request, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> Request | None:
        parsed = urlsplit(newurl)
        self.redirect_count += 1
        if (
            self.redirect_count > 3
            or parsed.scheme != "https"
            or parsed.hostname not in _ALLOWED_REDIRECT_HOSTS
        ):
            raise FastEmbedA1Error(
                "A1 download redirect is outside the bounded allowlist"
            )
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _open_restricted(request: Request, timeout: float) -> Any:
    return build_opener(_RestrictedRedirect()).open(request, timeout=timeout)


class HuggingFaceA1Backend:
    """Stream the five pinned files into only the isolated staging snapshot."""

    def __init__(
        self,
        project_root: Path,
        *,
        opener: Callable[[Request, float], Any] = _open_restricted,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.project_root = project_root.resolve()
        self.opener = opener
        self.clock = clock

    def execute(self) -> A1Execution:
        started_at = self.clock()
        results = [self._pending(spec) for spec in A1_FILE_SPECS]
        request_count = 0
        stop_reasons: tuple[str, ...] = ()
        try:
            snapshot = self.project_root / STAGING_SNAPSHOT_PATH
            snapshot.mkdir(parents=True, exist_ok=False)
            if snapshot.is_symlink():
                raise FastEmbedA1Error("A1 snapshot cannot be a symlink")
            for index, spec in enumerate(A1_FILE_SPECS):
                request_count += 1
                try:
                    results[index] = self._download(snapshot, spec)
                except (FastEmbedA1Error, HTTPError, URLError, TimeoutError, OSError):
                    partial = snapshot / f".{spec.path}.part"
                    bytes_written = partial.stat().st_size if partial.is_file() else 0
                    results[index] = self._incomplete(
                        spec, A1FileStatus.FAILED, bytes_written
                    )
                    raise
            self._validate_snapshot(snapshot, results)
        except (FastEmbedA1Error, HTTPError, URLError, TimeoutError, OSError) as error:
            stop_reasons = (self._safe_reason(error),)
        return A1Execution(
            started_at=started_at,
            ended_at=self.clock(),
            staging_snapshot=STAGING_SNAPSHOT_PATH.as_posix(),
            acquisition_count=1,
            file_request_count=request_count,
            total_bytes_written=sum(item.bytes_written for item in results),
            files=tuple(results),
            stop_reasons=stop_reasons,
        )

    def _download(self, snapshot: Path, spec: A1FileSpec) -> A1FileResult:
        url = (
            f"https://huggingface.co/{REPOSITORY}/resolve/{PINNED_COMMIT}/"
            f"{quote(spec.path, safe='')}?download=true"
        )
        request = Request(
            url,
            method="GET",
            headers={
                "Accept": "application/octet-stream",
                "Accept-Encoding": "identity",
                "User-Agent": "kri-m17-a1/1.0",
            },
        )
        target = snapshot / spec.path
        partial = snapshot / f".{spec.path}.part"
        sha256 = hashlib.sha256()
        git_blob_sha1 = hashlib.sha1(
            f"blob {spec.size}\0".encode(), usedforsecurity=False
        )
        written = 0
        try:
            with self.opener(request, DOWNLOAD_TIMEOUT_SECONDS) as response:
                final = urlsplit(response.geturl())
                if (
                    final.scheme != "https"
                    or final.hostname not in _ALLOWED_REDIRECT_HOSTS
                ):
                    raise FastEmbedA1Error("A1 response URL is outside the allowlist")
                if getattr(response, "status", None) != 200:
                    raise FastEmbedA1Error("A1 download returned a non-200 status")
                content_length = response.headers.get("Content-Length")
                if content_length is not None and (
                    not content_length.isdigit() or int(content_length) != spec.size
                ):
                    raise FastEmbedA1Error("A1 download content length differs from R1")
                with partial.open("xb") as handle:
                    while True:
                        chunk = response.read(DOWNLOAD_CHUNK_BYTES)
                        if not chunk:
                            break
                        if not isinstance(chunk, bytes):
                            raise FastEmbedA1Error(
                                "A1 download returned non-byte content"
                            )
                        written += len(chunk)
                        if written > spec.size:
                            raise FastEmbedA1Error(
                                "A1 download exceeds its exact byte bound"
                            )
                        sha256.update(chunk)
                        git_blob_sha1.update(chunk)
                        handle.write(chunk)
                    handle.flush()
                    os.fsync(handle.fileno())
            if written != spec.size:
                raise FastEmbedA1Error("A1 download is shorter than its R1 size")
            sha256_value = sha256.hexdigest()
            git_value = git_blob_sha1.hexdigest()
            if spec.integrity_kind is IntegrityKind.LFS_SHA256:
                if sha256_value != spec.upstream_identifier:
                    raise FastEmbedA1Error(
                        "A1 model SHA-256 differs from the R1 LFS identity"
                    )
                accepted_git: str | None = None
            else:
                if git_value != spec.upstream_identifier:
                    raise FastEmbedA1Error(
                        "A1 file differs from its R1 Git blob identity"
                    )
                accepted_git = git_value
            os.link(partial, target)
            partial.unlink()
            return A1FileResult(
                path=spec.path,
                expected_size=spec.size,
                integrity_kind=spec.integrity_kind,
                expected_upstream_identifier=spec.upstream_identifier,
                status=A1FileStatus.COMPLETED,
                bytes_written=written,
                sha256=sha256_value,
                git_blob_sha1=accepted_git,
            )
        except HTTPError as error:
            raise FastEmbedA1Error(
                f"A1 download returned HTTP status {error.code}"
            ) from error
        except (URLError, TimeoutError, OSError) as error:
            raise FastEmbedA1Error("A1 download transport or storage failed") from error

    @staticmethod
    def _pending(spec: A1FileSpec) -> A1FileResult:
        return HuggingFaceA1Backend._incomplete(spec, A1FileStatus.PENDING, 0)

    @staticmethod
    def _incomplete(
        spec: A1FileSpec, status: A1FileStatus, bytes_written: int
    ) -> A1FileResult:
        return A1FileResult(
            path=spec.path,
            expected_size=spec.size,
            integrity_kind=spec.integrity_kind,
            expected_upstream_identifier=spec.upstream_identifier,
            status=status,
            bytes_written=bytes_written,
        )

    @staticmethod
    def _validate_snapshot(snapshot: Path, results: list[A1FileResult]) -> None:
        expected = {spec.path for spec in A1_FILE_SPECS}
        try:
            entries = {path.name for path in snapshot.iterdir()}
        except OSError as error:
            raise FastEmbedA1Error("A1 snapshot cannot be inspected") from error
        if entries != expected:
            raise FastEmbedA1Error("A1 snapshot contains missing or extra paths")
        snapshot_resolved = snapshot.resolve(strict=True)
        by_path = {item.path: item for item in results}
        for spec in A1_FILE_SPECS:
            path = snapshot / spec.path
            try:
                resolved = path.resolve(strict=True)
                if (
                    path.is_symlink()
                    or not path.is_file()
                    or resolved.parent != snapshot_resolved
                ):
                    raise FastEmbedA1Error(
                        "A1 snapshot file is not a contained regular file"
                    )
                if path.stat().st_size != spec.size:
                    raise FastEmbedA1Error("A1 snapshot size changed after download")
                digest = hashlib.sha256()
                with path.open("rb") as handle:
                    while chunk := handle.read(DOWNLOAD_CHUNK_BYTES):
                        digest.update(chunk)
            except OSError as error:
                raise FastEmbedA1Error("A1 snapshot file cannot be verified") from error
            result = by_path[spec.path]
            if result.sha256 is None or digest.hexdigest() != result.sha256:
                raise FastEmbedA1Error("A1 snapshot SHA-256 changed after download")

    @staticmethod
    def _safe_reason(error: BaseException) -> str:
        if isinstance(error, FastEmbedA1Error):
            message = str(error)
        elif isinstance(error, OSError):
            message = "A1 acquisition storage failed"
        else:
            message = "A1 acquisition failed"
        return redact_sensitive_text(message)[:500]
