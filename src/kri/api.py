"""M10/M16 FastAPI orchestration over the existing M1-M15 boundaries."""

import asyncio
import os
from collections.abc import AsyncIterator, Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, Literal, Protocol

import uvicorn
from fastapi import FastAPI, Header, Query, Request, Response, status
from fastapi import Path as ApiPath
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from kri.analysis import (
    AnalysisError,
    AnalysisStore,
    AnalysisStoreError,
    DeterministicAnalyzer,
)
from kri.artifacts import ArtifactCatalogError, ArtifactHistory
from kri.collectors import (
    CollectorError,
    KubectlReader,
    KubernetesCollector,
    PrometheusCollector,
)
from kri.config import Settings, load_settings
from kri.contracts import (
    EXPERIMENT_ID_PATTERN,
    OBSERVATION_ID_PATTERN,
    AnalysisCreateRequest,
    AnalysisReport,
    ApiErrorResponse,
    ApiHealthResponse,
    ApiOperationResponse,
    ApiReadinessResponse,
    ArtifactCatalog,
    ArtifactEntry,
    ArtifactInspection,
    ArtifactPage,
    ArtifactType,
    ArtifactValidationStatus,
    BackendOperation,
    EffectivenessApproval,
    EffectivenessEvaluationOperationRequest,
    EffectivenessEvaluationRequest,
    EffectivenessPlan,
    EffectivenessTrialReference,
    EvidenceCreateRequest,
    ExperimentRecord,
    InferenceCreateRequest,
    InferenceOperationRequest,
    InferenceOptions,
    InferenceRunArtifact,
    InferenceRunSummary,
    LineageGraph,
    LineageTraversal,
    LLMInputArtifact,
    LLMInputCreateRequest,
    LLMInputPackage,
    LLMInputSummary,
    LLMQualityDatasetEnvelope,
    LLMQualityEvaluationReport,
    LLMValidationReport,
    LoadConfiguration,
    MetricsRangeRequest,
    ObservationCreateRequest,
    ObservationSnapshot,
    ObservationSummary,
    OperationalEvidencePackage,
    OperationPage,
    OperationResultReference,
    OperationStatus,
    OperationType,
    QualityEvaluationOperationRequest,
    QualityEvaluationRequest,
    RAGMode,
    RawMetricsSnapshot,
    RecommendationEffectivenessReport,
    StartLoadRequest,
    VerificationStatus,
    WorkloadConfiguration,
    WorkloadSnapshot,
)
from kri.dev import probe_url
from kri.effectiveness import (
    EffectivenessReportStore,
    EffectivenessReportStoreError,
    ReadOnlyEffectivenessEvaluator,
)
from kri.inference import (
    InferenceError,
    InferenceRunner,
    InferenceStore,
    InferenceStoreError,
    OllamaClient,
    canonical_digest,
)
from kri.knowledge import KnowledgeRepository
from kri.knowledge_index import (
    DISTANCE,
    VECTOR_DIMENSION,
    KnowledgeIndexError,
    KnowledgeInspectionAPI,
    QdrantHttpGateway,
)
from kri.llm_input import (
    LLMInputBuilder,
    LLMInputError,
    LLMInputStore,
    LLMInputStoreError,
)
from kri.observations import (
    ObservationBuilder,
    ObservationError,
    ObservationStore,
    ObservationStoreError,
)
from kri.operations import (
    DependencyReadiness,
    OperationCapacityError,
    OperationConflictError,
    OperationContext,
    OperationError,
    OperationHandler,
    OperationManager,
    OperationStore,
    OperationStoreError,
)
from kri.quality_evaluation import (
    QualityEvaluationError,
    QualityEvaluationStore,
    QualityEvaluationStoreError,
    QualityEvaluator,
    inference_run_id,
)
from kri.rag import (
    AnalysisEvidenceRetriever,
    OperationalEvidenceStore,
    OperationalEvidenceStoreError,
    RAGError,
)
from kri.safety import (
    MUTATION_APPROVAL_HEADER,
    BoundedRequestBodyMiddleware,
    redact_sensitive_text,
)
from kri.workload import (
    ExperimentStore,
    ExperimentStoreError,
    KubectlClient,
    KubernetesCommandError,
    WorkloadController,
    WorkloadError,
)

API_VERSION = "1.0.0"
ExperimentId = Annotated[str, ApiPath(pattern=EXPERIMENT_ID_PATTERN.pattern)]
ArtifactId = Annotated[str, ApiPath(pattern=OBSERVATION_ID_PATTERN.pattern)]
MutationApproval = Annotated[
    Literal["approved"], Header(alias=MUTATION_APPROVAL_HEADER)
]


class WorkloadOperations(Protocol):
    def deploy_application(self, configuration: WorkloadConfiguration) -> None: ...

    def delete_application(self) -> None: ...

    def start_load(
        self,
        workload: WorkloadConfiguration,
        load: LoadConfiguration,
        experiment_id: str | None = None,
    ) -> ExperimentRecord: ...

    def stop_load(self, experiment_id: str) -> ExperimentRecord: ...

    def sync_load(self, experiment_id: str) -> ExperimentRecord: ...


class WorkloadCollection(Protocol):
    def collect(self, deployment_name: str = "kri-workload") -> WorkloadSnapshot: ...


class MetricsCollection(Protocol):
    def collect(
        self,
        workload: WorkloadSnapshot,
        interval_start: datetime,
        interval_end: datetime,
        *,
        step_seconds: int = 5,
    ) -> RawMetricsSnapshot: ...


class AnalysisOperations(Protocol):
    def analyze_saved(
        self,
        store: ObservationStore,
        observation_id: str,
        analysis_id: str | None = None,
    ) -> AnalysisReport: ...


class EvidenceOperations(Protocol):
    def retrieve(
        self, analysis: AnalysisReport, limit_per_query: int = 5
    ) -> OperationalEvidencePackage: ...


class AnalysisStorage(Protocol):
    def save(self, report: AnalysisReport) -> Path: ...

    def load(self, analysis_id: str) -> AnalysisReport: ...


class EvidenceStorage(Protocol):
    def save(self, package: OperationalEvidencePackage) -> Path: ...

    def load(self, analysis_id: str) -> OperationalEvidencePackage: ...


class LLMInputOperations(Protocol):
    def build(
        self,
        analysis: AnalysisReport,
        evidence: OperationalEvidencePackage,
        package_id: str | None = None,
    ) -> LLMInputPackage: ...


class LLMInputStorage(Protocol):
    def save(self, package: LLMInputPackage) -> Path: ...

    def load(self, package_id: str) -> LLMInputPackage: ...

    def load_artifact(self, package_id: str) -> LLMInputArtifact: ...

    def inspect(self, package_id: str) -> LLMInputSummary: ...


class InferenceOperations(Protocol):
    def run(
        self,
        artifact: LLMInputArtifact,
        run_id: str,
        rag_mode: RAGMode,
        options: InferenceOptions,
    ) -> InferenceRunArtifact: ...


class InferenceStorage(Protocol):
    def save(self, artifact: InferenceRunArtifact) -> Path: ...

    def load(self, run_id: str) -> InferenceRunArtifact: ...

    def inspect(self, run_id: str) -> InferenceRunSummary: ...


class EffectivenessOperations(Protocol):
    def evaluate(
        self,
        plan: EffectivenessPlan,
        references: Sequence[EffectivenessTrialReference],
        *,
        report_id: str,
        approval: EffectivenessApproval,
        rollback_status: VerificationStatus,
        cleanup_status: VerificationStatus,
    ) -> RecommendationEffectivenessReport: ...


class EffectivenessStorage(Protocol):
    def save(self, report: RecommendationEffectivenessReport) -> Path: ...

    def load(self, report_id: str) -> RecommendationEffectivenessReport: ...


class QualityEvaluationOperations(Protocol):
    def evaluate(
        self,
        evaluation_id: str,
        dataset_envelope: LLMQualityDatasetEnvelope,
        packages: Mapping[str, LLMInputArtifact],
        runs: Mapping[str, InferenceRunArtifact],
        *,
        evidence_class: str,
        environment: Mapping[str, str],
    ) -> LLMQualityEvaluationReport: ...


class QualityEvaluationStorage(Protocol):
    def save(self, report: LLMQualityEvaluationReport) -> Path: ...

    def load(self, evaluation_id: str) -> LLMQualityEvaluationReport: ...


class ArtifactHistoryOperations(Protocol):
    def refresh(self) -> None: ...

    def catalog(self) -> ArtifactCatalog: ...

    def graph(self) -> LineageGraph: ...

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
    ) -> ArtifactPage: ...

    def get(self, artifact_key: str) -> ArtifactEntry: ...

    def inspect(self, artifact_key: str) -> tuple[ArtifactEntry, Any]: ...

    def traverse(
        self,
        artifact_key: str,
        *,
        direction: str = "ancestors",
        max_depth: int = 20,
        max_nodes: int = 500,
    ) -> tuple[str, ...]: ...


class DurableOperationManagement(Protocol):
    def start(self, handlers: Mapping[OperationType, OperationHandler]) -> None: ...

    def submit(
        self,
        *,
        operation_id: str,
        idempotency_key: str,
        operation_type: OperationType,
        request_payload: Any,
        timeout_seconds: int,
    ) -> BackendOperation: ...

    def get(self, operation_id: str) -> BackendOperation: ...

    def list(
        self,
        *,
        operation_type: OperationType | None = None,
        status: OperationStatus | None = None,
        page_size: int = 50,
        cursor: str | None = None,
    ) -> OperationPage: ...

    def cancel(self, operation_id: str) -> BackendOperation: ...

    def shutdown(self, *, wait: bool = True) -> None: ...


class ReadinessOperations(Protocol):
    def check(self) -> ApiReadinessResponse: ...


@dataclass(frozen=True)
class ApiServices:
    """Injected M1-M15 service graph used by the HTTP boundary."""

    workload: WorkloadOperations
    kubernetes: WorkloadCollection
    prometheus: MetricsCollection
    observation_builder: ObservationBuilder
    observations: ObservationStore
    analyzer: AnalysisOperations
    analyses: AnalysisStorage
    evidence: EvidenceOperations
    evidence_store: EvidenceStorage
    llm_builder: LLMInputOperations
    llm_inputs: LLMInputStorage
    inference: InferenceOperations
    inference_store: InferenceStorage
    effectiveness: EffectivenessOperations
    effectiveness_store: EffectivenessStorage
    quality: QualityEvaluationOperations
    quality_store: QualityEvaluationStorage
    artifacts: ArtifactHistoryOperations
    operations: DurableOperationManagement
    readiness: ReadinessOperations


def _run_inference_workflow(
    services: ApiServices,
    request: InferenceCreateRequest,
    context: OperationContext | None = None,
) -> InferenceRunArtifact:
    if context is not None:
        context.checkpoint()
    source = services.llm_inputs.load_artifact(request.package_id)
    if context is not None:
        context.checkpoint()
    artifact = services.inference.run(
        source, request.run_id, request.rag_mode, request.options
    )
    services.inference_store.save(artifact)
    services.artifacts.refresh()
    return artifact


def _run_quality_workflow(
    services: ApiServices,
    request: QualityEvaluationRequest,
    context: OperationContext | None = None,
) -> LLMQualityEvaluationReport:
    packages: dict[str, LLMInputArtifact] = {}
    runs: dict[str, InferenceRunArtifact] = {}
    for item in request.dataset.dataset.cases:
        if context is not None:
            context.checkpoint()
        packages[item.package_id] = services.llm_inputs.load_artifact(item.package_id)
        for repetition in range(1, request.dataset.dataset.trial_count + 1):
            for rag_mode in (RAGMode.OFF, RAGMode.ON):
                run_id = inference_run_id(
                    request.evaluation_id, item.case_id, repetition, rag_mode
                )
                runs[run_id] = services.inference_store.load(run_id)
    if context is not None:
        context.checkpoint()
    report = services.quality.evaluate(
        request.evaluation_id,
        request.dataset,
        packages,
        runs,
        evidence_class=request.evidence_class,
        environment=request.environment,
    )
    services.quality_store.save(report)
    services.artifacts.refresh()
    return report


def _run_effectiveness_workflow(
    services: ApiServices,
    request: EffectivenessEvaluationRequest,
    context: OperationContext | None = None,
) -> RecommendationEffectivenessReport:
    if context is not None:
        context.checkpoint()
    report = services.effectiveness.evaluate(
        request.plan.plan,
        request.trials.trials,
        report_id=request.report_id,
        approval=request.approval,
        rollback_status=request.rollback_status,
        cleanup_status=request.cleanup_status,
    )
    services.effectiveness_store.save(report)
    services.artifacts.refresh()
    return report


def _result_reference(
    artifact_type: ArtifactType, artifact_id: str, artifact: BaseModel
) -> OperationResultReference:
    return OperationResultReference(
        artifact_type=artifact_type,
        artifact_id=artifact_id,
        artifact_sha256=canonical_digest(artifact),
    )


class _InferenceOperationHandler:
    def __init__(self, services: ApiServices) -> None:
        self.services = services

    def execute(
        self, payload: Mapping[str, Any], context: OperationContext
    ) -> OperationResultReference:
        request = InferenceCreateRequest.model_validate(payload)
        artifact = _run_inference_workflow(self.services, request, context)
        return _result_reference(ArtifactType.INFERENCE, request.run_id, artifact)

    def reconcile(self, payload: Mapping[str, Any]) -> OperationResultReference | None:
        request = InferenceCreateRequest.model_validate(payload)
        try:
            artifact = self.services.inference_store.load(request.run_id)
        except InferenceStoreError as error:
            if "does not exist" in str(error):
                return None
            raise
        return _result_reference(ArtifactType.INFERENCE, request.run_id, artifact)


class _QualityOperationHandler:
    def __init__(self, services: ApiServices) -> None:
        self.services = services

    def execute(
        self, payload: Mapping[str, Any], context: OperationContext
    ) -> OperationResultReference:
        request = QualityEvaluationRequest.model_validate(payload)
        report = _run_quality_workflow(self.services, request, context)
        return _result_reference(
            ArtifactType.LLM_QUALITY_EVALUATION, request.evaluation_id, report
        )

    def reconcile(self, payload: Mapping[str, Any]) -> OperationResultReference | None:
        request = QualityEvaluationRequest.model_validate(payload)
        try:
            report = self.services.quality_store.load(request.evaluation_id)
        except QualityEvaluationStoreError as error:
            if "No such file" in str(error) or "does not exist" in str(error):
                return None
            raise
        return _result_reference(
            ArtifactType.LLM_QUALITY_EVALUATION, request.evaluation_id, report
        )


class _EffectivenessOperationHandler:
    def __init__(self, services: ApiServices) -> None:
        self.services = services

    def execute(
        self, payload: Mapping[str, Any], context: OperationContext
    ) -> OperationResultReference:
        request = EffectivenessEvaluationRequest.model_validate(payload)
        report = _run_effectiveness_workflow(self.services, request, context)
        return _result_reference(
            ArtifactType.EFFECTIVENESS_REPORT, request.report_id, report
        )

    def reconcile(self, payload: Mapping[str, Any]) -> OperationResultReference | None:
        request = EffectivenessEvaluationRequest.model_validate(payload)
        try:
            report = self.services.effectiveness_store.load(request.report_id)
        except EffectivenessReportStoreError as error:
            if "does not exist" in str(error):
                return None
            raise
        return _result_reference(
            ArtifactType.EFFECTIVENESS_REPORT, request.report_id, report
        )


class ApiProblemError(RuntimeError):
    """One intentionally mapped HTTP failure."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        details: tuple[str, ...] = (),
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.details = details


def _problem(error: Exception) -> ApiProblemError:
    message = redact_sensitive_text(str(error) or error.__class__.__name__)
    if isinstance(error, (CollectorError, KubernetesCommandError, KnowledgeIndexError)):
        return ApiProblemError(502, "external_dependency_error", message)
    if isinstance(error, RAGError):
        return ApiProblemError(502, "retrieval_error", message)
    if isinstance(error, ExperimentStoreError):
        if "does not exist" in message:
            return ApiProblemError(404, "experiment_not_found", message)
        if "already exists" in message:
            return ApiProblemError(409, "experiment_conflict", message)
        return ApiProblemError(500, "experiment_store_error", message)
    if isinstance(error, WorkloadError):
        if "already" in message:
            return ApiProblemError(409, "workload_conflict", message)
        return ApiProblemError(502, "workload_error", message)
    if isinstance(error, ObservationStoreError):
        if "does not exist" in message:
            return ApiProblemError(404, "observation_not_found", message)
        if "already exists" in message:
            return ApiProblemError(409, "observation_conflict", message)
        return ApiProblemError(500, "observation_store_error", message)
    if isinstance(error, ObservationError):
        return ApiProblemError(422, "observation_error", message)
    if isinstance(error, AnalysisError):
        return ApiProblemError(422, "analysis_error", message)
    if isinstance(error, AnalysisStoreError):
        if "does not exist" in message:
            return ApiProblemError(404, "analysis_not_found", message)
        if "already exists" in message:
            return ApiProblemError(409, "analysis_conflict", message)
        return ApiProblemError(500, "analysis_store_error", message)
    if isinstance(error, OperationalEvidenceStoreError):
        if "does not exist" in message:
            return ApiProblemError(404, "operational_evidence_not_found", message)
        if "already exists" in message:
            return ApiProblemError(409, "operational_evidence_conflict", message)
        return ApiProblemError(500, "operational_evidence_store_error", message)
    if isinstance(error, LLMInputError):
        return ApiProblemError(422, "llm_input_error", message)
    if isinstance(error, LLMInputStoreError):
        if "does not exist" in message:
            return ApiProblemError(404, "llm_input_not_found", message)
        if "already exists" in message:
            return ApiProblemError(409, "llm_input_conflict", message)
        return ApiProblemError(500, "llm_input_store_error", message)
    if isinstance(error, InferenceError):
        return ApiProblemError(422, "inference_error", message)
    if isinstance(error, InferenceStoreError):
        if "does not exist" in message:
            return ApiProblemError(404, "inference_not_found", message)
        if "already exists" in message:
            return ApiProblemError(409, "inference_conflict", message)
        return ApiProblemError(500, "inference_store_error", message)
    if isinstance(error, EffectivenessReportStoreError):
        if "does not exist" in message:
            return ApiProblemError(404, "effectiveness_report_not_found", message)
        if "already exists" in message:
            return ApiProblemError(409, "effectiveness_report_conflict", message)
        return ApiProblemError(500, "effectiveness_report_store_error", message)
    if isinstance(error, QualityEvaluationError):
        return ApiProblemError(422, "quality_evaluation_error", message)
    if isinstance(error, QualityEvaluationStoreError):
        if "does not exist" in message or "No such file" in message:
            return ApiProblemError(404, "quality_evaluation_not_found", message)
        if "already exists" in message:
            return ApiProblemError(409, "quality_evaluation_conflict", message)
        return ApiProblemError(500, "quality_evaluation_store_error", message)
    if isinstance(error, ArtifactCatalogError):
        if "not present" in message or "not a graph node" in message:
            return ApiProblemError(404, "artifact_not_found", message)
        if "drift" in message:
            return ApiProblemError(409, "artifact_drift", message)
        return ApiProblemError(422, "artifact_catalog_error", message)
    if isinstance(error, OperationConflictError):
        return ApiProblemError(409, "operation_conflict", message)
    if isinstance(error, OperationCapacityError):
        return ApiProblemError(429, "operation_capacity_exhausted", message)
    if isinstance(error, OperationStoreError):
        if "does not exist" in message:
            return ApiProblemError(404, "operation_not_found", message)
        return ApiProblemError(500, "operation_store_error", message)
    if isinstance(error, OperationError):
        return ApiProblemError(422, "operation_error", message)
    raise error


def build_services(
    settings: Settings,
    results_directory: Path = Path("results"),
    knowledge_root: Path = Path("knowledge"),
    evaluation_directory: Path = Path("evaluation"),
    state_directory: Path | None = None,
) -> ApiServices:
    """Construct production services after settings have validated."""

    observations = ObservationStore(results_directory / "observations")
    analyses = AnalysisStore(results_directory / "analyses")
    evidence_store = OperationalEvidenceStore(
        results_directory / "operational-evidence"
    )
    repository = KnowledgeRepository(knowledge_root)
    qdrant = QdrantHttpGateway(str(settings.qdrant_url), timeout_seconds=30)
    readiness_qdrant = QdrantHttpGateway(str(settings.qdrant_url), timeout_seconds=5)
    knowledge = KnowledgeInspectionAPI(repository, qdrant, settings.qdrant_collection)
    llm_inputs = LLMInputStore(results_directory / "llm-inputs")
    inference_store = InferenceStore(results_directory / "inference")
    effectiveness_store = EffectivenessReportStore(results_directory / "effectiveness")
    quality_store = QualityEvaluationStore(results_directory / "m13-evaluation")
    operation_state = state_directory or results_directory.parent / ".kri-state"
    operation_store = OperationStore(operation_state / "operations")
    results_directory.mkdir(parents=True, exist_ok=True)
    evaluation_directory.mkdir(parents=True, exist_ok=True)
    operation_state.mkdir(parents=True, exist_ok=True)
    kubernetes = KubernetesCollector(
        KubectlReader(settings.k8s_context, settings.k8s_namespace)
    )
    readiness_kubernetes = KubernetesCollector(
        KubectlReader(settings.k8s_context, settings.k8s_namespace, timeout_seconds=5)
    )
    ollama = OllamaClient(
        str(settings.ollama_url), timeout_seconds=settings.ollama_timeout_seconds
    )
    readiness_ollama = OllamaClient(str(settings.ollama_url), timeout_seconds=5)

    def kubernetes_ready() -> None:
        readiness_kubernetes.collect()

    def qdrant_index_ready() -> None:
        collection = readiness_qdrant.get_collection(settings.qdrant_collection)
        if collection is None:
            raise RuntimeError("configured knowledge collection does not exist")
        if (
            collection.vector_size != VECTOR_DIMENSION
            or collection.distance != DISTANCE
            or collection.point_count < 1
        ):
            raise RuntimeError("configured knowledge index is empty or incompatible")

    def model_ready() -> None:
        digest = readiness_ollama.model_digest(settings.ollama_model)
        if (
            settings.ollama_model_digest is not None
            and digest != settings.ollama_model_digest
        ):
            raise RuntimeError("configured Qwen3 model digest does not match")

    def artifact_stores_ready() -> None:
        for directory in (results_directory, evaluation_directory, operation_state):
            if not directory.is_dir() or not os.access(directory, os.R_OK | os.W_OK):
                raise RuntimeError(f"artifact root is unavailable: {directory}")
        operation_store.envelopes()

    return ApiServices(
        workload=WorkloadController(
            KubectlClient(settings.k8s_context, settings.k8s_namespace),
            ExperimentStore(results_directory / "experiments"),
            settings.workload_image,
        ),
        kubernetes=kubernetes,
        prometheus=PrometheusCollector(str(settings.prometheus_url)),
        observation_builder=ObservationBuilder(),
        observations=observations,
        analyzer=DeterministicAnalyzer(),
        analyses=analyses,
        evidence=AnalysisEvidenceRetriever(knowledge),
        evidence_store=evidence_store,
        llm_builder=LLMInputBuilder(),
        llm_inputs=llm_inputs,
        inference=InferenceRunner(
            ollama,
            str(settings.ollama_url),
            settings.ollama_model,
            settings.ollama_model_digest,
        ),
        inference_store=inference_store,
        effectiveness=ReadOnlyEffectivenessEvaluator(),
        effectiveness_store=effectiveness_store,
        quality=QualityEvaluator(),
        quality_store=quality_store,
        artifacts=ArtifactHistory(
            {"results": results_directory, "evaluation": evaluation_directory}
        ),
        operations=OperationManager(
            operation_store,
            max_workers=settings.operation_max_workers,
            max_pending=settings.operation_max_pending,
        ),
        readiness=DependencyReadiness(
            {
                "kubernetes": kubernetes_ready,
                "prometheus": lambda: probe_url(
                    f"{str(settings.prometheus_url).rstrip('/')}/-/ready"
                ),
                "qdrant": lambda: probe_url(
                    f"{str(settings.qdrant_url).rstrip('/')}/readyz"
                ),
                "ollama_model": model_ready,
                "artifact_stores": artifact_stores_ready,
                "knowledge_index": qdrant_index_ready,
            }
        ),
    )


def create_app(services: ApiServices) -> FastAPI:
    """Create the testable API around an injected M1-M15 service graph."""

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await asyncio.to_thread(services.operations.shutdown, wait=True)

    app = FastAPI(
        title="Kubernetes Resource Intelligence API",
        version=API_VERSION,
        description="Local versioned orchestration of the validated M1-M15 pipeline.",
        lifespan=lifespan,
    )
    app.add_middleware(BoundedRequestBodyMiddleware)
    services.operations.start(
        {
            OperationType.INFERENCE: _InferenceOperationHandler(services),
            OperationType.QUALITY_EVALUATION: _QualityOperationHandler(services),
            OperationType.EFFECTIVENESS_EVALUATION: _EffectivenessOperationHandler(
                services
            ),
        }
    )

    @app.exception_handler(CollectorError)
    @app.exception_handler(WorkloadError)
    @app.exception_handler(ObservationStoreError)
    @app.exception_handler(ObservationError)
    @app.exception_handler(AnalysisError)
    @app.exception_handler(AnalysisStoreError)
    @app.exception_handler(KnowledgeIndexError)
    @app.exception_handler(RAGError)
    @app.exception_handler(OperationalEvidenceStoreError)
    @app.exception_handler(LLMInputError)
    @app.exception_handler(LLMInputStoreError)
    @app.exception_handler(InferenceError)
    @app.exception_handler(InferenceStoreError)
    @app.exception_handler(EffectivenessReportStoreError)
    @app.exception_handler(QualityEvaluationError)
    @app.exception_handler(QualityEvaluationStoreError)
    @app.exception_handler(ArtifactCatalogError)
    @app.exception_handler(OperationError)
    async def domain_error_handler(_: Request, error: Exception) -> JSONResponse:
        problem = _problem(error)
        payload = ApiErrorResponse(
            code=problem.code,
            message=problem.message,
            details=problem.details,
        )
        return JSONResponse(
            status_code=problem.status_code,
            content=payload.model_dump(mode="json"),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_handler(
        _: Request, error: RequestValidationError
    ) -> JSONResponse:
        details = tuple(
            f"{'.'.join(str(part) for part in item['loc'])}: {item['msg']}"
            for item in error.errors()
        )
        payload = ApiErrorResponse(
            code="request_validation_error",
            message="request validation failed",
            details=details,
        )
        return JSONResponse(status_code=422, content=payload.model_dump(mode="json"))

    @app.get("/healthz", response_model=ApiHealthResponse)
    async def health() -> ApiHealthResponse:
        return ApiHealthResponse()

    @app.get("/readyz", response_model=ApiReadinessResponse)
    async def readiness(response: Response) -> ApiReadinessResponse:
        report = await asyncio.to_thread(services.readiness.check)
        if report.status.value == "not_ready":
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return report

    @app.put("/api/v1/workload", response_model=ApiOperationResponse)
    async def deploy_workload(
        configuration: WorkloadConfiguration,
        _approval: MutationApproval,
    ) -> ApiOperationResponse:
        await asyncio.to_thread(services.workload.deploy_application, configuration)
        return ApiOperationResponse(
            operation="deploy", resource="deployment/kri-workload"
        )

    @app.delete("/api/v1/workload", response_model=ApiOperationResponse)
    async def delete_workload(_approval: MutationApproval) -> ApiOperationResponse:
        await asyncio.to_thread(services.workload.delete_application)
        return ApiOperationResponse(
            operation="delete", resource="deployment-and-service/kri-workload"
        )

    @app.get("/api/v1/workload", response_model=WorkloadSnapshot)
    async def current_workload() -> WorkloadSnapshot:
        return await asyncio.to_thread(services.kubernetes.collect)

    @app.post(
        "/api/v1/load-experiments",
        response_model=ExperimentRecord,
        status_code=status.HTTP_201_CREATED,
    )
    async def start_load(
        request: StartLoadRequest, _approval: MutationApproval
    ) -> ExperimentRecord:
        record = await asyncio.to_thread(
            services.workload.start_load,
            request.workload,
            request.load,
            request.experiment_id,
        )
        await asyncio.to_thread(services.artifacts.refresh)
        return record

    @app.post(
        "/api/v1/load-experiments/{experiment_id}/stop",
        response_model=ExperimentRecord,
    )
    async def stop_load(
        experiment_id: ExperimentId, _approval: MutationApproval
    ) -> ExperimentRecord:
        record = await asyncio.to_thread(services.workload.stop_load, experiment_id)
        await asyncio.to_thread(services.artifacts.refresh)
        return record

    @app.get(
        "/api/v1/load-experiments/{experiment_id}",
        response_model=ExperimentRecord,
    )
    async def load_status(experiment_id: ExperimentId) -> ExperimentRecord:
        record = await asyncio.to_thread(services.workload.sync_load, experiment_id)
        await asyncio.to_thread(services.artifacts.refresh)
        return record

    @app.post("/api/v1/metrics/query", response_model=RawMetricsSnapshot)
    async def live_metrics(request: MetricsRangeRequest) -> RawMetricsSnapshot:
        workload = await asyncio.to_thread(services.kubernetes.collect)
        return await asyncio.to_thread(
            services.prometheus.collect,
            workload,
            request.interval_start,
            request.interval_end,
            step_seconds=request.step_seconds,
        )

    @app.post(
        "/api/v1/observations",
        response_model=ObservationSnapshot,
        status_code=status.HTTP_201_CREATED,
    )
    async def create_observation(
        request: ObservationCreateRequest,
    ) -> ObservationSnapshot:
        workload = await asyncio.to_thread(services.kubernetes.collect)
        metrics = await asyncio.to_thread(
            services.prometheus.collect,
            workload,
            request.interval_start,
            request.interval_end,
            step_seconds=request.step_seconds,
        )
        snapshot = await asyncio.to_thread(
            services.observation_builder.build,
            workload,
            metrics,
            request.observation_id,
        )
        await asyncio.to_thread(services.observations.save, snapshot)
        await asyncio.to_thread(services.artifacts.refresh)
        return snapshot

    @app.get(
        "/api/v1/observations/{observation_id}", response_model=ObservationSnapshot
    )
    async def get_observation(observation_id: ArtifactId) -> ObservationSnapshot:
        return await asyncio.to_thread(services.observations.load, observation_id)

    @app.get(
        "/api/v1/observations/{observation_id}/summary",
        response_model=ObservationSummary,
    )
    async def inspect_observation(observation_id: ArtifactId) -> ObservationSummary:
        return await asyncio.to_thread(services.observations.inspect, observation_id)

    @app.post("/api/v1/analyses", response_model=AnalysisReport)
    async def create_analysis(request: AnalysisCreateRequest) -> AnalysisReport:
        report = await asyncio.to_thread(
            services.analyzer.analyze_saved,
            services.observations,
            request.observation_id,
            request.analysis_id,
        )
        await asyncio.to_thread(services.analyses.save, report)
        await asyncio.to_thread(services.artifacts.refresh)
        return report

    @app.post("/api/v1/rag/evidence", response_model=OperationalEvidencePackage)
    async def create_evidence(
        request: EvidenceCreateRequest,
    ) -> OperationalEvidencePackage:
        package = await asyncio.to_thread(
            services.evidence.retrieve, request.analysis, request.limit_per_query
        )
        await asyncio.to_thread(services.evidence_store.save, package)
        await asyncio.to_thread(services.artifacts.refresh)
        return package

    @app.post(
        "/api/v1/llm-inputs",
        response_model=LLMInputPackage,
        status_code=status.HTTP_201_CREATED,
    )
    async def create_llm_input(request: LLMInputCreateRequest) -> LLMInputPackage:
        package = await asyncio.to_thread(
            services.llm_builder.build,
            request.analysis,
            request.evidence,
            request.package_id,
        )
        await asyncio.to_thread(services.llm_inputs.save, package)
        await asyncio.to_thread(services.artifacts.refresh)
        return package

    @app.get("/api/v1/llm-inputs/{package_id}", response_model=LLMInputPackage)
    async def get_llm_input(package_id: ArtifactId) -> LLMInputPackage:
        return await asyncio.to_thread(services.llm_inputs.load, package_id)

    @app.get(
        "/api/v1/llm-inputs/{package_id}/summary",
        response_model=LLMInputSummary,
    )
    async def inspect_llm_input(package_id: ArtifactId) -> LLMInputSummary:
        return await asyncio.to_thread(services.llm_inputs.inspect, package_id)

    @app.post(
        "/api/v1/inference-runs",
        response_model=InferenceRunArtifact,
        status_code=status.HTTP_201_CREATED,
    )
    async def create_inference_run(
        request: InferenceCreateRequest,
    ) -> InferenceRunArtifact:
        return await asyncio.to_thread(_run_inference_workflow, services, request)

    @app.get("/api/v1/inference-runs/{run_id}", response_model=InferenceRunArtifact)
    async def get_inference_run(run_id: ArtifactId) -> InferenceRunArtifact:
        return await asyncio.to_thread(services.inference_store.load, run_id)

    @app.get(
        "/api/v1/inference-runs/{run_id}/summary",
        response_model=InferenceRunSummary,
    )
    async def inspect_inference_run(run_id: ArtifactId) -> InferenceRunSummary:
        return await asyncio.to_thread(services.inference_store.inspect, run_id)

    @app.get(
        "/api/v1/inference-runs/{run_id}/validation",
        response_model=LLMValidationReport,
    )
    async def inspect_inference_validation(run_id: ArtifactId) -> LLMValidationReport:
        artifact = await asyncio.to_thread(services.inference_store.load, run_id)
        if artifact.validation is None:
            raise InferenceError("inference run has no validation result")
        return artifact.validation

    @app.post(
        "/api/v1/quality-evaluations",
        response_model=LLMQualityEvaluationReport,
        status_code=status.HTTP_201_CREATED,
    )
    async def create_quality_evaluation(
        request: QualityEvaluationRequest,
    ) -> LLMQualityEvaluationReport:
        return await asyncio.to_thread(_run_quality_workflow, services, request)

    @app.get(
        "/api/v1/quality-evaluations/{evaluation_id}",
        response_model=LLMQualityEvaluationReport,
    )
    async def get_quality_evaluation(
        evaluation_id: ArtifactId,
    ) -> LLMQualityEvaluationReport:
        return await asyncio.to_thread(services.quality_store.load, evaluation_id)

    @app.post(
        "/api/v1/effectiveness-reports",
        response_model=RecommendationEffectivenessReport,
        status_code=status.HTTP_201_CREATED,
    )
    async def create_effectiveness_report(
        request: EffectivenessEvaluationRequest,
    ) -> RecommendationEffectivenessReport:
        return await asyncio.to_thread(_run_effectiveness_workflow, services, request)

    @app.get(
        "/api/v1/effectiveness-reports/{report_id}",
        response_model=RecommendationEffectivenessReport,
    )
    async def get_effectiveness_report(
        report_id: ArtifactId,
    ) -> RecommendationEffectivenessReport:
        return await asyncio.to_thread(services.effectiveness_store.load, report_id)

    async def submit_operation(
        operation_id: str,
        idempotency_key: str,
        operation_type: OperationType,
        request: InferenceCreateRequest
        | QualityEvaluationRequest
        | EffectivenessEvaluationRequest,
        timeout_seconds: int,
    ) -> BackendOperation:
        return await asyncio.to_thread(
            services.operations.submit,
            operation_id=operation_id,
            idempotency_key=idempotency_key,
            operation_type=operation_type,
            request_payload=request.model_dump(mode="json"),
            timeout_seconds=timeout_seconds,
        )

    @app.post(
        "/api/v1/operations/inference",
        response_model=BackendOperation,
        status_code=status.HTTP_202_ACCEPTED,
    )
    async def submit_inference_operation(
        request: InferenceOperationRequest,
    ) -> BackendOperation:
        return await submit_operation(
            request.operation_id,
            request.idempotency_key,
            OperationType.INFERENCE,
            request.input,
            request.timeout_seconds,
        )

    @app.post(
        "/api/v1/operations/quality-evaluation",
        response_model=BackendOperation,
        status_code=status.HTTP_202_ACCEPTED,
    )
    async def submit_quality_operation(
        request: QualityEvaluationOperationRequest,
    ) -> BackendOperation:
        return await submit_operation(
            request.operation_id,
            request.idempotency_key,
            OperationType.QUALITY_EVALUATION,
            request.input,
            request.timeout_seconds,
        )

    @app.post(
        "/api/v1/operations/effectiveness-evaluation",
        response_model=BackendOperation,
        status_code=status.HTTP_202_ACCEPTED,
    )
    async def submit_effectiveness_operation(
        request: EffectivenessEvaluationOperationRequest,
    ) -> BackendOperation:
        return await submit_operation(
            request.operation_id,
            request.idempotency_key,
            OperationType.EFFECTIVENESS_EVALUATION,
            request.input,
            request.timeout_seconds,
        )

    @app.get("/api/v1/operations", response_model=OperationPage)
    async def list_operations(
        operation_type: OperationType | None = None,
        operation_status: Annotated[
            OperationStatus | None, Query(alias="status")
        ] = None,
        page_size: Annotated[int, Query(ge=1, le=100)] = 50,
        cursor: str | None = None,
    ) -> OperationPage:
        return await asyncio.to_thread(
            services.operations.list,
            operation_type=operation_type,
            status=operation_status,
            page_size=page_size,
            cursor=cursor,
        )

    @app.get("/api/v1/operations/{operation_id}", response_model=BackendOperation)
    async def get_operation(operation_id: ArtifactId) -> BackendOperation:
        return await asyncio.to_thread(services.operations.get, operation_id)

    @app.post(
        "/api/v1/operations/{operation_id}/cancel",
        response_model=BackendOperation,
    )
    async def cancel_operation(operation_id: ArtifactId) -> BackendOperation:
        return await asyncio.to_thread(services.operations.cancel, operation_id)

    @app.get("/api/v1/artifacts/catalog", response_model=ArtifactCatalog)
    async def get_artifact_catalog() -> ArtifactCatalog:
        return await asyncio.to_thread(services.artifacts.catalog)

    @app.get("/api/v1/artifacts", response_model=ArtifactPage)
    async def list_artifact_entries(
        artifact_type: ArtifactType | None = None,
        validation_status: ArtifactValidationStatus | None = None,
        status_filter: Annotated[str | None, Query(alias="status")] = None,
        experiment_id: str | None = None,
        observation_id: str | None = None,
        analysis_id: str | None = None,
        plan_id: str | None = None,
        page_size: Annotated[int, Query(ge=1, le=100)] = 50,
        cursor: str | None = None,
    ) -> ArtifactPage:
        return await asyncio.to_thread(
            services.artifacts.list,
            artifact_type=artifact_type,
            validation_status=validation_status,
            status=status_filter,
            experiment_id=experiment_id,
            observation_id=observation_id,
            analysis_id=analysis_id,
            plan_id=plan_id,
            page_size=page_size,
            cursor=cursor,
        )

    @app.get("/api/v1/artifacts/entry", response_model=ArtifactEntry)
    async def get_artifact_entry(artifact_key: str) -> ArtifactEntry:
        return await asyncio.to_thread(services.artifacts.get, artifact_key)

    @app.get("/api/v1/artifacts/content", response_model=ArtifactInspection)
    async def inspect_artifact_content(artifact_key: str) -> ArtifactInspection:
        entry, content = await asyncio.to_thread(
            services.artifacts.inspect, artifact_key
        )
        return ArtifactInspection(entry=entry, content=content)

    @app.get("/api/v1/lineage", response_model=LineageGraph)
    async def get_lineage_graph() -> LineageGraph:
        return await asyncio.to_thread(services.artifacts.graph)

    @app.get("/api/v1/lineage/traverse", response_model=LineageTraversal)
    async def traverse_artifact_lineage(
        artifact_key: str,
        direction: Literal["ancestors", "descendants"] = "ancestors",
        max_depth: Annotated[int, Query(ge=0, le=100)] = 20,
        max_nodes: Annotated[int, Query(ge=1, le=1000)] = 500,
    ) -> LineageTraversal:
        node_keys = await asyncio.to_thread(
            services.artifacts.traverse,
            artifact_key,
            direction=direction,
            max_depth=max_depth,
            max_nodes=max_nodes,
        )
        return LineageTraversal(
            start_key=artifact_key,
            direction=direction,
            node_keys=node_keys,
        )

    return app


def create_application() -> FastAPI:
    """Uvicorn factory that validates settings before constructing services."""

    return create_app(build_services(load_settings()))


def run() -> None:
    """Run the local-development API on loopback only."""

    uvicorn.run("kri.api:create_application", factory=True, host="127.0.0.1", port=8000)
