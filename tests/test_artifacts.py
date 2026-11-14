"""Offline tests for M15 experiment history and artifact lineage."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from kri.artifacts import (
    ArtifactCatalogBuilder,
    ArtifactCatalogError,
    build_lineage_graph,
    get_artifact,
    inspect_artifact,
    list_artifacts,
    traverse_lineage,
)
from kri.contracts import (
    ArtifactCatalog,
    ArtifactDigestKind,
    ArtifactEntry,
    ArtifactParentReference,
    ArtifactType,
    ArtifactValidationStatus,
    LineageRelationship,
    LineageValidationStatus,
)

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 11, 14, 16, 0, tzinfo=UTC)


def retained_catalog() -> ArtifactCatalog:
    return ArtifactCatalogBuilder(
        {
            "evaluation": ROOT / "evaluation",
            "results": ROOT / "results",
        },
        clock=lambda: NOW,
    ).build("m15-retained-artifacts")


def test_retained_history_links_v6_trials_and_both_effectiveness_reports() -> None:
    catalog = retained_catalog()
    graph = build_lineage_graph(catalog)

    policy_1_0 = get_artifact(catalog, "evaluation:m14-local-cpu-limit-report-v6.json")
    policy_1_1 = get_artifact(
        catalog, "evaluation:m14-local-cpu-limit-report-v6-policy-1-1.json"
    )
    manifest = get_artifact(catalog, "evaluation:m14-local-cpu-limit-trials-v6.json")

    assert policy_1_0.artifact_type is ArtifactType.EFFECTIVENESS_REPORT
    assert policy_1_0.status == "inconclusive"
    assert policy_1_1.artifact_type is ArtifactType.EFFECTIVENESS_REPORT
    assert policy_1_1.status == "ineffective"
    assert policy_1_1.validation_status is ArtifactValidationStatus.VALID
    assert manifest.validation_status is ArtifactValidationStatus.VALID

    report_edges = [
        edge for edge in graph.edges if edge.child_key == policy_1_1.artifact_key
    ]
    assert len(report_edges) == 1
    assert report_edges[0].validation_status is LineageValidationStatus.VALID
    assert report_edges[0].parent_key == ("evaluation:m14-local-cpu-limit-plan-v6.json")

    trial_edges = [
        edge for edge in graph.edges if edge.child_key == manifest.artifact_key
    ]
    assert len(trial_edges) == 9
    assert all(
        edge.validation_status is LineageValidationStatus.VALID for edge in trial_edges
    )
    assert {edge.relationship for edge in trial_edges} == {
        LineageRelationship.TRIALS_FOR_PLAN,
        LineageRelationship.TRIAL_EXPERIMENT,
        LineageRelationship.TRIAL_OBSERVATION,
    }

    ancestors = traverse_lineage(graph, policy_1_1.artifact_key)
    assert ancestors == (
        "evaluation:m14-local-cpu-limit-plan-v6.json",
        "evaluation:m14-local-cpu-limit-report-v6-policy-1-1.json",
        "results:observations/obs-ui-20261102161957.json",
    )

    m9_key = "results:m9-verification/llm-inputs/llm-input-m9-pipeline-20261101.json"
    m9_edges = [edge for edge in graph.edges if edge.child_key == m9_key]
    assert len(m9_edges) == 3
    assert all(
        edge.validation_status is LineageValidationStatus.VALID for edge in m9_edges
    )
    assert {edge.relationship for edge in m9_edges} == {
        LineageRelationship.BUILT_FROM_ANALYSIS,
        LineageRelationship.BUILT_FROM_EVIDENCE,
        LineageRelationship.BUILT_FROM_OBSERVATION,
    }

    m13_edges = [
        edge
        for edge in graph.edges
        if edge.child_key == "results:m13-evaluation/m13-final-20261105.json"
    ]
    assert len(m13_edges) == 17
    assert all(
        edge.validation_status is LineageValidationStatus.VALID for edge in m13_edges
    )


def test_retained_catalog_surfaces_historical_quality_without_hiding_files() -> None:
    catalog = retained_catalog()

    statuses = {entry.validation_status for entry in catalog.entries}
    codes = {issue.code for issue in catalog.issues}
    assert ArtifactValidationStatus.VALID in statuses
    assert ArtifactValidationStatus.INVALID in statuses
    assert ArtifactValidationStatus.UNSUPPORTED in statuses
    assert "invalid_artifact" in codes
    assert "unsupported_artifact" in codes
    assert "duplicate_artifact_identity" in codes
    assert len(catalog.entries) >= 200
    assert {
        entry.schema_version
        for entry in catalog.entries
        if entry.artifact_type is ArtifactType.EXPERIMENT
        and entry.validation_status is ArtifactValidationStatus.VALID
    } == {"1.0", "1.1", "1.2"}


def test_catalog_rebuild_and_pagination_are_deterministic() -> None:
    first = retained_catalog()
    second = retained_catalog()

    assert first == second
    page_1 = list_artifacts(
        first,
        artifact_type=ArtifactType.EXPERIMENT,
        validation_status=ArtifactValidationStatus.VALID,
        page_size=3,
    )
    assert len(page_1.entries) == 3
    assert page_1.next_cursor == "3"
    page_2 = list_artifacts(
        first,
        artifact_type=ArtifactType.EXPERIMENT,
        validation_status=ArtifactValidationStatus.VALID,
        page_size=3,
        cursor=page_1.next_cursor,
    )
    assert set(item.artifact_key for item in page_1.entries).isdisjoint(
        item.artifact_key for item in page_2.entries
    )
    assert page_1.total_count == page_2.total_count
    ineffective = list_artifacts(first, status="ineffective")
    assert [item.artifact_id for item in ineffective.entries] == [
        "m14-v6-cpu-limit-effectiveness-policy-1-1"
    ]
    v6_plan_history = list_artifacts(
        first, plan_id="m14-kri-workload-cpu-limit-20261114-v6"
    )
    assert {item.artifact_type for item in v6_plan_history.entries} == {
        ArtifactType.EFFECTIVENESS_PLAN,
        ArtifactType.EFFECTIVENESS_TRIAL_MANIFEST,
        ArtifactType.EFFECTIVENESS_REPORT,
    }

    with pytest.raises(ArtifactCatalogError, match="page size"):
        list_artifacts(first, page_size=101)
    with pytest.raises(ArtifactCatalogError, match="cursor"):
        list_artifacts(first, cursor="not-an-offset")


def test_invalid_unsupported_and_drifted_artifacts_remain_explicit(
    tmp_path: Path,
) -> None:
    invalid = tmp_path / "invalid.json"
    invalid.write_text("{", encoding="utf-8")
    unsupported = tmp_path / "unsupported.json"
    unsupported.write_text('{"hello":"world"}', encoding="utf-8")
    experiment = tmp_path / "experiment.json"
    source = ROOT / "results/experiments/m14v6-base-1-20261114.json"
    experiment.write_bytes(source.read_bytes())

    catalog = ArtifactCatalogBuilder({"fixture": tmp_path}, clock=lambda: NOW).build(
        "fixture-catalog"
    )

    invalid_entry = get_artifact(catalog, "fixture:invalid.json")
    unsupported_entry = get_artifact(catalog, "fixture:unsupported.json")
    experiment_entry = get_artifact(catalog, "fixture:experiment.json")
    assert invalid_entry.validation_status is ArtifactValidationStatus.INVALID
    assert unsupported_entry.validation_status is ArtifactValidationStatus.UNSUPPORTED
    assert experiment_entry.validation_status is ArtifactValidationStatus.VALID
    assert (
        inspect_artifact(catalog, {"fixture": tmp_path}, experiment_entry.artifact_key)
        == source.read_bytes()
    )

    experiment.write_bytes(source.read_bytes() + b" ")
    with pytest.raises(ArtifactCatalogError, match="grew beyond"):
        inspect_artifact(
            catalog,
            {"fixture": tmp_path},
            experiment_entry.artifact_key,
            max_bytes=experiment_entry.size_bytes,
        )

    experiment.write_text("{}", encoding="utf-8")
    with pytest.raises(ArtifactCatalogError, match="drifted"):
        inspect_artifact(catalog, {"fixture": tmp_path}, experiment_entry.artifact_key)


def test_digest_mismatch_and_missing_parent_fail_lineage_closed(tmp_path: Path) -> None:
    plan_source = ROOT / "evaluation/m14-local-cpu-limit-plan-v6.json"
    manifest_source = ROOT / "evaluation/m14-local-cpu-limit-trials-v6.json"
    (tmp_path / "plan.json").write_bytes(plan_source.read_bytes())
    manifest = json.loads(manifest_source.read_text(encoding="utf-8"))
    manifest["plan_sha256"] = "0" * 64
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    catalog = ArtifactCatalogBuilder({"fixture": tmp_path}, clock=lambda: NOW).build(
        "broken-lineage"
    )
    graph = build_lineage_graph(catalog)

    plan_edge = next(
        edge
        for edge in graph.edges
        if edge.relationship is LineageRelationship.TRIALS_FOR_PLAN
    )
    assert plan_edge.validation_status is LineageValidationStatus.DIGEST_MISMATCH
    assert any(
        edge.validation_status is LineageValidationStatus.MISSING
        for edge in graph.edges
    )
    assert not graph.valid
    assert {issue.code for issue in graph.issues} >= {
        "lineage_digest_mismatch",
        "lineage_missing",
    }


def test_cycle_is_reported_even_when_each_digest_reference_resolves() -> None:
    digest_a = hashlib.sha256(b"a").hexdigest()
    digest_b = hashlib.sha256(b"b").hexdigest()
    entry_a = ArtifactEntry(
        artifact_key="fixture:a.json",
        root_id="fixture",
        relative_path="a.json",
        artifact_type=ArtifactType.ANALYSIS,
        artifact_id="analysis-a",
        validation_status=ArtifactValidationStatus.VALID,
        content_sha256=digest_a,
        payload_sha256=digest_a,
        size_bytes=1,
        parents=(
            ArtifactParentReference(
                relationship=LineageRelationship.ANALYZES,
                parent_type=ArtifactType.ANALYSIS,
                parent_id="analysis-b",
                expected_sha256=digest_b,
                digest_kind=ArtifactDigestKind.PAYLOAD,
            ),
        ),
    )
    entry_b = ArtifactEntry(
        artifact_key="fixture:b.json",
        root_id="fixture",
        relative_path="b.json",
        artifact_type=ArtifactType.ANALYSIS,
        artifact_id="analysis-b",
        validation_status=ArtifactValidationStatus.VALID,
        content_sha256=digest_b,
        payload_sha256=digest_b,
        size_bytes=1,
        parents=(
            ArtifactParentReference(
                relationship=LineageRelationship.ANALYZES,
                parent_type=ArtifactType.ANALYSIS,
                parent_id="analysis-a",
                expected_sha256=digest_a,
                digest_kind=ArtifactDigestKind.PAYLOAD,
            ),
        ),
    )
    catalog = ArtifactCatalog(
        catalog_id="cycle-catalog",
        built_at=NOW,
        root_ids=("fixture",),
        source_scan_sha256="1" * 64,
        entries=(entry_a, entry_b),
        issues=(),
    )

    graph = build_lineage_graph(catalog)

    assert not graph.valid
    assert all(
        edge.validation_status is LineageValidationStatus.VALID for edge in graph.edges
    )
    assert [issue.code for issue in graph.issues] == ["lineage_cycle"]


def test_symlink_escape_is_reported_without_reading_target(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "outside.json"
    outside.write_text('{"secret":"outside"}', encoding="utf-8")
    (root / "escape.json").symlink_to(outside)

    catalog = ArtifactCatalogBuilder({"fixture": root}, clock=lambda: NOW).build(
        "unsafe-catalog"
    )

    assert catalog.entries == ()
    assert [issue.code for issue in catalog.issues] == ["unsafe_path"]
