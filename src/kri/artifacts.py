"""Read-only M15 artifact discovery, history, and lineage validation."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict, deque
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from kri.contracts import (
    AnalysisReport,
    ArtifactCatalog,
    ArtifactDigestKind,
    ArtifactEntry,
    ArtifactIssue,
    ArtifactPage,
    ArtifactParentReference,
    ArtifactType,
    ArtifactValidationStatus,
    CompatibilityManifestEnvelope,
    EffectivenessPlanEnvelope,
    EffectivenessTrialManifest,
    ExperimentRecord,
    InferenceArtifactEnvelope,
    LineageEdge,
    LineageGraph,
    LineageRelationship,
    LineageValidationStatus,
    LLMInputArtifact,
    LLMQualityDatasetEnvelope,
    LLMQualityEvaluationEnvelope,
    ObservationSnapshot,
    OperationalEvidencePackage,
    RecommendationEffectivenessReportEnvelope,
    RetrievalEvaluationDataset,
    RetrievalEvaluationReport,
)
from kri.observations import ObservationBuilder, ObservationError

CATALOG_BUILDER_VERSION = "1.0"
DEFAULT_MAX_FILES = 10_000
DEFAULT_MAX_FILE_BYTES = 16 * 1024 * 1024
DEFAULT_MAX_INSPECTION_BYTES = 1024 * 1024


class ArtifactCatalogError(RuntimeError):
    """Configured roots or bounded artifact reads are unsafe or invalid."""


def _canonical_digest(value: BaseModel) -> str:
    encoded = json.dumps(
        value.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


def _parent(
    relationship: LineageRelationship,
    parent_type: ArtifactType,
    expected_sha256: str,
    digest_kind: ArtifactDigestKind,
    parent_id: str | None = None,
) -> ArtifactParentReference:
    return ArtifactParentReference(
        relationship=relationship,
        parent_type=parent_type,
        parent_id=parent_id,
        expected_sha256=expected_sha256,
        digest_kind=digest_kind,
    )


class ArtifactCatalogBuilder:
    """Build a bounded catalog from authoritative JSON artifact roots."""

    def __init__(
        self,
        roots: Mapping[str, Path],
        *,
        max_files: int = DEFAULT_MAX_FILES,
        max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        if not roots:
            raise ArtifactCatalogError("at least one artifact root is required")
        if max_files < 1 or max_file_bytes < 1:
            raise ArtifactCatalogError("artifact scan bounds must be positive")
        self.roots = dict(roots)
        self.max_files = max_files
        self.max_file_bytes = max_file_bytes
        self.clock = clock

    def build(self, catalog_id: str) -> ArtifactCatalog:
        entries: list[ArtifactEntry] = []
        issues: list[ArtifactIssue] = []
        scan_records: list[tuple[str, str, str, int]] = []
        file_count = 0
        for root_id, configured_root in sorted(self.roots.items()):
            root = configured_root.resolve()
            if not root.is_dir():
                raise ArtifactCatalogError(
                    f"artifact root is not a directory: {root_id}"
                )
            for path in sorted(configured_root.rglob("*.json")):
                if not path.is_file():
                    continue
                file_count += 1
                if file_count > self.max_files:
                    raise ArtifactCatalogError(
                        "artifact scan exceeds configured file limit"
                    )
                relative = path.relative_to(configured_root).as_posix()
                key = f"{root_id}:{relative}"
                resolved = path.resolve()
                if not resolved.is_relative_to(root):
                    issues.append(
                        ArtifactIssue(
                            code="unsafe_path",
                            artifact_key=key,
                            message="Artifact resolves outside its configured root.",
                        )
                    )
                    scan_records.append((root_id, relative, "unsafe", 0))
                    continue
                size = resolved.stat().st_size
                if size > self.max_file_bytes:
                    issues.append(
                        ArtifactIssue(
                            code="artifact_too_large",
                            artifact_key=key,
                            message="Artifact exceeds the configured file-size limit.",
                        )
                    )
                    scan_records.append((root_id, relative, "too-large", size))
                    continue
                with resolved.open("rb") as stream:
                    content = stream.read(self.max_file_bytes + 1)
                if len(content) > self.max_file_bytes:
                    issues.append(
                        ArtifactIssue(
                            code="artifact_too_large",
                            artifact_key=key,
                            message="Artifact grew beyond the file-size limit.",
                        )
                    )
                    scan_records.append((root_id, relative, "too-large", len(content)))
                    continue
                content_sha256 = hashlib.sha256(content).hexdigest()
                scan_records.append((root_id, relative, content_sha256, size))
                entry = self._entry(root_id, relative, content, content_sha256)
                entries.append(entry)
                if entry.validation_status is not ArtifactValidationStatus.VALID:
                    issues.append(
                        ArtifactIssue(
                            code=(
                                "unsupported_artifact"
                                if entry.validation_status
                                is ArtifactValidationStatus.UNSUPPORTED
                                else "invalid_artifact"
                            ),
                            artifact_key=entry.artifact_key,
                            message=entry.validation_error
                            or "Artifact did not validate.",
                        )
                    )
        entries.sort(key=lambda item: item.artifact_key)
        identities: dict[tuple[ArtifactType, str], list[str]] = defaultdict(list)
        for entry in entries:
            if entry.validation_status is ArtifactValidationStatus.VALID:
                identities[(entry.artifact_type, entry.artifact_id)].append(
                    entry.artifact_key
                )
        for (artifact_type, artifact_id), keys in sorted(
            identities.items(), key=lambda item: (item[0][0].value, item[0][1])
        ):
            if len(keys) > 1:
                for key in keys:
                    issues.append(
                        ArtifactIssue(
                            code="duplicate_artifact_identity",
                            artifact_key=key,
                            message=(
                                f"Duplicate {artifact_type.value} identity: "
                                f"{artifact_id}."
                            ),
                        )
                    )
        scan_sha256 = hashlib.sha256(
            json.dumps(scan_records, separators=(",", ":")).encode()
        ).hexdigest()
        built_at = self.clock()
        if built_at.tzinfo is None:
            raise ArtifactCatalogError("catalog clock returned a naive timestamp")
        return ArtifactCatalog(
            catalog_id=catalog_id,
            built_at=built_at,
            root_ids=tuple(sorted(self.roots)),
            source_scan_sha256=scan_sha256,
            entries=tuple(entries),
            issues=tuple(
                sorted(
                    issues,
                    key=lambda item: (
                        item.artifact_key or "",
                        item.code,
                        item.message,
                    ),
                )
            ),
        )

    def _entry(
        self,
        root_id: str,
        relative_path: str,
        content: bytes,
        content_sha256: str,
    ) -> ArtifactEntry:
        key = f"{root_id}:{relative_path}"
        try:
            raw = json.loads(content)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            return self._failed_entry(
                root_id,
                relative_path,
                content_sha256,
                len(content),
                ArtifactType.UNKNOWN,
                ArtifactValidationStatus.INVALID,
                f"Invalid JSON: {error}",
            )
        if not isinstance(raw, dict):
            return self._failed_entry(
                root_id,
                relative_path,
                content_sha256,
                len(content),
                ArtifactType.UNKNOWN,
                ArtifactValidationStatus.UNSUPPORTED,
                "Top-level JSON value is not an artifact object.",
            )
        detected = self._detect(raw)
        if detected is None:
            return self._failed_entry(
                root_id,
                relative_path,
                content_sha256,
                len(content),
                ArtifactType.UNKNOWN,
                ArtifactValidationStatus.UNSUPPORTED,
                "No supported M1-M14 owning contract matched the JSON shape.",
            )
        artifact_type, model_type = detected
        try:
            model = model_type.model_validate(raw)
            if isinstance(model, ObservationSnapshot):
                ObservationBuilder().replay(model)
            fields = self._fields(artifact_type, model)
            return ArtifactEntry(
                artifact_key=key,
                root_id=root_id,
                relative_path=relative_path,
                artifact_type=artifact_type,
                content_sha256=content_sha256,
                size_bytes=len(content),
                validation_status=ArtifactValidationStatus.VALID,
                **fields,
            )
        except (ValidationError, ObservationError, ValueError) as error:
            artifact_id = self._candidate_id(artifact_type, raw, content_sha256)
            return self._failed_entry(
                root_id,
                relative_path,
                content_sha256,
                len(content),
                artifact_type,
                ArtifactValidationStatus.INVALID,
                str(error)[:1000],
                artifact_id,
                str(raw.get("schema_version"))
                if raw.get("schema_version") is not None
                else None,
            )

    @staticmethod
    def _detect(raw: dict[str, Any]) -> tuple[ArtifactType, type[BaseModel]] | None:
        if "manifest_sha256" in raw and "manifest" in raw:
            return ArtifactType.COMPATIBILITY_MANIFEST, CompatibilityManifestEnvelope
        if "plan_sha256" in raw and "plan" in raw:
            return ArtifactType.EFFECTIVENESS_PLAN, EffectivenessPlanEnvelope
        if "package_sha256" in raw and "package" in raw:
            return ArtifactType.LLM_INPUT, LLMInputArtifact
        if "artifact_sha256" in raw and "artifact" in raw:
            return ArtifactType.INFERENCE, InferenceArtifactEnvelope
        if "dataset_sha256" in raw and "dataset" in raw:
            return ArtifactType.LLM_QUALITY_DATASET, LLMQualityDatasetEnvelope
        if "report_sha256" in raw and isinstance(raw.get("report"), dict):
            report = raw["report"]
            if "classification" in report and "plan_id" in report:
                return (
                    ArtifactType.EFFECTIVENESS_REPORT,
                    RecommendationEffectivenessReportEnvelope,
                )
            if "evaluation_id" in report and "trials" in report:
                return (
                    ArtifactType.LLM_QUALITY_EVALUATION,
                    LLMQualityEvaluationEnvelope,
                )
        if "experiment_id" in raw and "workload_configuration" in raw:
            return ArtifactType.EXPERIMENT, ExperimentRecord
        if "observation_id" in raw and "workload_snapshot" in raw:
            return ArtifactType.OBSERVATION, ObservationSnapshot
        if "analysis_id" in raw and "statistics" in raw and "provenance" in raw:
            return ArtifactType.ANALYSIS, AnalysisReport
        if "analysis_id" in raw and "bundles" in raw:
            return ArtifactType.OPERATIONAL_EVIDENCE, OperationalEvidencePackage
        if "plan_id" in raw and "trials" in raw and "plan_sha256" in raw:
            return (
                ArtifactType.EFFECTIVENESS_TRIAL_MANIFEST,
                EffectivenessTrialManifest,
            )
        if "evaluated_at" in raw and "mean_recall_at_k" in raw:
            return ArtifactType.RETRIEVAL_EVALUATION, RetrievalEvaluationReport
        if "authored_by" in raw and "reviewed_by" in raw and "cases" in raw:
            return ArtifactType.RETRIEVAL_DATASET, RetrievalEvaluationDataset
        return None

    @staticmethod
    def _candidate_id(
        artifact_type: ArtifactType, raw: dict[str, Any], digest: str
    ) -> str:
        nested = (
            raw.get("manifest")
            or raw.get("plan")
            or raw.get("report")
            or raw.get("package")
            or raw.get("artifact")
            or raw.get("dataset")
        )
        values = nested if isinstance(nested, dict) else raw
        for field in (
            "manifest_id",
            "experiment_id",
            "observation_id",
            "analysis_id",
            "plan_id",
            "report_id",
            "package_id",
            "run_id",
            "evaluation_id",
            "dataset_version",
        ):
            value = values.get(field)
            if isinstance(value, str) and value:
                return value
        return f"{artifact_type.value}:{digest[:16]}"

    @staticmethod
    def _failed_entry(
        root_id: str,
        relative_path: str,
        content_sha256: str,
        size_bytes: int,
        artifact_type: ArtifactType,
        status: ArtifactValidationStatus,
        error: str,
        artifact_id: str | None = None,
        schema_version: str | None = None,
    ) -> ArtifactEntry:
        return ArtifactEntry(
            artifact_key=f"{root_id}:{relative_path}",
            root_id=root_id,
            relative_path=relative_path,
            artifact_type=artifact_type,
            artifact_id=artifact_id or f"unknown:{content_sha256[:16]}",
            schema_version=schema_version,
            validation_status=status,
            validation_error=error,
            content_sha256=content_sha256,
            size_bytes=size_bytes,
        )

    @staticmethod
    def _fields(artifact_type: ArtifactType, model: BaseModel) -> dict[str, Any]:
        payload_sha256 = _canonical_digest(model)
        value: Any
        parents: Any
        package: Any
        artifact: Any
        dataset: Any
        report: Any
        plan: Any
        if artifact_type is ArtifactType.EXPERIMENT:
            value = ExperimentRecord.model_validate(model)
            return {
                "artifact_id": value.experiment_id,
                "schema_version": value.schema_version,
                "created_at": value.start_timestamp,
                "status": value.lifecycle_state.value,
                "payload_sha256": payload_sha256,
                "experiment_id": value.experiment_id,
            }
        if artifact_type is ArtifactType.OBSERVATION:
            value = ObservationSnapshot.model_validate(model)
            return {
                "artifact_id": value.observation_id,
                "schema_version": value.schema_version,
                "created_at": value.created_at,
                "status": value.quality_report.status.value,
                "payload_sha256": payload_sha256,
                "source_sha256": value.provenance.source_digest_sha256,
                "workload_identity": value.workload_snapshot.identity,
                "cluster": value.workload_snapshot.identity.cluster,
                "namespace": value.workload_snapshot.identity.namespace,
                "workload": value.workload_snapshot.identity.deployment_name,
                "observation_id": value.observation_id,
            }
        if artifact_type is ArtifactType.ANALYSIS:
            value = AnalysisReport.model_validate(model)
            return {
                "artifact_id": value.analysis_id,
                "schema_version": value.schema_version,
                "created_at": value.created_at,
                "status": value.sufficiency.value,
                "payload_sha256": payload_sha256,
                "source_sha256": value.provenance.observation_source_digest_sha256,
                "workload_identity": value.identity,
                "cluster": value.identity.cluster,
                "namespace": value.identity.namespace,
                "workload": value.identity.deployment_name,
                "observation_id": value.observation_id,
                "analysis_id": value.analysis_id,
                "parents": (
                    _parent(
                        LineageRelationship.ANALYZES,
                        ArtifactType.OBSERVATION,
                        value.provenance.observation_source_digest_sha256,
                        ArtifactDigestKind.SOURCE,
                        value.observation_id,
                    ),
                ),
            }
        if artifact_type is ArtifactType.OPERATIONAL_EVIDENCE:
            value = OperationalEvidencePackage.model_validate(model)
            return {
                "artifact_id": f"evidence:{value.analysis_id}",
                "schema_version": value.schema_version,
                "created_at": value.created_at,
                "status": value.analysis_sufficiency.value,
                "payload_sha256": payload_sha256,
                "source_sha256": value.analysis_source_digest_sha256,
                "observation_id": value.observation_id,
                "analysis_id": value.analysis_id,
                "parents": (
                    _parent(
                        LineageRelationship.RETRIEVES_FOR,
                        ArtifactType.ANALYSIS,
                        value.analysis_source_digest_sha256,
                        ArtifactDigestKind.SOURCE,
                        value.analysis_id,
                    ),
                ),
            }
        if artifact_type is ArtifactType.RETRIEVAL_DATASET:
            value = RetrievalEvaluationDataset.model_validate(model)
            return {
                "artifact_id": f"retrieval-dataset:{value.dataset_version}",
                "schema_version": value.schema_version,
                "created_at": value.reviewed_at,
                "status": "reviewed",
                "payload_sha256": payload_sha256,
            }
        if artifact_type is ArtifactType.RETRIEVAL_EVALUATION:
            value = RetrievalEvaluationReport.model_validate(model)
            return {
                "artifact_id": f"retrieval-evaluation:{payload_sha256[:16]}",
                "schema_version": value.schema_version,
                "created_at": value.evaluated_at,
                "status": "passed" if value.passed else "failed",
                "payload_sha256": payload_sha256,
                "parents": (
                    _parent(
                        LineageRelationship.EVALUATES_DATASET,
                        ArtifactType.RETRIEVAL_DATASET,
                        value.dataset_sha256,
                        ArtifactDigestKind.PAYLOAD,
                        f"retrieval-dataset:{value.dataset_version}",
                    ),
                ),
            }
        if artifact_type is ArtifactType.LLM_INPUT:
            value = LLMInputArtifact.model_validate(model)
            package = value.package
            return {
                "artifact_id": package.package_id,
                "schema_version": value.schema_version,
                "created_at": package.created_at,
                "status": package.retrieval_status.value,
                "payload_sha256": value.package_sha256,
                "source_sha256": package.analysis_source_digest_sha256,
                "workload_identity": package.identity,
                "cluster": package.identity.cluster,
                "namespace": package.identity.namespace,
                "workload": package.identity.deployment_name,
                "observation_id": package.observation_id,
                "analysis_id": package.analysis_id,
                "package_id": package.package_id,
                "parents": (
                    _parent(
                        LineageRelationship.BUILT_FROM_ANALYSIS,
                        ArtifactType.ANALYSIS,
                        package.analysis_digest_sha256,
                        ArtifactDigestKind.PAYLOAD,
                        package.analysis_id,
                    ),
                    _parent(
                        LineageRelationship.BUILT_FROM_EVIDENCE,
                        ArtifactType.OPERATIONAL_EVIDENCE,
                        package.operational_evidence_digest_sha256,
                        ArtifactDigestKind.PAYLOAD,
                        f"evidence:{package.analysis_id}",
                    ),
                    _parent(
                        LineageRelationship.BUILT_FROM_OBSERVATION,
                        ArtifactType.OBSERVATION,
                        package.analysis_source_digest_sha256,
                        ArtifactDigestKind.SOURCE,
                        package.observation_id,
                    ),
                ),
            }
        if artifact_type is ArtifactType.INFERENCE:
            value = InferenceArtifactEnvelope.model_validate(model)
            artifact = value.artifact
            return {
                "artifact_id": artifact.run_id,
                "schema_version": value.schema_version,
                "created_at": artifact.requested_at,
                "status": artifact.status.value,
                "payload_sha256": value.artifact_sha256,
                "package_id": artifact.package_id,
                "run_id": artifact.run_id,
                "parents": (
                    _parent(
                        LineageRelationship.INFERRED_FROM,
                        ArtifactType.LLM_INPUT,
                        artifact.package_sha256,
                        ArtifactDigestKind.PAYLOAD,
                        artifact.package_id,
                    ),
                ),
            }
        if artifact_type is ArtifactType.LLM_QUALITY_DATASET:
            value = LLMQualityDatasetEnvelope.model_validate(model)
            dataset = value.dataset
            parents = tuple(
                _parent(
                    LineageRelationship.EVALUATES_INPUT,
                    ArtifactType.LLM_INPUT,
                    case.package_sha256,
                    ArtifactDigestKind.PAYLOAD,
                    case.package_id,
                )
                for case in dataset.cases
            )
            return {
                "artifact_id": f"llm-quality-dataset:{dataset.dataset_version}",
                "schema_version": value.schema_version,
                "created_at": dataset.created_at,
                "status": "reviewed",
                "payload_sha256": value.dataset_sha256,
                "parents": parents,
            }
        if artifact_type is ArtifactType.LLM_QUALITY_EVALUATION:
            value = LLMQualityEvaluationEnvelope.model_validate(model)
            report = value.report
            parents = [
                _parent(
                    LineageRelationship.EVALUATES_DATASET,
                    ArtifactType.LLM_QUALITY_DATASET,
                    report.dataset_sha256,
                    ArtifactDigestKind.PAYLOAD,
                    f"llm-quality-dataset:{report.dataset_version}",
                )
            ]
            for trial in report.trials:
                parents.extend(
                    (
                        _parent(
                            LineageRelationship.EVALUATES_INFERENCE,
                            ArtifactType.INFERENCE,
                            trial.inference_artifact_sha256,
                            ArtifactDigestKind.PAYLOAD,
                            trial.inference_run_id,
                        ),
                        _parent(
                            LineageRelationship.EVALUATES_INPUT,
                            ArtifactType.LLM_INPUT,
                            trial.input_package_sha256,
                            ArtifactDigestKind.PAYLOAD,
                        ),
                    )
                )
            return {
                "artifact_id": report.evaluation_id,
                "schema_version": value.schema_version,
                "created_at": report.created_at,
                "status": report.evidence_class,
                "payload_sha256": value.report_sha256,
                "parents": tuple(parents),
            }
        if artifact_type is ArtifactType.EFFECTIVENESS_PLAN:
            value = EffectivenessPlanEnvelope.model_validate(model)
            plan = value.plan
            return {
                "artifact_id": plan.plan_id,
                "schema_version": value.schema_version,
                "created_at": plan.created_at,
                "status": "planned",
                "payload_sha256": value.plan_sha256,
                "cluster": plan.cluster,
                "namespace": plan.namespace,
                "workload": plan.workload,
                "analysis_id": plan.source_analysis_id,
                "plan_id": plan.plan_id,
                "parents": (
                    _parent(
                        LineageRelationship.PLANNED_FROM_ANALYSIS,
                        ArtifactType.ANALYSIS,
                        plan.source_analysis_sha256,
                        ArtifactDigestKind.PAYLOAD,
                        plan.source_analysis_id,
                    ),
                    _parent(
                        LineageRelationship.PLANNED_FROM_OBSERVATION,
                        ArtifactType.OBSERVATION,
                        plan.source_observation_sha256,
                        ArtifactDigestKind.SOURCE,
                    ),
                ),
            }
        if artifact_type is ArtifactType.EFFECTIVENESS_TRIAL_MANIFEST:
            value = EffectivenessTrialManifest.model_validate(model)
            parents = [
                _parent(
                    LineageRelationship.TRIALS_FOR_PLAN,
                    ArtifactType.EFFECTIVENESS_PLAN,
                    value.plan_sha256,
                    ArtifactDigestKind.PAYLOAD,
                    value.plan_id,
                )
            ]
            for trial in value.trials:
                parents.extend(
                    (
                        _parent(
                            LineageRelationship.TRIAL_EXPERIMENT,
                            ArtifactType.EXPERIMENT,
                            trial.experiment_sha256,
                            ArtifactDigestKind.CONTENT,
                            trial.experiment_id,
                        ),
                        _parent(
                            LineageRelationship.TRIAL_OBSERVATION,
                            ArtifactType.OBSERVATION,
                            trial.observation_sha256,
                            ArtifactDigestKind.CONTENT,
                            trial.observation_id,
                        ),
                    )
                )
            return {
                "artifact_id": f"trials:{value.plan_id}",
                "schema_version": value.schema_version,
                "status": "fixed",
                "payload_sha256": payload_sha256,
                "plan_id": value.plan_id,
                "parents": tuple(parents),
            }
        if artifact_type is ArtifactType.EFFECTIVENESS_REPORT:
            value = RecommendationEffectivenessReportEnvelope.model_validate(model)
            report = value.report
            return {
                "artifact_id": report.report_id,
                "schema_version": value.schema_version,
                "created_at": report.created_at,
                "status": report.classification.value,
                "payload_sha256": value.report_sha256,
                "plan_id": report.plan_id,
                "parents": (
                    _parent(
                        LineageRelationship.REPORTS_PLAN,
                        ArtifactType.EFFECTIVENESS_PLAN,
                        report.plan_sha256,
                        ArtifactDigestKind.PAYLOAD,
                        report.plan_id,
                    ),
                ),
            }
        if artifact_type is ArtifactType.COMPATIBILITY_MANIFEST:
            value = CompatibilityManifestEnvelope.model_validate(model)
            manifest = value.manifest
            return {
                "artifact_id": manifest.manifest_id,
                "schema_version": value.schema_version,
                "created_at": manifest.created_at,
                "status": "frozen",
                "payload_sha256": value.manifest_sha256,
            }
        raise ArtifactCatalogError(f"unsupported artifact adapter: {artifact_type}")


def build_lineage_graph(catalog: ArtifactCatalog) -> LineageGraph:
    """Resolve explicit parent references and report drift, orphans, and cycles."""

    valid_entries = [
        entry
        for entry in catalog.entries
        if entry.validation_status is ArtifactValidationStatus.VALID
    ]
    by_identity: dict[tuple[ArtifactType, str], list[ArtifactEntry]] = defaultdict(list)
    by_type: dict[ArtifactType, list[ArtifactEntry]] = defaultdict(list)
    for entry in valid_entries:
        by_identity[(entry.artifact_type, entry.artifact_id)].append(entry)
        by_type[entry.artifact_type].append(entry)
    issues: list[ArtifactIssue] = []
    for (artifact_type, artifact_id), entries in sorted(
        by_identity.items(), key=lambda item: (item[0][0].value, item[0][1])
    ):
        if len(entries) > 1:
            issues.append(
                ArtifactIssue(
                    code="duplicate_artifact_identity",
                    artifact_key=entries[0].artifact_key,
                    message=f"Duplicate {artifact_type.value} identity: {artifact_id}.",
                )
            )
    edges: list[LineageEdge] = []
    for child in valid_entries:
        for reference in child.parents:
            candidates = (
                by_identity.get((reference.parent_type, reference.parent_id), [])
                if reference.parent_id is not None
                else by_type.get(reference.parent_type, [])
            )
            matches = [
                entry
                for entry in candidates
                if _entry_digest(entry, reference.digest_kind)
                == reference.expected_sha256
            ]
            if len(matches) == 1:
                parent = matches[0]
                status = LineageValidationStatus.VALID
                resolved = _entry_digest(parent, reference.digest_kind)
            elif len(matches) > 1:
                parent = None
                status = LineageValidationStatus.AMBIGUOUS
                resolved = reference.expected_sha256
            elif candidates:
                parent = candidates[0] if len(candidates) == 1 else None
                status = (
                    LineageValidationStatus.DIGEST_MISMATCH
                    if len(candidates) == 1
                    else LineageValidationStatus.AMBIGUOUS
                )
                resolved = (
                    _entry_digest(parent, reference.digest_kind)
                    if parent is not None
                    else None
                )
            else:
                parent = None
                status = LineageValidationStatus.MISSING
                resolved = None
            edge = LineageEdge(
                child_key=child.artifact_key,
                parent_key=parent.artifact_key if parent is not None else None,
                relationship=reference.relationship,
                parent_type=reference.parent_type,
                parent_id=reference.parent_id,
                digest_kind=reference.digest_kind,
                expected_sha256=reference.expected_sha256,
                resolved_sha256=resolved,
                validation_status=status,
            )
            edges.append(edge)
            if status is not LineageValidationStatus.VALID:
                issues.append(
                    ArtifactIssue(
                        code=f"lineage_{status.value}",
                        artifact_key=child.artifact_key,
                        related_artifact_key=edge.parent_key,
                        message=(
                            f"{reference.relationship.value} parent did not resolve "
                            f"as {reference.parent_type.value}/{reference.parent_id}."
                        ),
                    )
                )
    edges.sort(
        key=lambda item: (
            item.child_key,
            item.relationship.value,
            item.parent_type.value,
            item.parent_id or "",
            item.expected_sha256,
        )
    )
    cycle_nodes = _cycle_nodes(edges)
    if cycle_nodes:
        issues.append(
            ArtifactIssue(
                code="lineage_cycle",
                artifact_key=cycle_nodes[0],
                message="Lineage graph contains a directed cycle: "
                + ", ".join(cycle_nodes),
            )
        )
    issues.sort(key=lambda item: (item.artifact_key or "", item.code, item.message))
    return LineageGraph(
        catalog_id=catalog.catalog_id,
        source_scan_sha256=catalog.source_scan_sha256,
        node_keys=tuple(sorted(entry.artifact_key for entry in valid_entries)),
        edges=tuple(edges),
        issues=tuple(issues),
        valid=not issues
        and all(
            edge.validation_status is LineageValidationStatus.VALID for edge in edges
        ),
    )


def _entry_digest(entry: ArtifactEntry, kind: ArtifactDigestKind) -> str | None:
    if kind is ArtifactDigestKind.CONTENT:
        return entry.content_sha256
    if kind is ArtifactDigestKind.PAYLOAD:
        return entry.payload_sha256
    return entry.source_sha256


def _cycle_nodes(edges: Sequence[LineageEdge]) -> list[str]:
    adjacency: dict[str, list[str]] = defaultdict(list)
    for edge in edges:
        if (
            edge.validation_status is LineageValidationStatus.VALID
            and edge.parent_key is not None
        ):
            adjacency[edge.child_key].append(edge.parent_key)
    visiting: set[str] = set()
    visited: set[str] = set()
    stack: list[str] = []

    def visit(node: str) -> list[str]:
        if node in visiting:
            start = stack.index(node)
            return [*stack[start:], node]
        if node in visited:
            return []
        visiting.add(node)
        stack.append(node)
        for parent in sorted(adjacency.get(node, ())):
            cycle = visit(parent)
            if cycle:
                return cycle
        stack.pop()
        visiting.remove(node)
        visited.add(node)
        return []

    for node in sorted(adjacency):
        cycle = visit(node)
        if cycle:
            return cycle
    return []


def list_artifacts(
    catalog: ArtifactCatalog,
    *,
    artifact_type: ArtifactType | None = None,
    validation_status: ArtifactValidationStatus | None = None,
    status: str | None = None,
    experiment_id: str | None = None,
    observation_id: str | None = None,
    analysis_id: str | None = None,
    plan_id: str | None = None,
    page_size: int = 50,
    cursor: str | None = None,
) -> ArtifactPage:
    """Return one deterministic bounded page from a catalog."""

    if not 1 <= page_size <= 100:
        raise ArtifactCatalogError("page size must be from 1 through 100")
    if cursor is None:
        offset = 0
    elif cursor.isdecimal():
        offset = int(cursor)
    else:
        raise ArtifactCatalogError("catalog cursor must be a nonnegative decimal")
    values = [
        entry
        for entry in catalog.entries
        if artifact_type is None or entry.artifact_type is artifact_type
        if validation_status is None or entry.validation_status is validation_status
        if status is None or entry.status == status
        if experiment_id is None or entry.experiment_id == experiment_id
        if observation_id is None or entry.observation_id == observation_id
        if analysis_id is None or entry.analysis_id == analysis_id
        if plan_id is None or entry.plan_id == plan_id
    ]
    if offset > len(values):
        raise ArtifactCatalogError("catalog cursor exceeds the filtered result")
    page = values[offset : offset + page_size]
    next_offset = offset + len(page)
    return ArtifactPage(
        entries=tuple(page),
        total_count=len(values),
        next_cursor=str(next_offset) if next_offset < len(values) else None,
    )


def get_artifact(catalog: ArtifactCatalog, artifact_key: str) -> ArtifactEntry:
    """Resolve one exact catalog entry without filename inference."""

    matches = [entry for entry in catalog.entries if entry.artifact_key == artifact_key]
    if not matches:
        raise ArtifactCatalogError("artifact key is not present in the catalog")
    return matches[0]


def inspect_artifact(
    catalog: ArtifactCatalog,
    roots: Mapping[str, Path],
    artifact_key: str,
    *,
    max_bytes: int = DEFAULT_MAX_INSPECTION_BYTES,
) -> bytes:
    """Read bounded bytes only when the current source still matches the catalog."""

    if max_bytes < 1:
        raise ArtifactCatalogError("inspection size must be positive")
    entry = get_artifact(catalog, artifact_key)
    root = roots.get(entry.root_id)
    if root is None:
        raise ArtifactCatalogError("artifact root is not configured")
    resolved_root = root.resolve()
    path = (root / entry.relative_path).resolve()
    if not path.is_relative_to(resolved_root):
        raise ArtifactCatalogError("artifact inspection path escapes its root")
    if entry.size_bytes > max_bytes:
        raise ArtifactCatalogError("artifact exceeds the inspection-size limit")
    with path.open("rb") as stream:
        content = stream.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise ArtifactCatalogError("artifact grew beyond the inspection-size limit")
    if hashlib.sha256(content).hexdigest() != entry.content_sha256:
        raise ArtifactCatalogError("artifact content drifted after catalog build")
    return content


def traverse_lineage(
    graph: LineageGraph,
    start_key: str,
    *,
    direction: str = "ancestors",
    max_depth: int = 20,
    max_nodes: int = 500,
) -> tuple[str, ...]:
    """Return a bounded deterministic ancestor or descendant closure."""

    if start_key not in graph.node_keys:
        raise ArtifactCatalogError("lineage start key is not a graph node")
    if direction not in {"ancestors", "descendants"}:
        raise ArtifactCatalogError("lineage direction must be ancestors or descendants")
    if max_depth < 0 or max_nodes < 1:
        raise ArtifactCatalogError("lineage traversal bounds are invalid")
    adjacency: dict[str, set[str]] = defaultdict(set)
    for edge in graph.edges:
        if (
            edge.validation_status is not LineageValidationStatus.VALID
            or edge.parent_key is None
        ):
            continue
        source, target = (
            (edge.child_key, edge.parent_key)
            if direction == "ancestors"
            else (edge.parent_key, edge.child_key)
        )
        adjacency[source].add(target)
    found: set[str] = {start_key}
    pending: deque[tuple[str, int]] = deque([(start_key, 0)])
    while pending:
        node, depth = pending.popleft()
        if depth == max_depth:
            continue
        for related in sorted(adjacency.get(node, ())):
            if related in found:
                continue
            if len(found) >= max_nodes:
                raise ArtifactCatalogError("lineage traversal exceeds node limit")
            found.add(related)
            pending.append((related, depth + 1))
    return tuple(sorted(found))


class ArtifactHistory:
    """Refreshable in-memory M15 snapshot used by the M16 HTTP boundary."""

    def __init__(
        self,
        roots: Mapping[str, Path],
        *,
        catalog_id: str = "api-artifact-history",
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.roots = dict(roots)
        self.catalog_id = catalog_id
        self.builder = ArtifactCatalogBuilder(self.roots, clock=clock)
        self._catalog: ArtifactCatalog
        self._graph: LineageGraph
        self.refresh()

    def refresh(self) -> None:
        catalog = self.builder.build(self.catalog_id)
        self._catalog = catalog
        self._graph = build_lineage_graph(catalog)

    def catalog(self) -> ArtifactCatalog:
        return self._catalog

    def graph(self) -> LineageGraph:
        return self._graph

    def list(
        self,
        *,
        artifact_type: ArtifactType | None = None,
        validation_status: ArtifactValidationStatus | None = None,
        status: str | None = None,
        experiment_id: str | None = None,
        observation_id: str | None = None,
        analysis_id: str | None = None,
        plan_id: str | None = None,
        page_size: int = 50,
        cursor: str | None = None,
    ) -> ArtifactPage:
        return list_artifacts(
            self._catalog,
            artifact_type=artifact_type,
            validation_status=validation_status,
            status=status,
            experiment_id=experiment_id,
            observation_id=observation_id,
            analysis_id=analysis_id,
            plan_id=plan_id,
            page_size=page_size,
            cursor=cursor,
        )

    def get(self, artifact_key: str) -> ArtifactEntry:
        return get_artifact(self._catalog, artifact_key)

    def inspect(self, artifact_key: str) -> tuple[ArtifactEntry, object]:
        entry = self.get(artifact_key)
        content = inspect_artifact(self._catalog, self.roots, artifact_key)
        return entry, json.loads(content)

    def traverse(
        self,
        artifact_key: str,
        *,
        direction: str = "ancestors",
        max_depth: int = 20,
        max_nodes: int = 500,
    ) -> tuple[str, ...]:
        return traverse_lineage(
            self._graph,
            artifact_key,
            direction=direction,
            max_depth=max_depth,
            max_nodes=max_nodes,
        )
