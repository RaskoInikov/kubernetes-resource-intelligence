import { useEffect, useRef, useState, type ReactNode } from "react";
import { ApiError, api, type PipelineApi } from "./api";
import type {
  AnalysisReport,
  ArtifactEntry,
  GeneratedCitation,
  RawMetricsSnapshot,
  BackendOperation,
  ExperimentRecord,
  InferenceRunArtifact,
  LLMInputSummary,
  LoadConfiguration,
  ObservationSnapshot,
  OperationalEvidencePackage,
  ResourceRecommendation,
  WorkloadConfiguration,
  WorkloadIdentity,
  WorkloadSnapshot,
} from "./types";
import { chartForSignal, EvidenceContent, MetricsCharts, sourceAnchor } from "./visualization";
import { reopenResult, type HistoricalResult } from "./history";

const TERMINAL_OPERATIONS = new Set(["succeeded", "failed", "cancelled", "timed_out"]);
const TERMINAL_EXPERIMENTS = new Set(["succeeded", "failed", "stopped"]);
const MUTATION_APPROVAL = "approved" as const;
type StageState = "waiting" | "running" | "complete" | "failed";
type Stage = { label: string; state: StageState };
type ApplyPhase = "idle" | "checking" | "updating" | "rollout";
type ResourcePresetId = "low" | "medium" | "high";
type LoadPresetId = "light" | "moderate" | "heavy";
type ResourceSelection = ResourcePresetId | "custom";
type LoadSelection = LoadPresetId | "custom";
type CustomResources = { cpuRequest: string; cpuLimit: string; memoryRequest: string; memoryLimit: string; replicas: string };
type CustomLoad = { requestRate: string; concurrency: string; durationSeconds: string; workloadMode: LoadConfiguration["workload_mode"] };
type AnalysisContext = { analysisId: string; observationId: string; identity: WorkloadIdentity; configuration: WorkloadConfiguration };
type RecommendationPlan = { configuration: WorkloadConfiguration | null; changes: ResourceRecommendation[]; error: string | null };

const STAGE_LABELS = ["Check dependencies", "Apply approved resources", "Verify rollout", "Run bounded load", "Collect fresh observation", "Analyze metrics", "Retrieve Qdrant evidence", "Build validated LLM input", "Generate with Qwen3", "Validate fresh output"];
const initialStages = (): Stage[] => STAGE_LABELS.map((label) => ({ label, state: "waiting" }));

export const RESOURCE_PRESETS: Record<ResourcePresetId, { label: string; purpose: string; configuration: WorkloadConfiguration }> = {
  low: { label: "Low", purpose: "Tight limits make throttling or memory pressure observable under bounded load.", configuration: { schema_version: "1.0", cpu_request: "50m", cpu_limit: "100m", memory_request: "64Mi", memory_limit: "128Mi", replicas: 2 } },
  medium: { label: "Medium", purpose: "Balanced resources provide a comparison point for mixed workload behavior.", configuration: { schema_version: "1.0", cpu_request: "100m", cpu_limit: "250m", memory_request: "128Mi", memory_limit: "256Mi", replicas: 2 } },
  high: { label: "High", purpose: "Generous headroom supports investigation of possible overprovisioning under light load.", configuration: { schema_version: "1.0", cpu_request: "250m", cpu_limit: "500m", memory_request: "256Mi", memory_limit: "512Mi", replicas: 2 } },
};

export const LOAD_PRESETS: Record<LoadPresetId, { label: string; purpose: string; configuration: LoadConfiguration }> = {
  light: { label: "Low", purpose: "Low mixed traffic is useful when comparing actual demand with generous resources.", configuration: { schema_version: "1.0", workload_mode: "mixed", request_rate: 2, concurrency: 2, duration_seconds: 30 } },
  moderate: { label: "Medium", purpose: "CPU-focused traffic can reveal CFS throttling when paired with tight CPU limits.", configuration: { schema_version: "1.0", workload_mode: "cpu", request_rate: 10, concurrency: 4, duration_seconds: 45 } },
  heavy: { label: "High", purpose: "Bounded memory traffic can expose working-set pressure without exceeding the accepted browser-test envelope.", configuration: { schema_version: "1.0", workload_mode: "memory", request_rate: 10, concurrency: 4, duration_seconds: 60 } },
};

const RESOURCE_OPTIONS: ReadonlyArray<{ id: ResourceSelection; label: string }> = [{ id: "low", label: "Low" }, { id: "medium", label: "Medium" }, { id: "high", label: "High" }, { id: "custom", label: "Custom" }];
const LOAD_OPTIONS: ReadonlyArray<{ id: LoadSelection; label: string }> = [{ id: "light", label: "Low" }, { id: "moderate", label: "Medium" }, { id: "heavy", label: "High" }, { id: "custom", label: "Custom" }];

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

function provesTerminalJob(error: unknown): boolean {
  return error instanceof ApiError
    && error.code === "external_dependency_error"
    && /^succeeded Job\b/.test(error.message);
}

const wait = (milliseconds: number) => new Promise<void>((resolve) => window.setTimeout(resolve, milliseconds));

function resourcesMatch(snapshot: WorkloadSnapshot, configuration: WorkloadConfiguration): boolean {
  const resources = snapshot.container_resources.find((item) => item.container_name === "application");
  return snapshot.pods.length === configuration.replicas
    && snapshot.pods.every((pod) => pod.ready === true && pod.restart_count !== null)
    && resources?.cpu_request === configuration.cpu_request
    && resources.cpu_limit === configuration.cpu_limit
    && resources.memory_request === configuration.memory_request
    && resources.memory_limit === configuration.memory_limit;
}

async function awaitRollout(client: PipelineApi, configuration: WorkloadConfiguration, pollIntervalMs: number): Promise<WorkloadSnapshot> {
  const deadline = Date.now() + 180_000;
  while (Date.now() <= deadline) {
    const snapshot = await client.getWorkload();
    if (resourcesMatch(snapshot, configuration)) return snapshot;
    await wait(pollIntervalMs);
  }
  throw new Error("Workload rollout did not reach the selected ready configuration within three minutes.");
}

async function awaitExperiment(client: PipelineApi, initial: ExperimentRecord, pollIntervalMs: number, onProgress: (record: ExperimentRecord) => void): Promise<ExperimentRecord> {
  let record = initial;
  const deadline = Date.now() + (initial.load_configuration.duration_seconds + 120) * 1_000;
  while (!TERMINAL_EXPERIMENTS.has(record.lifecycle_state)) {
    if (Date.now() > deadline) throw new Error("Load experiment exceeded its bounded completion deadline.");
    onProgress(record); await wait(pollIntervalMs); record = await client.getLoad(record.experiment_id);
  }
  onProgress(record); return record;
}

async function awaitOperation(client: PipelineApi, initial: BackendOperation, pollIntervalMs: number, onProgress: (operation: BackendOperation) => void): Promise<BackendOperation> {
  let operation = initial;
  while (!TERMINAL_OPERATIONS.has(operation.status)) { onProgress(operation); await wait(pollIntervalMs); operation = await client.getOperation(operation.operation_id); }
  onProgress(operation); return operation;
}

function PresetSelector<T extends string>({ name, value, options, onChange }: { name: string; value: T; options: ReadonlyArray<{ id: T; label: string }>; onChange: (value: T) => void }) {
  return <div className="preset-selector" role="radiogroup" aria-label={`${name} presets`}><div className="selector-line" aria-hidden="true" />{options.map((option) => <label className={`selector-option ${value === option.id ? "selected" : ""}`} key={option.id}><input aria-label={`${option.label} ${name}`} type="radio" name={name} value={option.id} checked={value === option.id} onChange={() => onChange(option.id)} /><span className="selector-marker" aria-hidden="true" /><span className="selector-label">{option.label}</span></label>)}</div>;
}

type TitleIconName = "app" | "experiments" | "analysis" | "resources" | "load" | "pipeline" | "answer" | "graphs" | "evidence" | "history" | "sun" | "moon" | "play";

function TitleIcon({ name }: { name: TitleIconName }) {
  const paths: Record<TitleIconName, ReactNode> = {
    app: <><rect width="14" height="14" x="5" y="5" rx="2" /><path d="M9 9h6v6H9zM9 1v4M15 1v4M9 19v4M15 19v4M19 9h4M19 14h4M1 9h4M1 14h4" /></>,
    experiments: <><path d="M9 3h6M10 9V3m4 6V3" /><path d="M8.5 9h7l4 9a2 2 0 0 1-1.8 3H6.3a2 2 0 0 1-1.8-3zM7 16h10" /></>,
    analysis: <><path d="M3 3v18h18" /><path d="m7 16 4-5 4 3 5-7" /></>,
    resources: <><rect width="16" height="16" x="4" y="4" rx="2" /><path d="M9 9h6v6H9zM9 1v3M15 1v3M9 20v3M15 20v3M20 9h3M20 14h3M1 9h3M1 14h3" /></>,
    load: <><path d="M12 14 16 10" /><path d="M3.3 19a10 10 0 1 1 17.4 0M5 19h14" /></>,
    pipeline: <><rect width="6" height="6" x="3" y="3" rx="1" /><rect width="6" height="6" x="15" y="15" rx="1" /><path d="M9 6h4a2 2 0 0 1 2 2v7M15 18h-4a2 2 0 0 1-2-2V9" /></>,
    answer: <><path d="M21 15a4 4 0 0 1-4 4H8l-5 3V7a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4z" /><path d="M8 9h8M8 13h5" /></>,
    graphs: <><path d="M3 3v18h18" /><path d="m7 16 4-5 4 3 5-7" /></>,
    history: <><path d="M3 11a9 9 0 1 1 2.5 7M3 5v6h6" /><path d="M12 7v5l3 2" /></>,
    sun: <><circle cx="12" cy="12" r="4" /><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5" /></>,
    moon: <path d="M20 15a9 9 0 0 1-11-11 9 9 0 1 0 11 11Z" />,
    play: <path d="m8 5 12 7-12 7Z" />,
    evidence: <><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20V3H6.5A2.5 2.5 0 0 0 4 5.5z" /><path d="M8 7h8M8 11h6" /></>,
  };
  return <svg className="title-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">{paths[name]}</svg>;
}

function PanelTitle({ icon, id, as: Heading = "h2", children }: { icon: TitleIconName; id?: string; as?: "h2" | "h3"; children: ReactNode }) {
  return <Heading id={id} className="title-with-icon"><TitleIcon name={icon} />{children}</Heading>;
}

function ResourceValues({ configuration }: { configuration: WorkloadConfiguration }) {
  return <dl className="parameter-grid"><div><dt>CPU Request</dt><dd>{configuration.cpu_request}</dd></div><div><dt>CPU Limit</dt><dd>{configuration.cpu_limit}</dd></div><div><dt>Memory Request</dt><dd>{configuration.memory_request}</dd></div><div><dt>Memory Limit</dt><dd>{configuration.memory_limit}</dd></div><div><dt>Replicas</dt><dd>{configuration.replicas} {configuration.replicas === 1 ? "Pod" : "Pods"}</dd></div></dl>;
}

function LoadValues({ configuration }: { configuration: LoadConfiguration }) {
  return <dl className="parameter-grid load-parameters"><div><dt>Request Rate</dt><dd>{configuration.request_rate} req/s</dd></div><div><dt>Concurrency</dt><dd>{configuration.concurrency} {configuration.concurrency === 1 ? "worker" : "workers"}</dd></div><div><dt>Duration</dt><dd>{configuration.duration_seconds} s</dd></div></dl>;
}

function NumericField({ label, value, unit, error, onChange, integer = true }: { label: string; value: string; unit: string; error?: string; onChange: (value: string) => void; integer?: boolean }) {
  const id = `custom-${label.toLowerCase().replaceAll(" ", "-")}`;
  return <label className={`numeric-field ${error ? "invalid" : ""}`} htmlFor={id}><span>{label}</span><span className="input-with-unit"><input id={id} aria-label={label} type="number" inputMode={integer ? "numeric" : "decimal"} step={integer ? "1" : "any"} value={value} aria-invalid={Boolean(error)} aria-describedby={error ? `${id}-error` : undefined} onChange={(event) => onChange(event.target.value)} /><span aria-hidden="true">{unit}</span></span>{error && <small id={`${id}-error`} className="field-error">{error}</small>}</label>;
}

function resourceDefaults(configuration: WorkloadConfiguration): CustomResources {
  return { cpuRequest: configuration.cpu_request.replace(/m$/, ""), cpuLimit: configuration.cpu_limit.replace(/m$/, ""), memoryRequest: configuration.memory_request.replace(/Mi$/, ""), memoryLimit: configuration.memory_limit.replace(/Mi$/, ""), replicas: String(configuration.replicas) };
}

function loadDefaults(configuration: LoadConfiguration): CustomLoad {
  return { requestRate: String(configuration.request_rate), concurrency: String(configuration.concurrency), durationSeconds: String(configuration.duration_seconds), workloadMode: configuration.workload_mode };
}

function validateCustomResources(values: CustomResources): Record<keyof CustomResources, string> {
  const errors = { cpuRequest: "", cpuLimit: "", memoryRequest: "", memoryLimit: "", replicas: "" };
  const positiveWhole = (value: string) => /^[0-9]+$/.test(value) && BigInt(value) > 0n;
  const cpuRequest = positiveWhole(values.cpuRequest) ? BigInt(values.cpuRequest) : null; const cpuLimit = positiveWhole(values.cpuLimit) ? BigInt(values.cpuLimit) : null;
  const memoryRequest = positiveWhole(values.memoryRequest) ? BigInt(values.memoryRequest) : null; const memoryLimit = positiveWhole(values.memoryLimit) ? BigInt(values.memoryLimit) : null; const replicas = Number(values.replicas);
  if (cpuRequest === null) errors.cpuRequest = "Use a positive whole number.";
  if (cpuLimit === null) errors.cpuLimit = "Use a positive whole number.";
  if (cpuRequest !== null && cpuLimit !== null && cpuRequest > cpuLimit) errors.cpuRequest = "Request cannot exceed limit.";
  if (memoryRequest === null) errors.memoryRequest = "Use a positive whole number.";
  if (memoryLimit === null) errors.memoryLimit = "Use a positive whole number.";
  if (memoryRequest !== null && memoryLimit !== null && memoryRequest > memoryLimit) errors.memoryRequest = "Request cannot exceed limit.";
  if (!Number.isInteger(replicas) || replicas < 1 || replicas > 20) errors.replicas = "Enter a whole number from 1 to 20.";
  return errors;
}

function validateCustomLoad(values: CustomLoad): Record<"requestRate" | "concurrency" | "durationSeconds", string> {
  const errors = { requestRate: "", concurrency: "", durationSeconds: "" };
  const requestRate = Number(values.requestRate); const concurrency = Number(values.concurrency); const duration = Number(values.durationSeconds);
  if (!Number.isFinite(requestRate) || requestRate <= 0 || requestRate > 1000) errors.requestRate = "Enter a value above 0 and at most 1000.";
  if (!Number.isInteger(concurrency) || concurrency < 1 || concurrency > 100) errors.concurrency = "Enter a whole number from 1 to 100.";
  if (!Number.isInteger(duration) || duration < 1 || duration > 3600) errors.durationSeconds = "Enter a whole number from 1 to 3600.";
  return errors;
}

const hasErrors = (errors: Record<string, string>) => Object.values(errors).some(Boolean);

const RESOURCE_FIELDS = ["cpu_request", "cpu_limit", "memory_request", "memory_limit"] as const;
type ResourceField = typeof RESOURCE_FIELDS[number];

function cpuCores(quantity: string): number | null {
  const match = /^(\d+(?:\.\d+)?|\.\d+)(m?)$/.exec(quantity);
  if (!match) return null;
  const value = Number(match[1]);
  return Number.isFinite(value) && value > 0 ? value / (match[2] === "m" ? 1000 : 1) : null;
}

function memoryBytes(quantity: string): number | null {
  const match = /^([1-9]\d*)(Ki|Mi|Gi)$/.exec(quantity);
  if (!match) return null;
  const factors = { Ki: 1024, Mi: 1024 ** 2, Gi: 1024 ** 3 } as const;
  const value = Number(match[1]) * factors[match[2] as keyof typeof factors];
  return Number.isSafeInteger(value) ? value : null;
}

function validWorkloadConfiguration(configuration: WorkloadConfiguration): boolean {
  const cpuRequest = cpuCores(configuration.cpu_request); const cpuLimit = cpuCores(configuration.cpu_limit);
  const memoryRequest = memoryBytes(configuration.memory_request); const memoryLimit = memoryBytes(configuration.memory_limit);
  return cpuRequest !== null && cpuLimit !== null && cpuRequest <= cpuLimit
    && memoryRequest !== null && memoryLimit !== null && memoryRequest <= memoryLimit
    && Number.isInteger(configuration.replicas) && configuration.replicas >= 1 && configuration.replicas <= 20;
}

function quantityIncreases(resource: ResourceField, current: string, recommended: string): boolean {
  const parser = resource.startsWith("cpu_") ? cpuCores : memoryBytes;
  const currentValue = parser(current); const recommendedValue = parser(recommended);
  return currentValue !== null && recommendedValue !== null && recommendedValue > currentValue;
}

export function mergeRecommendations(configuration: WorkloadConfiguration, recommendations: ResourceRecommendation[]): RecommendationPlan {
  if (!recommendations.length) return { configuration: null, changes: [], error: "No deterministic resource recommendation is available." };
  const merged: WorkloadConfiguration = { ...configuration }; const seen = new Set<ResourceField>();
  for (const recommendation of recommendations) {
    if (!RESOURCE_FIELDS.includes(recommendation.resource as ResourceField) || recommendation.requires_approval !== true) return { configuration: null, changes: [], error: "The analysis contains an unsupported recommendation." };
    const resource = recommendation.resource as ResourceField;
    if (seen.has(resource)) return { configuration: null, changes: [], error: `The analysis contains duplicate ${resource.replaceAll("_", " ")} recommendations.` };
    if (configuration[resource] !== recommendation.current_value) return { configuration: null, changes: [], error: `The ${resource.replaceAll("_", " ")} recommendation is incompatible with its analyzed configuration.` };
    if (!quantityIncreases(resource, recommendation.current_value, recommendation.recommended_value)) return { configuration: null, changes: [], error: `The ${resource.replaceAll("_", " ")} recommendation is not a valid bounded increase.` };
    merged[resource] = recommendation.recommended_value; seen.add(resource);
  }
  if (!validWorkloadConfiguration(merged)) return { configuration: null, changes: [], error: "The combined recommendations violate resource request or limit constraints." };
  return { configuration: merged, changes: recommendations, error: null };
}

function workloadIdentityMatches(left: WorkloadIdentity, right: WorkloadIdentity): boolean {
  return left.cluster === right.cluster && left.namespace === right.namespace && left.deployment_name === right.deployment_name && left.deployment_uid === right.deployment_uid;
}

function configurationFromSnapshot(snapshot: WorkloadSnapshot): WorkloadConfiguration | null {
  const resources = snapshot.container_resources.find((item) => item.container_name === "application");
  if (!resources?.cpu_request || !resources.cpu_limit || !resources.memory_request || !resources.memory_limit) return null;
  const configuration: WorkloadConfiguration = { schema_version: "1.0", cpu_request: resources.cpu_request, cpu_limit: resources.cpu_limit, memory_request: resources.memory_request, memory_limit: resources.memory_limit, replicas: snapshot.pods.length };
  return validWorkloadConfiguration(configuration) ? configuration : null;
}

export function LLMAnswer({ analysis, artifact, evidence = null }: { analysis: AnalysisReport | null; artifact: InferenceRunArtifact | null; evidence?: OperationalEvidencePackage | null }) {
  const scenarios = [...new Set((analysis?.conditions ?? []).map((condition) => condition.condition_type))];
  const conditionIds = new Set((analysis?.conditions ?? []).map((condition) => condition.condition_id));
  const acceptedCandidate = artifact?.status === "accepted" && artifact.candidate && artifact.validation?.passed ? artifact.candidate : null;
  const rootCauses = new Map<string, { citations: GeneratedCitation[]; conditionIds: string[] }>();
  for (const problem of acceptedCandidate?.problems ?? []) {
    if (!conditionIds.has(problem.condition_id) || !problem.explanation) continue;
    const source = rootCauses.get(problem.explanation) ?? { citations: [], conditionIds: [] };
    source.citations.push(...problem.citations ?? []);
    source.conditionIds.push(problem.condition_id);
    rootCauses.set(problem.explanation, source);
  }
  const recommendations = (analysis?.recommendations ?? []).flatMap((recommendation) => {
    const generated = acceptedCandidate?.recommendations.find((item) => item.recommendation_id === recommendation.recommendation_id);
    if (!generated) return [{ recommendation, explanation: recommendation.rationale }];
    return generated.resource === recommendation.resource
      && generated.current_value === recommendation.current_value
      && generated.recommended_value === recommendation.recommended_value
      ? [{ recommendation, explanation: generated?.explanation ?? recommendation.rationale }]
      : [];
  });
  const availableChunks = new Map(evidence?.bundles.flatMap((bundle) => bundle.retrieval.hits
    .map(({ chunk }) => [chunk.chunk_id, chunk.section] as const)));
  function sourceLinks(citations: GeneratedCitation[] = [], sourceConditions: string[] = []) {
    const links = new Map<string, string>();
    const conditions = analysis?.conditions.filter((item) => sourceConditions.includes(item.condition_id)) ?? [];
    const statisticIds = new Set(conditions.flatMap((item) => item.statistic_ids ?? []));
    const evidenceIds = new Set([
      ...conditions.flatMap((item) => item.evidence_ids ?? []),
      ...(analysis?.statistics.filter((item) => statisticIds.has(item.statistic_id)).flatMap((item) => item.evidence_ids ?? []) ?? []),
    ]);
    for (const citation of citations) {
      if (citation.source === "knowledge_chunk" && availableChunks.has(citation.source_id)) {
        links.set(sourceAnchor("chunk", citation.source_id), `Qdrant citation · ${availableChunks.get(citation.source_id)}`);
      } else if (citation.source === "analysis_evidence") {
        evidenceIds.add(citation.source_id);
      }
    }
    for (const item of analysis?.evidence ?? []) {
      if (!evidenceIds.has(item.evidence_id)) continue;
      const chart = chartForSignal(item.signal_name ?? "");
      if (chart) links.set(`chart-${chart.id}`, `Prometheus chart · ${chart.title}`);
    }
    return links.size > 0 && <div className="answer-links">{[...links].map(([id, label]) => (
      <a href={`#${id}`} key={id} onClick={() => {
        const target = document.getElementById(id);
        const details = target?.closest("details");
        if (details) details.open = true;
        const citation = target?.querySelector("details");
        if (citation) citation.open = true;
        target?.focus({ preventScroll: true });
      }}>{label} ↗</a>
    ))}</div>;
  }

  return <div className="answer-copy">
    <PanelTitle icon="answer" as="h3">Answer</PanelTitle>
    {scenarios.length > 0 && <div className="scenario-row" aria-label="Detected scenarios">
      {scenarios.map((scenario) => <span className="scenario-tag" key={scenario}>{scenario.replaceAll("_", " ")}</span>)}
    </div>}
    <section className="answer-section">
      <PanelTitle icon="answer" as="h3">Summary</PanelTitle>
      {!artifact && <p className="empty">Run an experiment or open a saved result from History.</p>}
      {artifact && !acceptedCandidate && <div className="untrusted" role="status"><strong>No validated answer is available.</strong>
        <p>{artifact.failure?.message ?? artifact.validation?.issues.map((issue) => issue.message).join("; ") ?? "The generated output was rejected by independent validation."}</p>
      </div>}
      {acceptedCandidate && <><p className="summary">{acceptedCandidate.workload_explanation ?? acceptedCandidate.summary}</p>{sourceLinks(acceptedCandidate.workload_citations)}</>}
      {analysis && scenarios.length === 0 && <p className="muted">No deterministic scenario was detected for this workload.</p>}
    </section>
    {analysis && analysis.conditions.length > 0 && <section className="answer-section root-cause">
      <PanelTitle icon="analysis" as="h3">Root Cause</PanelTitle>
      {rootCauses.size ? [...rootCauses].map(([explanation, source]) => <div key={explanation}>
        <p>{explanation}</p>{sourceLinks(source.citations, source.conditionIds)}
      </div>) : <p className="muted">Validated model explanation unavailable.</p>}
    </section>}
    {recommendations.length > 0 && <section className="answer-section recommendation-section">
      <PanelTitle icon="resources" as="h3">Recommendation</PanelTitle>
      <div className="recommendation-table">
        <table>
          <thead><tr><th scope="col">Resource</th><th scope="col">Current</th><th scope="col">Recommended</th></tr></thead>
          <tbody>{recommendations.map(({ recommendation, explanation }) => (
            <tr key={recommendation.recommendation_id}>
              <th scope="row">{recommendation.resource.replaceAll("_", " ")}<small>{explanation}</small></th>
              <td><code>{recommendation.current_value}</code></td>
              <td><code>{recommendation.recommended_value}</code></td>
            </tr>
          ))}</tbody>
        </table>
      </div>
    </section>}
    {analysis && recommendations.length === 0 && <p className="muted">No deterministic resource recommendation was produced for this workload.</p>}
  </div>;
}

export function EvidenceSources({ evidence, observation = null, analysis = null, requested = null }: { evidence: OperationalEvidencePackage; observation?: ObservationSnapshot | null; analysis?: AnalysisReport | null; requested?: WorkloadConfiguration | null }) {
  const hits = evidence.bundles.flatMap((bundle) => bundle.retrieval.hits.map((hit) => ({ query: bundle.query, hit })));
  return <section className="evidence-panel" aria-labelledby="evidence-heading"><div className="panel-heading"><PanelTitle icon="evidence" id="evidence-heading" as="h3">Evidence &amp; Sources</PanelTitle><span className="count">{hits.length} retrieved</span></div>
    <EvidenceContent evidence={evidence} observation={observation} analysis={analysis} requested={requested} />
  </section>;
}

function RunCountdown({ experiment }: { experiment: ExperimentRecord | null }) {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const interval = window.setInterval(() => setNow(Date.now()), 250);
    return () => window.clearInterval(interval);
  }, []);
  const duration = experiment?.load_configuration.duration_seconds ?? 0;
  const start = Date.parse(experiment?.job_start_timestamp ?? "");
  const remaining = Number.isFinite(start) ? Math.min(duration, Math.max(0, Math.ceil((start + duration * 1000 - now) / 1000))) : null;
  const clock = remaining === null ? "—:—" : `${String(Math.floor(remaining / 60)).padStart(2, "0")}:${String(remaining % 60).padStart(2, "0")}`;
  return <div className="run-countdown">
    <div><strong>{remaining === null ? "Waiting for load to start" : remaining > 0 ? "Bounded load running" : "Waiting for Job result"}</strong><time>{clock}</time></div>
    <progress aria-label="Elapsed bounded load time" max={duration || 1} value={remaining === null ? undefined : duration - remaining} />
  </div>;
}

function RunHistory({ client, onResult, onClose }: {
  client: PipelineApi;
  onResult: (result: HistoricalResult, key: string) => void;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const request = useRef(0);
  const [entries, setEntries] = useState<ArtifactEntry[]>([]);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [opening, setOpening] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function loadPage(cursor?: string) {
    const version = ++request.current;
    setLoading(true);
    setError(null);
    try {
      const page = await client.listArtifacts("inference", cursor);
      if (version !== request.current) return;
      const valid = page.entries.filter((entry) => entry.validation_status === "valid");
      setEntries((current) => {
        const previous = cursor ? current : [];
        const byKey = new Map([...previous, ...valid].map((entry) => [entry.artifact_key, entry]));
        return [...byKey.values()].sort((first, second) => (second.created_at ?? "").localeCompare(first.created_at ?? ""));
      });
      setNextCursor(page.next_cursor);
    } catch (caught) {
      if (version === request.current) setError(failureMessage(caught));
    } finally {
      if (version === request.current) setLoading(false);
    }
  }

  useEffect(() => {
    if (!dialog.current?.open) dialog.current?.showModal?.();
    void loadPage();
    return () => { request.current += 1; };
  }, [client]);

  async function open(entry: ArtifactEntry) {
    const version = ++request.current;
    setOpening(entry.artifact_key);
    setError(null);
    try {
      const result = await reopenResult(client, entry);
      if (version === request.current) {
        dialog.current?.close?.();
        onResult(result, entry.artifact_key);
      }
    } catch (caught) {
      if (version === request.current) setError(failureMessage(caught));
    } finally {
      if (version === request.current) setOpening(null);
    }
  }

  function dismiss() {
    dialog.current?.close?.();
    onClose();
  }

  return <dialog ref={dialog} className="history-dialog panel" aria-labelledby="history-heading"
    onCancel={(event) => { event.preventDefault(); dismiss(); }}>
    <header className="panel-heading">
      <PanelTitle icon="history" id="history-heading">Run history</PanelTitle>
      <button className="glass-button" onClick={dismiss}>Close</button>
    </header>
    <p className="muted">Open a saved answer and its original evidence for incident review.</p>
    {error && <p className="error-banner" role="alert">{error}</p>}
    {loading && <p role="status">Loading saved results…</p>}
    {!loading && !error && !entries.length && <p className="empty">No saved results on this page.</p>}
    <ul className="history-runs">{entries.map((entry) => (
      <li key={entry.artifact_key}>
        <div><strong>{entry.artifact_id}</strong><small>{entry.created_at ?? "Time unavailable"} · {entry.status ?? "Status unavailable"}</small></div>
        <button className="glass-button" disabled={opening !== null || loading} onClick={() => void open(entry)}>
          {opening === entry.artifact_key ? "Opening…" : "Open result"}
        </button>
      </li>
    ))}</ul>
    <div className="history-actions">
      <button className="glass-button" disabled={loading || opening !== null} onClick={() => void loadPage()}>Refresh</button>
      {nextCursor && <button className="glass-button" disabled={loading || opening !== null} onClick={() => void loadPage(nextCursor)}>Load more</button>}
    </div>
  </dialog>;
}

export function App({ client = api, pollIntervalMs = 1_000, scrapeWaitMs = 16_000 }: { client?: PipelineApi; pollIntervalMs?: number; scrapeWaitMs?: number }) {
  const [theme, setTheme] = useState<"dark" | "light">(() => {
    try {
      return window.localStorage.getItem("kri-theme") === "light" ? "light" : "dark";
    } catch { return "dark"; }
  });
  const [historyOpen, setHistoryOpen] = useState(false);
  const [historicalResult, setHistoricalResult] = useState<HistoricalResult | null>(null);
  const [resultKey, setResultKey] = useState(() => new URLSearchParams(window.location.search).get("result"));
  const [resultError, setResultError] = useState<string | null>(null);
  const [liveMetrics, setLiveMetrics] = useState<RawMetricsSnapshot | null>(null);
  const [liveError, setLiveError] = useState<string | null>(null);
  const [runWorkload, setRunWorkload] = useState<WorkloadSnapshot | null>(null);
  const [target, setTarget] = useState<WorkloadIdentity | null>(null);
  const [draftMessage, setDraftMessage] = useState<string | null>(null);
  const [resourcePreset, setResourcePreset] = useState<ResourceSelection>("low"); const [loadPreset, setLoadPreset] = useState<LoadSelection>("moderate");
  const [customResources, setCustomResources] = useState<CustomResources>(() => resourceDefaults(RESOURCE_PRESETS.low.configuration));
  const [customLoad, setCustomLoad] = useState<CustomLoad>(() => loadDefaults(LOAD_PRESETS.moderate.configuration));
  const [stages, setStages] = useState(initialStages); const [busy, setBusy] = useState(false); const [error, setError] = useState<string | null>(null);
  const [experiment, setExperiment] = useState<ExperimentRecord | null>(null); const [observation, setObservation] = useState<ObservationSnapshot | null>(null); const [analysis, setAnalysis] = useState<AnalysisReport | null>(null); const [evidence, setEvidence] = useState<OperationalEvidencePackage | null>(null); const [input, setInput] = useState<LLMInputSummary | null>(null); const [operation, setOperation] = useState<BackendOperation | null>(null); const [artifact, setArtifact] = useState<InferenceRunArtifact | null>(null);
  const [analysisContext, setAnalysisContext] = useState<AnalysisContext | null>(null); const [applyPhase, setApplyPhase] = useState<ApplyPhase>("idle"); const [applyError, setApplyError] = useState<string | null>(null); const [appliedAnalysisId, setAppliedAnalysisId] = useState<string | null>(null);
  const resourceErrors = resourcePreset === "custom" ? validateCustomResources(customResources) : validateCustomResources(resourceDefaults(RESOURCE_PRESETS.low.configuration));
  const loadErrors = loadPreset === "custom" ? validateCustomLoad(customLoad) : validateCustomLoad(loadDefaults(LOAD_PRESETS.light.configuration));
  const invalidConfiguration = resourcePreset === "custom" && hasErrors(resourceErrors) || loadPreset === "custom" && hasErrors(loadErrors);
  const selectedResources: WorkloadConfiguration = resourcePreset === "custom" ? { schema_version: "1.0", cpu_request: `${customResources.cpuRequest}m`, cpu_limit: `${customResources.cpuLimit}m`, memory_request: `${customResources.memoryRequest}Mi`, memory_limit: `${customResources.memoryLimit}Mi`, replicas: Number(customResources.replicas) } : RESOURCE_PRESETS[resourcePreset].configuration;
  const selectedLoad: LoadConfiguration = loadPreset === "custom" ? { schema_version: "1.0", workload_mode: customLoad.workloadMode, request_rate: Number(customLoad.requestRate), concurrency: Number(customLoad.concurrency), duration_seconds: Number(customLoad.durationSeconds) } : LOAD_PRESETS[loadPreset].configuration;
  const estimatedRequests = Number.isFinite(selectedLoad.request_rate * selectedLoad.duration_seconds) ? selectedLoad.request_rate * selectedLoad.duration_seconds : 0;
  const validatedAnalysis = Boolean(analysis && analysisContext && input && artifact?.status === "accepted" && artifact.validation?.passed && artifact.package_id === input.package_id && input.analysis_id === analysis.analysis_id && input.observation_id === analysis.observation_id && analysisContext.analysisId === analysis.analysis_id && analysisContext.observationId === analysis.observation_id);
  const recommendationPlan = validatedAnalysis && analysisContext && analysis ? mergeRecommendations(analysisContext.configuration, analysis.recommendations) : { configuration: null, changes: [], error: "A current validated analysis is required." };
  const recommendationsApplied = Boolean(analysis && appliedAnalysisId === analysis.analysis_id);
  const applying = applyPhase !== "idle";
  const liveJobStart = experiment?.lifecycle_state === "running" && stages[3].state === "running"
    ? experiment.job_start_timestamp : null;
  const liveDuration = experiment?.load_configuration.duration_seconds ?? 0;
  useEffect(() => {
    if (!liveJobStart || !runWorkload) return;
    const start = Date.parse(liveJobStart);
    const deadline = start + liveDuration * 1000;
    if (!Number.isFinite(start) || deadline < Date.now()) return;
    let active = true;
    let timer: number | undefined;
    const podNames = new Set(runWorkload.pods.map((pod) => pod.name));

    async function refresh() {
      const end = Math.min(Date.now(), deadline);
      if (end > start) {
        try {
          const snapshot = await client.queryMetrics({
            interval_start: new Date(start).toISOString(),
            interval_end: new Date(end).toISOString(),
            step_seconds: 15,
          });
          if (!active) return;
          if (!runWorkload || !workloadIdentityMatches(snapshot.identity, runWorkload.identity)) {
            setLiveMetrics(null);
            throw new Error("The live metrics workload identity changed.");
          }
          setLiveMetrics({
            ...snapshot,
            series: snapshot.series.filter((series) => podNames.has(series.labels.pod)),
          });
          setLiveError(null);
        } catch (caught) {
          if (active) setLiveError(failureMessage(caught));
        }
      }
      if (active && end < deadline) timer = window.setTimeout(refresh, 3000);
    }
    void refresh();
    return () => { active = false; window.clearTimeout(timer); };
  }, [client, liveJobStart, liveDuration, runWorkload]);

  useEffect(() => {
    let active = true;
    void client.getWorkload().then((snapshot) => {
      if (active) setTarget(snapshot.identity);
    }).catch(() => {
      if (active) setTarget(null);
    });
    return () => { active = false; };
  }, [client]);

  useEffect(() => {
    if (!resultKey || historicalResult) return;
    let active = true;
    void reopenResult(client, resultKey).then((result) => {
      if (active) setHistoricalResult(result);
    }).catch((caught) => {
      if (active) setResultError(failureMessage(caught));
    });
    return () => { active = false; };
  }, [client, historicalResult, resultKey]);

  function setResultView(result: HistoricalResult | null, key: string | null) {
    const url = new URL(window.location.href);
    if (key) url.searchParams.set("result", key);
    else url.searchParams.delete("result");
    url.hash = "";
    window.history.replaceState(window.history.state, "", url);
    setResultError(null);
    setResultKey(key);
    setHistoricalResult(result);
  }

  function toggleTheme() {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    try { window.localStorage.setItem("kri-theme", next); } catch { /* Use the session theme. */ }
  }

  const markStage = (index: number, state: StageState) => setStages((current) => current.map((stage, position) => position === index ? { ...stage, state } : stage));

  function selectResources(selection: ResourceSelection) {
    if (selection === "custom" && resourcePreset !== "custom") setCustomResources(resourceDefaults(RESOURCE_PRESETS[resourcePreset].configuration));
    setResourcePreset(selection);
  }

  function selectLoad(selection: LoadSelection) {
    if (selection === "custom" && loadPreset !== "custom") setCustomLoad(loadDefaults(LOAD_PRESETS[loadPreset].configuration));
    setLoadPreset(selection);
  }

  async function executeExperiment() {
    if (invalidConfiguration || busy || applying || resultKey) return;
    setLiveMetrics(null); setLiveError(null); setRunWorkload(null); setDraftMessage(null);
    setBusy(true); setError(null); setApplyError(null); setAppliedAnalysisId(null); setAnalysisContext(null); setExperiment(null); setObservation(null); setAnalysis(null); setEvidence(null); setInput(null); setOperation(null); setArtifact(null); setStages(initialStages());
    let activeStage = 0; let ownedExperiment: ExperimentRecord | null = null;
    try {
      markStage(activeStage, "running"); const readiness = await client.readiness();
      if (readiness.status !== "ready") { const unavailable = readiness.checks.filter((check) => check.status !== "ready").map((check) => `${check.name}: ${check.message}`).join("; "); throw new Error(`Dependencies are not ready${unavailable ? ` — ${unavailable}` : ""}`); }
      markStage(activeStage++, "complete"); markStage(activeStage, "running"); await client.deployWorkload(selectedResources, MUTATION_APPROVAL);
      markStage(activeStage++, "complete"); markStage(activeStage, "running"); const rollout = await awaitRollout(client, selectedResources, pollIntervalMs); const baselineRestarts = new Map(rollout.pods.map((pod) => [pod.uid, pod.restart_count as number]));
      if (baselineRestarts.size !== rollout.pods.length) throw new Error("Workload rollout returned duplicate Pod identities.");
      setRunWorkload(rollout);
      setTarget(rollout.identity);
      markStage(activeStage++, "complete"); markStage(activeStage, "running"); const experimentId = freshId("ui-exp"); ownedExperiment = await client.startLoad(selectedResources, selectedLoad, MUTATION_APPROVAL, experimentId); if (ownedExperiment.experiment_id !== experimentId) throw new Error("Load controller returned an unexpected experiment identity."); setExperiment(ownedExperiment); try { ownedExperiment = await awaitExperiment(client, ownedExperiment, pollIntervalMs, setExperiment); } catch (loadError) { if (provesTerminalJob(loadError)) ownedExperiment = null; throw loadError; }
      if (ownedExperiment.lifecycle_state !== "succeeded" || !ownedExperiment.load_summary || ownedExperiment.load_summary.execution_status !== "completed") throw new Error(`Load experiment ended as ${ownedExperiment.lifecycle_state}.`);
      markStage(activeStage++, "complete"); markStage(activeStage, "running"); await wait(scrapeWaitMs); const intervalStart = ownedExperiment.job_start_timestamp ?? ownedExperiment.start_timestamp; const intervalEnd = new Date().toISOString(); const snapshot = await client.createObservation({ interval_start: intervalStart, interval_end: intervalEnd, step_seconds: 15 }, freshId("experiment-observation")); setObservation(snapshot);
      if (snapshot.workload_snapshot.identity.deployment_uid !== rollout.identity.deployment_uid || !resourcesMatch(snapshot.workload_snapshot, selectedResources) || snapshot.workload_snapshot.pods.length !== baselineRestarts.size) throw new Error("Workload identity, resources, or ready Pod set changed during the experiment; analysis stopped fail-closed.");
      for (const pod of snapshot.workload_snapshot.pods) { const baseline = baselineRestarts.get(pod.uid); if (baseline === undefined || pod.restart_count === null || pod.restart_count > baseline) throw new Error("Pod identity or restart count changed during the experiment; analysis stopped fail-closed."); }
      const observationSummary = await client.getObservationSummary(snapshot.observation_id); if (observationSummary.observation_id !== snapshot.observation_id) throw new Error("Observation summary identity does not match the fresh observation.");
      markStage(activeStage++, "complete"); markStage(activeStage, "running"); const report = await client.analyze(snapshot.observation_id, freshId("experiment-analysis")); if (report.observation_id !== snapshot.observation_id) throw new Error("Analysis is not bound to the fresh observation."); setAnalysis(report); setAnalysisContext({ analysisId: report.analysis_id, observationId: report.observation_id, identity: snapshot.workload_snapshot.identity, configuration: selectedResources });
      markStage(activeStage++, "complete"); markStage(activeStage, "running"); const retrieved = await client.retrieveEvidence(report); if (retrieved.analysis_id !== report.analysis_id || retrieved.observation_id !== report.observation_id) throw new Error("Retrieved evidence is not bound to the fresh analysis."); setEvidence(retrieved); if (retrieved.bundles.reduce((total, bundle) => total + bundle.retrieval.hits.length, 0) === 0) throw new Error("Fresh analysis produced no verified Qdrant evidence; generation was stopped fail-closed.");
      markStage(activeStage++, "complete"); markStage(activeStage, "running"); const llmPackage = await client.createLLMInput(report, retrieved, freshId("experiment-input")); const summary = await client.getLLMInputSummary(llmPackage.package_id); if (summary.retrieval_status !== "retrieved" || summary.excerpt_count < 1) throw new Error("Validated LLM input does not contain retrieved evidence; generation was stopped fail-closed."); setInput(summary);
      markStage(activeStage++, "complete"); markStage(activeStage, "running"); const runId = freshId("experiment-inference"); const operationId = freshId("experiment-operation"); const submitted = await client.submitOperation("inference", operationId, { schema_version: "1.0", package_id: summary.package_id, run_id: runId, rag_mode: "on", options: { temperature: 0, seed: 42, context_tokens: 8192, max_output_tokens: 2048, think: false } }, 600); setOperation(submitted); const completed = await awaitOperation(client, submitted, pollIntervalMs, setOperation);
      if (completed.status !== "succeeded" || !completed.result) throw new Error(completed.failure ? `${completed.failure.code}: ${completed.failure.message}` : `Inference operation ended as ${completed.status}`); if (completed.result.artifact_id !== runId || completed.result.artifact_type !== "inference") throw new Error("Durable operation returned an unexpected artifact identity.");
      markStage(activeStage++, "complete"); markStage(activeStage, "running"); const inference = await client.getInferenceRun(runId); if (inference.run_id !== runId || inference.package_id !== summary.package_id || inference.package_sha256 !== summary.package_sha256) throw new Error("Fresh inference artifact is not bound to the generated input package."); setArtifact(inference); markStage(activeStage, inference.status === "accepted" && inference.validation?.passed ? "complete" : "failed");
    } catch (caught) {
      markStage(activeStage, "failed"); let message = failureMessage(caught);
      if (ownedExperiment?.lifecycle_state === "running") { try { await client.stopLoad(ownedExperiment.experiment_id, MUTATION_APPROVAL); } catch (cleanupError) { message += ` Cleanup failed: ${failureMessage(cleanupError)}`; } }
      setError(message);
    } finally { setBusy(false); }
  }

  async function applyRecommendations() {
    if (resultKey || !analysis || !analysisContext || !recommendationPlan.configuration || recommendationPlan.error || !validatedAnalysis || recommendationsApplied || busy || applying) return;
    const confirmation = [`Apply deterministic recommendations from ${analysis.analysis_id}?`, "", ...recommendationPlan.changes.map((item) => `${item.resource.replaceAll("_", " ")}: ${item.current_value} → ${item.recommended_value}`), "", "This will update the current Kubernetes workload and verify its rollout."].join("\n");
    if (!window.confirm(confirmation)) return;
    const target = recommendationPlan.configuration;
    setDraftMessage(null);
    setApplyPhase("checking"); setApplyError(null);
    try {
      const current = await client.getWorkload();
      if (!workloadIdentityMatches(current.identity, analysisContext.identity)) throw new Error("The workload identity changed after analysis; recommendations are stale.");
      if (!resourcesMatch(current, analysisContext.configuration)) throw new Error("The workload configuration changed after analysis; recommendations are stale.");
      setApplyPhase("updating");
      await client.deployWorkload(target, MUTATION_APPROVAL);
      setApplyPhase("rollout");
      const rollout = await awaitRollout(client, target, pollIntervalMs);
      if (!workloadIdentityMatches(rollout.identity, analysisContext.identity)) throw new Error("The workload identity changed during the recommended rollout.");
      if (rollout.pods.some((pod) => pod.restart_count !== 0)) throw new Error("A Pod restarted during the recommended rollout; configuration synchronization stopped.");
      const applied = configurationFromSnapshot(rollout);
      if (!applied || !resourcesMatch(rollout, target)) throw new Error("The recommended workload configuration was not verified after rollout.");
      setCustomResources(resourceDefaults(applied)); setResourcePreset("custom"); setAppliedAnalysisId(analysis.analysis_id); setAnalysisContext({ ...analysisContext, configuration: applied });
    } catch (caught) {
      setApplyError(failureMessage(caught));
    } finally { setApplyPhase("idle"); }
  }

  function loadRecommendationDraft() {
    if (!recommendationPlan.configuration || busy || applying || resultKey) return;
    const draft = resourceDefaults(recommendationPlan.configuration);
    setCustomResources(draft);
    setResourcePreset("custom");
    setDraftMessage("Recommendations loaded into Custom resources for the next trial.");
  }

  const displayedArtifact = historicalResult?.artifact ?? artifact;
  const displayedAnalysis = historicalResult?.analysis ?? analysis;
  const displayedObservation = historicalResult?.observation ?? observation;
  const displayedEvidence = historicalResult?.evidence ?? evidence;
  const requested = historicalResult ? null : experiment?.workload_configuration ?? null;
  const validationState = displayedArtifact?.validation ? displayedArtifact.validation.passed ? "PASSED" : "REJECTED" : displayedArtifact?.status === "failed" ? "FAILED" : "NOT RUN";
  const validationLabel = validationState === "PASSED" ? "VALIDATED" : validationState;
  const applyStatus = applyPhase === "checking" ? "Confirming the current workload identity and analyzed configuration."
    : applyPhase === "updating" ? "Submitting the explicitly approved Kubernetes resource update."
      : applyPhase === "rollout" ? "Waiting for the updated Deployment rollout to become ready."
        : null;
  const applyLabel = applyPhase === "checking" ? "Checking workload…"
    : applyPhase === "updating" ? "Applying resources…"
      : applyPhase === "rollout" ? "Verifying rollout…"
        : recommendationsApplied ? "Configuration Applied" : "Apply Configuration";
  const lastLoadSummary = experiment?.load_summary;
  const displayedEstimate = experiment
    ? experiment.load_configuration.request_rate * experiment.load_configuration.duration_seconds
    : estimatedRequests;
  const activeStage = stages.find((stage) => stage.state === "running");
  const completedStages = stages.filter((stage) => stage.state === "complete").length;
  return <main data-theme={theme}>
    <div className="ambient-backdrop" aria-hidden="true" />
    <header className="hero">
      <div className="hero-brand">
        <span className="app-mark"><TitleIcon name="app" /></span>
        <div>
          <h1>Kubernetes LLM Experiment Playground</h1>
          <p className="lede">Configure Kubernetes resources, run controlled load tests, and analyze results with Qwen3.</p>
        </div>
      </div>
      <div className="header-controls">
        <button className="glass-button" onClick={() => setHistoryOpen(true)}>
          <TitleIcon name="history" />History
        </button>
        <button className="glass-button" onClick={toggleTheme} aria-label={theme === "dark" ? "Switch to light mode" : "Switch to dark mode"}>
          <TitleIcon name={theme === "dark" ? "sun" : "moon"} />{theme === "dark" ? "Light mode" : "Dark mode"}
        </button>
      </div>
    </header>
    {resultKey && !historicalResult && <div className="history-banner panel">
      <p role={resultError ? "alert" : "status"}>{resultError ?? "Opening saved result…"}</p>
      <button className="glass-button" onClick={() => setResultView(null, null)}>Return to workspace</button>
    </div>}
    {historicalResult && <div className="history-banner panel" role="status">
      <div><strong>Viewing saved result</strong><small>{historicalResult.artifact.run_id} · {historicalResult.artifact.requested_at}</small></div>
      <button className="glass-button" onClick={() => setResultView(null, null)}>Return to workspace</button>
    </div>}
    <div className="dashboard-grid">
      <div className="workspace">
        {!historicalResult && <section className="panel experiments-panel" aria-labelledby="experiments-heading">
          <div className="panel-heading"><PanelTitle icon="experiments" id="experiments-heading">Experiments</PanelTitle>
            <span className="workload-label">{target ? `${target.cluster} · ${target.namespace}/${target.deployment_name}` : "Target identity unavailable"}</span>
          </div>
          <fieldset className="experiment-settings" aria-label="Experiment configuration" disabled={busy || applying}>
            <section className="selector-panel" aria-labelledby="resources-heading"><div className="panel-heading"><PanelTitle icon="resources" id="resources-heading" as="h3">Application Resources</PanelTitle></div><PresetSelector name="resources" value={resourcePreset} options={RESOURCE_OPTIONS} onChange={selectResources} /><div className="parameter-panel">{resourcePreset === "custom" ? <div className="parameter-grid editable"><NumericField label="CPU Request" value={customResources.cpuRequest} unit="m" error={resourceErrors.cpuRequest} onChange={(value) => setCustomResources((current) => ({ ...current, cpuRequest: value }))} /><NumericField label="CPU Limit" value={customResources.cpuLimit} unit="m" error={resourceErrors.cpuLimit} onChange={(value) => setCustomResources((current) => ({ ...current, cpuLimit: value }))} /><NumericField label="Memory Request" value={customResources.memoryRequest} unit="MiB" error={resourceErrors.memoryRequest} onChange={(value) => setCustomResources((current) => ({ ...current, memoryRequest: value }))} /><NumericField label="Memory Limit" value={customResources.memoryLimit} unit="MiB" error={resourceErrors.memoryLimit} onChange={(value) => setCustomResources((current) => ({ ...current, memoryLimit: value }))} /><NumericField label="Replicas" value={customResources.replicas} unit="pods" error={resourceErrors.replicas} onChange={(value) => setCustomResources((current) => ({ ...current, replicas: value }))} /></div> : <ResourceValues configuration={selectedResources} />}</div></section>
            <section className="selector-panel" aria-labelledby="load-heading"><div className="panel-heading"><PanelTitle icon="load" id="load-heading" as="h3">Load Experiment</PanelTitle><span className={`status-pill ${experiment?.lifecycle_state ?? "idle"}`}>{experiment?.lifecycle_state ?? "not started"}</span></div><PresetSelector name="load" value={loadPreset} options={LOAD_OPTIONS} onChange={selectLoad} /><div className="parameter-panel">{loadPreset === "custom" ? <div className="parameter-grid editable load-parameters"><NumericField label="Request Rate" value={customLoad.requestRate} unit="req/s" error={loadErrors.requestRate} integer={false} onChange={(value) => setCustomLoad((current) => ({ ...current, requestRate: value }))} /><NumericField label="Concurrency" value={customLoad.concurrency} unit="workers" error={loadErrors.concurrency} onChange={(value) => setCustomLoad((current) => ({ ...current, concurrency: value }))} /><NumericField label="Duration" value={customLoad.durationSeconds} unit="seconds" error={loadErrors.durationSeconds} onChange={(value) => setCustomLoad((current) => ({ ...current, durationSeconds: value }))} /></div> : <LoadValues configuration={selectedLoad} />}</div><span className="load-mode">Traffic mode <strong>{selectedLoad.workload_mode}</strong></span></section>
          </fieldset>
          <div className="run-summary" aria-label="Load run summary">
            <strong>Load requests</strong>
            <span className="summary-metric"><small>Estimated</small><strong>{invalidConfiguration && !experiment ? "—" : displayedEstimate}</strong> scheduled</span>
            {lastLoadSummary ? <>
              <span className="summary-metric"><small>Actual</small><strong>{lastLoadSummary.requests_completed}</strong> completed</span>
              <span className="summary-metric"><strong>{lastLoadSummary.requests_succeeded}</strong> succeeded</span>
              <span className="summary-metric"><strong>{lastLoadSummary.request_failures}</strong> failed</span>
              <span className="summary-metric"><strong>{lastLoadSummary.request_timeouts}</strong> timed out</span>
            </> : experiment && <span className="summary-progress">Actual counts pending · {experiment.lifecycle_state}</span>}
          </div>
          <div className="experiment-action">
            {busy ? stages[3].state === "running"
              ? <RunCountdown experiment={experiment} />
              : <p className="run-progress" role="status">{activeStage?.label ?? "Preparing experiment…"}<span>{completedStages} / {stages.length} steps complete</span></p>
              : <>
                <button className="glass-button run-button" onClick={executeExperiment} disabled={invalidConfiguration || applying || Boolean(resultKey)}>
                  <TitleIcon name="play" />Execute Experiment
                </button>
                <div className="execute-context"><strong>Start a bounded load experiment</strong><small>Authorizes the displayed resources and one bounded load run on the configured workload.</small></div>
              </>}
          </div>
          {error && <div className="error-banner" role="alert">{error}</div>}
        </section>}
        <section className="panel answer-panel" id="result" aria-labelledby="answer-heading">
          <div className="panel-heading">
            <PanelTitle icon="answer" id="answer-heading">LLM Answer + Evidence</PanelTitle>
            <div className="answer-metadata">
              {displayedArtifact && <span>{displayedArtifact.model_name}</span>}
              <span className={`validation ${validationState.toLowerCase().replace(" ", "-")}`}>{validationLabel}</span>
            </div>
          </div>
          <div className="answer-grid">
            <div className="answer-main">
              <LLMAnswer analysis={displayedAnalysis} artifact={displayedArtifact} evidence={displayedEvidence} />
            </div>
            <div className="evidence-rail">
            {displayedEvidence ? <EvidenceSources evidence={displayedEvidence} observation={displayedObservation} analysis={displayedAnalysis} requested={requested} />
              : <section className="evidence-panel" aria-labelledby="evidence-heading">
                <div className="panel-heading"><PanelTitle as="h3" icon="evidence" id="evidence-heading">Evidence &amp; Sources</PanelTitle></div>
                <p className="empty">Observed metrics and retrieved knowledge appear here as the pipeline completes.</p>
              </section>}
              {!historicalResult && <div className="apply-action">
                {draftMessage && <p className="apply-success" role="status">{draftMessage}</p>}
                <button className="glass-button apply-button" onClick={loadRecommendationDraft}
                  disabled={busy || applying || recommendationsApplied || Boolean(resultKey) || !recommendationPlan.configuration}>
                  <TitleIcon name="resources" />Apply Recommendations
                </button>
                <small>Loads values into Custom for the next trial.</small>
                {(recommendationPlan.configuration || applying || recommendationsApplied) && <div className="workload-apply">
                  {applyError && <p className="error-banner" role="alert">{applyError}</p>}
                  {applyStatus && <p className="muted" role="status">{applyStatus}</p>}
                  {recommendationsApplied && <p className="apply-success" role="status">Configuration applied and rollout verified.</p>}
                  <button className="glass-button" onClick={applyRecommendations}
                    disabled={busy || applying || recommendationsApplied || Boolean(resultKey) || Boolean(recommendationPlan.error)}>{applyLabel}</button>
                  {!recommendationsApplied && <small>Updates the Kubernetes workload immediately after confirmation.</small>}
                </div>}
              </div>}
            </div>
          </div>
        </section>
        <section className="panel graphs-panel" aria-labelledby="graphs-heading">
          <div className="panel-heading"><PanelTitle icon="graphs" id="graphs-heading">Graphs</PanelTitle></div>
          <MetricsCharts observation={displayedObservation} requested={requested} analysis={displayedAnalysis} liveDurationSeconds={liveDuration}
            live={historicalResult ? null : liveMetrics} workload={runWorkload}
            livePending={!historicalResult && busy && stages[3].state === "running"} liveError={historicalResult || displayedObservation ? null : liveError} />
        </section>
      </div>
      <aside className="panel pipeline-panel" aria-labelledby="pipeline-heading">
        <div className="panel-heading"><PanelTitle icon="pipeline" id="pipeline-heading">Pipeline</PanelTitle><span className="count">10 steps</span></div>
        {historicalResult && <p className="muted">Saved results are opened from immutable artifacts. This board shows the current session.</p>}
        <ol className="pipeline-timeline" aria-label="Pipeline progress">
          {stages.map((stage) => <li className={`timeline-stage ${stage.state}`} key={stage.label}
            aria-current={stage.state === "running" ? "step" : undefined}>
            <span className="timeline-node" aria-hidden="true"><i /></span>
            <div className="timeline-card">
              <span className="timeline-label">{stage.label}</span>
              <span className="timeline-status sr-only">{stage.state}</span>
            </div>
          </li>)}
        </ol>
        <div className="pipeline-legend">
          {[["complete", "Completed"], ["running", "Running"], ["waiting", "Waiting"], ["failed", "Failed"]].map(([state, label]) => (
            <span className={state} key={state}><i aria-hidden="true" />{label}</span>
          ))}
        </div>
        {operation && !historicalResult && <p className="operation-progress muted">{operation.progress.message}</p>}
      </aside>
    </div>
    {historyOpen && <RunHistory client={client} onClose={() => setHistoryOpen(false)}
      onResult={(result, key) => { setResultView(result, key); setHistoryOpen(false); }} />}
  </main>;
}
