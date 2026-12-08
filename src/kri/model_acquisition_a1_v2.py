"""Approval-gated M17 FastEmbed A1 V2 acquisition with redirect policy 1.1."""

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
from urllib.parse import quote
from urllib.request import Request, build_opener
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from kri.compatibility import canonical_json_digest
from kri.model_acquisition import (
    DEFAULT_CACHE_PATH,
    FINAL_CACHE_PATH,
    FastEmbedR1EvidenceStore,
)
from kri.model_acquisition_a1 import (
    A1_FILE_SPECS,
    DOWNLOAD_CHUNK_BYTES,
    DOWNLOAD_TIMEOUT_SECONDS,
    MAX_A1_TOTAL_BYTES,
    PINNED_COMMIT,
    R1_APPROVAL_FILE_SHA256,
    R1_EVIDENCE_FILE_SHA256,
    R1_EVIDENCE_SHA256,
    REPOSITORY,
    A1FileResult,
    A1FileSpec,
    A1FileStatus,
    FastEmbedA1Error,
    HuggingFaceA1Backend,
    IntegrityKind,
)
from kri.model_acquisition_redirect import (
    FastEmbedA1RedirectPolicy,
    RedirectPolicyError,
    RestrictedA1RedirectHandler,
)
from kri.safety import redact_sensitive_text

PLAN_ID = "m17-fastembed-model-acquisition-20261126-v2"
PLAN_PATH = Path("docs/M17_FASTEMBED_MODEL_ACQUISITION_PLAN_V2.md")
PLAN_SHA256 = "20d9df16d7adda551f667bc53c528e3161f4cdeadfe6e75cc3f1843e51bbc54c"
R1_APPROVAL_PATH = Path(
    ".kri-state/model-acquisition/approvals/m17-fastembed-r1-20261125-v1.json"
)
R1_EVIDENCE_PATH = Path(
    ".kri-state/model-acquisition/evidence/m17-fastembed-r1-20261125-v1.json"
)
A1_ID = "m17-fastembed-a1-20261126-v2"
A1_APPROVAL_ID = "m17-fastembed-a1-approval-20261126-v2"
A1_APPROVAL_PATH = Path(f".kri-state/model-acquisition/approvals/{A1_ID}.json")
A1_EVIDENCE_PATH = Path(f".kri-state/model-acquisition/evidence/{A1_ID}.json")
STAGING_PATH = Path(
    ".kri-state/model-acquisition/staging/m17-fastembed-model-acquisition-20261126-v2"
)
STAGING_SNAPSHOT_PATH = (
    STAGING_PATH / "models--Qdrant--all-MiniLM-L6-v2-onnx" / "snapshots" / PINNED_COMMIT
)
V1_APPROVAL_PATH = Path(
    ".kri-state/model-acquisition/approvals/m17-fastembed-a1-20261126-v1.json"
)
V1_EVIDENCE_PATH = Path(
    ".kri-state/model-acquisition/evidence/m17-fastembed-a1-20261126-v1.json"
)
V1_STAGING_PATH = Path(
    ".kri-state/model-acquisition/staging/m17-fastembed-model-acquisition-20261125-v1"
)
V1_SNAPSHOT_PATH = (
    V1_STAGING_PATH
    / "models--Qdrant--all-MiniLM-L6-v2-onnx"
    / "snapshots"
    / PINNED_COMMIT
)
V1_APPROVAL_FILE_SHA256 = (
    "d2c9678b6d24646411b5ed31ead94a94334191210266fc7e4da20cfe7b20fd04"
)
V1_EVIDENCE_FILE_SHA256 = (
    "8fa5eef22224c4eaf06caaa02e1a1e53f9843b5a1fe346dc847ce0be4e7243be"
)
V1_EVIDENCE_SHA256 = "73cc9d43266ac554ae27382cacc939bfecaa8c5a0f8c5a617255738f0374ffb3"
REDIRECT_POLICY_SHA256 = (
    "1b7f2ffe20db150951f5f12a3abf0b14113a809786d3131d8230b0e5e8d759de"
)
RUNNER_SHA256 = "f6bc9403943ee628b748ee87130d8efed00c2e472d8ae0f8f4d6e60c7f2bde39"
MAX_APPROVAL_BYTES = 32 * 1024
MAX_EVIDENCE_BYTES = 128 * 1024
MAX_DOWNLOAD_REQUESTS = 5

A1_SCOPE = (
    "A1 V2: acquire exactly model.onnx, tokenizer.json, tokenizer_config.json, "
    "config.json, and special_tokens_map.json once from pinned commit "
    "d13954661f83248295ba75c1ed411eef3b7b936e into the exact V2 isolated "
    "staging root under redirect policy 1.1; enforce the R1 sizes and upstream "
    "identities, compute SHA-256 for all five files, persist one bounded "
    "create-only V2 manifest, preserve all V1 artifacts, and stop without "
    "preprocessor_config.json, cache admission, refs/main, FastEmbed or ONNX "
    "initialization, A2, or reconstruction."
)

FROZEN_INPUT_SHA256 = {
    PLAN_PATH.as_posix(): PLAN_SHA256,
    R1_APPROVAL_PATH.as_posix(): R1_APPROVAL_FILE_SHA256,
    R1_EVIDENCE_PATH.as_posix(): R1_EVIDENCE_FILE_SHA256,
    V1_APPROVAL_PATH.as_posix(): V1_APPROVAL_FILE_SHA256,
    V1_EVIDENCE_PATH.as_posix(): V1_EVIDENCE_FILE_SHA256,
    "src/kri/model_acquisition_a1.py": (
        "3f336531733023b28102d2ec6ef6ab394d8e0921c019337057cc2d96d463bf9e"
    ),
    "scripts/run_m17_fastembed_a1.py": (
        "a65dc65ed882a24b9c21ba6b3022b4e5fcfd0f99fe1006c0a298cd24a510f896"
    ),
    "scripts/run_m17_fastembed_a1_v2.py": RUNNER_SHA256,
    "src/kri/model_acquisition_redirect.py": REDIRECT_POLICY_SHA256,
    ".venv/lib/python3.13/site-packages/fastembed/common/preprocessor_utils.py": (
        "9961a4ca6ef2b0f29425df3b9cbf7f4d82a1d6534c2b363eac8af589a07b4f8f"
    ),
    ".venv/lib/python3.13/site-packages/fastembed/text/onnx_text_model.py": (
        "1d2cf326a32127177cc50290a03ca19727f6551f44b9ec691ed4e926e7dbc5a0"
    ),
}


class FastEmbedA1V2Error(RuntimeError):
    """A1 V2 cannot safely execute or persist evidence."""


class A1Status(StrEnum):
    PASSED = "passed"
    STOPPED = "stopped"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class FastEmbedA1V2Approval(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    approval_id: str
    a1_id: str
    plan_id: str
    plan_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    gate: Literal["A1_V2"]
    repository: str
    commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    runner_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    redirect_policy_version: Literal["1.1"]
    redirect_policy_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    r1_evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    r1_evidence_file_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    v1_stop_evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    v1_stop_evidence_file_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    file_count: int
    total_bytes: int
    approver: str = Field(min_length=1, max_length=200)
    approved_at: datetime
    scope: str = Field(max_length=1800)

    @model_validator(mode="after")
    def binds_exact_scope(self) -> FastEmbedA1V2Approval:
        if (
            self.approval_id != A1_APPROVAL_ID
            or self.a1_id != A1_ID
            or self.plan_id != PLAN_ID
            or self.plan_sha256 != PLAN_SHA256
            or self.repository != REPOSITORY
            or self.commit != PINNED_COMMIT
            or self.runner_sha256 != RUNNER_SHA256
            or self.redirect_policy_sha256 != REDIRECT_POLICY_SHA256
            or self.r1_evidence_sha256 != R1_EVIDENCE_SHA256
            or self.r1_evidence_file_sha256 != R1_EVIDENCE_FILE_SHA256
            or self.v1_stop_evidence_sha256 != V1_EVIDENCE_SHA256
            or self.v1_stop_evidence_file_sha256 != V1_EVIDENCE_FILE_SHA256
            or self.file_count != len(A1_FILE_SPECS)
            or self.total_bytes != MAX_A1_TOTAL_BYTES
            or self.scope != A1_SCOPE
        ):
            raise ValueError("approval does not bind the exact A1 V2 scope")
        if self.approved_at.tzinfo is None:
            raise ValueError("A1 V2 approval timestamp must include a timezone")
        return self


class A1V2Execution(StrictModel):
    started_at: datetime
    ended_at: datetime
    repository: Literal["Qdrant/all-MiniLM-L6-v2-onnx"] = "Qdrant/all-MiniLM-L6-v2-onnx"
    commit: Literal["d13954661f83248295ba75c1ed411eef3b7b936e"] = (
        "d13954661f83248295ba75c1ed411eef3b7b936e"
    )
    redirect_policy_version: Literal["1.1"] = "1.1"
    staging_snapshot: str
    acquisition_count: int = Field(ge=0, le=1)
    file_request_count: int = Field(ge=0, le=MAX_DOWNLOAD_REQUESTS)
    total_bytes_written: int = Field(ge=0, le=MAX_A1_TOTAL_BYTES)
    preprocessor_config_optional: Literal[True] = True
    cleanup_status: Literal["v2_staging_retained_no_cleanup_authority"] = (
        "v2_staging_retained_no_cleanup_authority"
    )
    files: tuple[A1FileResult, ...]
    stop_reasons: tuple[str, ...] = ()

    @model_validator(mode="after")
    def bounded(self) -> A1V2Execution:
        if self.started_at.tzinfo is None or self.ended_at.tzinfo is None:
            raise ValueError("A1 V2 timestamps must include a timezone")
        if self.ended_at < self.started_at:
            raise ValueError("A1 V2 cannot end before it starts")
        if self.staging_snapshot != STAGING_SNAPSHOT_PATH.as_posix():
            raise ValueError("A1 V2 staging snapshot differs from the frozen path")
        if tuple(item.path for item in self.files) != tuple(
            item.path for item in A1_FILE_SPECS
        ):
            raise ValueError("A1 V2 must record all five files exactly once in order")
        if self.total_bytes_written != sum(item.bytes_written for item in self.files):
            raise ValueError("A1 V2 total bytes do not match file results")
        if any(
            not reason or len(reason) > 500 or redact_sensitive_text(reason) != reason
            for reason in self.stop_reasons
        ):
            raise ValueError("A1 V2 stop reason is not bounded and redacted")
        return self

    def passed(self) -> bool:
        return (
            self.acquisition_count == 1
            and self.file_request_count == len(A1_FILE_SPECS)
            and self.total_bytes_written == MAX_A1_TOTAL_BYTES
            and all(item.status is A1FileStatus.COMPLETED for item in self.files)
            and not self.stop_reasons
        )


class FastEmbedA1V2Evidence(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    a1_id: Literal["m17-fastembed-a1-20261126-v2"] = "m17-fastembed-a1-20261126-v2"
    plan_id: Literal["m17-fastembed-model-acquisition-20261126-v2"] = (
        "m17-fastembed-model-acquisition-20261126-v2"
    )
    plan_sha256: Literal[
        "20d9df16d7adda551f667bc53c528e3161f4cdeadfe6e75cc3f1843e51bbc54c"
    ] = "20d9df16d7adda551f667bc53c528e3161f4cdeadfe6e75cc3f1843e51bbc54c"
    runner_sha256: Literal[
        "f6bc9403943ee628b748ee87130d8efed00c2e472d8ae0f8f4d6e60c7f2bde39"
    ] = "f6bc9403943ee628b748ee87130d8efed00c2e472d8ae0f8f4d6e60c7f2bde39"
    redirect_policy_sha256: Literal[
        "1b7f2ffe20db150951f5f12a3abf0b14113a809786d3131d8230b0e5e8d759de"
    ] = "1b7f2ffe20db150951f5f12a3abf0b14113a809786d3131d8230b0e5e8d759de"
    r1_evidence_sha256: Literal[
        "adedbe9a3af6c5ac1ec6fdd184eb4d616a5d4e5d64c8ddeaff0f1825a0d50e7b"
    ] = "adedbe9a3af6c5ac1ec6fdd184eb4d616a5d4e5d64c8ddeaff0f1825a0d50e7b"
    r1_evidence_file_sha256: Literal[
        "ff4dfe546097cf196ad1e2ab2db41cf09e455c09d46928aafdd2657345cd8c5f"
    ] = "ff4dfe546097cf196ad1e2ab2db41cf09e455c09d46928aafdd2657345cd8c5f"
    v1_stop_evidence_sha256: Literal[
        "73cc9d43266ac554ae27382cacc939bfecaa8c5a0f8c5a617255738f0374ffb3"
    ] = "73cc9d43266ac554ae27382cacc939bfecaa8c5a0f8c5a617255738f0374ffb3"
    v1_stop_evidence_file_sha256: Literal[
        "8fa5eef22224c4eaf06caaa02e1a1e53f9843b5a1fe346dc847ce0be4e7243be"
    ] = "8fa5eef22224c4eaf06caaa02e1a1e53f9843b5a1fe346dc847ce0be4e7243be"
    fastembed_version: Literal["0.9.1"] = "0.9.1"
    approval_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    status: A1Status
    execution: A1V2Execution

    @model_validator(mode="after")
    def consistent(self) -> FastEmbedA1V2Evidence:
        if (self.status is A1Status.PASSED) != self.execution.passed():
            raise ValueError("A1 V2 status does not match execution")
        return self


class FastEmbedA1V2Envelope(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    evidence: FastEmbedA1V2Evidence

    @model_validator(mode="after")
    def digest_matches(self) -> FastEmbedA1V2Envelope:
        if canonical_json_digest(self.evidence) != self.evidence_sha256:
            raise ValueError("A1 V2 evidence digest does not match")
        return self


class A1V2Backend(Protocol):
    def execute(self) -> A1V2Execution: ...


class FastEmbedA1V2EvidenceStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def save(self, evidence: FastEmbedA1V2Evidence) -> Path:
        envelope = FastEmbedA1V2Envelope(
            evidence_sha256=canonical_json_digest(evidence), evidence=evidence
        )
        content = envelope.model_dump_json(indent=2) + "\n"
        if len(content.encode()) > MAX_EVIDENCE_BYTES:
            raise FastEmbedA1V2Error("A1 V2 evidence exceeds size limit")
        temporary = self.path.with_name(f".{self.path.name}.{uuid4().hex}.tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.parent.is_symlink():
                raise FastEmbedA1V2Error("A1 V2 evidence root cannot be a symlink")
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
            raise FastEmbedA1V2Error(
                "could not persist create-only A1 V2 evidence"
            ) from error
        return self.path

    def load(self) -> FastEmbedA1V2Envelope:
        try:
            if self.path.is_symlink():
                raise FastEmbedA1V2Error("A1 V2 evidence cannot be a symlink")
            if self.path.stat().st_size > MAX_EVIDENCE_BYTES:
                raise FastEmbedA1V2Error("A1 V2 evidence exceeds size limit")
            return FastEmbedA1V2Envelope.model_validate_json(self.path.read_bytes())
        except FileNotFoundError as error:
            raise FastEmbedA1V2Error("A1 V2 evidence does not exist") from error
        except (OSError, ValidationError) as error:
            raise FastEmbedA1V2Error("invalid A1 V2 evidence") from error


class FastEmbedA1V2Runner:
    def __init__(
        self,
        project_root: Path,
        backend: A1V2Backend,
        *,
        default_cache_path: Path = DEFAULT_CACHE_PATH,
    ) -> None:
        self.project_root = project_root.resolve()
        self.backend = backend
        self.default_cache_path = default_cache_path

    def run(self, approval_path: Path) -> FastEmbedA1V2Envelope:
        approval_sha256 = self._load_approval(approval_path)
        self._validate_frozen_inputs()
        self._validate_preconditions()
        execution = self.backend.execute()
        self._validate_frozen_inputs()
        self._validate_postconditions(execution)
        evidence = FastEmbedA1V2Evidence(
            approval_sha256=approval_sha256,
            status=A1Status.PASSED if execution.passed() else A1Status.STOPPED,
            execution=execution,
        )
        store = FastEmbedA1V2EvidenceStore(self.project_root / A1_EVIDENCE_PATH)
        store.save(evidence)
        return store.load()

    def _load_approval(self, path: Path) -> str:
        try:
            if path.is_symlink():
                raise FastEmbedA1V2Error("A1 V2 approval cannot be a symlink")
            content = path.read_bytes()
            if len(content) > MAX_APPROVAL_BYTES:
                raise FastEmbedA1V2Error("A1 V2 approval exceeds size limit")
            FastEmbedA1V2Approval.model_validate_json(content)
            if path.absolute() != (self.project_root / A1_APPROVAL_PATH).absolute():
                raise FastEmbedA1V2Error("A1 V2 approval is outside its exact path")
            return hashlib.sha256(content).hexdigest()
        except (OSError, ValidationError) as error:
            raise FastEmbedA1V2Error("invalid A1 V2 approval") from error

    def _validate_frozen_inputs(self) -> None:
        for relative, digest in FROZEN_INPUT_SHA256.items():
            path = self.project_root / relative
            try:
                if (
                    path.is_symlink()
                    or hashlib.sha256(path.read_bytes()).hexdigest() != digest
                ):
                    raise FastEmbedA1V2Error(f"frozen A1 V2 input changed: {relative}")
            except OSError as error:
                raise FastEmbedA1V2Error(
                    f"could not read frozen A1 V2 input: {relative}"
                ) from error
        r1 = FastEmbedR1EvidenceStore(self.project_root / R1_EVIDENCE_PATH).load()
        if (
            r1.evidence_sha256 != R1_EVIDENCE_SHA256
            or r1.evidence.status.value != "passed"
            or r1.evidence.execution.commit != PINNED_COMMIT
        ):
            raise FastEmbedA1V2Error("R1 evidence does not authorize A1 V2")
        v1_snapshot = self.project_root / V1_SNAPSHOT_PATH
        if v1_snapshot.is_symlink() or not v1_snapshot.is_dir():
            raise FastEmbedA1V2Error("retained A1 V1 snapshot identity changed")
        try:
            if any(v1_snapshot.iterdir()):
                raise FastEmbedA1V2Error("retained A1 V1 snapshot is no longer empty")
        except OSError as error:
            raise FastEmbedA1V2Error(
                "retained A1 V1 snapshot cannot be read"
            ) from error

    def _validate_preconditions(self) -> None:
        for path in (
            self.project_root / STAGING_PATH,
            self.project_root / FINAL_CACHE_PATH,
            self.default_cache_path,
            self.project_root / A1_EVIDENCE_PATH,
        ):
            if path.exists() or path.is_symlink():
                raise FastEmbedA1V2Error(
                    "A1 V2 requires staging, cache, and evidence paths absent"
                )

    def _validate_postconditions(self, execution: A1V2Execution) -> None:
        for path in (self.project_root / FINAL_CACHE_PATH, self.default_cache_path):
            if path.exists() or path.is_symlink():
                raise FastEmbedA1V2Error("A1 V2 changed an admitted/default cache")
        staging = self.project_root / STAGING_PATH
        if staging.is_symlink():
            raise FastEmbedA1V2Error("A1 V2 staging root cannot be a symlink")
        if (
            execution.passed()
            and not (self.project_root / STAGING_SNAPSHOT_PATH).is_dir()
        ):
            raise FastEmbedA1V2Error("passing A1 V2 lacks its exact snapshot")


def _open_restricted_v2(
    request: Request, timeout: float
) -> tuple[Any, FastEmbedA1RedirectPolicy]:
    policy = FastEmbedA1RedirectPolicy()
    response = build_opener(RestrictedA1RedirectHandler(policy)).open(
        request, timeout=timeout
    )
    return response, policy


class HuggingFaceA1V2Backend:
    def __init__(
        self,
        project_root: Path,
        *,
        opener: Callable[
            [Request, float], tuple[Any, FastEmbedA1RedirectPolicy]
        ] = _open_restricted_v2,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.project_root = project_root.resolve()
        self.opener = opener
        self.clock = clock

    def execute(self) -> A1V2Execution:
        started_at = self.clock()
        results = [HuggingFaceA1Backend._pending(spec) for spec in A1_FILE_SPECS]
        request_count = 0
        stop_reasons: tuple[str, ...] = ()
        try:
            snapshot = self.project_root / STAGING_SNAPSHOT_PATH
            snapshot.mkdir(parents=True, exist_ok=False)
            if snapshot.is_symlink():
                raise FastEmbedA1V2Error("A1 V2 snapshot cannot be a symlink")
            for index, spec in enumerate(A1_FILE_SPECS):
                request_count += 1
                try:
                    results[index] = self._download(snapshot, spec)
                except (
                    FastEmbedA1V2Error,
                    FastEmbedA1Error,
                    RedirectPolicyError,
                    HTTPError,
                    URLError,
                    TimeoutError,
                    OSError,
                ):
                    partial = snapshot / f".{spec.path}.part"
                    bytes_written = partial.stat().st_size if partial.is_file() else 0
                    results[index] = HuggingFaceA1Backend._incomplete(
                        spec, A1FileStatus.FAILED, bytes_written
                    )
                    raise
            HuggingFaceA1Backend._validate_snapshot(snapshot, results)
        except (
            FastEmbedA1V2Error,
            FastEmbedA1Error,
            RedirectPolicyError,
            HTTPError,
            URLError,
            TimeoutError,
            OSError,
        ) as error:
            stop_reasons = (self._safe_reason(error),)
        return A1V2Execution(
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
                "User-Agent": "kri-m17-a1-v2/1.0",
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
            response, policy = self.opener(request, DOWNLOAD_TIMEOUT_SECONDS)
            with response:
                policy.validate_final_url(response.geturl())
                if getattr(response, "status", None) != 200:
                    raise FastEmbedA1V2Error("A1 V2 download returned non-200 status")
                content_length = response.headers.get("Content-Length")
                if content_length is not None and (
                    not content_length.isdigit() or int(content_length) != spec.size
                ):
                    raise FastEmbedA1V2Error("A1 V2 content length differs from R1")
                with partial.open("xb") as handle:
                    while True:
                        chunk = response.read(DOWNLOAD_CHUNK_BYTES)
                        if not chunk:
                            break
                        if not isinstance(chunk, bytes):
                            raise FastEmbedA1V2Error(
                                "A1 V2 download returned non-byte content"
                            )
                        written += len(chunk)
                        if written > spec.size:
                            raise FastEmbedA1V2Error(
                                "A1 V2 download exceeds exact byte bound"
                            )
                        sha256.update(chunk)
                        git_blob_sha1.update(chunk)
                        handle.write(chunk)
                    handle.flush()
                    os.fsync(handle.fileno())
            if written != spec.size:
                raise FastEmbedA1V2Error("A1 V2 download is shorter than R1 size")
            sha256_value = sha256.hexdigest()
            git_value = git_blob_sha1.hexdigest()
            if spec.integrity_kind is IntegrityKind.LFS_SHA256:
                if sha256_value != spec.upstream_identifier:
                    raise FastEmbedA1V2Error("A1 V2 model LFS SHA-256 mismatch")
                accepted_git: str | None = None
            else:
                if git_value != spec.upstream_identifier:
                    raise FastEmbedA1V2Error("A1 V2 Git blob identity mismatch")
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
            raise FastEmbedA1V2Error(
                f"A1 V2 download returned HTTP status {error.code}"
            ) from error
        except (URLError, TimeoutError, OSError) as error:
            raise FastEmbedA1V2Error(
                "A1 V2 download transport or storage failed"
            ) from error

    @staticmethod
    def _safe_reason(error: BaseException) -> str:
        if isinstance(error, RedirectPolicyError):
            message = f"A1 V2 redirect stopped: {error.code.value}"
        elif isinstance(error, (FastEmbedA1V2Error, FastEmbedA1Error)):
            message = str(error)
        elif isinstance(error, OSError):
            message = "A1 V2 acquisition storage failed"
        else:
            message = "A1 V2 acquisition failed"
        return redact_sensitive_text(message)[:500]
