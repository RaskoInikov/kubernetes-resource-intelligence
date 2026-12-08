"""Offline tests for fail-closed FastEmbed A2 cache admission."""

from __future__ import annotations

import hashlib
import os
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from kri import model_acquisition_a2 as a2
from kri.compatibility import canonical_json_digest
from kri.model_acquisition import FINAL_CACHE_PATH
from kri.model_acquisition_a1_v2 import FastEmbedA1V2EvidenceStore

ROOT = Path(__file__).parents[1]
REAL_A1 = (
    ROOT / ".kri-state/model-acquisition/evidence/m17-fastembed-a1-20261126-v2.json"
)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def prepare(
    monkeypatch: pytest.MonkeyPatch, root: Path
) -> tuple[Path, a2.FastEmbedA2Approval]:
    plan = root / "plan.md"
    plan.write_text("plan")
    monkeypatch.setattr(a2, "PLAN_PATH", Path("plan.md"))
    monkeypatch.setattr(a2, "PLAN_SHA256", digest(b"plan"))
    (root / "core.py").write_bytes(b"core")
    (root / "cli.py").write_bytes(b"cli")
    monkeypatch.setattr(a2, "CORE_PATH", Path("core.py"))
    monkeypatch.setattr(a2, "CLI_PATH", Path("cli.py"))
    monkeypatch.setattr(a2, "CLI_SHA256", digest(b"cli"))
    monkeypatch.setattr(a2, "APPROVAL_PATH", Path("state/approval.json"))
    monkeypatch.setattr(a2, "EVIDENCE_PATH", Path("state/evidence.json"))
    monkeypatch.setattr(a2, "STAGING_PATH", Path("stage"))
    snapshot_path = Path("stage") / a2.REPOSITORY_DIRECTORY / "snapshots" / a2.COMMIT
    monkeypatch.setattr(a2, "STAGING_SNAPSHOT_PATH", snapshot_path)
    monkeypatch.setattr(a2, "FINAL_CACHE_PATH", Path("cache"))
    content = b"model"
    monkeypatch.setattr(
        a2, "FILE_IDENTITIES", {"model.onnx": (len(content), digest(content))}
    )
    snapshot = root / snapshot_path
    snapshot.mkdir(parents=True)
    (snapshot / "model.onnx").write_bytes(content)

    a1_path = root / "a1.json"
    a1_path.write_bytes(REAL_A1.read_bytes())
    monkeypatch.setattr(a2, "A1_EVIDENCE_PATH", Path("a1.json"))
    envelope = FastEmbedA1V2EvidenceStore(a1_path).load()
    monkeypatch.setattr(a2, "A1_EVIDENCE_SHA256", envelope.evidence_sha256)
    monkeypatch.setattr(a2, "A1_EVIDENCE_FILE_SHA256", digest(a1_path.read_bytes()))

    registry_path = Path("runtime/pooled.py")
    registry = (
        b' model="sentence-transformers/all-MiniLM-L6-v2" '
        b'hf="Qdrant/all-MiniLM-L6-v2-onnx" '
        b'model_file="model.onnx" dim=384 '
    )
    (root / registry_path).parent.mkdir()
    (root / registry_path).write_bytes(registry)
    monkeypatch.setattr(
        a2, "RUNTIME_IDENTITIES", {str(registry_path): digest(registry)}
    )
    monkeypatch.setattr(
        a2.FastEmbedCacheLayoutValidator,
        "_validate_runtime",
        lambda self: _validate_test_runtime(self, registry_path),
    )
    approval = a2.FastEmbedA2Approval(
        approval_id=a2.APPROVAL_ID,
        a2_id=a2.A2_ID,
        plan_id=a2.PLAN_ID,
        plan_sha256=a2.PLAN_SHA256,
        gate="A2",
        repository=a2.REPOSITORY,
        commit=a2.COMMIT,
        a1_evidence_sha256=a2.A1_EVIDENCE_SHA256,
        a1_evidence_file_sha256=a2.A1_EVIDENCE_FILE_SHA256,
        runner_sha256=digest(b"core"),
        cli_sha256=a2.CLI_SHA256,
        files=(
            a2.A2File(path="model.onnx", size=len(content), sha256=digest(content)),
        ),
        approver="tester",
        approved_at=datetime.now(UTC),
        scope=a2.APPROVAL_SCOPE,
    )
    approval_path = root / a2.APPROVAL_PATH
    approval_path.parent.mkdir(parents=True)
    approval_path.write_text(approval.model_dump_json())
    return approval_path, approval


def _validate_test_runtime(
    validator: a2.FastEmbedCacheLayoutValidator, path: Path
) -> None:
    expected = a2.RUNTIME_IDENTITIES[str(path)]
    if a2._sha256(validator.project_root / path) != expected:
        raise a2.FastEmbedA2Error("runtime identity changed")


def test_a2_admits_atomically_and_validates_static_layout(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    approval_path, _ = prepare(monkeypatch, tmp_path)
    result = a2.FastEmbedA2Runner(tmp_path).run(approval_path)
    assert result.evidence.status == "passed"
    assert result.evidence.atomic_rename_completed
    assert result.evidence.files[0].path == "model.onnx"
    assert not (tmp_path / "stage").exists()
    assert (tmp_path / "cache" / a2.REFERENCE_PATH).read_text() == a2.COMMIT
    assert a2.FastEmbedA2EvidenceStore(tmp_path / a2.EVIDENCE_PATH).load() == result


def test_a2_post_admission_failure_is_create_only_stop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    approval_path, _ = prepare(monkeypatch, tmp_path)
    monkeypatch.setattr(
        a2.FastEmbedCacheLayoutValidator,
        "validate",
        lambda *_: (_ for _ in ()).throw(a2.FastEmbedA2Error("layout rejected")),
    )
    with pytest.raises(a2.FastEmbedA2Error, match="layout rejected"):
        a2.FastEmbedA2Runner(tmp_path).run(approval_path)
    evidence = a2.FastEmbedA2EvidenceStore(tmp_path / a2.EVIDENCE_PATH).load().evidence
    assert evidence.status == "stopped"
    assert evidence.atomic_rename_completed
    assert evidence.stop_reasons == ("layout rejected",)
    assert (tmp_path / "cache").is_dir()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("scope", "broad"),
        ("commit", "main"),
        ("files", ()),
    ],
)
def test_a2_approval_rejects_any_scope_drift(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    field: str,
    value: Any,
) -> None:
    _, approval = prepare(monkeypatch, tmp_path)
    with pytest.raises(ValidationError, match="exact frozen A2 scope"):
        a2.FastEmbedA2Approval.model_validate({**approval.model_dump(), field: value})
    with pytest.raises(ValidationError, match="timezone"):
        a2.FastEmbedA2Approval.model_validate(
            {**approval.model_dump(), "approved_at": datetime.now()}
        )


def test_a2_evidence_contract_and_envelope_are_fail_closed() -> None:
    now = datetime.now(UTC)
    base = dict(
        approval_sha256="a" * 64,
        runner_sha256="runner",
        cli_sha256="cli",
        status="passed",
        started_at=now,
        ended_at=now,
        atomic_rename_completed=True,
        files=(),
    )
    evidence = a2.FastEmbedA2Evidence(**base)
    a2.FastEmbedA2Envelope(
        evidence_sha256=canonical_json_digest(evidence), evidence=evidence
    )
    for update in (
        {"ended_at": now - timedelta(seconds=1)},
        {"atomic_rename_completed": False},
        {"stop_reasons": ("bad",)},
        {"status": "stopped", "stop_reasons": ()},
    ):
        with pytest.raises(ValidationError):
            a2.FastEmbedA2Evidence(**{**base, **update})
    with pytest.raises(ValidationError, match="digest"):
        a2.FastEmbedA2Envelope(evidence_sha256="0" * 64, evidence=evidence)


def test_a2_layout_rejects_unsafe_or_incompatible_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    approval_path, _ = prepare(monkeypatch, tmp_path)
    runner = a2.FastEmbedA2Runner(tmp_path)
    runner.run(approval_path)
    cache = tmp_path / "cache"
    validator = runner.validator
    (cache / a2.REFERENCE_PATH).write_text("wrong")
    with pytest.raises(a2.FastEmbedA2Error, match="refs/main"):
        validator.validate(cache)
    (cache / a2.REFERENCE_PATH).write_text(a2.COMMIT)
    (cache / a2.ADMITTED_SNAPSHOT_PATH / "extra").write_text("extra")
    with pytest.raises(a2.FastEmbedA2Error, match="path set"):
        validator.validate(cache)
    (cache / a2.ADMITTED_SNAPSHOT_PATH / "extra").unlink()
    (cache / a2.REPOSITORY_DIRECTORY / "metadata").write_text("extra")
    with pytest.raises(a2.FastEmbedA2Error, match="unexpected metadata"):
        validator.validate(cache)
    with pytest.raises(a2.FastEmbedA2Error, match="unsafe or absent"):
        validator.validate(tmp_path / "missing")


def test_a2_preflight_rejects_collisions_and_changed_inputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _approval_path, approval = prepare(monkeypatch, tmp_path)
    runner = a2.FastEmbedA2Runner(tmp_path)
    (tmp_path / a2.EVIDENCE_PATH).write_text("collision")
    with pytest.raises(a2.FastEmbedA2Error, match="output path"):
        runner._preflight(approval)
    (tmp_path / a2.EVIDENCE_PATH).unlink()
    (tmp_path / "plan.md").write_text("changed")
    with pytest.raises(a2.FastEmbedA2Error, match="plan identity"):
        runner._preflight(approval)


def test_a2_approval_and_evidence_stores_reject_unsafe_input(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    approval_path, _ = prepare(monkeypatch, tmp_path)
    runner = a2.FastEmbedA2Runner(tmp_path)
    wrong = tmp_path / "wrong.json"
    wrong.write_text("{}")
    with pytest.raises(a2.FastEmbedA2Error, match="outside"):
        runner._load_approval(wrong)
    approval_path.write_bytes(b"x" * (a2.MAX_APPROVAL_BYTES + 1))
    with pytest.raises(a2.FastEmbedA2Error, match="size"):
        runner._load_approval(approval_path)

    store = a2.FastEmbedA2EvidenceStore(tmp_path / "missing.json")
    with pytest.raises(a2.FastEmbedA2Error, match="does not exist"):
        store.load()
    (tmp_path / "missing.json").write_text("bad")
    with pytest.raises(a2.FastEmbedA2Error, match="invalid"):
        store.load()


def test_a2_helpers_reject_file_identity_and_bound_reasons(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(a2, "FILE_IDENTITIES", {"x": (1, digest(b"x"))})
    path = tmp_path / "x"
    path.write_bytes(b"y")
    with pytest.raises(a2.FastEmbedA2Error, match="identity mismatch"):
        a2._validate_file(path, "x")
    assert a2._bounded_reason(Exception("x" * 600)) == "x" * 500
    assert a2._bounded_reason(Exception()) == "Exception"


def test_a2_store_rejects_size_symlink_collision_and_unsafe_load(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = datetime.now(UTC)
    evidence = a2.FastEmbedA2Evidence(
        approval_sha256="a" * 64,
        runner_sha256="runner",
        cli_sha256="cli",
        status="stopped",
        started_at=now,
        ended_at=now,
        atomic_rename_completed=False,
        files=(),
        stop_reasons=("stop",),
    )
    monkeypatch.setattr(a2, "MAX_EVIDENCE_BYTES", 1)
    with pytest.raises(a2.FastEmbedA2Error, match="size"):
        a2.FastEmbedA2EvidenceStore(tmp_path / "large.json").save(evidence)
    monkeypatch.setattr(a2, "MAX_EVIDENCE_BYTES", 128 * 1024)
    collision = tmp_path / "collision.json"
    collision.write_text("existing")
    with pytest.raises(a2.FastEmbedA2Error, match="persist"):
        a2.FastEmbedA2EvidenceStore(collision).save(evidence)
    target = tmp_path / "target"
    target.write_text("x")
    link = tmp_path / "link.json"
    link.symlink_to(target)
    with pytest.raises(a2.FastEmbedA2Error, match="unsafe"):
        a2.FastEmbedA2EvidenceStore(link).load()
    oversized = tmp_path / "oversized.json"
    oversized.write_bytes(b"x" * (a2.MAX_EVIDENCE_BYTES + 1))
    with pytest.raises(a2.FastEmbedA2Error, match="unsafe"):
        a2.FastEmbedA2EvidenceStore(oversized).load()


def test_a2_real_static_runtime_check_rejects_drift_missing_and_registry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    registry_relative = Path(
        ".venv/lib/python3.13/site-packages/fastembed/text/"
        "pooled_normalized_embedding.py"
    )
    registry = tmp_path / registry_relative
    registry.parent.mkdir(parents=True)
    valid = (
        'model="sentence-transformers/all-MiniLM-L6-v2" '
        'hf="Qdrant/all-MiniLM-L6-v2-onnx" '
        'model_file="model.onnx" dim=384'
    )
    registry.write_text(valid)
    monkeypatch.setattr(
        a2, "RUNTIME_IDENTITIES", {str(registry_relative): digest(valid.encode())}
    )
    validator = a2.FastEmbedCacheLayoutValidator(tmp_path)
    validator._validate_runtime()
    registry.write_text("changed")
    with pytest.raises(a2.FastEmbedA2Error, match="identity changed"):
        validator._validate_runtime()
    registry.unlink()
    with pytest.raises(a2.FastEmbedA2Error, match="cannot be read"):
        validator._validate_runtime()
    registry.write_text("incomplete")
    monkeypatch.setattr(
        a2, "RUNTIME_IDENTITIES", {str(registry_relative): digest(b"incomplete")}
    )
    with pytest.raises(a2.FastEmbedA2Error, match="registry contract"):
        validator._validate_runtime()


def test_a2_more_preflight_and_path_failures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    approval_path, approval = prepare(monkeypatch, tmp_path)
    runner = a2.FastEmbedA2Runner(tmp_path)
    a1_path = tmp_path / a2.A1_EVIDENCE_PATH
    original_a1 = a1_path.read_bytes()
    a1_path.write_bytes(original_a1 + b" ")
    with pytest.raises(a2.FastEmbedA2Error, match="evidence file identity"):
        runner._preflight(approval)
    a1_path.write_bytes(original_a1)
    monkeypatch.setattr(a2, "A1_EVIDENCE_SHA256", "0" * 64)
    with pytest.raises(a2.FastEmbedA2Error, match="does not authorize"):
        runner._preflight(approval)
    monkeypatch.setattr(
        a2,
        "A1_EVIDENCE_SHA256",
        FastEmbedA1V2EvidenceStore(a1_path).load().evidence_sha256,
    )
    snapshot = tmp_path / a2.STAGING_SNAPSHOT_PATH
    (snapshot / "model.onnx").unlink()
    with pytest.raises(a2.FastEmbedA2Error, match="cannot be read"):
        runner._preflight(approval)

    approval_path.write_text("not-json")
    with pytest.raises(a2.FastEmbedA2Error, match="invalid"):
        runner._load_approval(approval_path)


def test_a2_preflight_binds_core_and_cli(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, approval = prepare(monkeypatch, tmp_path)
    runner = a2.FastEmbedA2Runner(tmp_path)
    with pytest.raises(a2.FastEmbedA2Error, match="runner identity"):
        runner._preflight(approval.model_copy(update={"runner_sha256": "0" * 64}))
    (tmp_path / a2.CLI_PATH).write_text("changed")
    with pytest.raises(a2.FastEmbedA2Error, match="CLI identity"):
        runner._preflight(approval)


def test_a2_layout_rejects_repository_and_reference_io_and_unsafe_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    approval_path, _ = prepare(monkeypatch, tmp_path)
    runner = a2.FastEmbedA2Runner(tmp_path)
    runner.run(approval_path)
    cache = tmp_path / "cache"
    reference = cache / a2.REFERENCE_PATH
    reference.unlink()
    with pytest.raises(a2.FastEmbedA2Error, match="cannot be validated"):
        runner.validator.validate(cache)
    reference.parent.rmdir()
    repository = cache / a2.REPOSITORY_DIRECTORY
    moved = tmp_path / "moved"
    repository.rename(moved)
    repository.symlink_to(moved, target_is_directory=True)
    with pytest.raises(a2.FastEmbedA2Error, match="layout is unsafe"):
        runner.validator.validate(cache)
    repository.unlink()
    moved.rename(repository)
    reference.parent.mkdir()
    reference.write_text(a2.COMMIT)
    file_path = cache / a2.ADMITTED_SNAPSHOT_PATH / "model.onnx"
    actual = tmp_path / "actual"
    file_path.rename(actual)
    file_path.symlink_to(actual)
    with pytest.raises(a2.FastEmbedA2Error, match=r"unsafe A2 file|path set"):
        runner.validator.validate(cache)


def test_a2_remaining_fail_closed_boundaries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    approval_path, approval = prepare(monkeypatch, tmp_path)
    runner = a2.FastEmbedA2Runner(tmp_path)
    snapshot = tmp_path / a2.STAGING_SNAPSHOT_PATH
    (snapshot / "extra").write_text("extra")
    with pytest.raises(a2.FastEmbedA2Error, match="missing or extra"):
        runner._preflight(approval)
    (snapshot / "extra").unlink()
    changed = approval.model_copy(update={"files": ()})
    with pytest.raises(a2.FastEmbedA2Error, match="approved identities"):
        runner._preflight(changed)
    moved = tmp_path / "snapshot-moved"
    snapshot.rename(moved)
    snapshot.symlink_to(moved, target_is_directory=True)
    with pytest.raises(a2.FastEmbedA2Error, match="unsafe or absent"):
        runner._preflight(approval)

    parent_target = tmp_path / "parent-target"
    parent_target.mkdir()
    parent_link = tmp_path / "parent-link"
    parent_link.symlink_to(parent_target, target_is_directory=True)
    snapshot.unlink()
    moved.rename(snapshot)
    monkeypatch.setattr(a2, "FINAL_CACHE_PATH", Path("parent-link/cache"))
    with pytest.raises(a2.FastEmbedA2Error, match="parent cannot be a symlink"):
        runner.run(approval_path)


def test_a2_evidence_store_rejects_symlink_parent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "target"
    target.mkdir()
    parent = tmp_path / "parent"
    parent.symlink_to(target, target_is_directory=True)
    now = datetime.now(UTC)
    evidence = a2.FastEmbedA2Evidence(
        approval_sha256="a" * 64,
        runner_sha256="runner",
        cli_sha256="cli",
        status="stopped",
        started_at=now,
        ended_at=now,
        atomic_rename_completed=False,
        files=(),
        stop_reasons=("stop",),
    )
    with pytest.raises(a2.FastEmbedA2Error, match="root cannot be a symlink"):
        a2.FastEmbedA2EvidenceStore(parent / "evidence.json").save(evidence)


def test_real_retained_snapshot_is_static_layout_compatible() -> None:
    with tempfile.TemporaryDirectory(prefix=".a2-layout-", dir=ROOT) as temporary:
        cache = Path(temporary) / "fastembed-0.9.1"
        snapshot = cache / a2.ADMITTED_SNAPSHOT_PATH
        snapshot.mkdir(parents=True)
        admitted = ROOT / FINAL_CACHE_PATH / a2.ADMITTED_SNAPSHOT_PATH
        retained = admitted if admitted.is_dir() else ROOT / a2.STAGING_SNAPSHOT_PATH
        for relative in a2.FILE_IDENTITIES:
            os.link(retained / relative, snapshot / relative)
        reference = cache / a2.REFERENCE_PATH
        reference.parent.mkdir(parents=True)
        reference.write_text(a2.COMMIT, encoding="ascii")
        files = a2.FastEmbedCacheLayoutValidator(ROOT).validate(cache)
        assert {item.path for item in files} == set(a2.FILE_IDENTITIES)
