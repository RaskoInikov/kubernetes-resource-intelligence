import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { PipelineApi } from "./api";
import { App } from "./App";
import type { BackendOperation, InferenceRunArtifact } from "./types";

const digest = (character: string) => character.repeat(64);
const evidence = {
  schema_version: "1.0", analysis_id: "fresh-analysis", observation_id: "fresh-observation", created_at: "2026-12-08T10:00:00Z",
  bundles: [{ query_id: "query-1", query_kind: "condition", query: "CPU throttling", retrieval: { hits: [{ score: .91, semantic_score: .9, lexical_match_ratio: .8, chunk: { chunk_id: "cpu-1", document_id: "cpu-guide", document_title: "CPU guide", section: "Diagnosis", verification_status: "verified", text: "Check sustained throttling.", sources: [{ title: "Kubernetes", uri: "https://kubernetes.io/docs/" }] } }] } }],
};
const operation = {
  schema_version: "1.0", operation_id: "placeholder", idempotency_key: "placeholder", operation_type: "inference", status: "succeeded", created_at: "2026-12-08T10:00:00Z", started_at: "2026-12-08T10:00:00Z", ended_at: "2026-12-08T10:01:00Z", deadline_at: "2026-12-08T10:10:00Z", timeout_seconds: 600, progress: { completed: 1, total: 1, message: "complete" }, cancel_requested_at: null, request_sha256: digest("a"), recovery_count: 0, revision: 3, result: { artifact_type: "inference", artifact_id: "placeholder", artifact_sha256: digest("b") }, failure: null,
} as BackendOperation;

function clientFixture(options: { ready?: boolean; accepted?: boolean; hits?: boolean } = {}): PipelineApi {
  const ready = options.ready ?? true; const accepted = options.accepted ?? true; const hits = options.hits ?? true;
  let runId = ""; let operationId = "";
  return {
    readiness: vi.fn().mockResolvedValue({ schema_version: "1.0", status: ready ? "ready" : "not_ready", checks: [{ name: "ollama", status: ready ? "ready" : "not_ready", checked_at: "2026-12-08T10:00:00Z", message: ready ? "ready" : "offline" }] }),
    createObservation: vi.fn().mockImplementation((_range, observationId) => Promise.resolve({ observation_id: observationId, created_at: "2026-12-08T10:00:00Z", quality_report: { status: "complete", issues: [] }, normalized_series: [], provenance: { source_digest_sha256: digest("c") } })),
    analyze: vi.fn().mockImplementation((observationId, analysisId) => Promise.resolve({ analysis_id: analysisId, observation_id: observationId, created_at: "2026-12-08T10:00:01Z", sufficiency: "sufficient", statistics: [], conditions: [{ condition_id: "cpu-pressure", condition_type: "cpu", severity: "warning", message: "pressure", observed_value: 1, threshold: .8 }], recommendations: [], risks_and_uncertainties: ["short window"] })),
    retrieveEvidence: vi.fn().mockResolvedValue(hits ? evidence : { ...evidence, bundles: [] }),
    createLLMInput: vi.fn().mockImplementation((_analysis, _evidence, packageId) => Promise.resolve({ package_id: packageId, analysis_id: "fresh-analysis", observation_id: "fresh-observation", created_at: "2026-12-08T10:00:02Z", sufficiency: "sufficient", retrieval_status: "retrieved", analysis_digest_sha256: digest("d"), operational_evidence_digest_sha256: digest("e"), statistics: [], conditions: [], recommendations: [], risks_and_uncertainties: [], retrieval_queries: [], retrieval_hits: [], evidence_excerpts: [{}] })),
    getLLMInputSummary: vi.fn().mockImplementation((packageId) => Promise.resolve({ package_id: packageId, created_at: "2026-12-08T10:00:02Z", analysis_id: "fresh-analysis", observation_id: "fresh-observation", sufficiency: "sufficient", retrieval_status: "retrieved", statistic_count: 1, condition_count: 1, recommendation_count: 0, uncertainty_count: 1, query_count: 1, hit_reference_count: 1, excerpt_count: 1, package_sha256: digest("f") })),
    submitOperation: vi.fn().mockImplementation((_type, submittedOperationId, input) => { operationId = submittedOperationId; runId = input.run_id as string; return Promise.resolve({ ...operation, operation_id: operationId, idempotency_key: operationId, result: { ...operation.result!, artifact_id: runId } }); }),
    getOperation: vi.fn(),
    getInferenceRun: vi.fn().mockImplementation(() => Promise.resolve({ run_id: runId, status: accepted ? "accepted" : "rejected", requested_at: "2026-12-08T10:00:03Z", started_at: "2026-12-08T10:00:03Z", ended_at: "2026-12-08T10:01:00Z", package_id: expect.anything(), package_sha256: digest("f"), rag_mode: "on", ollama_url: "http://127.0.0.1:11434", model_name: "qwen3:4b", model_digest: digest("1"), prompt_sha256: digest("2"), raw_response_sha256: digest("3"), prompt_eval_count: 100, eval_count: 80, total_duration_ns: 1, candidate: { run_id: runId, package_id: "input", package_sha256: digest("f"), rag_mode: "on", summary: "Fresh CPU explanation.", workload_explanation: "CPU pressure was observed with partial monitoring coverage.", workload_citations: [{ source: "knowledge_chunk", source_id: "cpu-1" }], problems: [{ condition_id: "cpu-pressure", explanation: "CPU pressure was observed.", numerical_claims: [], citations: [{ source: "knowledge_chunk", source_id: "cpu-1" }] }], recommendations: [], uncertainties: [], approval_required: true }, validation: { validator_version: "1.0", run_id: runId, package_id: "input", package_sha256: digest("f"), candidate_sha256: digest("4"), validated_at: "2026-12-08T10:01:00Z", passed: accepted, issues: accepted ? [] : [{ code: "bad_citation", location: "summary", message: "Unsupported citation" }] }, accepted_output: accepted ? { candidate_sha256: digest("4"), validation_sha256: digest("5") } : null, failure: null } as unknown as InferenceRunArtifact)),
  } as unknown as PipelineApi;
}

describe("LLM Generation Playground", () => {
  it("runs the fresh pipeline and renders validated output with immutable identities", async () => {
    const client = clientFixture();
    // Bind the artifact to the dynamically generated package ID.
    vi.mocked(client.getInferenceRun).mockImplementation(async (runId) => {
      const packageId = vi.mocked(client.getLLMInputSummary).mock.calls[0][0];
      const base = await clientFixture().getInferenceRun(runId);
      return { ...base, run_id: runId, package_id: packageId, candidate: { ...base.candidate!, run_id: runId, package_id: packageId }, validation: { ...base.validation!, run_id: runId, package_id: packageId } };
    });
    render(<App client={client} pollIntervalMs={0} />);
    fireEvent.click(screen.getByRole("button", { name: "Run Fresh Analysis" }));
    expect(await screen.findByText("CPU pressure was observed with partial monitoring coverage.")).toBeInTheDocument();
    expect(screen.getByText("VALIDATED", { selector: ".validation" })).toBeInTheDocument();
    expect(screen.getByText("CPU guide")).toBeInTheDocument();
    expect(screen.getByText("qwen3:4b")).toBeInTheDocument();
    expect(screen.getByText(/^fresh-operation-/)).toBeInTheDocument();
    expect(client.submitOperation).toHaveBeenCalledWith("inference", expect.stringMatching(/^fresh-operation-/), expect.objectContaining({ rag_mode: "on", run_id: expect.stringMatching(/^fresh-inference-/) }), 600);
  });

  it("fails closed before collection when dependencies are not ready", async () => {
    const client = clientFixture({ ready: false }); render(<App client={client} />);
    fireEvent.click(screen.getByRole("button", { name: "Run Fresh Analysis" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("ollama: offline");
    expect(client.createObservation).not.toHaveBeenCalled();
  });

  it("does not invoke Qwen3 when verified RAG evidence is absent", async () => {
    const client = clientFixture({ hits: false }); render(<App client={client} />);
    fireEvent.click(screen.getByRole("button", { name: "Run Fresh Analysis" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("no verified Qdrant evidence");
    expect(client.submitOperation).not.toHaveBeenCalled();
  });

  it("keeps rejected generation out of the answer window", async () => {
    const client = clientFixture({ accepted: false });
    vi.mocked(client.getInferenceRun).mockImplementation(async (runId) => {
      const packageId = vi.mocked(client.getLLMInputSummary).mock.calls[0][0];
      const base = await clientFixture({ accepted: false }).getInferenceRun(runId);
      return { ...base, run_id: runId, package_id: packageId, candidate: { ...base.candidate!, run_id: runId, package_id: packageId }, validation: { ...base.validation!, run_id: runId, package_id: packageId } };
    });
    render(<App client={client} pollIntervalMs={0} />); fireEvent.click(screen.getByRole("button", { name: "Run Fresh Analysis" }));
    expect(await screen.findByText("No validated answer is available.")).toBeInTheDocument();
    expect(screen.getByText("REJECTED", { selector: ".validation" })).toBeInTheDocument();
    expect(screen.queryByText("Fresh CPU explanation.")).not.toBeInTheDocument();
  });

  it("shows one finding-free result and concise coverage notes", async () => {
    const client = clientFixture();
    vi.mocked(client.getInferenceRun).mockImplementation(async (runId) => {
      const packageId = vi.mocked(client.getLLMInputSummary).mock.calls[0][0];
      const base = await clientFixture().getInferenceRun(runId);
      return {
        ...base,
        run_id: runId,
        package_id: packageId,
        candidate: {
          ...base.candidate!, run_id: runId, package_id: packageId, problems: [], recommendations: [],
          uncertainties: [
            { uncertainty_id: "uncertainty-1", explanation: "The result is limited to the recorded window.", source_text: "Analysis is limited to the recorded interval start through end." },
            { uncertainty_id: "uncertainty-2", explanation: "CPU sampling limits peak precision.", source_text: "CPU counter samples contain repeated range evaluations for pod-a/application." },
            { uncertainty_id: "uncertainty-3", explanation: "CPU sampling limits peak precision.", source_text: "CPU counter samples contain repeated range evaluations for pod-b/application." },
            { uncertainty_id: "uncertainty-4", explanation: "Request latency is unavailable.", source_text: "missing_metric_family: kri_http_request_duration_seconds_bucket: query returned no series" },
            { uncertainty_id: "uncertainty-5", explanation: "Request counts are unavailable.", source_text: "missing_metric_family: kri_http_requests_total: query returned no series" },
          ],
        },
        validation: { ...base.validation!, run_id: runId, package_id: packageId },
      };
    });
    render(<App client={client} pollIntervalMs={0} />);
    fireEvent.click(screen.getByRole("button", { name: "Run Fresh Analysis" }));
    expect(await screen.findByText("CPU pressure was observed with partial monitoring coverage.")).toBeInTheDocument();
    expect(screen.getByText("Data coverage")).toBeInTheDocument();
    expect(screen.getByText(/Application request metrics were unavailable/)).toBeInTheDocument();
    expect(screen.queryByText(/affected pod scopes/)).not.toBeInTheDocument();
    expect(screen.queryByText(/missing metric families/)).not.toBeInTheDocument();
    expect(screen.queryAllByText("CPU sampling limits peak precision.")).toHaveLength(0);
  });
});
