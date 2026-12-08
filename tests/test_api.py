"""Offline M10 FastAPI orchestration, validation, and error-boundary tests."""

import asyncio
import json
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

import httpx
import pytest
from fastapi import FastAPI

from kri.analysis import (
    AnalysisError,
    AnalysisStore,
    AnalysisStoreError,
    DeterministicAnalyzer,
)
from kri.api import (
    ApiProblemError,
    ApiServices,
    _EffectivenessOperationHandler,
    _InferenceOperationHandler,
    _problem,
    _QualityOperationHandler,
    build_services,
    create_app,
    create_application,
    run,
)
from kri.artifacts import ArtifactCatalogError, ArtifactHistory
from kri.collectors import CollectorError
from kri.config import Settings
from kri.contracts import (
    AnalysisReport,
    AnalysisSufficiency,
    ContainerResources,
    ExperimentRecord,
    ExperimentState,
    InferenceFailure,
    InferenceOptions,
    InferenceRunArtifact,
    InferenceStatus,
    LoadConfiguration,
    MissingData,
    OperationalEvidencePackage,
    PodObservation,
    RAGMode,
    RawMetricsSnapshot,
    WorkloadConfiguration,
    WorkloadIdentity,
    WorkloadMode,
    WorkloadSnapshot,
)
from kri.effectiveness import (
    EffectivenessReportStore,
    EffectivenessReportStoreError,
    ReadOnlyEffectivenessEvaluator,
)
from kri.inference import InferenceError, InferenceStore, InferenceStoreError
from kri.knowledge_index import KnowledgeIndexError, QdrantCollectionInfo
from kri.llm_input import (
    LLMInputBuilder,
    LLMInputError,
    LLMInputStore,
    LLMInputStoreError,
)
from kri.observations import (
    NORMALIZATION_SPECS,
    ObservationBuilder,
    ObservationError,
    ObservationStore,
    ObservationStoreError,
)
from kri.operations import (
    DependencyReadiness,
    OperationCapacityError,
    OperationConflictError,
    OperationError,
    OperationManager,
    OperationStore,
    OperationStoreError,
)
from kri.quality_evaluation import (
    QualityEvaluationError,
    QualityEvaluationStore,
    QualityEvaluationStoreError,
    QualityEvaluator,
)
from kri.rag import (
    OperationalEvidenceStore,
    OperationalEvidenceStoreError,
    RAGError,
)
from kri.workload import (
    ExperimentStoreError,
    KubernetesCommandError,
    WorkloadError,
)

START = datetime(2026, 11, 1, 12, 0, tzinfo=UTC)
END = START + timedelta(seconds=60)
NOW = END + timedelta(seconds=1)


@pytest.fixture(autouse=True)
def execute_api_calls_inline(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep offline ASGI tests out of the sandbox's blocked executor shutdown."""

    async def call(function: Any, /, *args: Any, **kwargs: Any) -> Any:
        return function(*args, **kwargs)

    monkeypatch.setattr("kri.api.asyncio.to_thread", call)


class ApiClient:
    """Small synchronous facade over HTTPX's in-process async ASGI transport."""

    def __init__(self, app: FastAPI, *, approve_mutations: bool = True) -> None:
        self.app = app
        self.approve_mutations = approve_mutations

    def request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        if self.approve_mutations and _is_mutation_request(method, path):
            headers = dict(kwargs.pop("headers", {}))
            headers.setdefault("X-KRI-Mutation-Approval", "approved")
            kwargs["headers"] = headers

        async def send() -> httpx.Response:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=self.app),
                base_url="http://testserver",
            ) as client:
                return await client.request(method, path, **kwargs)

        return asyncio.run(send())

    def get(self, path: str) -> httpx.Response:
        return self.request("GET", path)

    def post(self, path: str, **kwargs: Any) -> httpx.Response:
        return self.request("POST", path, **kwargs)

    def put(self, path: str, **kwargs: Any) -> httpx.Response:
        return self.request("PUT", path, **kwargs)

    def delete(self, path: str) -> httpx.Response:
        return self.request("DELETE", path)


def _is_mutation_request(method: str, path: str) -> bool:
    if method == "PUT" and path == "/api/v1/workload":
        return True
    if method == "DELETE" and path == "/api/v1/workload":
        return True
    return method == "POST" and (
        path == "/api/v1/load-experiments"
        or (path.startswith("/api/v1/load-experiments/") and path.endswith("/stop"))
    )


def identity() -> WorkloadIdentity:
    return WorkloadIdentity(
        cluster="kind-test",
        namespace="payments",
        deployment_name="kri-workload",
        deployment_uid="deployment-uid",
    )


def workload_snapshot() -> WorkloadSnapshot:
    return WorkloadSnapshot(
        observed_at=END,
        identity=identity(),
        deployment_resource_version="42",
        pods=(
            PodObservation(
                name="kri-workload-abc",
                uid="pod-uid",
                ready=True,
                restart_count=0,
            ),
        ),
        container_resources=(
            ContainerResources(
                container_name="application",
                cpu_request="50m",
                cpu_limit="100m",
                memory_request="64Mi",
                memory_limit="128Mi",
            ),
        ),
        events=(),
    )


def raw_metrics() -> RawMetricsSnapshot:
    return RawMetricsSnapshot(
        collected_at=NOW,
        interval_start=START,
        interval_end=END,
        identity=identity(),
        series=(),
        missing_data=tuple(
            MissingData(
                source="prometheus",
                field=metric_name,
                reason="offline API fixture has no series",
            )
            for metric_name in sorted(NORMALIZATION_SPECS)
        ),
    )


def workload_configuration() -> WorkloadConfiguration:
    return WorkloadConfiguration(
        cpu_request="50m",
        cpu_limit="100m",
        memory_request="64Mi",
        memory_limit="128Mi",
        replicas=1,
    )


def load_configuration() -> LoadConfiguration:
    return LoadConfiguration(
        workload_mode=WorkloadMode.MIXED,
        concurrency=2,
        request_rate=5,
        duration_seconds=60,
    )


def experiment(state: ExperimentState = ExperimentState.RUNNING) -> ExperimentRecord:
    terminal = state is not ExperimentState.RUNNING
    return ExperimentRecord(
        experiment_id="exp-api",
        workload_configuration=workload_configuration(),
        load_configuration=load_configuration(),
        start_timestamp=START,
        end_timestamp=END if terminal else None,
        lifecycle_state=state,
        termination_reason="UserStopped" if terminal else None,
        termination_source="controller" if terminal else None,
    )


class FakeWorkload:
    def __init__(self) -> None:
        self.deployments: list[WorkloadConfiguration] = []
        self.deleted = False
        self.started: list[
            tuple[WorkloadConfiguration, LoadConfiguration, str | None]
        ] = []
        self.error: WorkloadError | None = None

    def _raise(self) -> None:
        if self.error is not None:
            raise self.error

    def deploy_application(self, configuration: WorkloadConfiguration) -> None:
        self._raise()
        self.deployments.append(configuration)

    def delete_application(self) -> None:
        self._raise()
        self.deleted = True

    def start_load(
        self,
        workload: WorkloadConfiguration,
        load: LoadConfiguration,
        experiment_id: str | None = None,
    ) -> ExperimentRecord:
        self._raise()
        self.started.append((workload, load, experiment_id))
        return experiment()

    def stop_load(self, experiment_id: str) -> ExperimentRecord:
        self._raise()
        assert experiment_id == "exp-api"
        return experiment(ExperimentState.STOPPED)

    def sync_load(self, experiment_id: str) -> ExperimentRecord:
        self._raise()
        assert experiment_id == "exp-api"
        return experiment()


class FakeKubernetesCollector:
    def __init__(self) -> None:
        self.error: CollectorError | None = None
        self.calls = 0

    def collect(self, deployment_name: str = "kri-workload") -> WorkloadSnapshot:
        self.calls += 1
        if self.error is not None:
            raise self.error
        assert deployment_name == "kri-workload"
        return workload_snapshot()


class FakePrometheusCollector:
    def __init__(self) -> None:
        self.calls: list[tuple[WorkloadSnapshot, datetime, datetime, int]] = []

    def collect(
        self,
        workload: WorkloadSnapshot,
        interval_start: datetime,
        interval_end: datetime,
        *,
        step_seconds: int = 5,
    ) -> RawMetricsSnapshot:
        self.calls.append((workload, interval_start, interval_end, step_seconds))
        return raw_metrics()


class FakeEvidenceRetriever:
    def __init__(self) -> None:
        self.calls: list[tuple[AnalysisReport, int]] = []

    def retrieve(
        self, analysis: AnalysisReport, limit_per_query: int = 5
    ) -> OperationalEvidencePackage:
        self.calls.append((analysis, limit_per_query))
        return OperationalEvidencePackage(
            analysis_id=analysis.analysis_id,
            observation_id=analysis.observation_id,
            analysis_source_digest_sha256=(
                analysis.provenance.observation_source_digest_sha256
            ),
            analysis_sufficiency=analysis.sufficiency,
            created_at=NOW,
            bundles=(),
        )


class FakeInferenceRunner:
    """Return one complete terminal M12 record without calling Ollama."""

    def run(
        self,
        artifact: Any,
        run_id: str,
        rag_mode: RAGMode,
        options: InferenceOptions,
    ) -> InferenceRunArtifact:
        return InferenceRunArtifact(
            run_id=run_id,
            status=InferenceStatus.FAILED,
            requested_at=NOW,
            started_at=NOW,
            ended_at=NOW,
            package_id=artifact.package.package_id,
            package_sha256=artifact.package_sha256,
            rag_mode=rag_mode,
            ollama_url="http://offline.test",
            model_name="qwen3:offline",
            options=options,
            prompt_sha256="1" * 64,
            failure=InferenceFailure(
                code="offline_failure", message="offline API fixture"
            ),
        )


def service_graph(tmp_path: Path) -> tuple[ApiServices, FakeWorkload, Any, Any]:
    workload = FakeWorkload()
    kubernetes = FakeKubernetesCollector()
    prometheus = FakePrometheusCollector()
    observations = ObservationStore(tmp_path / "observations")
    tmp_path.mkdir(parents=True, exist_ok=True)
    services = ApiServices(
        workload=workload,
        kubernetes=kubernetes,
        prometheus=prometheus,
        observation_builder=ObservationBuilder(clock=lambda: NOW),
        observations=observations,
        analyzer=DeterministicAnalyzer(clock=lambda: NOW),
        analyses=AnalysisStore(tmp_path / "analyses"),
        evidence=FakeEvidenceRetriever(),
        evidence_store=OperationalEvidenceStore(tmp_path / "operational-evidence"),
        llm_builder=LLMInputBuilder(clock=lambda: NOW),
        llm_inputs=LLMInputStore(tmp_path / "llm-inputs"),
        inference=FakeInferenceRunner(),
        inference_store=InferenceStore(tmp_path / "inference"),
        effectiveness=ReadOnlyEffectivenessEvaluator(),
        effectiveness_store=EffectivenessReportStore(tmp_path / "effectiveness"),
        quality=QualityEvaluator(clock=lambda: NOW),
        quality_store=QualityEvaluationStore(tmp_path / "m13-evaluation"),
        artifacts=ArtifactHistory({"results": tmp_path}, clock=lambda: NOW),
        operations=OperationManager(
            OperationStore(tmp_path.parent / f".{tmp_path.name}-state" / "operations"),
            max_workers=2,
            max_pending=8,
        ),
        readiness=DependencyReadiness(
            {
                "kubernetes": lambda: None,
                "prometheus": lambda: None,
                "qdrant": lambda: None,
                "ollama_model": lambda: None,
                "artifact_stores": lambda: None,
                "knowledge_index": lambda: None,
            },
            clock=lambda: NOW,
        ),
    )
    return services, workload, kubernetes, prometheus


def interval_body() -> dict[str, object]:
    return {
        "interval_start": START.isoformat(),
        "interval_end": END.isoformat(),
        "step_seconds": 10,
    }


def test_all_api_success_routes_and_openapi(tmp_path: Path) -> None:
    services, workload, kubernetes, prometheus = service_graph(tmp_path)
    client = ApiClient(create_app(services))

    assert client.get("/healthz").json() == {
        "schema_version": "1.0",
        "status": "ok",
        "api_version": "v1",
    }
    openapi = client.get("/openapi.json")
    assert openapi.status_code == 200
    paths = openapi.json()["paths"]
    assert {
        "/api/v1/inference-runs",
        "/api/v1/quality-evaluations",
        "/api/v1/effectiveness-reports",
        "/api/v1/artifacts",
        "/api/v1/artifacts/content",
        "/api/v1/lineage/traverse",
        "/api/v1/operations/inference",
        "/api/v1/operations/quality-evaluation",
        "/api/v1/operations/effectiveness-evaluation",
    }.issubset(paths)
    assert set(paths["/api/v1/inference-runs"]) == {"post"}
    assert set(paths["/api/v1/quality-evaluations"]) == {"post"}
    assert set(paths["/api/v1/effectiveness-reports"]) == {"post"}
    assert set(paths["/api/v1/artifacts/content"]) == {"get"}
    assert set(paths["/api/v1/operations/inference"]) == {"post"}

    configuration = workload_configuration().model_dump(mode="json")
    deployed = client.put("/api/v1/workload", json=configuration)
    assert deployed.status_code == 200
    assert deployed.json()["operation"] == "deploy"
    assert workload.deployments == [workload_configuration()]
    assert client.get("/api/v1/workload").json()["identity"] == identity().model_dump()
    deleted = client.delete("/api/v1/workload")
    assert deleted.json()["resource"] == "deployment-and-service/kri-workload"
    assert workload.deleted is True

    started = client.post(
        "/api/v1/load-experiments",
        json={
            "workload": configuration,
            "load": load_configuration().model_dump(mode="json"),
            "experiment_id": "exp-api",
        },
    )
    assert started.status_code == 201
    assert started.json()["lifecycle_state"] == "running"
    assert client.get("/api/v1/load-experiments/exp-api").status_code == 200
    stopped = client.post("/api/v1/load-experiments/exp-api/stop")
    assert stopped.json()["lifecycle_state"] == "stopped"
    assert stopped.json()["termination_reason"] == "UserStopped"
    assert stopped.json()["termination_source"] == "controller"

    metrics = client.post("/api/v1/metrics/query", json=interval_body())
    assert metrics.status_code == 200
    assert len(metrics.json()["missing_data"]) == len(NORMALIZATION_SPECS)
    assert prometheus.calls[-1][3] == 10

    observation_request = {**interval_body(), "observation_id": "obs-api"}
    created = client.post("/api/v1/observations", json=observation_request)
    assert created.status_code == 201
    assert created.json()["observation_id"] == "obs-api"
    assert client.get("/api/v1/observations/obs-api").status_code == 200
    summary = client.get("/api/v1/observations/obs-api/summary")
    assert summary.json()["quality_status"] == "insufficient"

    analysis_response = client.post(
        "/api/v1/analyses",
        json={"observation_id": "obs-api", "analysis_id": "analysis-api"},
    )
    assert analysis_response.status_code == 200
    analysis = analysis_response.json()
    assert analysis["sufficiency"] == AnalysisSufficiency.INSUFFICIENT

    evidence_response = client.post(
        "/api/v1/rag/evidence",
        json={"analysis": analysis, "limit_per_query": 3},
    )
    assert evidence_response.status_code == 200
    evidence = evidence_response.json()
    assert evidence["bundles"] == []
    assert (tmp_path / "analyses" / "analysis-api.json").is_file()
    assert (tmp_path / "operational-evidence" / "analysis-api.json").is_file()

    package_response = client.post(
        "/api/v1/llm-inputs",
        json={
            "analysis": analysis,
            "evidence": evidence,
            "package_id": "llm-api",
        },
    )
    assert package_response.status_code == 201
    assert package_response.json()["retrieval_status"] == "no_findings"
    invalid_package = client.post(
        "/api/v1/llm-inputs",
        json={
            "analysis": analysis,
            "evidence": evidence,
            "package_id": "INVALID",
        },
    )
    assert invalid_package.status_code == 422
    assert client.get("/api/v1/llm-inputs/llm-api").status_code == 200
    package_summary = client.get("/api/v1/llm-inputs/llm-api/summary")
    assert package_summary.json()["package_id"] == "llm-api"
    inference = client.post(
        "/api/v1/inference-runs",
        json={"package_id": "llm-api", "run_id": "run-api", "rag_mode": "off"},
    )
    assert inference.status_code == 201
    assert inference.json()["status"] == "failed"
    assert client.get("/api/v1/inference-runs/run-api").status_code == 200
    assert (
        client.get("/api/v1/inference-runs/run-api/summary").json()["run_id"]
        == "run-api"
    )
    unavailable_validation = client.get("/api/v1/inference-runs/run-api/validation")
    assert unavailable_validation.status_code == 422
    assert unavailable_validation.json()["code"] == "inference_error"

    catalog = client.get("/api/v1/artifacts/catalog")
    assert catalog.status_code == 200
    artifact_key = "results:inference/run-api.json"
    listed = client.get("/api/v1/artifacts?artifact_type=inference")
    assert [item["artifact_key"] for item in listed.json()["entries"]] == [artifact_key]
    assert (
        client.get(f"/api/v1/artifacts/entry?artifact_key={artifact_key}").json()[
            "validation_status"
        ]
        == "valid"
    )
    inspected = client.get(f"/api/v1/artifacts/content?artifact_key={artifact_key}")
    assert inspected.json()["content"]["artifact"]["run_id"] == "run-api"
    lineage = client.get("/api/v1/lineage")
    assert lineage.status_code == 200
    traversed = client.get(f"/api/v1/lineage/traverse?artifact_key={artifact_key}")
    assert artifact_key in traversed.json()["node_keys"]
    assert kubernetes.calls == 3


def wait_for_api_operation(client: ApiClient, operation_id: str) -> dict[str, Any]:
    for _ in range(200):
        response = client.get(f"/api/v1/operations/{operation_id}")
        assert response.status_code == 200
        operation = cast(dict[str, Any], response.json())
        if operation["status"] in {"succeeded", "failed", "cancelled", "timed_out"}:
            return operation
        time.sleep(0.005)
    raise AssertionError("API operation did not become terminal")


def test_durable_inference_operation_and_readiness_are_inspectable(
    tmp_path: Path,
) -> None:
    from tests.test_inference import source_artifact

    services, workload, kubernetes, prometheus = service_graph(tmp_path)
    services.llm_inputs.save(source_artifact().package)
    client = ApiClient(create_app(services))

    readiness = client.get("/readyz")
    assert readiness.status_code == 200
    assert readiness.json()["status"] == "ready"
    assert len(readiness.json()["checks"]) == 6

    body = {
        "operation_id": "operation-inference",
        "idempotency_key": "idem-inference",
        "timeout_seconds": 30,
        "input": {
            "package_id": source_artifact().package.package_id,
            "run_id": "run-operation-api",
            "rag_mode": "off",
        },
    }
    submitted = client.post("/api/v1/operations/inference", json=body)
    assert submitted.status_code == 202
    completed = wait_for_api_operation(client, "operation-inference")
    assert completed["status"] == "succeeded"
    assert completed["result"]["artifact_id"] == "run-operation-api"
    assert client.get("/api/v1/inference-runs/run-operation-api").status_code == 200

    repeated = client.post("/api/v1/operations/inference", json=body)
    assert repeated.status_code == 202
    assert repeated.json() == completed
    listed = client.get("/api/v1/operations?status=succeeded")
    assert listed.json()["total_count"] == 1
    assert listed.json()["operations"][0] == completed

    conflicting = {
        **body,
        "operation_id": "operation-conflict",
        "input": {
            **cast(dict[str, Any], body["input"]),
            "run_id": "different-run",
        },
    }
    conflict = client.post("/api/v1/operations/inference", json=conflicting)
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "operation_conflict"
    assert workload.deployments == []
    assert workload.started == []
    assert workload.deleted is False
    assert kubernetes.calls == 0
    assert prometheus.calls == []


def test_readiness_failure_is_503_and_preserves_all_checks(tmp_path: Path) -> None:
    services, _, _, _ = service_graph(tmp_path)
    readiness = cast(DependencyReadiness, services.readiness)

    def unavailable() -> None:
        raise RuntimeError("configured model unavailable")

    readiness.probes["ollama_model"] = unavailable
    response = ApiClient(create_app(services)).get("/readyz")
    assert response.status_code == 503
    assert response.json()["status"] == "not_ready"
    assert len(response.json()["checks"]) == 6
    model = next(
        item for item in response.json()["checks"] if item["name"] == "ollama_model"
    )
    assert model["status"] == "not_ready"
    assert model["message"] == "configured model unavailable"


def test_effectiveness_api_reuses_retained_evaluator_without_kubernetes(
    tmp_path: Path,
) -> None:
    services, workload, kubernetes, prometheus = service_graph(tmp_path)
    client = ApiClient(create_app(services))
    request = {
        "plan": json.loads(
            Path("evaluation/m14-local-cpu-limit-plan-v6.json").read_text()
        ),
        "approval": json.loads(
            Path("evaluation/m14-local-cpu-limit-approval-g3-v6.json").read_text()
        ),
        "trials": json.loads(
            Path("evaluation/m14-local-cpu-limit-trials-v6.json").read_text()
        ),
        "report_id": "m16-api-effectiveness",
        "rollback_status": "verified",
        "cleanup_status": "verified",
    }

    created = client.post("/api/v1/effectiveness-reports", json=request)
    assert created.status_code == 201
    assert created.json()["report_id"] == "m16-api-effectiveness"
    loaded = client.get("/api/v1/effectiveness-reports/m16-api-effectiveness")
    assert loaded.json() == created.json()
    duplicate = client.post("/api/v1/effectiveness-reports", json=request)
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "effectiveness_report_conflict"
    mismatched = {**request, "approval": {**request["approval"], "plan_id": "other"}}
    invalid = client.post("/api/v1/effectiveness-reports", json=mismatched)
    assert invalid.status_code == 422
    assert invalid.json()["code"] == "request_validation_error"

    operation_input = {**request, "report_id": "m16-operation-effectiveness"}
    submitted = client.post(
        "/api/v1/operations/effectiveness-evaluation",
        json={
            "operation_id": "operation-effectiveness",
            "idempotency_key": "idem-effectiveness",
            "timeout_seconds": 30,
            "input": operation_input,
        },
    )
    assert submitted.status_code == 202
    completed = wait_for_api_operation(client, "operation-effectiveness")
    assert completed["status"] == "succeeded"
    assert completed["result"]["artifact_id"] == "m16-operation-effectiveness"
    assert workload.deployments == []
    assert workload.started == []
    assert workload.deleted is False
    assert kubernetes.calls == 0
    assert prometheus.calls == []


def test_quality_evaluation_api_loads_exact_owning_store_artifacts(
    tmp_path: Path,
) -> None:
    from tests.test_inference import source_artifact
    from tests.test_quality_evaluation import all_runs, dataset_envelope

    services, workload, kubernetes, prometheus = service_graph(tmp_path)
    services.llm_inputs.save(source_artifact().package)
    for artifact in all_runs().values():
        services.inference_store.save(artifact)
    client = ApiClient(create_app(services))

    created = client.post(
        "/api/v1/quality-evaluations",
        json={
            "evaluation_id": "quality-eval",
            "dataset": dataset_envelope().model_dump(mode="json"),
            "evidence_class": "offline-recorded",
            "environment": {"source": "offline-test"},
        },
    )
    assert created.status_code == 201
    assert len(created.json()["trials"]) == 4
    loaded = client.get("/api/v1/quality-evaluations/quality-eval")
    assert loaded.json() == created.json()
    assert workload.deployments == []
    assert workload.started == []
    assert kubernetes.calls == 0
    assert prometheus.calls == []


def test_quality_evaluation_operation_uses_same_component_workflow(
    tmp_path: Path,
) -> None:
    from tests.test_inference import source_artifact
    from tests.test_quality_evaluation import all_runs, dataset_envelope

    services, workload, kubernetes, prometheus = service_graph(tmp_path)
    services.llm_inputs.save(source_artifact().package)
    for artifact in all_runs().values():
        services.inference_store.save(artifact)
    client = ApiClient(create_app(services))

    submitted = client.post(
        "/api/v1/operations/quality-evaluation",
        json={
            "operation_id": "operation-quality",
            "idempotency_key": "idem-quality",
            "timeout_seconds": 30,
            "input": {
                "evaluation_id": "quality-eval",
                "dataset": dataset_envelope().model_dump(mode="json"),
                "evidence_class": "offline-recorded",
                "environment": {"source": "offline-operation-test"},
            },
        },
    )
    assert submitted.status_code == 202
    completed = wait_for_api_operation(client, "operation-quality")
    assert completed["status"] == "succeeded"
    assert completed["result"]["artifact_id"] == "quality-eval"
    assert client.get("/api/v1/quality-evaluations/quality-eval").status_code == 200
    assert workload.started == []
    assert kubernetes.calls == 0
    assert prometheus.calls == []


@pytest.mark.parametrize(
    "payload",
    [
        {**interval_body(), "interval_end": START.isoformat()},
        {
            **interval_body(),
            "interval_end": (START + timedelta(microseconds=500)).isoformat(),
        },
        {**interval_body(), "interval_start": "2026-11-01T12:00:00"},
        {**interval_body(), "step_seconds": 0},
    ],
)
def test_request_validation_is_versioned(
    tmp_path: Path, payload: dict[str, object]
) -> None:
    services, _, _, _ = service_graph(tmp_path)
    response = ApiClient(create_app(services)).post(
        "/api/v1/metrics/query", json=payload
    )
    assert response.status_code == 422
    assert response.json()["schema_version"] == "1.0"
    assert response.json()["code"] == "request_validation_error"
    assert response.json()["details"]


@pytest.mark.parametrize(
    ("path", "payload"),
    [
        ("/api/v1/observations", {**interval_body(), "observation_id": "INVALID"}),
        (
            "/api/v1/load-experiments",
            {
                "workload": workload_configuration().model_dump(mode="json"),
                "load": load_configuration().model_dump(mode="json"),
                "experiment_id": "INVALID",
            },
        ),
        (
            "/api/v1/analyses",
            {"observation_id": "INVALID", "analysis_id": "INVALID"},
        ),
    ],
)
def test_safe_identifier_validation(
    tmp_path: Path, path: str, payload: dict[str, object]
) -> None:
    services, _, _, _ = service_graph(tmp_path)
    assert ApiClient(create_app(services)).post(path, json=payload).status_code == 422


def test_domain_error_handler_and_missing_artifacts(tmp_path: Path) -> None:
    services, _, kubernetes, _ = service_graph(tmp_path)
    kubernetes.error = CollectorError("kubectl unavailable")
    client = ApiClient(create_app(services))
    response = client.get("/api/v1/workload")
    assert response.status_code == 502
    assert response.json()["code"] == "external_dependency_error"

    missing = client.get("/api/v1/observations/missing")
    assert missing.status_code == 404
    assert missing.json()["code"] == "observation_not_found"
    missing_package = client.get("/api/v1/llm-inputs/missing")
    assert missing_package.status_code == 404
    assert missing_package.json()["code"] == "llm_input_not_found"
    missing_inference = client.get("/api/v1/inference-runs/missing")
    assert missing_inference.status_code == 404
    assert missing_inference.json()["code"] == "inference_not_found"
    missing_effectiveness = client.get("/api/v1/effectiveness-reports/missing")
    assert missing_effectiveness.status_code == 404
    assert missing_effectiveness.json()["code"] == "effectiveness_report_not_found"
    missing_quality = client.get("/api/v1/quality-evaluations/missing")
    assert missing_quality.status_code == 404
    assert missing_quality.json()["code"] == "quality_evaluation_not_found"
    missing_artifact = client.get(
        "/api/v1/artifacts/entry?artifact_key=results:missing.json"
    )
    assert missing_artifact.status_code == 404
    assert missing_artifact.json()["code"] == "artifact_not_found"
    missing_operation = client.get("/api/v1/operations/missing")
    assert missing_operation.status_code == 404
    assert missing_operation.json()["code"] == "operation_not_found"
    invalid_path = client.get("/api/v1/observations/INVALID")
    assert invalid_path.status_code == 422
    assert invalid_path.json()["code"] == "request_validation_error"


@pytest.mark.parametrize(
    ("error", "status_code", "code"),
    [
        (CollectorError("failed"), 502, "external_dependency_error"),
        (KubernetesCommandError("failed"), 502, "external_dependency_error"),
        (KnowledgeIndexError("failed"), 502, "external_dependency_error"),
        (RAGError("failed"), 502, "retrieval_error"),
        (
            ExperimentStoreError("experiment does not exist"),
            404,
            "experiment_not_found",
        ),
        (ExperimentStoreError("experiment already exists"), 409, "experiment_conflict"),
        (ExperimentStoreError("disk"), 500, "experiment_store_error"),
        (WorkloadError("already stopped"), 409, "workload_conflict"),
        (WorkloadError("failed"), 502, "workload_error"),
        (
            ObservationStoreError("observation does not exist"),
            404,
            "observation_not_found",
        ),
        (
            ObservationStoreError("observation already exists"),
            409,
            "observation_conflict",
        ),
        (ObservationStoreError("corrupt"), 500, "observation_store_error"),
        (ObservationError("identity"), 422, "observation_error"),
        (AnalysisError("invalid"), 422, "analysis_error"),
        (AnalysisStoreError("analysis does not exist"), 404, "analysis_not_found"),
        (AnalysisStoreError("analysis already exists"), 409, "analysis_conflict"),
        (AnalysisStoreError("corrupt"), 500, "analysis_store_error"),
        (
            OperationalEvidenceStoreError("evidence does not exist"),
            404,
            "operational_evidence_not_found",
        ),
        (
            OperationalEvidenceStoreError("evidence already exists"),
            409,
            "operational_evidence_conflict",
        ),
        (
            OperationalEvidenceStoreError("corrupt"),
            500,
            "operational_evidence_store_error",
        ),
        (LLMInputError("mismatch"), 422, "llm_input_error"),
        (LLMInputStoreError("package does not exist"), 404, "llm_input_not_found"),
        (LLMInputStoreError("package already exists"), 409, "llm_input_conflict"),
        (LLMInputStoreError("corrupt"), 500, "llm_input_store_error"),
        (InferenceError("invalid"), 422, "inference_error"),
        (InferenceStoreError("run does not exist"), 404, "inference_not_found"),
        (InferenceStoreError("run already exists"), 409, "inference_conflict"),
        (
            EffectivenessReportStoreError("report does not exist"),
            404,
            "effectiveness_report_not_found",
        ),
        (
            EffectivenessReportStoreError("report already exists"),
            409,
            "effectiveness_report_conflict",
        ),
        (ArtifactCatalogError("artifact is not present"), 404, "artifact_not_found"),
        (
            QualityEvaluationError("invalid"),
            422,
            "quality_evaluation_error",
        ),
        (
            QualityEvaluationStoreError("evaluation already exists"),
            409,
            "quality_evaluation_conflict",
        ),
        (OperationConflictError("different input"), 409, "operation_conflict"),
        (
            OperationCapacityError("capacity"),
            429,
            "operation_capacity_exhausted",
        ),
        (OperationStoreError("operation does not exist"), 404, "operation_not_found"),
    ],
)
def test_domain_error_mapping(error: Exception, status_code: int, code: str) -> None:
    problem = _problem(error)
    assert problem.status_code == status_code
    assert problem.code == code
    assert problem.message == str(error)


@pytest.mark.parametrize(
    ("error", "status_code", "code"),
    [
        (InferenceStoreError("corrupt"), 500, "inference_store_error"),
        (
            EffectivenessReportStoreError("corrupt"),
            500,
            "effectiveness_report_store_error",
        ),
        (
            QualityEvaluationStoreError("corrupt"),
            500,
            "quality_evaluation_store_error",
        ),
        (ArtifactCatalogError("content drift"), 409, "artifact_drift"),
        (ArtifactCatalogError("invalid catalog"), 422, "artifact_catalog_error"),
        (OperationStoreError("corrupt"), 500, "operation_store_error"),
        (OperationError("invalid"), 422, "operation_error"),
    ],
)
def test_remaining_domain_error_mapping(
    error: Exception, status_code: int, code: str
) -> None:
    problem = _problem(error)
    assert (problem.status_code, problem.code) == (status_code, code)


def test_unknown_error_is_not_hidden() -> None:
    error = RuntimeError("unexpected")
    with pytest.raises(RuntimeError, match="unexpected") as caught:
        _problem(error)
    assert caught.value is error
    assert ApiProblemError(418, "teapot", "short").details == ()


def settings() -> Settings:
    return Settings(
        k8s_context="kind-test",
        k8s_namespace="payments",
        workload_image="kri-workload:local",
        prometheus_url="http://prometheus.test:9090",
        qdrant_url="http://qdrant.test:6333",
        qdrant_collection="kri_test",
        ollama_url="http://ollama.test:11434",
        ollama_model="qwen3:offline",
    )


def test_production_factory_and_runner_are_lazy_and_scoped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    built = build_services(
        settings(),
        results_directory=tmp_path / "results",
        knowledge_root=Path("knowledge"),
        evaluation_directory=tmp_path / "evaluation",
        state_directory=tmp_path / "state",
    )
    assert isinstance(built.observations, ObservationStore)
    assert isinstance(built.analyses, AnalysisStore)
    assert isinstance(built.evidence_store, OperationalEvidenceStore)
    assert isinstance(built.llm_inputs, LLMInputStore)
    assert isinstance(built.operations, OperationManager)
    assert isinstance(built.readiness, DependencyReadiness)
    assert (tmp_path / "state").is_dir()

    monkeypatch.setattr("kri.api.load_settings", settings)
    monkeypatch.setattr("kri.api.build_services", lambda _: built)
    assert create_application().title == "Kubernetes Resource Intelligence API"

    calls: list[tuple[tuple[object, ...], dict[str, object]]] = []
    monkeypatch.setattr(
        "kri.api.uvicorn.run", lambda *args, **kwargs: calls.append((args, kwargs))
    )
    run()
    assert calls == [
        (
            ("kri.api:create_application",),
            {"factory": True, "host": "127.0.0.1", "port": 8000},
        )
    ]


def test_operation_handlers_reconcile_present_missing_and_corrupt_artifacts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.test_inference import (
        FakeClient,
        runner,
        source_artifact,
        valid_candidate,
    )
    from tests.test_quality_evaluation import dataset_envelope

    services, _, _, _ = service_graph(tmp_path)
    source = source_artifact()
    inference = runner(FakeClient(valid_candidate(source).model_dump_json())).run(
        source, "run-reconcile", RAGMode.ON
    )
    inference_payload = {
        "package_id": source.package.package_id,
        "run_id": "run-reconcile",
        "rag_mode": "on",
    }
    inference_handler = _InferenceOperationHandler(services)
    monkeypatch.setattr(services.inference_store, "load", lambda _: inference)
    assert inference_handler.reconcile(inference_payload) is not None
    monkeypatch.setattr(
        services.inference_store,
        "load",
        lambda _: (_ for _ in ()).throw(InferenceStoreError("does not exist")),
    )
    assert inference_handler.reconcile(inference_payload) is None
    monkeypatch.setattr(
        services.inference_store,
        "load",
        lambda _: (_ for _ in ()).throw(InferenceStoreError("corrupt")),
    )
    with pytest.raises(InferenceStoreError, match="corrupt"):
        inference_handler.reconcile(inference_payload)

    quality_payload = {
        "evaluation_id": "quality-reconcile",
        "dataset": dataset_envelope().model_dump(mode="json"),
        "evidence_class": "offline-recorded",
        "environment": {"source": "test"},
    }
    quality_handler = _QualityOperationHandler(services)
    monkeypatch.setattr(services.quality_store, "load", lambda _: inference)
    assert quality_handler.reconcile(quality_payload) is not None
    for message in ("does not exist", "No such file"):
        monkeypatch.setattr(
            services.quality_store,
            "load",
            lambda _, value=message: (_ for _ in ()).throw(
                QualityEvaluationStoreError(value)
            ),
        )
        assert quality_handler.reconcile(quality_payload) is None
    monkeypatch.setattr(
        services.quality_store,
        "load",
        lambda _: (_ for _ in ()).throw(QualityEvaluationStoreError("corrupt")),
    )
    with pytest.raises(QualityEvaluationStoreError, match="corrupt"):
        quality_handler.reconcile(quality_payload)

    effectiveness_payload = {
        "plan": json.loads(
            Path("evaluation/m14-local-cpu-limit-plan-v6.json").read_text()
        ),
        "approval": json.loads(
            Path("evaluation/m14-local-cpu-limit-approval-g3-v6.json").read_text()
        ),
        "trials": json.loads(
            Path("evaluation/m14-local-cpu-limit-trials-v6.json").read_text()
        ),
        "report_id": "effectiveness-reconcile",
        "rollback_status": "verified",
        "cleanup_status": "verified",
    }
    effectiveness_handler = _EffectivenessOperationHandler(services)
    monkeypatch.setattr(services.effectiveness_store, "load", lambda _: inference)
    assert effectiveness_handler.reconcile(effectiveness_payload) is not None
    monkeypatch.setattr(
        services.effectiveness_store,
        "load",
        lambda _: (_ for _ in ()).throw(
            EffectivenessReportStoreError("does not exist")
        ),
    )
    assert effectiveness_handler.reconcile(effectiveness_payload) is None
    monkeypatch.setattr(
        services.effectiveness_store,
        "load",
        lambda _: (_ for _ in ()).throw(EffectivenessReportStoreError("corrupt")),
    )
    with pytest.raises(EffectivenessReportStoreError, match="corrupt"):
        effectiveness_handler.reconcile(effectiveness_payload)
    services.operations.shutdown()


def test_validation_cancel_and_lifespan_routes(tmp_path: Path) -> None:
    from tests.test_inference import (
        FakeClient,
        runner,
        source_artifact,
        valid_candidate,
    )

    services, _, _, _ = service_graph(tmp_path)
    source = source_artifact()
    accepted = runner(
        FakeClient(valid_candidate(source, run_id="run-validation").model_dump_json())
    ).run(source, "run-validation", RAGMode.ON)
    services.inference_store.save(accepted)
    app = create_app(services)
    client = ApiClient(app)
    response = client.get("/api/v1/inference-runs/run-validation/validation")
    assert response.status_code == 200
    assert response.json()["passed"] is True
    cancelled = client.post("/api/v1/operations/missing/cancel")
    assert cancelled.status_code == 404

    async def lifespan() -> None:
        async with app.router.lifespan_context(app):
            pass

    asyncio.run(lifespan())


def test_production_readiness_probes_are_offline_and_fail_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from kri.knowledge_index import DISTANCE, VECTOR_DIMENSION

    monkeypatch.setattr("kri.api.KubernetesCollector.collect", lambda _: None)
    collection: QdrantCollectionInfo | None = QdrantCollectionInfo(
        VECTOR_DIMENSION, DISTANCE, 1
    )
    monkeypatch.setattr(
        "kri.api.QdrantHttpGateway.get_collection", lambda *_: collection
    )
    monkeypatch.setattr("kri.api.OllamaClient.model_digest", lambda *_: "a" * 64)
    configured = settings().model_copy(update={"ollama_model_digest": "a" * 64})
    built = build_services(
        configured,
        results_directory=tmp_path / "results",
        knowledge_root=Path("knowledge"),
        evaluation_directory=tmp_path / "evaluation",
        state_directory=tmp_path / "state",
    )
    readiness = cast(DependencyReadiness, built.readiness)
    readiness.probes["kubernetes"]()
    readiness.probes["knowledge_index"]()
    readiness.probes["ollama_model"]()
    readiness.probes["artifact_stores"]()

    collection = None
    with pytest.raises(RuntimeError, match="does not exist"):
        readiness.probes["knowledge_index"]()
    for invalid_collection in (
        QdrantCollectionInfo(1, DISTANCE, 1),
        QdrantCollectionInfo(VECTOR_DIMENSION, "Dot", 1),
        QdrantCollectionInfo(VECTOR_DIMENSION, DISTANCE, 0),
    ):
        collection = invalid_collection
        with pytest.raises(RuntimeError, match="empty or incompatible"):
            readiness.probes["knowledge_index"]()
    collection = QdrantCollectionInfo(VECTOR_DIMENSION, DISTANCE, 1)

    monkeypatch.setattr("kri.api.OllamaClient.model_digest", lambda *_: "b" * 64)
    with pytest.raises(RuntimeError, match="digest"):
        readiness.probes["ollama_model"]()

    (tmp_path / "evaluation").rmdir()
    with pytest.raises(RuntimeError, match="artifact root"):
        readiness.probes["artifact_stores"]()
    (tmp_path / "evaluation").mkdir()
    monkeypatch.setattr("kri.api.os.access", lambda *_: False)
    with pytest.raises(RuntimeError, match="artifact root"):
        readiness.probes["artifact_stores"]()
    built.operations.shutdown()
