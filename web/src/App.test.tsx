import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ApiError, type PipelineApi } from "./api";
import { App, LLMAnswer, mergeRecommendations } from "./App";
import type { AnalysisReport, ArtifactEntry, LineageGraph, BackendOperation, ExperimentRecord, InferenceRunArtifact, LoadConfiguration, ObservationSnapshot, ResourceRecommendation, WorkloadConfiguration, WorkloadSnapshot } from "./types";
import { buildChartModels, MetricsCharts } from "./visualization";
import { reopenResult } from "./history";

const digest = (character: string) => character.repeat(64);
const resources = { schema_version: "1.0" as const, cpu_request: "50m", cpu_limit: "100m", memory_request: "64Mi", memory_limit: "128Mi", replicas: 2 };
const load = { schema_version: "1.0" as const, workload_mode: "cpu" as const, request_rate: 10, concurrency: 4, duration_seconds: 45 };
const workload: WorkloadSnapshot = {
  schema_version: "1.0", observed_at: "2026-12-09T10:00:00Z", identity: { cluster: "kind", namespace: "payments", deployment_name: "kri-workload", deployment_uid: "deployment-1" }, deployment_resource_version: "42",
  pods: [{ name: "pod-a", uid: "pod-a-uid", ready: true, restart_count: 0 }, { name: "pod-b", uid: "pod-b-uid", ready: true, restart_count: 0 }],
  container_resources: [{ container_name: "application", cpu_request: "50m", cpu_limit: "100m", memory_request: "64Mi", memory_limit: "128Mi" }], missing_data: [],
};
const metricTimes = ["2026-12-09T10:00:00Z", "2026-12-09T10:00:10Z", "2026-12-09T10:00:20Z"];
const normalizedSeries = [
  { signal_name: "cpu_usage_seconds_total", source_metric_name: "container_cpu_usage_seconds_total", metric_kind: "counter" as const, unit: "cpu_seconds", aggregation_scope: "container", labels: { pod: "pod-a", container: "application" }, samples: metricTimes.map((timestamp, index) => ({ timestamp, value: [10, 10.5, 11.5][index] })) },
  { signal_name: "cpu_cfs_periods_total", source_metric_name: "container_cpu_cfs_periods_total", metric_kind: "counter" as const, unit: "periods", aggregation_scope: "container", labels: { pod: "pod-a", container: "application" }, samples: metricTimes.map((timestamp, index) => ({ timestamp, value: [100, 200, 300][index] })) },
  { signal_name: "cpu_cfs_throttled_periods_total", source_metric_name: "container_cpu_cfs_throttled_periods_total", metric_kind: "counter" as const, unit: "periods", aggregation_scope: "container", labels: { pod: "pod-a", container: "application" }, samples: metricTimes.map((timestamp, index) => ({ timestamp, value: [10, 35, 55][index] })) },
  { signal_name: "memory_working_set_bytes", source_metric_name: "container_memory_working_set_bytes", metric_kind: "gauge" as const, unit: "bytes", aggregation_scope: "container", labels: { pod: "pod-a", container: "application" }, samples: metricTimes.map((timestamp, index) => ({ timestamp, value: [64, 72, 80][index] * 1024 ** 2 })) },
];
const observation = {
  schema_version: "1.0", observation_id: "observation", created_at: "2026-12-09T10:00:21Z", workload_snapshot: workload,
  raw_metrics_snapshot: { schema_version: "1.0", source: "prometheus", collected_at: "2026-12-09T10:00:21Z", interval_start: metricTimes[0], interval_end: metricTimes[2], identity: workload.identity, series: [], missing_data: [
    { source: "prometheus", field: "kri_http_requests_total", reason: "query returned no series" },
    { source: "prometheus", field: "kri_http_request_duration_seconds_sum", reason: "query returned no series" },
    { source: "prometheus", field: "kri_http_request_duration_seconds_count", reason: "query returned no series" },
  ] },
  normalized_series: normalizedSeries, quality_report: { status: "degraded", issues: [] }, provenance: { source_digest_sha256: digest("c") },
} as const;
const runningExperiment: ExperimentRecord = {
  schema_version: "1.2", experiment_id: "placeholder", workload_configuration: resources, load_configuration: load, lifecycle_state: "running", start_timestamp: "2026-12-09T10:00:00Z", job_uid: "job-1", job_start_timestamp: "2026-12-09T10:00:01Z", end_timestamp: null, termination_reason: null, termination_message: null, termination_source: null, load_summary: null,
};
const succeededExperiment: ExperimentRecord = {
  ...runningExperiment, lifecycle_state: "succeeded", end_timestamp: "2026-12-09T10:00:46Z", termination_reason: "Complete", termination_source: "kubernetes",
  load_summary: { schema_version: "1.1", execution_status: "completed", execution_failure_reason: null, exit_code: 0, requests_started: 450, requests_completed: 450, requests_succeeded: 449, request_failures: 1, request_timeouts: 0, stuck_workers: 0 },
};
const evidence = {
  schema_version: "1.0", analysis_id: "analysis", observation_id: "observation", created_at: "2026-12-09T10:01:00Z",
  bundles: [{ query_id: "query-cpu", query_kind: "condition", query: "How to interpret measured CPU throttling", retrieval: { hits: [{ score: 0.6180432516666666, semantic_score: 0.67, lexical_match_ratio: 0.27, chunk: { chunk_id: "cpu-chunk-1", point_id: "point-1", document_id: "cpu-guide", document_title: "CPU Guide", section: "Diagnosis", verification_status: "verified", text: "Compare measured throttling with the configured CPU limit.", sources: [{ source_id: "kubernetes-resources", title: "Kubernetes resources", uri: "https://kubernetes.io/docs/" }] } }] } }],
};
const operation: BackendOperation = {
  schema_version: "1.0", operation_id: "placeholder", idempotency_key: "placeholder", operation_type: "inference", status: "succeeded", created_at: "2026-12-09T10:01:00Z", started_at: "2026-12-09T10:01:00Z", ended_at: "2026-12-09T10:02:00Z", deadline_at: "2026-12-09T10:11:00Z", timeout_seconds: 600, progress: { completed: 1, total: 1, message: "complete" }, cancel_requested_at: null, request_sha256: digest("a"), recovery_count: 0, revision: 3, result: { artifact_type: "inference", artifact_id: "placeholder", artifact_sha256: digest("b") }, failure: null,
};

function clientFixture(options: { ready?: boolean; hits?: boolean; accepted?: boolean; restartIncrease?: boolean; missingTerminalSummary?: boolean } = {}): PipelineApi {
  const ready = options.ready ?? true; const hits = options.hits ?? true; const accepted = options.accepted ?? true;
  let packageId = ""; let runId = ""; let experimentId = ""; let observationId = ""; let analysisId = "";
  let deployedResources: WorkloadConfiguration = resources; let submittedLoad: LoadConfiguration = load;
  const currentWorkload = (): WorkloadSnapshot => ({ ...workload, pods: Array.from({ length: deployedResources.replicas }, (_, index) => ({ name: `pod-${index}`, uid: `pod-${index}-uid`, ready: true, restart_count: 0 })), container_resources: [{ container_name: "application", cpu_request: deployedResources.cpu_request, cpu_limit: deployedResources.cpu_limit, memory_request: deployedResources.memory_request, memory_limit: deployedResources.memory_limit }] });
  return {
    readiness: vi.fn().mockResolvedValue({ schema_version: "1.0", status: ready ? "ready" : "not_ready", checks: [{ name: "qdrant", status: ready ? "ready" : "not_ready", checked_at: "2026-12-09T10:00:00Z", message: ready ? "ready" : "offline" }] }),
    deployWorkload: vi.fn().mockImplementation((configuration) => { deployedResources = configuration; return Promise.resolve(); }),
    getWorkload: vi.fn().mockImplementation(() => Promise.resolve(currentWorkload())),
    startLoad: vi.fn().mockImplementation((requestedResources, requestedLoad, _approval, id) => { experimentId = id; deployedResources = requestedResources; submittedLoad = requestedLoad; return Promise.resolve({ ...runningExperiment, experiment_id: id, workload_configuration: requestedResources, load_configuration: requestedLoad }); }),
    getLoad: vi.fn().mockImplementation(() => options.missingTerminalSummary
      ? Promise.reject(new ApiError("Refresh load", 502, "external_dependency_error", "succeeded Job has no load execution summary"))
      : Promise.resolve({ ...succeededExperiment, experiment_id: experimentId, workload_configuration: deployedResources, load_configuration: submittedLoad })),
    stopLoad: vi.fn().mockResolvedValue({ ...succeededExperiment, lifecycle_state: "stopped" }),
    createObservation: vi.fn().mockImplementation((_range, id) => { observationId = id; const snapshot = currentWorkload(); return Promise.resolve({ ...observation, observation_id: id, workload_snapshot: options.restartIncrease ? { ...snapshot, pods: snapshot.pods.map((pod, index) => index === 0 ? { ...pod, restart_count: 1 } : pod) } : snapshot, raw_metrics_snapshot: { ...observation.raw_metrics_snapshot, identity: workload.identity } }); }),
    getObservationSummary: vi.fn().mockImplementation(() => Promise.resolve({ observation_id: observationId, created_at: "2026-12-09T10:01:02Z", identity: workload.identity, interval_start: "2026-12-09T10:00:01Z", interval_end: "2026-12-09T10:01:02Z", quality_status: "complete", issue_count: 0, normalized_series_count: 12, sample_count: 96 })),
    analyze: vi.fn().mockImplementation((sourceObservationId, id) => { analysisId = id; return Promise.resolve({ analysis_id: id, observation_id: sourceObservationId, created_at: "2026-12-09T10:01:03Z", sufficiency: "partial", statistics: [{ statistic_id: "cpu-ratio", name: "cpu_throttle_period_ratio", value: 0.42, unit: "ratio", aggregation_scope: "pod-a/application" }], conditions: [{ condition_id: "cpu-pressure", condition_type: "cpu_throttling", severity: "warning", message: "Measured throttling exceeded policy threshold.", observed_value: 0.42, threshold: 0.2, evidence_ids: ["evidence-cfs"] }], evidence: [{ evidence_id: "evidence-cfs", source: "normalized_series", signal_name: "cpu_cfs_throttled_periods_total", resource_field: null, labels: { pod: "pod-a" }, interval_start: metricTimes[0], interval_end: metricTimes[2], sample_count: 3, description: "Recorded cFS throttled periods" }], recommendations: [{ recommendation_id: "cpu-limit", resource: "cpu_limit", current_value: "100m", recommended_value: "150m", rationale: "bounded headroom", requires_approval: true }], risks_and_uncertainties: ["missing_metric_family: kri_http_requests_total: query returned no series", "missing_metric_family: kri_http_requests_total: query returned no series"] }); }),
    retrieveEvidence: vi.fn().mockImplementation(() => Promise.resolve(hits ? { ...evidence, analysis_id: analysisId, observation_id: observationId } : { ...evidence, analysis_id: analysisId, observation_id: observationId, bundles: [] })),
    createLLMInput: vi.fn().mockImplementation((_analysis, _evidence, id) => { packageId = id; return Promise.resolve({ package_id: id, analysis_id: analysisId, observation_id: observationId, created_at: "2026-12-09T10:01:04Z", sufficiency: "partial", retrieval_status: "retrieved", analysis_digest_sha256: digest("d"), operational_evidence_digest_sha256: digest("e"), statistics: [], conditions: [], recommendations: [], risks_and_uncertainties: [], retrieval_queries: [], retrieval_hits: [], evidence_excerpts: [{}] }); }),
    getLLMInputSummary: vi.fn().mockImplementation(() => Promise.resolve({ package_id: packageId, created_at: "2026-12-09T10:01:04Z", analysis_id: analysisId, observation_id: observationId, sufficiency: "partial", retrieval_status: "retrieved", statistic_count: 1, condition_count: 1, recommendation_count: 1, uncertainty_count: 1, query_count: 1, hit_reference_count: 1, excerpt_count: 1, package_sha256: digest("f") })),
    submitOperation: vi.fn().mockImplementation((_type, operationId, input) => { runId = input.run_id as string; return Promise.resolve({ ...operation, operation_id: operationId, idempotency_key: operationId, result: { ...operation.result!, artifact_id: runId } }); }),
    getOperation: vi.fn(),
    getInferenceRun: vi.fn().mockImplementation(() => Promise.resolve({ run_id: runId, status: accepted ? "accepted" : "rejected", requested_at: "2026-12-09T10:01:05Z", started_at: "2026-12-09T10:01:05Z", ended_at: "2026-12-09T10:02:00Z", package_id: packageId, package_sha256: digest("f"), rag_mode: "on", ollama_url: "http://127.0.0.1:11434", model_name: "qwen3:4b", model_digest: digest("1"), prompt_sha256: digest("2"), raw_response_sha256: digest("3"), prompt_eval_count: 100, eval_count: 80, total_duration_ns: 1, candidate: { run_id: runId, package_id: packageId, package_sha256: digest("f"), rag_mode: "on", summary: "Measured CPU behavior.", workload_explanation: "Measured CPU throttling exceeded the deterministic policy threshold while request telemetry remained unavailable.", workload_citations: [{ source: "knowledge_chunk", source_id: "cpu-chunk-1" }], problems: [{ condition_id: "cpu-pressure", explanation: "CFS quota enforcement is a possible explanation for the measured throttling.", numerical_claims: [], citations: [{ source: "knowledge_chunk", source_id: "cpu-chunk-1" }] }], recommendations: [{ recommendation_id: "cpu-limit", explanation: "Bounded CPU headroom may reduce quota enforcement.", resource: "cpu_limit", current_value: "100m", recommended_value: "150m", citations: [] }], uncertainties: [{ uncertainty_id: "uncertainty-1", source_text: "missing_metric_family: kri_http_requests_total: query returned no series", explanation: "Request telemetry is unavailable for correlation." }], approval_required: true }, validation: { validator_version: "1.0", run_id: runId, package_id: packageId, package_sha256: digest("f"), candidate_sha256: digest("4"), validated_at: "2026-12-09T10:02:00Z", passed: accepted, issues: accepted ? [] : [{ code: "bad_citation", location: "workload_explanation", message: "Unsupported citation" }] }, accepted_output: accepted ? { candidate_sha256: digest("4"), validation_sha256: digest("5") } : null, failure: null } as InferenceRunArtifact)),
  } as unknown as PipelineApi;
}

function approveAndRun() {
  fireEvent.click(screen.getByRole("button", { name: "Execute Experiment" }));
}

describe("Kubernetes LLM Experiment Playground", () => {
  it("opens the cited chart and exact Qdrant excerpt from the validated root cause", async () => {
    render(<App client={clientFixture()} pollIntervalMs={0} scrapeWaitMs={0} />);
    approveAndRun();
    const explanation = await screen.findByText("CFS quota enforcement is a possible explanation for the measured throttling.");
    const rootCause = explanation.closest("section")!;
    const chart = rootCause.querySelector('a[href="#chart-throttle"]');
    expect(chart).toBeInTheDocument();
    fireEvent.click(chart!);
    expect(document.getElementById("chart-throttle")).toHaveFocus();
    const citation = rootCause.querySelector('a[href="#chunk-cpu-chunk-1"]');
    expect(citation).toBeInTheDocument();
    fireEvent.click(citation!);
    const chunk = document.getElementById("chunk-cpu-chunk-1");
    expect(chunk).toHaveFocus();
    expect(chunk?.querySelector("details")).toHaveAttribute("open");
    expect(screen.getByText("CPU Guide")).toBeInTheDocument();
    expect(screen.getByText(/score 0\.6180432516666666/)).toBeInTheDocument();
  });

  it("loads the recommendations into editable Custom settings without approval or a workload update", async () => {
    const client = clientFixture();
    const confirm = vi.spyOn(window, "confirm");
    render(<App client={client} pollIntervalMs={0} scrapeWaitMs={0} />);
    approveAndRun();
    const apply = screen.getByRole("button", { name: "Apply Recommendations" });
    await waitFor(() => expect(apply).toBeEnabled());
    fireEvent.click(apply);
    expect(screen.getByLabelText("CPU Limit")).toHaveValue(150);
    expect(screen.getByRole("radio", { name: "Custom resources" })).toBeChecked();
    expect(client.deployWorkload).toHaveBeenCalledTimes(1);
    expect(confirm).not.toHaveBeenCalled();
    fireEvent.change(screen.getByLabelText("CPU Limit"), { target: { value: "175" } });
    expect(screen.getByLabelText("CPU Limit")).toHaveValue(175);
  });

  it("shows only validated model explanations matched to deterministic conditions", () => {
    const analysis = {
      analysis_id: "analysis-multi", observation_id: "observation", created_at: "2026-12-09T10:01:03Z", sufficiency: "partial", statistics: [],
      conditions: [
        { condition_id: "cpu-condition", condition_type: "cpu_throttling", severity: "critical", message: "CPU throttling crossed policy.", observed_value: 0.5, threshold: 0.2 },
        { condition_id: "memory-condition", condition_type: "memory_pressure", severity: "warning", message: "Memory working set crossed policy.", observed_value: 0.9, threshold: 0.85 },
      ],
      recommendations: [{ recommendation_id: "memory-limit", resource: "memory_limit", current_value: "128Mi", recommended_value: "192Mi", rationale: "bounded memory headroom", requires_approval: true }],
      risks_and_uncertainties: ["missing_metric_family: kri_http_requests_total: query returned no series"],
    } as AnalysisReport;
    const artifact = {
      status: "accepted", validation: { passed: true },
      candidate: {
        problems: [
          { condition_id: "cpu-condition", explanation: "CPU quota enforcement may explain the measured throttling." },
          { condition_id: "memory-condition", explanation: "Working-set growth may explain the memory condition." },
        ],
        recommendations: [{ recommendation_id: "memory-limit", explanation: "Bounded headroom may reduce memory pressure.", resource: "memory_limit", current_value: "1Gi", recommended_value: "2Gi" }],
        uncertainties: [{ uncertainty_id: "u1", source_text: analysis.risks_and_uncertainties[0], explanation: "Request telemetry is unavailable for correlation." }],
      },
    } as unknown as InferenceRunArtifact;
    render(<LLMAnswer analysis={analysis} artifact={artifact} />);

    expect(screen.getByText("cpu throttling", { selector: ".scenario-tag" })).toBeInTheDocument();
    expect(screen.getByText("memory pressure", { selector: ".scenario-tag" })).toBeInTheDocument();
    expect(screen.getByText("CPU quota enforcement may explain the measured throttling.")).toBeInTheDocument();
    expect(screen.getByText("Working-set growth may explain the memory condition.")).toBeInTheDocument();
    expect(screen.queryByText("128Mi")).not.toBeInTheDocument();
    expect(screen.queryByText("192Mi")).not.toBeInTheDocument();
    expect(screen.queryByText("1Gi")).not.toBeInTheDocument();
    expect(screen.queryByText("2Gi")).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Recommendation" })).not.toBeInTheDocument();
    expect(screen.queryByText(/Possible explanation grounded/)).not.toBeInTheDocument();
  });

  it("does not fabricate a scenario or root cause for a finding-free analysis", () => {
    const analysis = {
      analysis_id: "analysis-empty", observation_id: "observation", created_at: "2026-12-09T10:01:03Z", sufficiency: "sufficient", statistics: [], conditions: [], recommendations: [], risks_and_uncertainties: [],
    } as unknown as AnalysisReport;
    const artifact = {
      status: "accepted", validation: { passed: true }, candidate: { workload_explanation: "The recorded workload window had no deterministic threshold finding.", problems: [], recommendations: [], uncertainties: [] },
    } as unknown as InferenceRunArtifact;
    render(<LLMAnswer analysis={analysis} artifact={artifact} />);

    expect(screen.getByText("The recorded workload window had no deterministic threshold finding.")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Root Cause" })).not.toBeInTheDocument();
    expect(document.querySelector(".scenario-tag")).toBeNull();
  });

  it("shows an unavailable state when accepted output has no condition-bound explanation", () => {
    const analysis = {
      analysis_id: "analysis-no-cause", observation_id: "observation", created_at: "2026-12-09T10:01:03Z", sufficiency: "partial", statistics: [],
      conditions: [{ condition_id: "cpu-condition", condition_type: "cpu_throttling_high", severity: "warning", message: "CPU throttling is high", observed_value: 0.4, threshold: 0.2 }],
      recommendations: [], risks_and_uncertainties: [],
    } as AnalysisReport;
    const artifact = { status: "accepted", validation: { passed: true }, candidate: { workload_explanation: "Measured workload explanation.", problems: [], recommendations: [], uncertainties: [] } } as unknown as InferenceRunArtifact;

    render(<LLMAnswer analysis={analysis} artifact={artifact} />);

    expect(screen.getByText("cpu throttling high", { selector: ".scenario-tag" })).toBeInTheDocument();
    expect(screen.getByText("Validated model explanation unavailable.")).toBeInTheDocument();
  });

  it("keeps deterministic scenarios and recommendations visible after inference timeout", () => {
    const analysis = {
      analysis_id: "analysis-timeout", observation_id: "observation", created_at: "2026-12-10T07:51:00Z", sufficiency: "partial", statistics: [],
      conditions: [{ condition_id: "cpu-limit", condition_type: "cpu_limit_saturation", severity: "critical", message: "Peak CPU usage is near the configured limit.", observed_value: 1.03, threshold: 0.9 }],
      recommendations: [{ recommendation_id: "increase-cpu-limit", resource: "cpu_limit", current_value: "100m", recommended_value: "170m", rationale: "Increase is based on measured CPU limit saturation with bounded headroom.", requires_approval: true }],
      risks_and_uncertainties: [],
    } as AnalysisReport;
    const artifact = { status: "failed", candidate: null, validation: null, failure: { code: "ollama_unavailable", message: "timed out" } } as unknown as InferenceRunArtifact;

    render(<LLMAnswer analysis={analysis} artifact={artifact} />);

    expect(screen.getByText("No validated answer is available.")).toBeInTheDocument();
    expect(screen.getByText("timed out")).toBeInTheDocument();
    expect(screen.getByText("cpu limit saturation", { selector: ".scenario-tag" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Recommendation" })).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "170m" })).toBeInTheDocument();
    expect(screen.getByText("Increase is based on measured CPU limit saturation with bounded headroom.")).toBeInTheDocument();
    expect(screen.getByText("Validated model explanation unavailable.")).toBeInTheDocument();
  });

  it("keeps resource and load presets independent with one execution action", () => {
    render(<App client={clientFixture()} pollIntervalMs={0} scrapeWaitMs={0} />);
    fireEvent.click(screen.getByRole("radio", { name: "High resources" }));
    fireEvent.click(screen.getByRole("radio", { name: "Low load" }));
    expect(screen.getAllByText("500m").length).toBeGreaterThan(0);
    expect(screen.getAllByText("2 req/s").length).toBeGreaterThan(0);
    const execute = screen.getByRole("button", { name: "Execute Experiment" });
    expect(execute).toBeEnabled();
    expect(screen.queryByRole("heading", { name: "Review & Confirm" })).not.toBeInTheDocument();
    const loadHeading = screen.getByRole("heading", { name: "Load Experiment" });
    expect(loadHeading.compareDocumentPosition(execute) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("renders configuration, answer and graphs with a dedicated pipeline rail", () => {
    const { container } = render(<App client={clientFixture()} pollIntervalMs={0} scrapeWaitMs={0} />);

    expect(screen.getByText("Configure Kubernetes resources, run controlled load tests, and analyze results with Qwen3.")).toBeInTheDocument();
    const dashboard = container.querySelector(".dashboard-grid");
    const workspace = container.querySelector(".workspace");
    expect(dashboard).toContainElement(workspace as HTMLElement);
    expect(dashboard).toContainElement(screen.getByRole("complementary", { name: "Pipeline" }));
    expect([...workspace!.children].map((panel) => panel.getAttribute("aria-labelledby"))).toEqual([
      "experiments-heading", "answer-heading", "graphs-heading",
    ]);
    const resourcesPanel = screen.getByRole("heading", { name: "Application Resources" }).closest("section");
    const loadPanel = screen.getByRole("heading", { name: "Load Experiment" }).closest("section");
    expect(resourcesPanel).toHaveClass("selector-panel");
    expect(loadPanel).toHaveClass("selector-panel");
    expect(container.querySelector("details.selector-panel")).not.toBeInTheDocument();
    expect(resourcesPanel?.querySelectorAll(".selector-option")).toHaveLength(4);
    expect(loadPanel?.querySelectorAll(".selector-option")).toHaveLength(4);
    expect(resourcesPanel?.querySelectorAll(".parameter-panel")).toHaveLength(1);
    expect(loadPanel?.querySelectorAll(".parameter-panel")).toHaveLength(1);
    expect(workspace?.querySelector(".run-summary")).toHaveTextContent("450 scheduled");
    const timeline = container.querySelector(".pipeline-timeline");
    expect(timeline?.querySelectorAll(".timeline-stage")).toHaveLength(10);
    expect([...timeline!.querySelectorAll(".timeline-label")].map((node) => node.textContent)).toEqual([
      "Check dependencies", "Apply approved resources", "Verify rollout", "Run bounded load", "Collect fresh observation",
      "Analyze metrics", "Retrieve Qdrant evidence", "Build validated LLM input", "Generate with Qwen3", "Validate fresh output",
    ]);
    expect(screen.getByText("Traffic mode")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Pipeline" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Graphs" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Evidence & Sources" })).toBeInTheDocument();
    expect(screen.queryByText("Run identity and immutable artifact")).not.toBeInTheDocument();
    expect(screen.queryByText("Any resource change still requires explicit approval.")).not.toBeInTheDocument();
  });

  it("maps actual counter and gauge samples into Pod charts with requested and observed thresholds", () => {
    const httpSeries = [
      { signal_name: "http_requests_total", source_metric_name: "kri_http_requests_total", metric_kind: "counter" as const, unit: "requests", aggregation_scope: "route", labels: { pod: "pod-a", route: "/work" }, samples: metricTimes.map((timestamp, index) => ({ timestamp, value: [0, 10, 30][index] })) },
      { signal_name: "http_request_duration_seconds_sum", source_metric_name: "kri_http_request_duration_seconds_sum", metric_kind: "histogram_sum" as const, unit: "seconds", aggregation_scope: "route", labels: { pod: "pod-a", route: "/work" }, samples: metricTimes.map((timestamp, index) => ({ timestamp, value: [0, 1, 3][index] })) },
      { signal_name: "http_request_duration_seconds_count", source_metric_name: "kri_http_request_duration_seconds_count", metric_kind: "histogram_count" as const, unit: "observations", aggregation_scope: "route", labels: { pod: "pod-a", route: "/work" }, samples: metricTimes.map((timestamp, index) => ({ timestamp, value: [0, 10, 30][index] })) },
    ];
    const charts = buildChartModels({ ...observation, normalized_series: [...normalizedSeries, ...httpSeries] } as unknown as ObservationSnapshot, resources);
    const cpu = charts.find((chart) => chart.id === "cpu")!;
    const throttle = charts.find((chart) => chart.id === "throttle")!;
    const memory = charts.find((chart) => chart.id === "memory")!;

    expect(cpu.lines.find((line) => line.label === "pod-a")?.points).toEqual([
      { timestamp: metricTimes[1], value: 50 }, { timestamp: metricTimes[2], value: 100 },
    ]);
    expect(cpu.lines.map((line) => line.label)).toEqual(expect.arrayContaining(["Requested request (50m)", "Requested limit (100m)", "Observed request (50m)", "Observed limit (100m)"]));
    expect(throttle.lines[0].points).toEqual([{ timestamp: metricTimes[1], value: 25 }, { timestamp: metricTimes[2], value: 20 }]);
    expect(memory.lines[0].points.map((point) => point.value)).toEqual([64, 72, 80]);
    expect(charts.find((chart) => chart.id === "requests")?.lines[0].points.map((point) => point.value)).toEqual([1, 2]);
    expect(charts.find((chart) => chart.id === "latency")?.lines[0].points.map((point) => point.value)).toEqual([100, 100]);
  });

  it("renders concise unavailable states for genuinely missing HTTP metrics", () => {
    render(<MetricsCharts observation={observation as unknown as ObservationSnapshot} requested={resources} />);

    expect(screen.getByRole("img", { name: "CPU usage time series" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "CPU throttling time series" })).toBeInTheDocument();
    expect(screen.getByText("Unavailable: kri_http_requests_total: query returned no series")).toBeInTheDocument();
    expect(screen.getByText("Unavailable: kri_http_request_duration_seconds_sum: query returned no series")).toBeInTheDocument();
    expect(screen.queryByText(/0 requests\/sec/)).not.toBeInTheDocument();
  });

  it("shows only available load progress before replacing it with measured counts", async () => {
    const client = clientFixture();
    let finishLoad!: (record: ExperimentRecord) => void;
    const pendingLoad = new Promise<ExperimentRecord>((resolve) => { finishLoad = resolve; });
    vi.mocked(client.getLoad).mockReturnValueOnce(pendingLoad);
    const { container } = render(<App client={client} pollIntervalMs={0} scrapeWaitMs={0} />);

    approveAndRun();
    expect(await screen.findByText("Actual counts pending · running")).toBeInTheDocument();
    expect(container.querySelector(".run-summary")).not.toHaveTextContent("0 completed");
    await act(async () => { finishLoad(succeededExperiment); });
    expect(await screen.findByText("CFS quota enforcement is a possible explanation for the measured throttling.")).toBeInTheDocument();
    expect(container.querySelector(".run-summary")).toHaveTextContent("450 completed");
    expect(container.querySelector(".run-summary")).toHaveTextContent("449 succeeded");
  });

  it("initializes Custom from the immediately preceding independent preset and preserves edits in Custom", () => {
    render(<App client={clientFixture()} pollIntervalMs={0} scrapeWaitMs={0} />);

    fireEvent.click(screen.getByRole("radio", { name: "Medium resources" }));
    fireEvent.click(screen.getByRole("radio", { name: "Custom resources" }));
    const cpuRequest = screen.getByLabelText("CPU Request");
    expect(cpuRequest).toHaveValue(100);
    fireEvent.change(cpuRequest, { target: { value: "125" } });
    fireEvent.change(screen.getByLabelText("CPU Limit"), { target: { value: "300" } });
    expect(screen.getByLabelText("CPU Request")).toHaveValue(125);
    fireEvent.click(screen.getByRole("radio", { name: "Low resources" }));
    fireEvent.click(screen.getByRole("radio", { name: "Custom resources" }));
    expect(screen.getByLabelText("CPU Request")).toHaveValue(50);
    expect(screen.getByLabelText("CPU Limit")).toHaveValue(100);

    fireEvent.click(screen.getByRole("radio", { name: "High load" }));
    fireEvent.click(screen.getByRole("radio", { name: "Custom load" }));
    expect(screen.getByLabelText("Duration")).toHaveValue(60);
    fireEvent.change(screen.getByLabelText("Duration"), { target: { value: "75" } });
    fireEvent.change(screen.getByLabelText("Concurrency"), { target: { value: "5" } });
    expect(screen.getByLabelText("Duration")).toHaveValue(75);
    fireEvent.click(screen.getByRole("radio", { name: "Low load" }));
    fireEvent.click(screen.getByRole("radio", { name: "Custom load" }));
    expect(screen.getByLabelText("Duration")).toHaveValue(30);
    expect(screen.getByLabelText("Request Rate")).toHaveValue(2);
  });

  it("shows contract-bound Custom errors and prevents invalid submission", () => {
    const client = clientFixture();
    render(<App client={client} pollIntervalMs={0} scrapeWaitMs={0} />);
    fireEvent.click(screen.getByRole("radio", { name: "Custom resources" }));
    fireEvent.change(screen.getByLabelText("CPU Request"), { target: { value: "200" } });
    fireEvent.change(screen.getByLabelText("CPU Limit"), { target: { value: "100" } });
    fireEvent.change(screen.getByLabelText("Replicas"), { target: { value: "21" } });
    fireEvent.click(screen.getByRole("radio", { name: "Custom load" }));
    fireEvent.change(screen.getByLabelText("Request Rate"), { target: { value: "1001" } });

    expect(screen.getByText("Request cannot exceed limit.")).toBeInTheDocument();
    expect(screen.getByText("Enter a whole number from 1 to 20.")).toBeInTheDocument();
    expect(screen.getByText("Enter a value above 0 and at most 1000.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Execute Experiment" })).toBeDisabled();
    expect(client.deployWorkload).not.toHaveBeenCalled();
  });

  it("passes exact valid Custom configurations through the real workflow and renders results", async () => {
    const client = clientFixture();
    const { container } = render(<App client={client} pollIntervalMs={0} scrapeWaitMs={0} />);
    fireEvent.click(screen.getByRole("radio", { name: "Custom resources" }));
    fireEvent.change(screen.getByLabelText("CPU Request"), { target: { value: "75" } });
    fireEvent.change(screen.getByLabelText("CPU Limit"), { target: { value: "150" } });
    fireEvent.change(screen.getByLabelText("Memory Request"), { target: { value: "96" } });
    fireEvent.change(screen.getByLabelText("Memory Limit"), { target: { value: "192" } });
    fireEvent.change(screen.getByLabelText("Replicas"), { target: { value: "3" } });
    fireEvent.click(screen.getByRole("radio", { name: "Custom load" }));
    fireEvent.change(screen.getByLabelText("Request Rate"), { target: { value: "7.5" } });
    fireEvent.change(screen.getByLabelText("Concurrency"), { target: { value: "3" } });
    fireEvent.change(screen.getByLabelText("Duration"), { target: { value: "20" } });

    expect(container.querySelector(".run-summary")).toHaveTextContent("150 scheduled");
    approveAndRun();
    expect(await screen.findByText("CFS quota enforcement is a possible explanation for the measured throttling.")).toBeInTheDocument();
    const customResources = { schema_version: "1.0", cpu_request: "75m", cpu_limit: "150m", memory_request: "96Mi", memory_limit: "192Mi", replicas: 3 };
    const customLoad = { schema_version: "1.0", workload_mode: "cpu", request_rate: 7.5, concurrency: 3, duration_seconds: 20 };
    expect(client.deployWorkload).toHaveBeenCalledWith(customResources, "approved");
    expect(client.startLoad).toHaveBeenCalledWith(customResources, customLoad, "approved", expect.stringMatching(/^ui-exp-/));
    expect(container.querySelector(".run-summary")).toHaveTextContent("450 completed");
  });

  it("merges every deterministic recommendation while preserving unchanged resources", () => {
    const recommendations = [
      { recommendation_id: "cpu", resource: "cpu_limit", current_value: "100m", recommended_value: "150m", rationale: "bounded", requires_approval: true },
      { recommendation_id: "memory", resource: "memory_limit", current_value: "128Mi", recommended_value: "192Mi", rationale: "bounded", requires_approval: true },
    ] as ResourceRecommendation[];

    expect(mergeRecommendations(resources, recommendations)).toEqual({
      configuration: { ...resources, cpu_limit: "150m", memory_limit: "192Mi" },
      changes: recommendations,
      error: null,
    });
    expect(mergeRecommendations(resources, [{ ...recommendations[0], current_value: "250m" }])).toMatchObject({ configuration: null, error: expect.stringContaining("incompatible") });
  });

  it("confirms and applies deterministic recommendations, verifies rollout, and synchronizes Custom", async () => {
    const client = clientFixture(); const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
    render(<App client={client} pollIntervalMs={0} scrapeWaitMs={0} />); approveAndRun();
    expect(await screen.findByText("CFS quota enforcement is a possible explanation for the measured throttling.")).toBeInTheDocument();

    let finishMutation!: () => void;
    const pendingMutation = new Promise<void>((resolve) => { finishMutation = resolve; });
    vi.mocked(client.getWorkload)
      .mockResolvedValueOnce(workload)
      .mockResolvedValueOnce({ ...workload, container_resources: [{ ...workload.container_resources[0], cpu_limit: "150m" }] });
    vi.mocked(client.deployWorkload).mockReturnValueOnce(pendingMutation);

    fireEvent.click(screen.getByRole("button", { name: "Apply Configuration" }));
    expect(await screen.findByRole("button", { name: "Applying resources…" })).toBeDisabled();
    expect(screen.getByText("Submitting the explicitly approved Kubernetes resource update.")).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Low resources" })).toBeChecked();
    await act(async () => { finishMutation(); });
    expect(await screen.findByText("Configuration applied and rollout verified.")).toBeInTheDocument();
    expect(confirm).toHaveBeenCalledWith(expect.stringContaining("cpu limit: 100m → 150m"));
    expect(client.deployWorkload).toHaveBeenLastCalledWith({ ...resources, cpu_limit: "150m" }, "approved");
    expect(screen.getByRole("radio", { name: "Custom resources" })).toBeChecked();
    expect(screen.getByLabelText("CPU Limit")).toHaveValue(150);
    expect(screen.getByRole("button", { name: "Configuration Applied" })).toBeDisabled();
    confirm.mockRestore();
  });

  it("does not mutate when recommendation confirmation is declined", async () => {
    const client = clientFixture(); const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    render(<App client={client} pollIntervalMs={0} scrapeWaitMs={0} />); approveAndRun();
    await waitFor(() => expect(screen.getByRole("button", { name: "Apply Configuration" })).toBeEnabled());
    fireEvent.click(screen.getByRole("button", { name: "Apply Configuration" }));

    expect(confirm).toHaveBeenCalledTimes(1);
    expect(client.deployWorkload).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("radio", { name: "Low resources" })).toBeChecked();
    confirm.mockRestore();
  });

  it("rejects stale recommendation identity without mutation or UI synchronization", async () => {
    const client = clientFixture(); const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
    render(<App client={client} pollIntervalMs={0} scrapeWaitMs={0} />); approveAndRun();
    await waitFor(() => expect(screen.getByRole("button", { name: "Apply Configuration" })).toBeEnabled());
    vi.mocked(client.getWorkload).mockResolvedValueOnce({ ...workload, identity: { ...workload.identity, deployment_uid: "replacement-deployment" } });
    fireEvent.click(screen.getByRole("button", { name: "Apply Configuration" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("workload identity changed after analysis");
    expect(client.deployWorkload).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("radio", { name: "Low resources" })).toBeChecked();
    confirm.mockRestore();
  });

  it("preserves UI state and reports a recommendation rollout failure", async () => {
    const client = clientFixture(); const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
    render(<App client={client} pollIntervalMs={0} scrapeWaitMs={0} />); approveAndRun();
    await waitFor(() => expect(screen.getByRole("button", { name: "Apply Configuration" })).toBeEnabled());
    vi.mocked(client.deployWorkload).mockRejectedValueOnce(new Error("recommended rollout failed"));
    fireEvent.click(screen.getByRole("button", { name: "Apply Configuration" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("recommended rollout failed");
    expect(screen.getByRole("radio", { name: "Low resources" })).toBeChecked();
    expect(screen.queryByText("Configuration applied and rollout verified.")).not.toBeInTheDocument();
    confirm.mockRestore();
  });

  it("runs the approved experiment and renders actual metrics, validated prose, and complete RAG identity", async () => {
    const client = clientFixture(); render(<App client={client} pollIntervalMs={0} scrapeWaitMs={0} />); approveAndRun();
    expect(await screen.findByText("CFS quota enforcement is a possible explanation for the measured throttling.")).toBeInTheDocument();
    expect(screen.getByText("VALIDATED", { selector: ".validation" })).toBeInTheDocument();
    expect(screen.getByText("cpu throttling", { selector: ".scenario-tag" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Recommendation" })).toBeInTheDocument();
    expect(screen.getByText("Bounded CPU headroom may reduce quota enforcement.")).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "150m" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Analysis Results" })).not.toBeInTheDocument();
    expect(screen.getByText(/score 0\.6180432516666666/)).toBeInTheDocument();
    expect(screen.getByText("cpu-chunk-1")).toBeInTheDocument();
    expect(screen.queryByText(/Query: How to interpret measured CPU throttling/)).not.toBeInTheDocument();
    expect(document.querySelector(".run-summary")).toHaveTextContent("450 completed");
    expect([...document.querySelectorAll(".timeline-status")].map((node) => node.textContent)).toEqual(Array(10).fill("complete"));
    expect(client.deployWorkload).toHaveBeenCalledWith(resources, "approved");
    expect(client.startLoad).toHaveBeenCalledWith(resources, load, "approved", expect.stringMatching(/^ui-exp-/));
    expect(client.createObservation).toHaveBeenCalledWith(expect.objectContaining({ interval_start: "2026-12-09T10:00:01Z", step_seconds: 15 }), expect.stringMatching(/^experiment-observation-/));
  });

  it("fails closed before mutation when dependencies are unavailable", async () => {
    const client = clientFixture({ ready: false }); render(<App client={client} pollIntervalMs={0} scrapeWaitMs={0} />); approveAndRun();
    expect(await screen.findByRole("alert")).toHaveTextContent("qdrant: offline");
    expect(document.querySelector(".timeline-stage:first-child")).toHaveClass("failed");
    expect(document.querySelectorAll(".timeline-stage.waiting")).toHaveLength(9);
    expect(client.deployWorkload).not.toHaveBeenCalled();
  });

  it("rejects a Pod restart increase before deterministic analysis", async () => {
    const client = clientFixture({ restartIncrease: true }); render(<App client={client} pollIntervalMs={0} scrapeWaitMs={0} />); approveAndRun();
    expect(await screen.findByRole("alert")).toHaveTextContent("restart count changed");
    expect(client.analyze).not.toHaveBeenCalled();
  });

  it("does not stop a Job that Kubernetes already proved succeeded", async () => {
    const client = clientFixture({ missingTerminalSummary: true }); render(<App client={client} pollIntervalMs={0} scrapeWaitMs={0} />); approveAndRun();
    expect(await screen.findByRole("alert")).toHaveTextContent("succeeded Job has no load execution summary");
    expect(client.stopLoad).not.toHaveBeenCalled();
  });

  it("does not invoke Qwen3 without verified Qdrant evidence", async () => {
    const client = clientFixture({ hits: false }); render(<App client={client} pollIntervalMs={0} scrapeWaitMs={0} />); approveAndRun();
    expect(await screen.findByRole("alert")).toHaveTextContent("no verified Qdrant evidence");
    expect(client.submitOperation).not.toHaveBeenCalled();
  });

  it("keeps rejected generation out of the LLM answer", async () => {
    const client = clientFixture({ accepted: false }); render(<App client={client} pollIntervalMs={0} scrapeWaitMs={0} />); approveAndRun();
    expect(await screen.findByText("No validated answer is available.")).toBeInTheDocument();
    expect(screen.getByText("REJECTED", { selector: ".validation" })).toBeInTheDocument();
    expect(screen.queryByText("CFS quota enforcement is a possible explanation for the measured throttling.")).not.toBeInTheDocument();
    expect(screen.getByText("cpu throttling", { selector: ".scenario-tag" })).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "150m" })).toBeInTheDocument();
  });
});

describe("saved results", () => {
  function historyFixture() {
    const entry = (type: string, id: string): ArtifactEntry => ({
      artifact_key: `results:${id}.json`, root_id: "results", relative_path: `${id}.json`,
      artifact_type: type, artifact_id: id, schema_version: "1.0", created_at: metricTimes[0],
      status: "accepted", validation_status: "valid", content_sha256: digest("a"),
      payload_sha256: digest("b"), source_sha256: digest("c"), validation_error: null,
    });
    const inference = entry("inference", "saved-run");
    const input = entry("llm_input", "saved-input");
    const report = entry("analysis", "analysis");
    const retrieval = entry("operational_evidence", "evidence:analysis");
    const snapshot = entry("observation", "observation");
    const edge = (child: ArtifactEntry, parent: ArtifactEntry, relationship: string, semantic = false): LineageGraph["edges"][number] => ({
      child_key: child.artifact_key, parent_key: parent.artifact_key, relationship, validation_status: "valid",
      digest_kind: semantic ? "source" : "payload", expected_sha256: digest(semantic ? "c" : "b"),
    });
    const graph: LineageGraph = {
      catalog_id: "test-catalog", source_scan_sha256: digest("d"), valid: true, issues: [],
      node_keys: [inference, input, report, retrieval, snapshot].map((item) => item.artifact_key),
      edges: [
        edge(inference, input, "inferred_from"), edge(input, report, "built_from_analysis"),
        edge(input, retrieval, "built_from_evidence"), edge(input, snapshot, "built_from_observation", true),
        edge(report, snapshot, "analyzes", true), edge(retrieval, report, "retrieves_for", true),
      ],
    };
    const documents = new Map<string, { entry: ArtifactEntry; content: unknown }>([
      [inference.artifact_key, { entry: inference, content: { artifact: { run_id: "saved-run", status: "accepted",
        package_id: "saved-input", package_sha256: digest("b"), candidate: { summary: "Saved incident summary.", problems: [], recommendations: [] },
        validation: { passed: true } } } }],
      [input.artifact_key, { entry: input, content: { package_sha256: digest("b"),
        package: { package_id: "saved-input", analysis_id: "analysis", observation_id: "observation" } } }],
      [report.artifact_key, { entry: report, content: { analysis_id: "analysis", observation_id: "observation",
        statistics: [], conditions: [], recommendations: [] } }],
      [retrieval.artifact_key, { entry: retrieval, content: evidence }],
      [snapshot.artifact_key, { entry: snapshot, content: observation }],
    ]);
    const client = clientFixture();
    client.listArtifacts = vi.fn().mockResolvedValue({ entries: [inference], next_cursor: null });
    client.getLineage = vi.fn().mockResolvedValue(graph);
    client.inspectArtifact = vi.fn().mockImplementation(async (key) => documents.get(key));
    return { client, inference, graph };
  }

  it("opens History without submitting mutations and retains the current draft on return", async () => {
    const { client } = historyFixture();
    Object.defineProperty(HTMLDialogElement.prototype, "showModal", {
      configurable: true, value(this: HTMLDialogElement) { this.open = true; },
    });
    render(<App client={client} />);
    fireEvent.click(screen.getByRole("radio", { name: "High resources" }));
    fireEvent.click(screen.getByRole("button", { name: "History" }));
    fireEvent.click(await screen.findByRole("button", { name: "Open result" }));
    expect(await screen.findByText("Saved incident summary.")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "CPU usage time series" })).toBeInTheDocument();
    expect(client.deployWorkload).not.toHaveBeenCalled();
    expect(client.startLoad).not.toHaveBeenCalled();
    expect(client.submitOperation).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Return to workspace" }));
    expect(screen.getByRole("radio", { name: "High resources" })).toBeChecked();
  });

  it("refuses to reopen results with a mismatched source digest", async () => {
    const { client, inference, graph } = historyFixture();
    graph.edges.find((edge) => edge.relationship === "built_from_evidence")!.expected_sha256 = digest("e");
    await expect(reopenResult(client, inference)).rejects.toThrow("A source artifact is unavailable or invalid.");
    expect(client.startLoad).not.toHaveBeenCalled();
  });
});
