import { useState } from "react";
import { ApiError, api, type PipelineApi } from "./api";
import type { AnalysisReport, BackendOperation, InferenceRunArtifact, LLMInputSummary, OperationalEvidencePackage } from "./types";

const TERMINAL = new Set(["succeeded", "failed", "cancelled", "timed_out"]);
type StageState = "waiting" | "running" | "complete" | "failed";
type Stage = { label: string; state: StageState };
const STAGE_LABELS = ["Check dependencies", "Collect fresh observation", "Analyze metrics", "Retrieve Qdrant evidence", "Build validated LLM input", "Generate with Qwen3", "Validate and load artifact"];
const initialStages = (): Stage[] => STAGE_LABELS.map((label) => ({ label, state: "waiting" }));

function freshId(prefix: string): string {
  const entropy = globalThis.crypto?.randomUUID?.().replaceAll("-", "").slice(0, 8) ?? Math.random().toString(36).slice(2, 10);
  return `${prefix}-${Date.now().toString(36)}-${entropy}`;
}

function failureMessage(error: unknown): string {
  if (error instanceof ApiError) {
    const status = error.status === null ? "" : `HTTP ${error.status} · `;
    const details = error.details.length ? ` — ${error.details.join("; ")}` : "";
    return `${error.operation}: ${status}${error.code}: ${error.message}${details}`;
  }
  return error instanceof Error ? error.message : "Unknown pipeline failure";
}

const wait = (milliseconds: number) => new Promise<void>((resolve) => window.setTimeout(resolve, milliseconds));

async function awaitOperation(client: PipelineApi, initial: BackendOperation, pollIntervalMs: number, onProgress: (operation: BackendOperation) => void): Promise<BackendOperation> {
  let operation = initial;
  while (!TERMINAL.has(operation.status)) {
    onProgress(operation);
    await wait(pollIntervalMs);
    operation = await client.getOperation(operation.operation_id);
  }
  onProgress(operation);
  return operation;
}

function shortDigest(value: string | null | undefined): string {
  return value ? `${value.slice(0, 12)}…${value.slice(-8)}` : "not reported";
}

function EvidenceSources({ evidence }: { evidence: OperationalEvidencePackage }) {
  const hits = evidence.bundles.flatMap((bundle) => bundle.retrieval.hits.map((hit) => ({ query: bundle.query, hit })));
  return (
    <section className="panel evidence-panel" aria-labelledby="evidence-heading">
      <div className="panel-heading">
        <div><p className="eyebrow">Grounding</p><h2 id="evidence-heading">Evidence &amp; Sources</h2></div>
        <span className="count">{hits.length} retrieved</span>
      </div>
      {hits.length === 0 ? <p className="empty">No RAG evidence was retrieved. Generation was not started.</p> : (
        <div className="evidence-list">
          {hits.map(({ query, hit }, index) => (
            <article className="evidence-card" key={`${hit.chunk.chunk_id}-${index}`}>
              <div className="evidence-meta"><span>{hit.chunk.document_title}</span><span>{hit.chunk.section}</span><span>score {hit.score.toFixed(3)}</span></div>
              <p>{hit.chunk.text}</p><p className="query">Query: {query}</p>
              <div className="source-links">{hit.chunk.sources.map((source) => <a key={source.uri} href={source.uri} target="_blank" rel="noreferrer">{source.title}</a>)}</div>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}

type GeneratedUncertainty = NonNullable<InferenceRunArtifact["candidate"]>["uncertainties"][number];

function limitationKind(uncertainty: GeneratedUncertainty): "window" | "missing-http" | "cpu-sampling" | "other" {
  if (uncertainty.source_text.startsWith("Analysis is limited to the recorded interval ")) return "window";
  if (uncertainty.source_text.startsWith("missing_metric_family: kri_http_")) return "missing-http";
  if (uncertainty.source_text.startsWith("CPU counter samples contain repeated range evaluations")) return "cpu-sampling";
  return "other";
}

function Limitations({ uncertainties }: { uncertainties: GeneratedUncertainty[] }) {
  const grouped = uncertainties.reduce<Record<"window" | "missing-http" | "cpu-sampling" | "other", GeneratedUncertainty[]>>((result, uncertainty) => {
    result[limitationKind(uncertainty)].push(uncertainty);
    return result;
  }, { window: [], "missing-http": [], "cpu-sampling": [], other: [] });
  const otherExplanations = [...new Set(grouped.other.map((item) => item.explanation))];
  return (
    <section>
      <h3>Data coverage</h3>
      <ul className="limitations">
        {otherExplanations.map((explanation) => <li key={explanation}>{explanation}</li>)}
        {grouped.window.length > 0 && <li>
          This result covers a short observation window and may not represent longer-term behavior.
        </li>}
        {grouped["cpu-sampling"].length > 0 && <li>
          Peak CPU rates account for repeated samples and remain limited by monitoring cadence.
        </li>}
        {grouped["missing-http"].length > 0 && <li>
          Application request metrics were unavailable, so request rate, latency, and error behavior were not evaluated.
        </li>}
      </ul>
      <p className="citations">Exact source limitations remain available in the immutable inference artifact below.</p>
    </section>
  );
}

function Answer({ artifact }: { artifact: InferenceRunArtifact }) {
  if (artifact.status !== "accepted" || !artifact.candidate || !artifact.validation?.passed) {
    return <div className="untrusted" role="status"><strong>No validated answer is available.</strong><p>{artifact.failure?.message ?? artifact.validation?.issues.map((issue) => issue.message).join("; ") ?? "The generated output was rejected by independent validation."}</p></div>;
  }
  const answer = artifact.candidate;
  return (
    <div className="answer-copy">
      <p className="summary">{answer.workload_explanation ?? answer.summary}</p>
      {answer.problems.map((problem) => <section key={problem.condition_id}><h3>{problem.condition_id.replaceAll("-", " ")}</h3><p>{problem.explanation}</p><p className="citations">Sources: {problem.citations.map((citation) => citation.source_id).join(", ")}</p></section>)}
      {answer.recommendations.map((recommendation) => <section key={recommendation.recommendation_id}><h3>Recommendation: {recommendation.resource}</h3><p>{recommendation.explanation}</p><p className="recommendation-value">{recommendation.current_value} → {recommendation.recommended_value}</p><p className="citations">Sources: {recommendation.citations.map((citation) => citation.source_id).join(", ")}</p></section>)}
      {answer.uncertainties.length > 0 && <Limitations uncertainties={answer.uncertainties} />}
      <p className="approval-note">Any resource change still requires explicit approval.</p>
    </div>
  );
}

export function App({ client = api, pollIntervalMs = 1_000 }: { client?: PipelineApi; pollIntervalMs?: number }) {
  const [stages, setStages] = useState(initialStages);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [analysis, setAnalysis] = useState<AnalysisReport | null>(null);
  const [evidence, setEvidence] = useState<OperationalEvidencePackage | null>(null);
  const [input, setInput] = useState<LLMInputSummary | null>(null);
  const [operation, setOperation] = useState<BackendOperation | null>(null);
  const [artifact, setArtifact] = useState<InferenceRunArtifact | null>(null);
  const markStage = (index: number, state: StageState) => setStages((current) => current.map((stage, position) => position === index ? { ...stage, state } : stage));

  async function runFreshAnalysis() {
    setBusy(true); setError(null); setAnalysis(null); setEvidence(null); setInput(null); setOperation(null); setArtifact(null); setStages(initialStages());
    let activeStage = 0;
    try {
      markStage(activeStage, "running");
      const readiness = await client.readiness();
      if (readiness.status !== "ready") {
        const unavailable = readiness.checks.filter((check) => check.status !== "ready").map((check) => `${check.name}: ${check.message}`).join("; ");
        throw new Error(`Dependencies are not ready${unavailable ? ` — ${unavailable}` : ""}`);
      }
      markStage(activeStage++, "complete"); markStage(activeStage, "running");
      const end = new Date();
      const observation = await client.createObservation({ interval_start: new Date(end.getTime() - 5 * 60_000).toISOString(), interval_end: end.toISOString(), step_seconds: 15 }, freshId("fresh-observation"));
      markStage(activeStage++, "complete"); markStage(activeStage, "running");
      const report = await client.analyze(observation.observation_id, freshId("fresh-analysis")); setAnalysis(report);
      markStage(activeStage++, "complete"); markStage(activeStage, "running");
      const retrieved = await client.retrieveEvidence(report); setEvidence(retrieved);
      if (retrieved.bundles.reduce((total, bundle) => total + bundle.retrieval.hits.length, 0) === 0) throw new Error("Fresh analysis produced no verified Qdrant evidence; generation was stopped fail-closed.");
      markStage(activeStage++, "complete"); markStage(activeStage, "running");
      const llmPackage = await client.createLLMInput(report, retrieved, freshId("fresh-input"));
      const summary = await client.getLLMInputSummary(llmPackage.package_id);
      if (summary.retrieval_status !== "retrieved" || summary.excerpt_count < 1) throw new Error("Validated LLM input does not contain retrieved evidence; generation was stopped fail-closed.");
      setInput(summary); markStage(activeStage++, "complete"); markStage(activeStage, "running");
      const runId = freshId("fresh-inference"); const operationId = freshId("fresh-operation");
      const submitted = await client.submitOperation("inference", operationId, { schema_version: "1.0", package_id: summary.package_id, run_id: runId, rag_mode: "on", options: { temperature: 0, seed: 42, context_tokens: 8192, max_output_tokens: 2048, think: false } }, 600);
      setOperation(submitted);
      const completed = await awaitOperation(client, submitted, pollIntervalMs, setOperation);
      if (completed.status !== "succeeded" || !completed.result) throw new Error(completed.failure ? `${completed.failure.code}: ${completed.failure.message}` : `Inference operation ended as ${completed.status}`);
      if (completed.result.artifact_id !== runId || completed.result.artifact_type !== "inference") throw new Error("Durable operation returned an unexpected artifact identity.");
      markStage(activeStage++, "complete"); markStage(activeStage, "running");
      const inference = await client.getInferenceRun(runId);
      if (inference.run_id !== runId || inference.package_id !== summary.package_id || inference.package_sha256 !== summary.package_sha256) throw new Error("Fresh inference artifact is not bound to the generated input package.");
      setArtifact(inference); markStage(activeStage, "complete");
    } catch (caught) { markStage(activeStage, "failed"); setError(failureMessage(caught)); } finally { setBusy(false); }
  }

  const validationState = artifact?.validation ? artifact.validation.passed ? "PASSED" : "REJECTED" : artifact?.status === "failed" ? "FAILED" : "NOT RUN";
  const validationLabel = validationState === "PASSED" ? "VALIDATED" : validationState;
  return (
    <main>
      <header className="hero"><div><p className="eyebrow">Kubernetes Resource Intelligence</p><h1>LLM Generation Playground</h1><p className="lede">Collect live metrics, run deterministic analysis, ground Qwen3 with verified Qdrant evidence, and independently validate every generated claim.</p></div><button className="run-button" onClick={runFreshAnalysis} disabled={busy}>{busy ? "Running fresh pipeline…" : "Run Fresh Analysis"}</button></header>
      <section className="pipeline" aria-label="Pipeline progress">{stages.map((stage, index) => <div className={`stage ${stage.state}`} key={stage.label}><span className="stage-index">{index + 1}</span><span>{stage.label}</span><strong>{stage.state}</strong></div>)}</section>
      {error && <div className="error-banner" role="alert">{error}</div>}
      <section className="panel answer-panel" aria-labelledby="answer-heading"><div className="panel-heading"><div><p className="eyebrow">Validated generation</p><h2 id="answer-heading">LLM Answer</h2></div><span className={`validation ${validationState.toLowerCase().replace(" ", "-")}`}>{validationLabel}</span></div>{artifact ? <Answer artifact={artifact} /> : <p className="empty">Run a fresh analysis to generate a new, source-bound Qwen3 explanation.</p>}</section>
      {evidence && <EvidenceSources evidence={evidence} />}
      <section className="panel identity-panel" aria-labelledby="identity-heading"><div className="panel-heading"><div><p className="eyebrow">Freshness proof</p><h2 id="identity-heading">Run Identity</h2></div></div><dl className="identity-grid">
        <div><dt>Operation ID</dt><dd>{operation?.operation_id ?? "—"}</dd></div><div><dt>Operation status</dt><dd>{operation?.status ?? "—"}</dd></div><div><dt>Input digest</dt><dd title={input?.package_sha256}>{shortDigest(input?.package_sha256)}</dd></div><div><dt>Operation request</dt><dd title={operation?.request_sha256}>{shortDigest(operation?.request_sha256)}</dd></div><div><dt>Model</dt><dd>{artifact?.model_name ?? "—"}</dd></div><div><dt>Model digest</dt><dd title={artifact?.model_digest ?? undefined}>{shortDigest(artifact?.model_digest)}</dd></div><div><dt>Output artifact</dt><dd>{operation?.result?.artifact_id ?? "—"}</dd></div><div><dt>Artifact digest</dt><dd title={operation?.result?.artifact_sha256}>{shortDigest(operation?.result?.artifact_sha256)}</dd></div><div><dt>Prompt digest</dt><dd title={artifact?.prompt_sha256}>{shortDigest(artifact?.prompt_sha256)}</dd></div><div><dt>Validation</dt><dd>{validationState}</dd></div>
      </dl>{artifact && <details><summary>Inspect immutable inference artifact</summary><pre>{JSON.stringify(artifact, null, 2)}</pre></details>}{analysis && <p className="analysis-note">Deterministic analysis: {analysis.analysis_id} · {analysis.conditions.length} conditions · {analysis.recommendations.length} recommendations</p>}</section>
    </main>
  );
}
