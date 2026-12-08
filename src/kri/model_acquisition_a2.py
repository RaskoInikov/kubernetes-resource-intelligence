"""Approval-gated admission of the immutable A1 V2 snapshot into FastEmbed cache."""

from __future__ import annotations

import hashlib
import os
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import Field, ValidationError, model_validator

from kri.compatibility import canonical_json_digest
from kri.model_acquisition import FINAL_CACHE_PATH, StrictModel
from kri.model_acquisition_a1 import PINNED_COMMIT as COMMIT
from kri.model_acquisition_a1 import REPOSITORY
from kri.model_acquisition_a1_v2 import (
    A1_EVIDENCE_PATH,
    PLAN_ID,
    PLAN_PATH,
    PLAN_SHA256,
    STAGING_PATH,
    STAGING_SNAPSHOT_PATH,
    FastEmbedA1V2EvidenceStore,
)

__all__ = [
    "A1_EVIDENCE_PATH",
    "COMMIT",
    "PLAN_ID",
    "PLAN_SHA256",
    "REPOSITORY",
    "STAGING_SNAPSHOT_PATH",
]

A1_EVIDENCE_SHA256 = "c6f71b0db906adedb39c7581635fc62ddd61b797e1d4501b38bc08f415586f3f"
A1_EVIDENCE_FILE_SHA256 = (
    "62351cc46097bf7ec4fa376a8e7a0a883d1ec3bbf5cf56aa7b897066371a2ca5"
)
A2_ID = "m17-fastembed-a2-20261126-v1"
APPROVAL_ID = "m17-fastembed-a2-approval-20261126-v1"
APPROVAL_PATH = Path(".kri-state/model-acquisition/approvals") / f"{A2_ID}.json"
EVIDENCE_PATH = Path(".kri-state/model-acquisition/evidence") / f"{A2_ID}.json"
REPOSITORY_DIRECTORY = "models--Qdrant--all-MiniLM-L6-v2-onnx"
REFERENCE_PATH = Path(REPOSITORY_DIRECTORY) / "refs" / "main"
ADMITTED_SNAPSHOT_PATH = Path(REPOSITORY_DIRECTORY) / "snapshots" / COMMIT
MAX_APPROVAL_BYTES = 32 * 1024
MAX_EVIDENCE_BYTES = 128 * 1024
CORE_PATH = Path("src/kri/model_acquisition_a2.py")
CLI_PATH = Path("scripts/run_m17_fastembed_a2.py")
CLI_SHA256 = "570eb30283c51a9223da67a8caad841ad13f8abe6bdae5920f0d6c57e0906410"

FILE_IDENTITIES = {
    "model.onnx": (
        90387630,
        "bbd7b466f6d58e646fdc2bd5fd67b2f5e93c0b687011bd4548c420f7bd46f0c5",
    ),
    "tokenizer.json": (
        711649,
        "851ca67100d372ca3ae031a6abd168f53489eebfd7d89523f35c5c9b4d372c3c",
    ),
    "tokenizer_config.json": (
        1412,
        "abda01c8c14c5151ae498aceb30db406d6b91242c394fd88d3b6fd5a63a101e6",
    ),
    "config.json": (
        650,
        "1b4d8e2a3988377ed8b519a31d8d31025a25f1c5f8606998e8014111438efcd7",
    ),
    "special_tokens_map.json": (
        695,
        "5d5b662e421ea9fac075174bb0688ee0d9431699900b90662acd44b2a350503a",
    ),
}
RUNTIME_IDENTITIES = {
    (
        ".venv/lib/python3.13/site-packages/fastembed/common/model_management.py"
    ): "97d41fcecba2e68d74fd20dbda1a10308f0d4a6218b71b9cedd39445d1a7be09",
    (
        ".venv/lib/python3.13/site-packages/fastembed/text/"
        "pooled_normalized_embedding.py"
    ): "09f7a49f1d037e2b7e9a5d73e4a8423b89527e6e48bdd2315593538d4cd5a834",
    (
        ".venv/lib/python3.13/site-packages/fastembed/text/text_embedding.py"
    ): "1d1919111271933c168c7476189cace78a324b14ef64d3300cabcdac95126fb4",
    (
        ".venv/lib/python3.13/site-packages/fastembed/common/utils.py"
    ): "55a9f14e2c4c82b119823d863e02c848c00741ba000c62aad0cb31c9078198eb",
    (
        ".venv/lib/python3.13/site-packages/fastembed-0.9.1.dist-info/METADATA"
    ): "90d4c8dc5eb54c1faef2e543edf2e4ee862a58113890ac45b4d64325e1f98e31",
    (
        ".venv/lib/python3.13/site-packages/huggingface_hub/_snapshot_download.py"
    ): "951b59344ac705da2083959de19d02a644a379a1fc119147062881a181f0978f",
}
APPROVAL_SCOPE = (
    "A2: revalidate the immutable passing A1 V2 evidence and five staged files; "
    "write only refs/main in the owned staging root; atomically rename that complete "
    "root to .kri-state/model-cache/fastembed-0.9.1; statically verify the exact "
    "FastEmbed 0.9.1 offline cache layout; persist one bounded create-only A2 "
    "evidence record; stop without model initialization, embedding, Qdrant access, "
    "A1 retry, reconstruction, service startup, or cleanup."
)


class FastEmbedA2Error(RuntimeError):
    """A2 cannot safely admit or verify the frozen cache."""


class A2File(StrictModel):
    path: str
    size: int = Field(ge=1)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class FastEmbedA2Approval(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    approval_id: str
    a2_id: str
    plan_id: str
    plan_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    gate: Literal["A2"]
    repository: str
    commit: str
    a1_evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    a1_evidence_file_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    runner_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    cli_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    files: tuple[A2File, ...]
    approver: str = Field(min_length=1, max_length=200)
    approved_at: datetime
    scope: str = Field(max_length=1500)

    @model_validator(mode="after")
    def exact_scope(self) -> FastEmbedA2Approval:
        expected = tuple(
            A2File(path=path, size=size, sha256=digest)
            for path, (size, digest) in FILE_IDENTITIES.items()
        )
        if (
            self.approval_id != APPROVAL_ID
            or self.a2_id != A2_ID
            or self.plan_id != PLAN_ID
            or self.plan_sha256 != PLAN_SHA256
            or self.repository != REPOSITORY
            or self.commit != COMMIT
            or self.a1_evidence_sha256 != A1_EVIDENCE_SHA256
            or self.a1_evidence_file_sha256 != A1_EVIDENCE_FILE_SHA256
            or self.cli_sha256 != CLI_SHA256
            or self.files != expected
            or self.scope != APPROVAL_SCOPE
        ):
            raise ValueError("approval does not bind the exact frozen A2 scope")
        if self.approved_at.tzinfo is None:
            raise ValueError("approval timestamp must include a timezone")
        return self


class FastEmbedA2Evidence(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    a2_id: Literal["m17-fastembed-a2-20261126-v1"] = "m17-fastembed-a2-20261126-v1"
    plan_id: Literal["m17-fastembed-model-acquisition-20261126-v2"] = (
        "m17-fastembed-model-acquisition-20261126-v2"
    )
    plan_sha256: Literal[
        "20d9df16d7adda551f667bc53c528e3161f4cdeadfe6e75cc3f1843e51bbc54c"
    ] = "20d9df16d7adda551f667bc53c528e3161f4cdeadfe6e75cc3f1843e51bbc54c"
    a1_evidence_sha256: Literal[
        "c6f71b0db906adedb39c7581635fc62ddd61b797e1d4501b38bc08f415586f3f"
    ] = "c6f71b0db906adedb39c7581635fc62ddd61b797e1d4501b38bc08f415586f3f"
    approval_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    runner_sha256: str
    cli_sha256: str
    status: Literal["passed", "stopped"]
    started_at: datetime
    ended_at: datetime
    repository: Literal["Qdrant/all-MiniLM-L6-v2-onnx"] = "Qdrant/all-MiniLM-L6-v2-onnx"
    commit: Literal["d13954661f83248295ba75c1ed411eef3b7b936e"] = (
        "d13954661f83248295ba75c1ed411eef3b7b936e"
    )
    final_cache: Literal[".kri-state/model-cache/fastembed-0.9.1"] = (
        ".kri-state/model-cache/fastembed-0.9.1"
    )
    compatibility_mode: Literal["static_fastembed_0.9.1_no_import"] = (
        "static_fastembed_0.9.1_no_import"
    )
    atomic_rename_completed: bool
    files: tuple[A2File, ...]
    stop_reasons: tuple[str, ...] = ()

    @model_validator(mode="after")
    def consistent(self) -> FastEmbedA2Evidence:
        if self.ended_at < self.started_at:
            raise ValueError("A2 timestamps are reversed")
        if self.status == "passed" and (
            not self.atomic_rename_completed or self.stop_reasons
        ):
            raise ValueError("passing A2 evidence is inconsistent")
        if self.status == "stopped" and not self.stop_reasons:
            raise ValueError("stopped A2 evidence needs a reason")
        return self


class FastEmbedA2Envelope(StrictModel):
    schema_version: Literal["1.0"] = "1.0"
    evidence_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    evidence: FastEmbedA2Evidence

    @model_validator(mode="after")
    def digest_matches(self) -> FastEmbedA2Envelope:
        if canonical_json_digest(self.evidence) != self.evidence_sha256:
            raise ValueError("A2 evidence digest does not match")
        return self


class FastEmbedA2EvidenceStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def save(self, evidence: FastEmbedA2Evidence) -> FastEmbedA2Envelope:
        envelope = FastEmbedA2Envelope(
            evidence_sha256=canonical_json_digest(evidence), evidence=evidence
        )
        content = envelope.model_dump_json(indent=2) + "\n"
        if len(content.encode()) > MAX_EVIDENCE_BYTES:
            raise FastEmbedA2Error("A2 evidence exceeds size limit")
        temporary = self.path.with_name(f".{self.path.name}.{uuid4().hex}.tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.path.parent.is_symlink():
                raise FastEmbedA2Error("A2 evidence root cannot be a symlink")
            with temporary.open("x", encoding="utf-8") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.link(temporary, self.path)
            temporary.unlink()
        except OSError as error:
            with suppress(OSError):
                temporary.unlink(missing_ok=True)
            raise FastEmbedA2Error(
                "could not persist create-only A2 evidence"
            ) from error
        return envelope

    def load(self) -> FastEmbedA2Envelope:
        try:
            if self.path.is_symlink() or self.path.stat().st_size > MAX_EVIDENCE_BYTES:
                raise FastEmbedA2Error("unsafe A2 evidence")
            return FastEmbedA2Envelope.model_validate_json(self.path.read_bytes())
        except FileNotFoundError as error:
            raise FastEmbedA2Error("A2 evidence does not exist") from error
        except (OSError, ValidationError) as error:
            raise FastEmbedA2Error("invalid A2 evidence") from error


class FastEmbedCacheLayoutValidator:
    """Static compatibility check that never imports or constructs FastEmbed."""

    def __init__(self, project_root: Path) -> None:
        self.project_root = project_root

    def validate(self, cache_root: Path) -> tuple[A2File, ...]:
        self._validate_runtime()
        if cache_root.is_symlink() or not cache_root.is_dir():
            raise FastEmbedA2Error("admitted cache root is unsafe or absent")
        repo = cache_root / REPOSITORY_DIRECTORY
        reference = cache_root / REFERENCE_PATH
        snapshot = cache_root / ADMITTED_SNAPSHOT_PATH
        if repo.is_symlink() or snapshot.is_symlink() or not snapshot.is_dir():
            raise FastEmbedA2Error("admitted repository layout is unsafe")
        try:
            if (
                reference.is_symlink()
                or reference.read_text(encoding="ascii") != COMMIT
            ):
                raise FastEmbedA2Error("refs/main does not bind the pinned commit")
        except (OSError, UnicodeDecodeError) as error:
            raise FastEmbedA2Error("refs/main cannot be validated") from error
        allowed = {Path(path) for path in FILE_IDENTITIES}
        discovered = {
            path.relative_to(snapshot)
            for path in snapshot.rglob("*")
            if path.is_file() or path.is_symlink()
        }
        if discovered != allowed:
            raise FastEmbedA2Error("admitted snapshot path set differs from A1 V2")
        files = tuple(_validate_file(snapshot / path, path) for path in FILE_IDENTITIES)
        extra_repo_paths = {
            path.relative_to(repo)
            for path in repo.rglob("*")
            if (path.is_file() or path.is_symlink())
            and not path.is_relative_to(snapshot)
            and path != reference
        }
        if extra_repo_paths:
            raise FastEmbedA2Error("admitted repository contains unexpected metadata")
        return files

    def _validate_runtime(self) -> None:
        for relative, expected in RUNTIME_IDENTITIES.items():
            path = self.project_root / relative
            try:
                if path.is_symlink() or _sha256(path) != expected:
                    raise FastEmbedA2Error(f"runtime identity changed: {relative}")
            except OSError as error:
                raise FastEmbedA2Error(
                    f"runtime identity cannot be read: {relative}"
                ) from error
        registry = (
            self.project_root / ".venv/lib/python3.13/site-packages/fastembed/text/"
            "pooled_normalized_embedding.py"
        ).read_text(encoding="utf-8")
        required = (
            'model="sentence-transformers/all-MiniLM-L6-v2"',
            'hf="Qdrant/all-MiniLM-L6-v2-onnx"',
            'model_file="model.onnx"',
            "dim=384",
        )
        if not all(marker in registry for marker in required):
            raise FastEmbedA2Error("FastEmbed registry contract changed")


class FastEmbedA2Runner:
    def __init__(self, project_root: Path) -> None:
        self.project_root = project_root.resolve()
        self.store = FastEmbedA2EvidenceStore(self.project_root / EVIDENCE_PATH)
        self.validator = FastEmbedCacheLayoutValidator(self.project_root)

    def run(self, approval_path: Path) -> FastEmbedA2Envelope:
        started = datetime.now(UTC)
        approval, approval_sha = self._load_approval(approval_path)
        self._preflight(approval)
        admitted = False
        files: tuple[A2File, ...] = ()
        try:
            staging = self.project_root / STAGING_PATH
            reference = staging / REFERENCE_PATH
            reference.parent.mkdir(parents=True, exist_ok=False)
            with reference.open("x", encoding="ascii") as handle:
                handle.write(COMMIT)
                handle.flush()
                os.fsync(handle.fileno())
            final = self.project_root / FINAL_CACHE_PATH
            final.parent.mkdir(parents=True, exist_ok=True)
            if final.parent.is_symlink():
                raise FastEmbedA2Error("final cache parent cannot be a symlink")
            staging.rename(final)
            admitted = True
            files = self.validator.validate(final)
            return self.store.save(
                self._evidence(
                    started,
                    approval_sha,
                    approval.runner_sha256,
                    "passed",
                    admitted,
                    files,
                    (),
                )
            )
        except Exception as error:
            reason = _bounded_reason(error)
            self.store.save(
                self._evidence(
                    started,
                    approval_sha,
                    approval.runner_sha256,
                    "stopped",
                    admitted,
                    files,
                    (reason,),
                )
            )
            raise FastEmbedA2Error(reason) from error

    def _load_approval(self, path: Path) -> tuple[FastEmbedA2Approval, str]:
        expected = (self.project_root / APPROVAL_PATH).resolve()
        try:
            if path.resolve() != expected or path.is_symlink():
                raise FastEmbedA2Error("A2 approval is outside its exact path")
            content = path.read_bytes()
            if len(content) > MAX_APPROVAL_BYTES:
                raise FastEmbedA2Error("A2 approval exceeds size limit")
            return FastEmbedA2Approval.model_validate_json(content), hashlib.sha256(
                content
            ).hexdigest()
        except (OSError, ValidationError) as error:
            raise FastEmbedA2Error("invalid A2 approval") from error

    def _preflight(self, approval: FastEmbedA2Approval) -> None:
        if self.store.path.exists() or (self.project_root / FINAL_CACHE_PATH).exists():
            raise FastEmbedA2Error("A2 output path already exists")
        if _sha256(self.project_root / PLAN_PATH) != PLAN_SHA256:
            raise FastEmbedA2Error("A2 plan identity changed")
        if _sha256(self.project_root / CORE_PATH) != approval.runner_sha256:
            raise FastEmbedA2Error("A2 runner identity changed")
        if _sha256(self.project_root / CLI_PATH) != CLI_SHA256:
            raise FastEmbedA2Error("A2 CLI identity changed")
        a1_path = self.project_root / A1_EVIDENCE_PATH
        if _sha256(a1_path) != A1_EVIDENCE_FILE_SHA256:
            raise FastEmbedA2Error("A1 V2 evidence file identity changed")
        a1 = FastEmbedA1V2EvidenceStore(a1_path).load()
        if a1.evidence_sha256 != A1_EVIDENCE_SHA256 or a1.evidence.status != "passed":
            raise FastEmbedA2Error("A1 V2 evidence does not authorize A2")
        staging = self.project_root / STAGING_PATH
        snapshot = self.project_root / STAGING_SNAPSHOT_PATH
        if staging.is_symlink() or snapshot.is_symlink() or not snapshot.is_dir():
            raise FastEmbedA2Error("A1 V2 staging snapshot is unsafe or absent")
        files = tuple(_validate_file(snapshot / path, path) for path in FILE_IDENTITIES)
        if files != approval.files:
            raise FastEmbedA2Error("staged files differ from approved identities")
        expected_paths = {Path(path) for path in FILE_IDENTITIES}
        found = {
            path.relative_to(snapshot)
            for path in snapshot.rglob("*")
            if path.is_file() or path.is_symlink()
        }
        if found != expected_paths:
            raise FastEmbedA2Error("staged snapshot has missing or extra paths")
        self.validator._validate_runtime()

    @staticmethod
    def _evidence(
        started: datetime,
        approval_sha: str,
        runner_sha: str,
        status: Literal["passed", "stopped"],
        admitted: bool,
        files: tuple[A2File, ...],
        reasons: tuple[str, ...],
    ) -> FastEmbedA2Evidence:
        return FastEmbedA2Evidence(
            approval_sha256=approval_sha,
            runner_sha256=runner_sha,
            cli_sha256=CLI_SHA256,
            status=status,
            started_at=started,
            ended_at=datetime.now(UTC),
            atomic_rename_completed=admitted,
            files=files,
            stop_reasons=reasons,
        )


def _validate_file(path: Path, relative: str) -> A2File:
    expected_size, expected_sha = FILE_IDENTITIES[relative]
    try:
        resolved = path.resolve(strict=True)
        if path.is_symlink() or not path.is_file() or resolved != path:
            raise FastEmbedA2Error(f"unsafe A2 file: {relative}")
        size = path.stat().st_size
        digest = _sha256(path)
    except OSError as error:
        raise FastEmbedA2Error(f"A2 file cannot be read: {relative}") from error
    if size != expected_size or digest != expected_sha:
        raise FastEmbedA2Error(f"A2 file identity mismatch: {relative}")
    return A2File(path=relative, size=size, sha256=digest)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _bounded_reason(error: Exception) -> str:
    text = str(error).replace("\n", " ").strip()
    return (text or error.__class__.__name__)[:500]
