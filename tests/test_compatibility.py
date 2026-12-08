"""Focused offline tests for the M17 compatibility manifest."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from kri.api import create_app
from kri.artifacts import ArtifactCatalogBuilder, build_lineage_graph
from kri.compatibility import (
    CompatibilityManifestError,
    artifact_lineage_compatibility_issues,
    canonical_json_digest,
    compatibility_issue_message_digest,
    load_compatibility_manifest,
    openapi_operations,
    validate_compatibility,
)
from kri.contracts import (
    ArtifactIssue,
    ArtifactType,
    CompatibilityManifest,
    CompatibilityManifestEnvelope,
    CompatibilityValidationResult,
    OpenApiCompatibilityContract,
    SupportedArtifactContract,
)
from tests.test_api import service_graph

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_PATH = ROOT / "evaluation/m17-backend-compatibility-v1-1.json"
NOW = datetime(2026, 11, 15, 14, 0, tzinfo=UTC)


@pytest.fixture(scope="module")
def retained_state(
    tmp_path_factory: pytest.TempPathFactory,
) -> tuple[dict[str, Any], Any, Any, CompatibilityManifestEnvelope]:
    services, *_ = service_graph(tmp_path_factory.mktemp("compatibility-services"))
    openapi = create_app(services).openapi()
    catalog = ArtifactCatalogBuilder(
        {"evaluation": ROOT / "evaluation", "results": ROOT / "results"},
        clock=lambda: NOW,
    ).build("m17-compatibility-test")
    graph = build_lineage_graph(catalog)
    return openapi, catalog, graph, load_compatibility_manifest(MANIFEST_PATH)


def test_retained_manifest_freezes_api_artifacts_lineage_and_exceptions(
    retained_state: tuple[dict[str, Any], Any, Any, CompatibilityManifestEnvelope],
) -> None:
    openapi, catalog, graph, envelope = retained_state
    result = validate_compatibility(envelope.manifest, openapi, catalog, graph)

    assert envelope.manifest_sha256 == canonical_json_digest(envelope.manifest)
    assert result.compatible is False
    assert len(result.issues) == 2
    assert {item.code for item in result.issues} == {"unexpected_lineage_issue"}
    assert {item.subject for item in result.issues} == {
        "results:llm-inputs/m18-browser-llm-input-20261130-v1.json"
    }
    assert result.openapi_sha256 == envelope.manifest.openapi.document_sha256
    assert envelope.manifest.manifest_version == "1.1.0"
    assert len(envelope.manifest.openapi.operations) == 37
    assert len(envelope.manifest.artifact_contracts) == 14
    assert len(envelope.manifest.required_artifacts) == 23
    assert len(envelope.manifest.required_lineage) == 21
    assert len(envelope.manifest.historical_exceptions) == 15
    assert all(item.nonblocking for item in envelope.manifest.historical_exceptions)
    assert len(
        artifact_lineage_compatibility_issues(envelope.manifest, catalog, graph)
    ) == 2
    manifest_entry = next(
        item
        for item in catalog.entries
        if item.artifact_type is ArtifactType.COMPATIBILITY_MANIFEST
    )
    assert manifest_entry.artifact_id == envelope.manifest.manifest_id
    assert manifest_entry.payload_sha256 == envelope.manifest_sha256


def test_openapi_drift_and_malformed_operations_fail_closed(
    retained_state: tuple[dict[str, Any], Any, Any, CompatibilityManifestEnvelope],
) -> None:
    openapi, catalog, graph, envelope = retained_state
    changed = json.loads(json.dumps(openapi))
    del changed["paths"]["/readyz"]
    result = validate_compatibility(envelope.manifest, changed, catalog, graph)
    assert result.compatible is False
    assert {item.code for item in result.issues} == {
        "openapi_digest_mismatch",
        "openapi_operations_mismatch",
        "unexpected_lineage_issue",
    }

    malformed = {**openapi, "paths": []}
    malformed_result = validate_compatibility(
        envelope.manifest, malformed, catalog, graph
    )
    assert "invalid_openapi" in {item.code for item in malformed_result.issues}

    changed_versions = {
        **openapi,
        "openapi": "9.9.9",
        "info": {**openapi["info"], "version": "9.9.9"},
    }
    version_result = validate_compatibility(
        envelope.manifest, changed_versions, catalog, graph
    )
    assert {"openapi_version_mismatch", "api_version_mismatch"}.issubset(
        {item.code for item in version_result.issues}
    )


def test_required_artifact_schema_and_lineage_drift_fail_closed(
    retained_state: tuple[dict[str, Any], Any, Any, CompatibilityManifestEnvelope],
) -> None:
    openapi, catalog, graph, envelope = retained_state
    required_key = envelope.manifest.required_artifacts[0].artifact_key
    changed_entries = tuple(
        item.model_copy(update={"content_sha256": "0" * 64})
        if item.artifact_key == required_key
        else item
        for item in catalog.entries
    )
    changed_catalog = catalog.model_copy(update={"entries": changed_entries})
    result = validate_compatibility(envelope.manifest, openapi, changed_catalog, graph)
    assert "required_artifact_mismatch" in {item.code for item in result.issues}

    missing_catalog = catalog.model_copy(
        update={
            "entries": tuple(
                item for item in catalog.entries if item.artifact_key != required_key
            )
        }
    )
    missing_result = validate_compatibility(
        envelope.manifest, openapi, missing_catalog, graph
    )
    assert "required_artifact_missing" in {item.code for item in missing_result.issues}

    valid_entry = next(
        item for item in catalog.entries if item.artifact_type is ArtifactType.ANALYSIS
    )
    unsupported = valid_entry.model_copy(update={"schema_version": "9.9"})
    schema_catalog = catalog.model_copy(
        update={
            "entries": tuple(
                unsupported if item is valid_entry else item for item in catalog.entries
            )
        }
    )
    schema_result = validate_compatibility(
        envelope.manifest, openapi, schema_catalog, graph
    )
    assert "unsupported_artifact_schema" in {item.code for item in schema_result.issues}

    required_edge = envelope.manifest.required_lineage[0]
    reduced_graph = graph.model_copy(
        update={
            "edges": tuple(
                item
                for item in graph.edges
                if not (
                    item.child_key == required_edge.child_key
                    and item.parent_key == required_edge.parent_key
                    and item.relationship is required_edge.relationship
                )
            )
        }
    )
    lineage_result = validate_compatibility(
        envelope.manifest, openapi, catalog, reduced_graph
    )
    assert "required_lineage_missing" in {item.code for item in lineage_result.issues}


def test_historical_exceptions_are_exact_not_wildcards(
    retained_state: tuple[dict[str, Any], Any, Any, CompatibilityManifestEnvelope],
) -> None:
    openapi, catalog, graph, envelope = retained_state
    unexpected = ArtifactIssue(
        code="lineage_missing",
        artifact_key="results:new-artifact.json",
        message="A new missing parent must not be waived.",
    )
    extra_graph = graph.model_copy(update={"issues": (*graph.issues, unexpected)})
    extra_result = validate_compatibility(
        envelope.manifest, openapi, catalog, extra_graph
    )
    assert "unexpected_lineage_issue" in {item.code for item in extra_result.issues}

    reduced_graph = graph.model_copy(update={"issues": graph.issues[1:]})
    reduced_result = validate_compatibility(
        envelope.manifest, openapi, catalog, reduced_graph
    )
    assert "historical_exception_changed" in {
        item.code for item in reduced_result.issues
    }
    assert compatibility_issue_message_digest(unexpected.message) == (
        "dc6be159f18182bef76c420d6892e4f8582bfe73b93ddafaf0be3bec1fbcdc16"
    )


def test_manifest_contract_rejects_digest_order_and_endpoint_drift(
    retained_state: tuple[dict[str, Any], Any, Any, CompatibilityManifestEnvelope],
) -> None:
    _, _, _, envelope = retained_state
    with pytest.raises(ValidationError, match="digest does not match"):
        CompatibilityManifestEnvelope.model_validate(
            {**envelope.model_dump(), "manifest_sha256": "0" * 64}
        )

    payload = envelope.manifest.model_dump()
    payload["required_artifacts"] = tuple(
        reversed(envelope.manifest.required_artifacts)
    )
    with pytest.raises(ValidationError, match="required artifacts"):
        CompatibilityManifest.model_validate(payload)

    lineage = envelope.manifest.required_lineage[0].model_copy(
        update={"parent_key": "results:not-required.json"}
    )
    payload = envelope.manifest.model_dump()
    payload["required_lineage"] = (lineage, *envelope.manifest.required_lineage[1:])
    with pytest.raises(ValidationError, match="endpoints"):
        CompatibilityManifest.model_validate(payload)


def test_manifest_loader_rejects_missing_corrupt_symlink_and_oversize(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(CompatibilityManifestError, match="does not exist"):
        load_compatibility_manifest(tmp_path / "missing.json")

    corrupt = tmp_path / "corrupt.json"
    corrupt.write_text("{}")
    with pytest.raises(CompatibilityManifestError, match="invalid"):
        load_compatibility_manifest(corrupt)

    linked = tmp_path / "linked.json"
    linked.symlink_to(MANIFEST_PATH)
    with pytest.raises(CompatibilityManifestError, match="symlink"):
        load_compatibility_manifest(linked)

    monkeypatch.setattr("kri.compatibility.MAX_COMPATIBILITY_MANIFEST_BYTES", 1)
    with pytest.raises(CompatibilityManifestError, match="size limit"):
        load_compatibility_manifest(MANIFEST_PATH)


@pytest.mark.parametrize(
    "document, message",
    [
        ({"paths": {"/x": []}}, "path entries"),
        ({"paths": {"/x": {"get": []}}}, "operations must be objects"),
        ({"paths": {"/x": {"get": {}}}}, "operation IDs"),
    ],
)
def test_openapi_surface_rejects_malformed_documents(
    document: dict[str, Any], message: str
) -> None:
    with pytest.raises(CompatibilityManifestError, match=message):
        openapi_operations(document)


def test_openapi_surface_ignores_nonoperation_path_fields() -> None:
    operations = openapi_operations(
        {
            "paths": {
                "/x": {
                    "parameters": [],
                    "get": {"operationId": "get_x"},
                }
            }
        }
    )
    assert [(item.path, item.method, item.operation_id) for item in operations] == [
        ("/x", "GET", "get_x")
    ]


def test_manifest_contract_all_order_identity_and_support_guards(
    retained_state: tuple[dict[str, Any], Any, Any, CompatibilityManifestEnvelope],
) -> None:
    _, _, _, envelope = retained_state
    manifest = envelope.manifest
    openapi = manifest.openapi.model_dump(mode="json")
    with pytest.raises(ValidationError, match="OpenAPI operations"):
        OpenApiCompatibilityContract.model_validate(
            {**openapi, "operations": [openapi["operations"][0]] * 2}
        )
    with pytest.raises(ValidationError, match="unknown artifacts"):
        SupportedArtifactContract(
            artifact_type=ArtifactType.UNKNOWN, schema_versions=("1.0",)
        )
    with pytest.raises(ValidationError, match="unique and sorted"):
        SupportedArtifactContract(
            artifact_type=ArtifactType.ANALYSIS, schema_versions=("2.0", "1.0")
        )

    base = manifest.model_dump(mode="json")
    with pytest.raises(ValidationError, match="manifest ID"):
        CompatibilityManifest.model_validate({**base, "manifest_id": "INVALID"})
    with pytest.raises(ValidationError, match="timestamp"):
        CompatibilityManifest.model_validate(
            {**base, "created_at": datetime(2026, 11, 15)}
        )
    with pytest.raises(ValidationError, match="supported artifact contracts"):
        CompatibilityManifest.model_validate(
            {**base, "artifact_contracts": list(reversed(base["artifact_contracts"]))}
        )
    with pytest.raises(ValidationError, match="required lineage"):
        CompatibilityManifest.model_validate(
            {**base, "required_lineage": list(reversed(base["required_lineage"]))}
        )
    unsupported = dict(base["required_artifacts"][0])
    unsupported["schema_version"] = "999.0"
    with pytest.raises(ValidationError, match="supported schema"):
        CompatibilityManifest.model_validate(
            {
                **base,
                "required_artifacts": [
                    unsupported,
                    *base["required_artifacts"][1:],
                ],
            }
        )
    first_exception = base["historical_exceptions"][0]
    with pytest.raises(ValidationError, match="exception IDs"):
        CompatibilityManifest.model_validate(
            {
                **base,
                "historical_exceptions": [
                    first_exception,
                    first_exception,
                ],
            }
        )
    duplicate_fingerprint = {
        **first_exception,
        "exception_id": "different_exception_id",
    }
    with pytest.raises(ValidationError, match="fingerprints"):
        CompatibilityManifest.model_validate(
            {
                **base,
                "historical_exceptions": [
                    first_exception,
                    duplicate_fingerprint,
                ],
            }
        )

    with pytest.raises(ValidationError, match="status"):
        CompatibilityValidationResult(
            manifest_id=manifest.manifest_id,
            manifest_sha256=envelope.manifest_sha256,
            openapi_sha256=manifest.openapi.document_sha256,
            compatible=True,
            issues=(
                {
                    "code": "drift",
                    "subject": "manifest",
                    "message": "drift",
                },
            ),
        )
