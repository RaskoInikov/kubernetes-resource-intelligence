"""Approval-gated M17 FastEmbed R1 metadata resolution and evidence."""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Callable
from contextlib import suppress
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal, Protocol, cast
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from kri.compatibility import canonical_json_digest
from kri.safety import redact_sensitive_text

PLAN_ID = "m17-fastembed-model-acquisition-20261125-v1"
PLAN_PATH = Path("docs/M17_FASTEMBED_MODEL_ACQUISITION_PLAN_V1.md")
PLAN_SHA256 = "6c67442889170cad5481e1a5d656f39e03cc0462352f4081308375e036bd7569"
R1_ID = "m17-fastembed-r1-20261125-v1"
APPROVAL_ID = "m17-fastembed-r1-approval-20261125-v1"
REPOSITORY = "Qdrant/all-MiniLM-L6-v2-onnx"
MODEL_API_URL = f"https://huggingface.co/api/models/{REPOSITORY}?expand[]=sha"
TREE_API_PREFIX = f"https://huggingface.co/api/models/{REPOSITORY}/tree/"
R1_ROOT = Path(".kri-state/model-acquisition")
APPROVAL_PATH = R1_ROOT / "approvals" / f"{R1_ID}.json"
EVIDENCE_PATH = R1_ROOT / "evidence" / f"{R1_ID}.json"
STAGING_PATH = R1_ROOT / "staging" / "m17-fastembed-model-acquisition-20261125-v1"
FINAL_CACHE_PATH = Path(".kri-state/model-cache/fastembed-0.9.1")
DEFAULT_CACHE_PATH = Path("/tmp/fastembed_cache")
MAX_APPROVAL_BYTES = 32 * 1024
MAX_EVIDENCE_BYTES = 128 * 1024
MAX_RESPONSE_BYTES = 1024 * 1024
MAX_TREE_ENTRIES = 10_000
REQUEST_TIMEOUT_SECONDS = 15

PERMITTED_PATHS = (
    "model.onnx",
    "tokenizer.json",
    "tokenizer_config.json",
    "config.json",
    "special_tokens_map.json",
    "preprocessor_config.json",
)
MANDATORY_PATHS = frozenset(PERMITTED_PATHS[:3])
APPROVAL_SCOPE = (
    "R1: resolve the default revision of Qdrant/all-MiniLM-L6-v2-onnx once "
    "using read-only Hugging Face metadata; list repository-tree metadata once "
    "at the returned immutable commit; retain records only for model.onnx, "
    "tokenizer.json, tokenizer_config.json, config.json, special_tokens_map.json, "
    "and preprocessor_config.json; persist one bounded create-only R1 identity "
    "record; stop without file-content download, cache creation, FastEmbed "
    "initialization, A1, A2, or reconstruction."
)

FROZEN_FILE_SHA256 = {
    PLAN_PATH.as_posix(): PLAN_SHA256,
    (
        ".venv/lib/python3.13/site-packages/fastembed/text/"
        "pooled_normalized_embedding.py"
    ): "09f7a49f1d037e2b7e9a5d73e4a8423b89527e6e48bdd2315593538d4cd5a834",
    (
        ".venv/lib/python3.13/site-packages/fastembed/common/model_management.py"
    ): "97d41fcecba2e68d74fd20dbda1a10308f0d4a6218b71b9cedd39445d1a7be09",
    (
        ".venv/lib/python3.13/site-packages/fastembed/common/utils.py"
    ): "55a9f14e2c4c82b119823d863e02c848c00741ba000c62aad0cb31c9078198eb",
    (
        ".venv/lib/python3.13/site-packages/fastembed/text/text_embedding.py"
    ): "1d1919111271933c168c7476189cace78a324b14ef64d3300cabcdac95126fb4",
    (
        ".venv/lib/python3.13/site-packages/fastembed-0.9.1.dist-info/METADATA"
    ): "90d4c8dc5eb54c1faef2e543edf2e4ee862a58113890ac45b4d64325e1f98e31",
    (
        ".venv/lib/python3.13/site-packages/huggingface_hub/_snapshot_download.py"
    ): "951b59344ac705da2083959de19d02a644a379a1fc119147062881a181f0978f",
}

_COMMIT_PATTERN = re.compile(r"^[0-9a-f]{40}$")
_UPSTREAM_ID_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,200}$")


class FastEmbedR1Error(RuntimeError):
    """R1 cannot safely resolve or persist upstream metadata."""


class R1Status(StrEnum):
    PASSED = "passed"
    STOPPED = "stopped"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class FastEmbedR1Approval(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    approval_id: str
    r1_id: str
    plan_id: str
    plan_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    gate: Literal["R1"]
    repository: str
    approver: str = Field(min_length=1, max_length=200)
    approved_at: datetime
    scope: str = Field(max_length=1000)

    @model_validator(mode="after")
    def binds_exact_r1(self) -> FastEmbedR1Approval:
        if (
            self.approval_id != APPROVAL_ID
            or self.r1_id != R1_ID
            or self.plan_id != PLAN_ID
            or self.plan_sha256 != PLAN_SHA256
            or self.repository != REPOSITORY
            or self.scope != APPROVAL_SCOPE
        ):
            raise ValueError("approval does not bind the exact frozen R1 scope")
        if self.approved_at.tzinfo is None:
            raise ValueError("approval timestamp must include a timezone")
        return self


class R1PathMetadata(StrictModel):
    path: str
    present: bool
    size: int | None = Field(default=None, ge=0)
    upstream_identifier: str | None = Field(default=None, max_length=200)
    lfs_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def path_result_is_consistent(self) -> R1PathMetadata:
        if self.path not in PERMITTED_PATHS:
            raise ValueError("R1 path is outside the exact allowlist")
        if self.present:
            if self.size is None or self.upstream_identifier is None:
                raise ValueError("present R1 path lacks size or upstream identifier")
            if not _UPSTREAM_ID_PATTERN.fullmatch(self.upstream_identifier):
                raise ValueError("R1 upstream identifier is invalid")
        elif any(
            value is not None
            for value in (self.size, self.upstream_identifier, self.lfs_sha256)
        ):
            raise ValueError("absent R1 path cannot carry file metadata")
        return self


class R1Execution(StrictModel):
    started_at: datetime
    ended_at: datetime
    repository: Literal["Qdrant/all-MiniLM-L6-v2-onnx"] = "Qdrant/all-MiniLM-L6-v2-onnx"
    revision_resolution_count: int = Field(ge=0, le=1)
    tree_listing_count: int = Field(ge=0, le=1)
    commit: str | None = Field(default=None, pattern=r"^[0-9a-f]{40}$")
    tree_entry_count: int = Field(ge=0, le=MAX_TREE_ENTRIES)
    external_data_candidate_count: int = Field(ge=0, le=MAX_TREE_ENTRIES)
    paths: tuple[R1PathMetadata, ...]
    stop_reasons: tuple[str, ...] = ()

    @model_validator(mode="after")
    def execution_is_bounded(self) -> R1Execution:
        if self.started_at.tzinfo is None or self.ended_at.tzinfo is None:
            raise ValueError("R1 timestamps must include a timezone")
        if self.ended_at < self.started_at:
            raise ValueError("R1 cannot end before it starts")
        if tuple(item.path for item in self.paths) != PERMITTED_PATHS:
            raise ValueError("R1 must record each permitted path exactly once in order")
        for reason in self.stop_reasons:
            if (
                not reason
                or len(reason) > 500
                or redact_sensitive_text(reason) != reason
            ):
                raise ValueError("R1 stop reason is not bounded and redacted")
        return self

    def passed(self) -> bool:
        by_path = {item.path: item for item in self.paths}
        return (
            self.revision_resolution_count == 1
            and self.tree_listing_count == 1
            and self.commit is not None
            and all(by_path[path].present for path in MANDATORY_PATHS)
            and self.external_data_candidate_count == 0
            and not self.stop_reasons
        )


class FastEmbedR1Evidence(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    r1_id: Literal["m17-fastembed-r1-20261125-v1"] = "m17-fastembed-r1-20261125-v1"
    plan_id: Literal["m17-fastembed-model-acquisition-20261125-v1"] = (
        "m17-fastembed-model-acquisition-20261125-v1"
    )
    plan_sha256: Literal[
        "6c67442889170cad5481e1a5d656f39e03cc0462352f4081308375e036bd7569"
    ] = "6c67442889170cad5481e1a5d656f39e03cc0462352f4081308375e036bd7569"
    approval_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    status: R1Status
    execution: R1Execution

    @model_validator(mode="after")
    def evidence_is_consistent(self) -> FastEmbedR1Evidence:
        if (self.status is R1Status.PASSED) != self.execution.passed():
            raise ValueError("R1 status does not match metadata execution")
        return self


class FastEmbedR1Envelope(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    evidence: FastEmbedR1Evidence

    @model_validator(mode="after")
    def digest_matches(self) -> FastEmbedR1Envelope:
        if canonical_json_digest(self.evidence) != self.evidence_sha256:
            raise ValueError("R1 evidence digest does not match")
        return self


class R1MetadataBackend(Protocol):
    def execute(self) -> R1Execution: ...


class FastEmbedR1EvidenceStore:
    """Create-only, bounded, digest-validating storage for the one R1 record."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def save(self, evidence: FastEmbedR1Evidence) -> Path:
        envelope = FastEmbedR1Envelope(
            evidence_sha256=canonical_json_digest(evidence), evidence=evidence
        )
        content = envelope.model_dump_json(indent=2) + "\n"
        if len(content.encode()) > MAX_EVIDENCE_BYTES:
            raise FastEmbedR1Error("R1 evidence exceeds size limit")
        temporary = self.path.with_name(f".{self.path.name}.{uuid4().hex}.tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.parent.is_symlink():
                raise FastEmbedR1Error("R1 evidence root cannot be a symlink")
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
            raise FastEmbedR1Error(
                "could not persist create-only R1 evidence"
            ) from error
        return self.path

    def load(self) -> FastEmbedR1Envelope:
        try:
            if self.path.is_symlink():
                raise FastEmbedR1Error("R1 evidence cannot be a symlink")
            if self.path.stat().st_size > MAX_EVIDENCE_BYTES:
                raise FastEmbedR1Error("R1 evidence exceeds size limit")
            return FastEmbedR1Envelope.model_validate_json(
                self.path.read_text(encoding="utf-8")
            )
        except FileNotFoundError as error:
            raise FastEmbedR1Error("R1 evidence does not exist") from error
        except (OSError, ValidationError) as error:
            raise FastEmbedR1Error("invalid R1 evidence") from error


class FastEmbedR1Runner:
    """Validate exact R1 approval, execute metadata only, and persist evidence."""

    def __init__(
        self,
        project_root: Path,
        backend: R1MetadataBackend,
        *,
        default_cache_path: Path = DEFAULT_CACHE_PATH,
    ) -> None:
        self.project_root = project_root.resolve()
        self.backend = backend
        self.default_cache_path = default_cache_path

    def run(self, approval_path: Path) -> FastEmbedR1Envelope:
        approval, approval_sha256 = self._load_approval(approval_path)
        del approval
        self._validate_preconditions()
        evidence_path = self.project_root / EVIDENCE_PATH
        if evidence_path.exists() or evidence_path.is_symlink():
            raise FastEmbedR1Error("R1 evidence already exists")
        execution = self.backend.execute()
        self._validate_preconditions()
        evidence = FastEmbedR1Evidence(
            approval_sha256=approval_sha256,
            status=R1Status.PASSED if execution.passed() else R1Status.STOPPED,
            execution=execution,
        )
        store = FastEmbedR1EvidenceStore(evidence_path)
        store.save(evidence)
        return store.load()

    def _load_approval(self, path: Path) -> tuple[FastEmbedR1Approval, str]:
        try:
            if path.is_symlink():
                raise FastEmbedR1Error("R1 approval cannot be a symlink")
            content = path.read_bytes()
            if len(content) > MAX_APPROVAL_BYTES:
                raise FastEmbedR1Error("R1 approval exceeds size limit")
            approval = FastEmbedR1Approval.model_validate_json(content)
            expected = self.project_root / APPROVAL_PATH
            approval_root = self.project_root / R1_ROOT / "approvals"
            if (self.project_root / R1_ROOT).is_symlink() or approval_root.is_symlink():
                raise FastEmbedR1Error("R1 approval roots cannot be symlinks")
            if path.absolute() != expected.absolute():
                raise FastEmbedR1Error("R1 approval is outside its exact path")
            return approval, hashlib.sha256(content).hexdigest()
        except (OSError, ValidationError) as error:
            raise FastEmbedR1Error("invalid R1 approval") from error

    def _validate_preconditions(self) -> None:
        for relative, digest in FROZEN_FILE_SHA256.items():
            path = self.project_root / relative
            try:
                if (
                    path.is_symlink()
                    or hashlib.sha256(path.read_bytes()).hexdigest() != digest
                ):
                    raise FastEmbedR1Error(f"frozen R1 input changed: {relative}")
            except OSError as error:
                raise FastEmbedR1Error(
                    f"could not read frozen R1 input: {relative}"
                ) from error
        for path in (
            self.project_root / STAGING_PATH,
            self.project_root / FINAL_CACHE_PATH,
            self.default_cache_path,
        ):
            if path.exists() or path.is_symlink():
                raise FastEmbedR1Error(
                    "R1 requires every model cache path to be absent"
                )
        evidence_root = self.project_root / R1_ROOT / "evidence"
        if (self.project_root / R1_ROOT).is_symlink() or evidence_root.is_symlink():
            raise FastEmbedR1Error("R1 evidence roots cannot be symlinks")


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        del args, kwargs
        return None


def _open_no_redirect(request: Request, timeout: float) -> Any:
    return build_opener(_NoRedirect).open(request, timeout=timeout)


class HuggingFaceR1MetadataBackend:
    """Perform only the two exact, bounded Hugging Face metadata requests."""

    def __init__(
        self,
        *,
        opener: Callable[[Request, float], Any] = _open_no_redirect,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.opener = opener
        self.clock = clock

    def execute(self) -> R1Execution:
        started_at = self.clock()
        revision_count = 0
        tree_count = 0
        commit: str | None = None
        tree_entry_count = 0
        external_count = 0
        paths = self._absent_paths()
        reasons: tuple[str, ...] = ()
        try:
            revision_count = 1
            model_info = self._request_json(MODEL_API_URL)
            if not isinstance(model_info, dict):
                raise FastEmbedR1Error("model metadata must be a JSON object")
            candidate = model_info.get("sha")
            if not isinstance(candidate, str) or not _COMMIT_PATTERN.fullmatch(
                candidate
            ):
                raise FastEmbedR1Error("model metadata lacks an immutable commit")
            commit = candidate
            tree_url = f"{TREE_API_PREFIX}{commit}?recursive=true&expand=true"
            tree_count = 1
            tree = self._request_json(tree_url)
            if not isinstance(tree, list):
                raise FastEmbedR1Error("tree metadata must be a JSON array")
            if len(tree) > MAX_TREE_ENTRIES:
                raise FastEmbedR1Error("tree metadata exceeds entry limit")
            tree_entry_count = len(tree)
            paths, external_count = self._path_metadata(tree)
            missing = sorted(
                path
                for path in MANDATORY_PATHS
                if not paths[PERMITTED_PATHS.index(path)].present
            )
            if missing:
                raise FastEmbedR1Error("tree metadata lacks a mandatory permitted path")
            if external_count:
                raise FastEmbedR1Error(
                    "tree metadata contains an external-data candidate"
                )
        except (
            FastEmbedR1Error,
            HTTPError,
            URLError,
            TimeoutError,
            OSError,
            ValidationError,
        ) as error:
            reasons = (self._safe_reason(error),)
        return R1Execution(
            started_at=started_at,
            ended_at=self.clock(),
            revision_resolution_count=revision_count,
            tree_listing_count=tree_count,
            commit=commit,
            tree_entry_count=tree_entry_count,
            external_data_candidate_count=external_count,
            paths=paths,
            stop_reasons=reasons,
        )

    def _request_json(self, url: str) -> object:
        if url != MODEL_API_URL and not (
            url.startswith(TREE_API_PREFIX)
            and re.fullmatch(
                rf"{re.escape(TREE_API_PREFIX)}[0-9a-f]{{40}}\?recursive=true&expand=true",
                url,
            )
        ):
            raise FastEmbedR1Error("metadata URL is outside the exact R1 allowlist")
        request = Request(
            url,
            method="GET",
            headers={"Accept": "application/json", "User-Agent": "kri-m17-r1/1.0"},
        )
        try:
            with self.opener(request, REQUEST_TIMEOUT_SECONDS) as response:
                if response.geturl() != url:
                    raise FastEmbedR1Error("metadata request redirected")
                if getattr(response, "status", None) != 200:
                    raise FastEmbedR1Error("metadata request returned a non-200 status")
                content_type = response.headers.get("Content-Type", "")
                if not content_type.lower().startswith("application/json"):
                    raise FastEmbedR1Error("metadata response is not JSON")
                if response.headers.get("Link"):
                    raise FastEmbedR1Error("metadata response requires pagination")
                content_length = response.headers.get("Content-Length")
                if content_length is not None and (
                    not content_length.isdigit()
                    or int(content_length) > MAX_RESPONSE_BYTES
                ):
                    raise FastEmbedR1Error("metadata response has an invalid size")
                content = cast(bytes, response.read(MAX_RESPONSE_BYTES + 1))
        except HTTPError as error:
            raise FastEmbedR1Error(
                f"metadata request returned HTTP status {error.code}"
            ) from error
        except (URLError, TimeoutError, OSError) as error:
            raise FastEmbedR1Error("metadata request transport failed") from error
        if len(content) > MAX_RESPONSE_BYTES:
            raise FastEmbedR1Error("metadata response exceeds size limit")
        try:
            return json.loads(content.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise FastEmbedR1Error("metadata response contains invalid JSON") from error

    @staticmethod
    def _path_metadata(tree: list[object]) -> tuple[tuple[R1PathMetadata, ...], int]:
        found: dict[str, R1PathMetadata] = {}
        external_count = 0
        for raw in tree:
            if not isinstance(raw, dict):
                raise FastEmbedR1Error("tree entry must be a JSON object")
            path = raw.get("path")
            if not isinstance(path, str):
                raise FastEmbedR1Error("tree entry lacks a path")
            lowered = path.lower()
            if lowered.endswith((".onnx_data", ".onnx.data", ".data")):
                external_count += 1
            if path not in PERMITTED_PATHS:
                continue
            if path in found:
                raise FastEmbedR1Error("tree metadata duplicates a permitted path")
            size = raw.get("size")
            identifier = raw.get("oid") or raw.get("blob_id")
            lfs = raw.get("lfs")
            lfs_sha256: str | None = None
            if isinstance(lfs, dict):
                lfs_oid = lfs.get("oid")
                if isinstance(lfs_oid, str):
                    identifier = lfs_oid
                    normalized = lfs_oid.removeprefix("sha256:")
                    if re.fullmatch(r"[0-9a-f]{64}", normalized):
                        lfs_sha256 = normalized
            if not isinstance(size, int) or isinstance(size, bool) or size < 0:
                raise FastEmbedR1Error("permitted path has an invalid size")
            if not isinstance(identifier, str):
                raise FastEmbedR1Error("permitted path lacks an upstream identifier")
            found[path] = R1PathMetadata(
                path=path,
                present=True,
                size=size,
                upstream_identifier=identifier,
                lfs_sha256=lfs_sha256,
            )
        return tuple(
            found.get(path, R1PathMetadata(path=path, present=False))
            for path in PERMITTED_PATHS
        ), external_count

    @staticmethod
    def _absent_paths() -> tuple[R1PathMetadata, ...]:
        return tuple(
            R1PathMetadata(path=path, present=False) for path in PERMITTED_PATHS
        )

    @staticmethod
    def _safe_reason(error: BaseException) -> str:
        if isinstance(error, FastEmbedR1Error):
            message = str(error)
        else:
            message = "metadata operation failed"
        return redact_sensitive_text(message)[:500]
