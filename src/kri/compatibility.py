"""Pure offline validation for the versioned M17 compatibility manifest."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from kri.contracts import (
    ArtifactCatalog,
    ArtifactValidationStatus,
    CompatibilityIssue,
    CompatibilityManifest,
    CompatibilityManifestEnvelope,
    CompatibilityValidationResult,
    LineageGraph,
    LineageValidationStatus,
    OpenApiOperationContract,
)

MAX_COMPATIBILITY_MANIFEST_BYTES = 2 * 1024 * 1024
_HTTP_METHODS = frozenset({"delete", "get", "patch", "post", "put"})


class CompatibilityManifestError(RuntimeError):
    """A compatibility manifest or OpenAPI document was unsafe or invalid."""


def canonical_json_digest(value: object) -> str:
    """Return a stable SHA-256 for a JSON-compatible object or contract."""

    if isinstance(value, BaseModel):
        value = value.model_dump(mode="json")
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def compatibility_issue_message_digest(message: str) -> str:
    """Return the exact message fingerprint used by historical exceptions."""

    return hashlib.sha256(message.encode()).hexdigest()


def load_compatibility_manifest(path: Path) -> CompatibilityManifestEnvelope:
    """Load one bounded, non-symlink, digest-validated manifest envelope."""

    try:
        if path.is_symlink():
            raise CompatibilityManifestError(
                "compatibility manifest cannot be a symlink"
            )
        if path.stat().st_size > MAX_COMPATIBILITY_MANIFEST_BYTES:
            raise CompatibilityManifestError(
                "compatibility manifest exceeds the size limit"
            )
        return CompatibilityManifestEnvelope.model_validate_json(
            path.read_text(encoding="utf-8")
        )
    except FileNotFoundError as error:
        raise CompatibilityManifestError(
            f"compatibility manifest does not exist: {path}"
        ) from error
    except (OSError, ValidationError) as error:
        raise CompatibilityManifestError(
            f"invalid compatibility manifest: {error}"
        ) from error


def openapi_operations(
    document: Mapping[str, Any],
) -> tuple[OpenApiOperationContract, ...]:
    """Extract a deterministic path/method/operation-ID surface."""

    paths = document.get("paths")
    if not isinstance(paths, Mapping):
        raise CompatibilityManifestError("OpenAPI paths must be an object")
    operations: list[OpenApiOperationContract] = []
    for path, path_item in paths.items():
        if not isinstance(path, str) or not isinstance(path_item, Mapping):
            raise CompatibilityManifestError("OpenAPI path entries must be objects")
        for method, operation in path_item.items():
            if not isinstance(method, str) or method.lower() not in _HTTP_METHODS:
                continue
            if not isinstance(operation, Mapping):
                raise CompatibilityManifestError("OpenAPI operations must be objects")
            operation_id = operation.get("operationId")
            if not isinstance(operation_id, str):
                raise CompatibilityManifestError(
                    "OpenAPI operations require string operation IDs"
                )
            operations.append(
                OpenApiOperationContract(
                    path=path,
                    method=method.upper(),
                    operation_id=operation_id,
                )
            )
    return tuple(
        sorted(
            operations,
            key=lambda item: (item.path, item.method, item.operation_id),
        )
    )


def _issue(code: str, subject: str, message: str) -> CompatibilityIssue:
    return CompatibilityIssue(code=code, subject=subject, message=message)


def artifact_lineage_compatibility_issues(
    manifest: CompatibilityManifest,
    catalog: ArtifactCatalog,
    graph: LineageGraph,
) -> tuple[CompatibilityIssue, ...]:
    """Validate artifact contracts and exact historical lineage exceptions."""

    issues: list[CompatibilityIssue] = []
    supported = {
        item.artifact_type: set(item.schema_versions)
        for item in manifest.artifact_contracts
    }
    for catalog_entry in catalog.entries:
        if (
            catalog_entry.validation_status is ArtifactValidationStatus.VALID
            and catalog_entry.schema_version
            not in supported.get(catalog_entry.artifact_type, set())
        ):
            issues.append(
                _issue(
                    "unsupported_artifact_schema",
                    catalog_entry.artifact_key,
                    "Valid artifact uses a schema outside the compatibility manifest.",
                )
            )

    entries = {item.artifact_key: item for item in catalog.entries}
    for required_artifact in manifest.required_artifacts:
        matched_entry = entries.get(required_artifact.artifact_key)
        if matched_entry is None:
            issues.append(
                _issue(
                    "required_artifact_missing",
                    required_artifact.artifact_key,
                    "Required immutable artifact is missing.",
                )
            )
        elif (
            matched_entry.validation_status is not ArtifactValidationStatus.VALID
            or matched_entry.artifact_type is not required_artifact.artifact_type
            or matched_entry.schema_version != required_artifact.schema_version
            or matched_entry.content_sha256 != required_artifact.content_sha256
        ):
            issues.append(
                _issue(
                    "required_artifact_mismatch",
                    required_artifact.artifact_key,
                    "Required immutable artifact identity or content changed.",
                )
            )

    actual_edges = {
        (
            item.child_key,
            item.parent_key,
            item.relationship,
            item.digest_kind,
            item.expected_sha256,
        )
        for item in graph.edges
        if item.validation_status is LineageValidationStatus.VALID
    }
    for required_edge in manifest.required_lineage:
        key = (
            required_edge.child_key,
            required_edge.parent_key,
            required_edge.relationship,
            required_edge.digest_kind,
            required_edge.expected_sha256,
        )
        if key not in actual_edges:
            issues.append(
                _issue(
                    "required_lineage_missing",
                    required_edge.child_key,
                    (
                        f"Required lineage to {required_edge.parent_key} is absent "
                        "or invalid."
                    ),
                )
            )

    expected_exceptions = {
        (item.issue_code, item.artifact_key, item.message_sha256)
        for item in manifest.historical_exceptions
    }
    actual_exceptions = {
        (
            item.code,
            item.artifact_key or "",
            compatibility_issue_message_digest(item.message),
        )
        for item in graph.issues
    }
    for fingerprint in sorted(actual_exceptions - expected_exceptions):
        issues.append(
            _issue(
                "unexpected_lineage_issue",
                fingerprint[1] or "lineage",
                "Lineage graph contains an undeclared issue.",
            )
        )
    for fingerprint in sorted(expected_exceptions - actual_exceptions):
        issues.append(
            _issue(
                "historical_exception_changed",
                fingerprint[1],
                "Declared historical lineage exception is absent or changed.",
            )
        )
    return tuple(
        sorted(issues, key=lambda item: (item.code, item.subject, item.message))
    )


def validate_compatibility(
    manifest: CompatibilityManifest,
    openapi_document: Mapping[str, Any],
    catalog: ArtifactCatalog,
    graph: LineageGraph,
) -> CompatibilityValidationResult:
    """Compare current offline API and retained lineage to one exact manifest."""

    issues: list[CompatibilityIssue] = []
    openapi_sha256 = canonical_json_digest(openapi_document)
    if openapi_sha256 != manifest.openapi.document_sha256:
        issues.append(
            _issue(
                "openapi_digest_mismatch",
                "openapi",
                "Canonical OpenAPI document digest changed.",
            )
        )
    if openapi_document.get("openapi") != manifest.openapi.openapi_version:
        issues.append(
            _issue("openapi_version_mismatch", "openapi", "OpenAPI version changed.")
        )
    info = openapi_document.get("info")
    api_version = info.get("version") if isinstance(info, Mapping) else None
    if api_version != manifest.openapi.api_version:
        issues.append(_issue("api_version_mismatch", "openapi", "API version changed."))
    try:
        actual_operations = openapi_operations(openapi_document)
    except CompatibilityManifestError as error:
        actual_operations = ()
        issues.append(_issue("invalid_openapi", "openapi", str(error)))
    if actual_operations != manifest.openapi.operations:
        issues.append(
            _issue(
                "openapi_operations_mismatch",
                "openapi",
                "OpenAPI path, method, or operation ID surface changed.",
            )
        )

    issues.extend(artifact_lineage_compatibility_issues(manifest, catalog, graph))

    issues.sort(key=lambda item: (item.code, item.subject, item.message))
    return CompatibilityValidationResult(
        manifest_id=manifest.manifest_id,
        manifest_sha256=canonical_json_digest(manifest),
        openapi_sha256=openapi_sha256,
        compatible=not issues,
        issues=tuple(issues),
    )
