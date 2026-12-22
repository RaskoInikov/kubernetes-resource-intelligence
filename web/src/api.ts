import type {
  AnalysisReport,
  ApiReadinessResponse,
  ArtifactInspection,
  ArtifactPage,
  BackendOperation,
  ExperimentRecord,
  InferenceRunArtifact,
  LLMInputPackage,
  LLMInputSummary,
  LineageGraph,
  LineageTraversal,
  LoadConfiguration,
  ObservationSnapshot,
  ObservationSummary,
  OperationalEvidencePackage,
  OperationPage,
  OperationType,
  RawMetricsSnapshot,
  WorkloadConfiguration,
  WorkloadSnapshot,
} from "./types";

export class ApiError extends Error {
  constructor(
    readonly operation: string,
    readonly status: number | null,
    readonly code: string,
    message: string,
    readonly details: string[] = [],
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export interface MetricsRange {
  interval_start: string;
  interval_end: string;
  step_seconds: number;
}

export interface PipelineApi {
  health(): Promise<{ status: "ok"; api_version: "v1" }>;
  readiness(): Promise<ApiReadinessResponse>;
  deployWorkload(configuration: WorkloadConfiguration, approval: "approved"): Promise<void>;
  deleteWorkload(approval: "approved"): Promise<void>;
  getWorkload(): Promise<WorkloadSnapshot>;
  startLoad(
    workload: WorkloadConfiguration,
    load: LoadConfiguration,
    approval: "approved",
    experimentId?: string,
  ): Promise<ExperimentRecord>;
  getLoad(experimentId: string): Promise<ExperimentRecord>;
  stopLoad(experimentId: string, approval: "approved"): Promise<ExperimentRecord>;
  queryMetrics(range: MetricsRange): Promise<RawMetricsSnapshot>;
  createObservation(
    range: MetricsRange,
    observationId?: string,
  ): Promise<ObservationSnapshot>;
  getObservation(observationId: string): Promise<ObservationSnapshot>;
  getObservationSummary(observationId: string): Promise<ObservationSummary>;
  analyze(observationId: string, analysisId?: string): Promise<AnalysisReport>;
  retrieveEvidence(analysis: AnalysisReport): Promise<OperationalEvidencePackage>;
  createLLMInput(
    analysis: AnalysisReport,
    evidence: OperationalEvidencePackage,
    packageId?: string,
  ): Promise<LLMInputPackage>;
  getLLMInput(packageId: string): Promise<LLMInputPackage>;
  getLLMInputSummary(packageId: string): Promise<LLMInputSummary>;
  getInferenceRun(runId: string): Promise<InferenceRunArtifact>;
  submitOperation(operationType: OperationType, operationId: string, input: Record<string, unknown>, timeoutSeconds: number): Promise<BackendOperation>;
  listOperations(): Promise<OperationPage>;
  getOperation(operationId: string): Promise<BackendOperation>;
  cancelOperation(operationId: string): Promise<BackendOperation>;
  listArtifacts(artifactType?: string, cursor?: string): Promise<ArtifactPage>;
  inspectArtifact(artifactKey: string): Promise<ArtifactInspection>;
  getLineage(): Promise<LineageGraph>;
  traverseLineage(artifactKey: string, direction: "ancestors" | "descendants"): Promise<LineageTraversal>;
}

declare global {
  interface Window {
    __KRI_CONFIG__?: { apiBaseUrl?: string };
  }
}

const defaultBaseUrl = window.__KRI_CONFIG__?.apiBaseUrl ?? (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";
const mutationApproval = { "X-KRI-Mutation-Approval": "approved" };

function mutationHeaders(approval: "approved"): Record<string, string> {
  if (approval !== "approved") {
    throw new ApiError(
      "Authorize Kubernetes mutation",
      null,
      "mutation_approval_required",
      "The exact resource and load configuration must be explicitly confirmed.",
    );
  }
  return mutationApproval;
}

async function request<T>(
  operation: string,
  path: string,
  init: RequestInit = {},
  baseUrl = defaultBaseUrl,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${baseUrl.replace(/\/$/, "")}${path}`, {
      ...init,
      headers: {
        Accept: "application/json",
        ...(init.body ? { "Content-Type": "application/json" } : {}),
        ...init.headers,
      },
    });
  } catch (error) {
    throw new ApiError(
      operation,
      null,
      "network_error",
      error instanceof Error ? error.message : "network request failed",
    );
  }
  if (!response.ok) {
    let body: { code?: string; message?: string; details?: string[] } = {};
    try {
      body = (await response.json()) as typeof body;
    } catch {
      body = {};
    }
    throw new ApiError(
      operation,
      response.status,
      body.code ?? "http_error",
      body.message ?? `${response.status} ${response.statusText}`,
      body.details ?? [],
    );
  }
  return (await response.json()) as T;
}

const json = (value: unknown): string => JSON.stringify(value);

export const api: PipelineApi = {
  health: () => request("Connect to FastAPI", "/healthz"),
  readiness: () => request("Check dependencies", "/readyz"),
  async deployWorkload(configuration, approval) {
    await request("Deploy workload", "/api/v1/workload", {
      method: "PUT",
      body: json(configuration),
      headers: mutationHeaders(approval),
    });
  },
  async deleteWorkload(approval) {
    await request("Delete workload", "/api/v1/workload", { method: "DELETE", headers: mutationHeaders(approval) });
  },
  getWorkload: () => request("Refresh workload", "/api/v1/workload"),
  startLoad: (workload, load, approval, experimentId) =>
    request("Start load", "/api/v1/load-experiments", {
      method: "POST",
      headers: mutationHeaders(approval),
      body: json({
        workload,
        load,
        ...(experimentId ? { experiment_id: experimentId } : {}),
      }),
    }),
  getLoad: (experimentId) =>
    request("Refresh load", `/api/v1/load-experiments/${experimentId}`),
  stopLoad: (experimentId, approval) =>
    request("Stop load", `/api/v1/load-experiments/${experimentId}/stop`, {
      method: "POST",
      headers: mutationHeaders(approval),
    }),
  queryMetrics: (range) =>
    request("Query metrics", "/api/v1/metrics/query", {
      method: "POST",
      body: json(range),
    }),
  createObservation: (range, observationId) =>
    request("Collect observation", "/api/v1/observations", {
      method: "POST",
      body: json({
        ...range,
        ...(observationId ? { observation_id: observationId } : {}),
      }),
    }),
  getObservation: (observationId) =>
    request("Load observation", `/api/v1/observations/${observationId}`),
  getObservationSummary: (observationId) =>
    request(
      "Inspect observation",
      `/api/v1/observations/${observationId}/summary`,
    ),
  analyze: (observationId, analysisId) =>
    request("Run analysis", "/api/v1/analyses", {
      method: "POST",
      body: json({
        observation_id: observationId,
        ...(analysisId ? { analysis_id: analysisId } : {}),
      }),
    }),
  retrieveEvidence: (analysis) =>
    request("Retrieve RAG evidence", "/api/v1/rag/evidence", {
      method: "POST",
      body: json({ analysis, limit_per_query: 5 }),
    }),
  createLLMInput: (analysis, evidence, packageId) =>
    request("Create LLM input", "/api/v1/llm-inputs", {
      method: "POST",
      body: json({
        analysis,
        evidence,
        ...(packageId ? { package_id: packageId } : {}),
      }),
    }),
  getLLMInput: (packageId) =>
    request("Load LLM input", `/api/v1/llm-inputs/${packageId}`),
  getLLMInputSummary: (packageId) =>
    request("Inspect LLM input", `/api/v1/llm-inputs/${packageId}/summary`),
  getInferenceRun: (runId) =>
    request("Load fresh inference artifact", `/api/v1/inference-runs/${runId}`),
  submitOperation: (operationType, operationId, input, timeoutSeconds) =>
    request("Submit durable operation", `/api/v1/operations/${operationType.replaceAll("_", "-")}`, {
      method: "POST",
      body: json({ operation_id: operationId, idempotency_key: operationId, timeout_seconds: timeoutSeconds, input }),
    }),
  listOperations: () => request("List durable operations", "/api/v1/operations?page_size=50"),
  getOperation: (operationId) => request("Recover durable operation", `/api/v1/operations/${encodeURIComponent(operationId)}`),
  cancelOperation: (operationId) => request("Cancel durable operation", `/api/v1/operations/${encodeURIComponent(operationId)}/cancel`, { method: "POST" }),
  listArtifacts: (artifactType, cursor) => {
    const query = new URLSearchParams({ page_size: "50" });
    if (artifactType) query.set("artifact_type", artifactType);
    if (cursor) query.set("cursor", cursor);
    return request("List artifacts", `/api/v1/artifacts?${query}`);
  },
  inspectArtifact: (artifactKey) => request("Inspect artifact", `/api/v1/artifacts/content?artifact_key=${encodeURIComponent(artifactKey)}`),
  getLineage: () => request("Load lineage", "/api/v1/lineage"),
  traverseLineage: (artifactKey, direction) => {
    const query = new URLSearchParams({ artifact_key: artifactKey, direction, max_depth: "20", max_nodes: "200" });
    return request("Traverse lineage", `/api/v1/lineage/traverse?${query}`);
  },
};
