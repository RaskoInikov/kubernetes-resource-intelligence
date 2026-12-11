import { useState, type ReactNode } from "react";
import { ApiError, api, type PipelineApi } from "./api";
import type {
  AnalysisReport,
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
import { EvidenceContent, MetricsCharts } from "./visualization";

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

type TitleIconName = "app" | "experiments" | "analysis" | "resources" | "load" | "pipeline" | "answer" | "graphs" | "evidence";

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
    evidence: <><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20V3H6.5A2.5 2.5 0 0 0 4 5.5z" /><path d="M8 7h8M8 11h6" /></>,
  };
  return <svg className="title-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">{paths[name]}</svg>;
}

function PanelTitle({ icon, id, children }: { icon: TitleIconName; id?: string; children: ReactNode }) {
  return <h2 id={id} className="title-with-icon"><TitleIcon name={icon} />{children}</h2>;
}

function StageIcon({ index }: { index: number }) {
  const paths: ReactNode[] = [
    <><path d="M4 12h3l2-4 3 8 2-4h6" /><path d="M4 5h16v14H4z" /></>,
    <><path d="M4 7h10M4 17h16M14 7h6M10 4v6M15 14v6" /></>,
    <><path d="M5 12 10 17 20 7" /><circle cx="12" cy="12" r="9" /></>,
    <><path d="M12 14 16 10" /><path d="M4 19a9 9 0 1 1 16 0" /></>,
    <><ellipse cx="12" cy="5" rx="8" ry="3" /><path d="M4 5v6c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 11v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6" /></>,
    <><path d="M4 19V9M10 19V5M16 19v-7M22 19H2" /></>,
    <><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20V3H6.5A2.5 2.5 0 0 0 4 5.5z" /><path d="M8 7h8M8 11h6" /></>,
    <><path d="M6 3h9l4 4v14H6zM14 3v5h5M9 13h6M9 17h4" /></>,
    <><path d="M12 3 14 8l5 2-5 2-2 5-2-5-5-2 5-2z" /><path d="m18 16 1 2 2 1-2 1-1 2-1-2-2-1 2-1z" /></>,
    <><path d="M12 3 20 7v5c0 5-3.4 8-8 9-4.6-1-8-4-8-9V7z" /><path d="m8.5 12 2.2 2.2 4.8-4.8" /></>,
  ];
  return <svg className="stage-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">{paths[index]}</svg>;
}

function ResourceValues({ configuration }: { configuration: WorkloadConfiguration }) {
  return <dl className="parameter-grid"><div><dt>CPU Request</dt><dd>{configuration.cpu_request}</dd></div><div><dt>CPU Limit</dt><dd>{configuration.cpu_limit}</dd></div><div><dt>Memory Request</dt><dd>{configuration.memory_request}</dd></div><div><dt>Memory Limit</dt><dd>{configuration.memory_limit}</dd></div><div><dt>Replicas</dt><dd>{configuration.replicas}</dd></div></dl>;
}

function LoadValues({ configuration }: { configuration: LoadConfiguration }) {
  return <dl className="parameter-grid load-parameters"><div><dt>Request Rate</dt><dd>{configuration.request_rate} req/s</dd></div><div><dt>Concurrency</dt><dd>{configuration.concurrency}</dd></div><div><dt>Duration</dt><dd>{configuration.duration_seconds}s</dd></div></dl>;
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

export function LLMAnswer({ analysis, artifact }: { analysis: AnalysisReport | null; artifact: InferenceRunArtifact | null }) {
  const scenarios = [...new Set((analysis?.conditions ?? []).map((condition) => condition.condition_type))];
  const conditionIds = new Set((analysis?.conditions ?? []).map((condition) => condition.condition_id));
  const acceptedCandidate = artifact?.status === "accepted" && artifact.candidate && artifact.validation?.passed ? artifact.candidate : null;
  const rootCauses = [...new Set((acceptedCandidate?.problems ?? []).filter((problem) => conditionIds.has(problem.condition_id)).map((problem) => problem.explanation).filter(Boolean))];
  const recommendations = (analysis?.recommendations ?? []).flatMap((recommendation) => {
    const generated = acceptedCandidate?.recommendations.find((item) => item.recommendation_id === recommendation.recommendation_id);
    if (!generated) return [{ recommendation, explanation: recommendation.rationale }];
    return generated.resource === recommendation.resource
      && generated.current_value === recommendation.current_value
      && generated.recommended_value === recommendation.recommended_value
      ? [{ recommendation, explanation: generated?.explanation ?? recommendation.rationale }]
      : [];
  });
  return <div className="answer-copy">
    {!artifact && <p className="empty">Complete an approved experiment to generate a new, source-bound Qwen3 explanation.</p>}
    {artifact && !acceptedCandidate && <div className="untrusted" role="status"><strong>No validated answer is available.</strong><p>{artifact.failure?.message ?? artifact.validation?.issues.map((issue) => issue.message).join("; ") ?? "The generated output was rejected by independent validation."}</p></div>}
    {acceptedCandidate && <p className="summary">{acceptedCandidate.workload_explanation ?? acceptedCandidate.summary}</p>}
    {scenarios.length > 0 && <div className="scenario-row" aria-label="Detected scenarios">{scenarios.map((scenario) => <span className="scenario-tag" key={scenario}>{scenario.replaceAll("_", " ")}</span>)}</div>}
    {analysis && scenarios.length === 0 && <p className="muted">No deterministic scenario was detected for this workload.</p>}
    {analysis && analysis.conditions.length > 0 && <section className="root-cause"><h3>Root Cause</h3>{rootCauses.length ? rootCauses.map((explanation) => <p key={explanation}>{explanation}</p>) : <p className="muted">Validated model explanation unavailable.</p>}</section>}
    {recommendations.length > 0 && <section className="recommendation-section"><h3>Recommendation</h3>{recommendations.map(({ recommendation, explanation }) => <div className="answer-recommendation" key={recommendation.recommendation_id}><p>{explanation}</p><p className="recommendation-value"><strong>{recommendation.resource.replaceAll("_", " ")}</strong> {recommendation.current_value} → {recommendation.recommended_value}</p></div>)}</section>}
    {analysis && recommendations.length === 0 && <p className="muted">No deterministic resource recommendation was produced for this workload.</p>}
  </div>;
}

export function EvidenceSources({ evidence, observation = null, analysis = null, requested = null }: { evidence: OperationalEvidencePackage; observation?: ObservationSnapshot | null; analysis?: AnalysisReport | null; requested?: WorkloadConfiguration | null }) {
  const hits = evidence.bundles.flatMap((bundle) => bundle.retrieval.hits.map((hit) => ({ query: bundle.query, hit })));
  return <section className="panel dashboard-panel evidence-panel" aria-labelledby="evidence-heading"><div className="panel-heading"><PanelTitle icon="evidence" id="evidence-heading">Evidence &amp; Sources</PanelTitle><span className="count">{hits.length} retrieved</span></div>
    <EvidenceContent evidence={evidence} observation={observation} analysis={analysis} requested={requested} />
  </section>;
}

export function App({ client = api, pollIntervalMs = 1_000, scrapeWaitMs = 16_000 }: { client?: PipelineApi; pollIntervalMs?: number; scrapeWaitMs?: number }) {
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
    if (invalidConfiguration) return;
    setBusy(true); setError(null); setApplyError(null); setAppliedAnalysisId(null); setAnalysisContext(null); setExperiment(null); setObservation(null); setAnalysis(null); setEvidence(null); setInput(null); setOperation(null); setArtifact(null); setStages(initialStages());
    let activeStage = 0; let ownedExperiment: ExperimentRecord | null = null;
    try {
      markStage(activeStage, "running"); const readiness = await client.readiness();
      if (readiness.status !== "ready") { const unavailable = readiness.checks.filter((check) => check.status !== "ready").map((check) => `${check.name}: ${check.message}`).join("; "); throw new Error(`Dependencies are not ready${unavailable ? ` — ${unavailable}` : ""}`); }
      markStage(activeStage++, "complete"); markStage(activeStage, "running"); await client.deployWorkload(selectedResources, MUTATION_APPROVAL);
      markStage(activeStage++, "complete"); markStage(activeStage, "running"); const rollout = await awaitRollout(client, selectedResources, pollIntervalMs); const baselineRestarts = new Map(rollout.pods.map((pod) => [pod.uid, pod.restart_count as number]));
      if (baselineRestarts.size !== rollout.pods.length) throw new Error("Workload rollout returned duplicate Pod identities.");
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
    if (!analysis || !analysisContext || !recommendationPlan.configuration || recommendationPlan.error || !validatedAnalysis || recommendationsApplied || busy || applying) return;
    const confirmation = [`Apply deterministic recommendations from ${analysis.analysis_id}?`, "", ...recommendationPlan.changes.map((item) => `${item.resource.replaceAll("_", " ")}: ${item.current_value} → ${item.recommended_value}`), "", "This will update the current Kubernetes workload and verify its rollout."].join("\n");
    if (!window.confirm(confirmation)) return;
    const target = recommendationPlan.configuration;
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

  const validationState = artifact?.validation ? artifact.validation.passed ? "PASSED" : "REJECTED" : artifact?.status === "failed" ? "FAILED" : "NOT RUN";
  const validationLabel = validationState === "PASSED" ? "VALIDATED" : validationState;
  const applyStatus = applyPhase === "checking" ? "Confirming the current workload identity and analyzed configuration."
    : applyPhase === "updating" ? "Submitting the explicitly approved Kubernetes resource update."
      : applyPhase === "rollout" ? "Waiting for the updated Deployment rollout to become ready."
        : null;
  const applyLabel = applyPhase === "checking" ? "Checking workload…"
    : applyPhase === "updating" ? "Applying resources…"
      : applyPhase === "rollout" ? "Verifying rollout…"
        : recommendationsApplied ? "Configuration Applied" : "Apply Configuration";
  return <main><header className="hero"><div><h1 className="title-with-icon"><TitleIcon name="app" />Kubernetes LLM Experiment Playground</h1><p className="lede">Configure Kubernetes resources, run controlled load tests, and analyze results with Qwen3.</p></div></header>
    <div className="dashboard-grid">
      <div className="dashboard-column experiments-column">
        <header className="column-heading"><PanelTitle icon="experiments">Experiments</PanelTitle></header>
        <section className="panel dashboard-panel selector-panel" aria-labelledby="resources-heading"><div className="panel-heading"><PanelTitle icon="resources" id="resources-heading">Application Resources</PanelTitle></div><PresetSelector name="resources" value={resourcePreset} options={RESOURCE_OPTIONS} onChange={selectResources} /><div className="parameter-panel">{resourcePreset === "custom" ? <div className="parameter-grid editable"><NumericField label="CPU Request" value={customResources.cpuRequest} unit="millicores" error={resourceErrors.cpuRequest} onChange={(value) => setCustomResources((current) => ({ ...current, cpuRequest: value }))} /><NumericField label="CPU Limit" value={customResources.cpuLimit} unit="millicores" error={resourceErrors.cpuLimit} onChange={(value) => setCustomResources((current) => ({ ...current, cpuLimit: value }))} /><NumericField label="Memory Request" value={customResources.memoryRequest} unit="MiB" error={resourceErrors.memoryRequest} onChange={(value) => setCustomResources((current) => ({ ...current, memoryRequest: value }))} /><NumericField label="Memory Limit" value={customResources.memoryLimit} unit="MiB" error={resourceErrors.memoryLimit} onChange={(value) => setCustomResources((current) => ({ ...current, memoryLimit: value }))} /><NumericField label="Replicas" value={customResources.replicas} unit="pods" error={resourceErrors.replicas} onChange={(value) => setCustomResources((current) => ({ ...current, replicas: value }))} /></div> : <ResourceValues configuration={selectedResources} />}</div></section>
        <section className="panel dashboard-panel selector-panel" aria-labelledby="load-heading"><div className="panel-heading"><PanelTitle icon="load" id="load-heading">Load Experiment</PanelTitle><span className={`status-pill ${experiment?.lifecycle_state ?? "idle"}`}>{experiment?.lifecycle_state ?? "not started"}</span></div><PresetSelector name="load" value={loadPreset} options={LOAD_OPTIONS} onChange={selectLoad} /><div className="parameter-panel">{loadPreset === "custom" ? <div className="parameter-grid editable load-parameters"><NumericField label="Request Rate" value={customLoad.requestRate} unit="requests/second" error={loadErrors.requestRate} integer={false} onChange={(value) => setCustomLoad((current) => ({ ...current, requestRate: value }))} /><NumericField label="Concurrency" value={customLoad.concurrency} unit="workers" error={loadErrors.concurrency} onChange={(value) => setCustomLoad((current) => ({ ...current, concurrency: value }))} /><NumericField label="Duration" value={customLoad.durationSeconds} unit="seconds" error={loadErrors.durationSeconds} onChange={(value) => setCustomLoad((current) => ({ ...current, durationSeconds: value }))} /></div> : <LoadValues configuration={selectedLoad} />}</div><div className="run-summary" aria-label="Load run summary"><span className="summary-metric estimate"><small>Estimated</small><strong>{estimatedRequests}</strong> scheduled</span>{experiment?.load_summary ? <><span className="summary-divider" aria-hidden="true" /><span className="summary-metric measured"><small>Actual</small><strong>{experiment.load_summary.requests_completed}</strong> completed</span><span className="summary-metric measured"><strong>{experiment.load_summary.requests_succeeded}</strong> succeeded</span><span className="summary-metric measured"><strong>{experiment.load_summary.request_failures}</strong> failed</span><span className="summary-metric measured"><strong>{experiment.load_summary.request_timeouts}</strong> timed out</span></> : experiment ? <><span className="summary-divider" aria-hidden="true" /><span className="summary-progress">Actual counts pending · {experiment.lifecycle_state}</span></> : null}</div><div className="experiment-action"><button className="run-button" onClick={executeExperiment} disabled={busy || invalidConfiguration}>{busy ? "Experiment pipeline running…" : "Start Experiment & Analysis"}</button></div></section>
        <section className="panel dashboard-panel graphs-panel" aria-labelledby="graphs-heading"><div className="panel-heading"><PanelTitle icon="graphs" id="graphs-heading">Graphs</PanelTitle></div><MetricsCharts observation={observation} requested={experiment?.workload_configuration ?? null} /></section>
      </div>
      <div className="dashboard-column analysis-column">
        <header className="column-heading"><PanelTitle icon="analysis">Analysis</PanelTitle></header>
        <section className="panel dashboard-panel pipeline-panel" aria-labelledby="pipeline-heading"><div className="panel-heading"><PanelTitle icon="pipeline" id="pipeline-heading">Pipeline Board</PanelTitle></div><div className="pipeline-timeline" aria-label="Pipeline progress">{stages.map((stage, index) => <div className={`timeline-stage ${stage.state}`} key={stage.label}><span className="timeline-node">{index + 1}</span><span className="timeline-branch" aria-hidden="true" /><div className="timeline-card"><StageIcon index={index} /><span className="timeline-label">{stage.label}</span><strong className="timeline-status">{stage.state}</strong></div></div>)}</div>{error && <div className="error-banner" role="alert">{error}</div>}</section>
        <section className="panel dashboard-panel answer-panel" aria-labelledby="answer-heading"><div className="panel-heading"><PanelTitle icon="answer" id="answer-heading">LLM Answer</PanelTitle><span className={`validation ${validationState.toLowerCase().replace(" ", "-")}`}>{validationLabel}</span></div><LLMAnswer analysis={analysis} artifact={artifact} /><div className="apply-action">{applyError && <p className="apply-error" role="alert">{applyError}</p>}{applyStatus && <p className="apply-progress" role="status">{applyStatus}</p>}{recommendationsApplied && <p className="apply-success" role="status">Configuration applied and rollout verified.</p>}<button className="apply-button" onClick={applyRecommendations} disabled={busy || applying || recommendationsApplied || Boolean(recommendationPlan.error)}>{applyLabel}</button></div></section>
        {evidence ? <EvidenceSources evidence={evidence} observation={observation} analysis={analysis} requested={experiment?.workload_configuration ?? null} /> : <section className="panel dashboard-panel evidence-panel" aria-labelledby="evidence-heading"><div className="panel-heading"><PanelTitle icon="evidence" id="evidence-heading">Evidence &amp; Sources</PanelTitle><span className="count">0 retrieved</span></div><p className="empty">Run an experiment to retrieve observed facts and grounded knowledge.</p></section>}
      </div>
    </div>
  </main>;
}
