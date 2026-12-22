export type JsonObject = Record<string, unknown>;

export interface WorkloadConfiguration {
  schema_version: "1.0";
  cpu_request: string;
  cpu_limit: string;
  memory_request: string;
  memory_limit: string;
  replicas: number;
}

export interface LoadConfiguration {
  schema_version: "1.0";
  workload_mode: "cpu" | "memory" | "mixed";
  concurrency: number;
  request_rate: number;
  duration_seconds: number;
}

export interface LoadExecutionSummary extends JsonObject {
  schema_version: "1.1";
  execution_status: "completed" | "failed";
  execution_failure_reason: "stuck_worker" | null;
  exit_code: number;
  requests_started: number;
  requests_completed: number;
  requests_succeeded: number;
  request_failures: number;
  request_timeouts: number;
  stuck_workers: number;
}

export interface WorkloadIdentity {
  cluster: string;
  namespace: string;
  deployment_name: string;
  deployment_uid: string;
}

export interface MissingData {
  source: "kubernetes" | "prometheus";
  field: string;
  reason: string;
}

export interface WorkloadSnapshot extends JsonObject {
  observed_at: string;
  identity: WorkloadIdentity;
  deployment_resource_version: string;
  pods: Array<{ name: string; uid: string; ready: boolean | null; restart_count: number | null }>;
  container_resources: Array<{
    container_name: string;
    cpu_request: string | null;
    cpu_limit: string | null;
    memory_request: string | null;
    memory_limit: string | null;
  }>;
  missing_data: MissingData[];
}

export interface ExperimentRecord extends JsonObject {
  schema_version: "1.0" | "1.1" | "1.2";
  experiment_id: string;
  workload_configuration: WorkloadConfiguration;
  load_configuration: LoadConfiguration;
  lifecycle_state: "running" | "stopped" | "succeeded" | "failed";
  start_timestamp: string;
  job_uid: string | null;
  job_start_timestamp: string | null;
  end_timestamp: string | null;
  termination_reason: string | null;
  termination_message: string | null;
  termination_source: "kubernetes" | "controller" | null;
  load_summary: LoadExecutionSummary | null;
}

export interface MetricSample {
  timestamp: string;
  value: number;
}

export interface MetricSeries {
  metric_name: string;
  labels: Record<string, string>;
  unit: string;
  samples: MetricSample[];
}

export interface NormalizedMetricSeries {
  signal_name: string;
  source_metric_name: string;
  metric_kind: "counter" | "gauge" | "histogram_bucket" | "histogram_sum" | "histogram_count";
  unit: string;
  aggregation_scope: string;
  labels: Record<string, string>;
  samples: MetricSample[];
}

export interface RawMetricsSnapshot extends JsonObject {
  collected_at: string;
  interval_start: string;
  interval_end: string;
  identity: WorkloadIdentity;
  series: MetricSeries[];
  missing_data: MissingData[];
}

export interface ObservationSnapshot extends JsonObject {
  observation_id: string;
  created_at: string;
  quality_report: { status: string; issues: Array<Record<string, unknown>> };
  normalized_series: NormalizedMetricSeries[];
  workload_snapshot: WorkloadSnapshot;
  raw_metrics_snapshot: RawMetricsSnapshot;
  provenance: { source_digest_sha256: string };
}

export interface ObservationSummary extends JsonObject {
  observation_id: string;
  created_at: string;
  identity: WorkloadIdentity;
  interval_start: string;
  interval_end: string;
  quality_status: string;
  issue_count: number;
  normalized_series_count: number;
  sample_count: number;
}

export interface CalculatedStatistic extends JsonObject {
  statistic_id: string;
  name: string;
  value: number;
  unit: string;
  aggregation_scope: string;
  labels?: Record<string, string>;
  evidence_ids?: string[];
}

export interface DetectedCondition extends JsonObject {
  condition_id: string;
  condition_type: string;
  severity: "warning" | "critical";
  message: string;
  observed_value: number;
  threshold: number;
  statistic_ids?: string[];
  evidence_ids?: string[];
}

export interface ResourceRecommendation extends JsonObject {
  recommendation_id: string;
  resource: string;
  current_value: string;
  recommended_value: string;
  rationale: string;
  condition_ids?: string[];
  statistic_ids?: string[];
  evidence_ids?: string[];
  requires_approval: true;
}

export interface AnalysisEvidence extends JsonObject {
  evidence_id: string;
  source: "normalized_series" | "workload_configuration" | "quality_report";
  signal_name: string | null;
  resource_field: string | null;
  labels: Record<string, string>;
  interval_start: string | null;
  interval_end: string | null;
  sample_count: number;
  description: string;
}

export interface AnalysisReport extends JsonObject {
  analysis_id: string;
  observation_id: string;
  created_at: string;
  sufficiency: string;
  statistics: CalculatedStatistic[];
  conditions: DetectedCondition[];
  recommendations: ResourceRecommendation[];
  evidence?: AnalysisEvidence[];
  risks_and_uncertainties: string[];
}

export interface RetrievalHit {
  score: number;
  semantic_score: number | null;
  lexical_match_ratio: number | null;
  chunk: {
    chunk_id: string;
    point_id: string;
    document_id: string;
    document_title: string;
    section: string;
    verification_status: string;
    text: string;
    sources: Array<{ source_id: string; title: string; uri: string }>;
  };
}

export interface EvidenceBundle {
  query_id: string;
  query_kind: string;
  source_id?: string;
  condition_ids?: string[];
  statistic_ids?: string[];
  analysis_evidence_ids?: string[];
  query: string;
  retrieval: { hits: RetrievalHit[] };
}

export interface OperationalEvidencePackage extends JsonObject {
  analysis_id: string;
  observation_id: string;
  created_at: string;
  bundles: EvidenceBundle[];
}

export interface LLMInputPackage extends JsonObject {
  package_id: string;
  analysis_id: string;
  observation_id: string;
  created_at: string;
  sufficiency: string;
  retrieval_status: string;
  analysis_digest_sha256: string;
  operational_evidence_digest_sha256: string;
  statistics: CalculatedStatistic[];
  conditions: DetectedCondition[];
  recommendations: ResourceRecommendation[];
  risks_and_uncertainties: string[];
  retrieval_queries: unknown[];
  retrieval_hits: unknown[];
  evidence_excerpts: unknown[];
}

export interface LLMInputSummary extends JsonObject {
  package_id: string;
  created_at: string;
  analysis_id: string;
  observation_id: string;
  sufficiency: string;
  retrieval_status: string;
  statistic_count: number;
  condition_count: number;
  recommendation_count: number;
  uncertainty_count: number;
  query_count: number;
  hit_reference_count: number;
  excerpt_count: number;
  package_sha256: string;
}

export interface ReadinessCheck {
  name: string;
  status: "ready" | "not_ready";
  checked_at: string;
  message: string;
}

export interface ApiReadinessResponse extends JsonObject {
  schema_version: "1.0";
  status: "ready" | "not_ready";
  checks: ReadinessCheck[];
}

export type OperationType = "inference" | "quality_evaluation" | "effectiveness_evaluation";
export type OperationStatus = "queued" | "running" | "succeeded" | "failed" | "cancelled" | "timed_out";

export interface BackendOperation extends JsonObject {
  schema_version: "1.0";
  operation_id: string;
  idempotency_key: string;
  operation_type: OperationType;
  status: OperationStatus;
  created_at: string;
  started_at: string | null;
  ended_at: string | null;
  deadline_at: string;
  timeout_seconds: number;
  request_sha256: string;
  progress: { completed: number; total: number; message: string };
  cancel_requested_at: string | null;
  recovery_count: number;
  revision: number;
  result: { artifact_type: string; artifact_id: string; artifact_sha256: string } | null;
  failure: { code: string; message: string } | null;
}

export interface GeneratedCitation {
  source: "analysis_evidence" | "knowledge_chunk";
  source_id: string;
}

export interface LLMOutputCandidate extends JsonObject {
  run_id: string;
  package_id: string;
  package_sha256: string;
  rag_mode: "on" | "off";
  summary: string;
  workload_explanation?: string;
  workload_citations?: GeneratedCitation[];
  problems: Array<{
    condition_id: string;
    explanation: string;
    numerical_claims: Array<{
      claim_id: string;
      statistic_id: string;
      value: number;
      unit: string;
    }>;
    citations: GeneratedCitation[];
  }>;
  recommendations: Array<{
    recommendation_id: string;
    explanation: string;
    resource: string;
    current_value: string;
    recommended_value: string;
    citations: GeneratedCitation[];
  }>;
  uncertainties: Array<{
    uncertainty_id: string;
    source_text: string;
    explanation: string;
  }>;
  approval_required: true;
}

export interface LLMValidationReport extends JsonObject {
  validator_version: "1.0";
  run_id: string;
  package_id: string;
  package_sha256: string;
  candidate_sha256: string;
  validated_at: string;
  passed: boolean;
  issues: Array<{ code: string; location: string; message: string }>;
}

export interface InferenceRunArtifact extends JsonObject {
  run_id: string;
  status: "accepted" | "rejected" | "failed";
  requested_at: string;
  started_at: string;
  ended_at: string;
  package_id: string;
  package_sha256: string;
  rag_mode: "on" | "off";
  ollama_url: string;
  model_name: string;
  model_digest: string | null;
  prompt_sha256: string;
  raw_response_sha256: string | null;
  prompt_eval_count: number | null;
  eval_count: number | null;
  total_duration_ns: number | null;
  candidate: LLMOutputCandidate | null;
  validation: LLMValidationReport | null;
  accepted_output: {
    candidate_sha256: string;
    validation_sha256: string;
  } | null;
  failure: { code: string; message: string } | null;
}

export interface OperationPage extends JsonObject {
  operations: BackendOperation[];
  next_cursor: string | null;
}

export interface ArtifactEntry extends JsonObject {
  artifact_key: string;
  root_id: string;
  relative_path: string;
  artifact_type: string;
  artifact_id: string;
  schema_version: string | null;
  created_at: string | null;
  status: string | null;
  validation_status: "valid" | "invalid" | "unsupported";
  content_sha256: string;
  payload_sha256?: string | null;
  source_sha256?: string | null;
  validation_error: string | null;
}

export interface ArtifactPage extends JsonObject {
  entries: ArtifactEntry[];
  next_cursor: string | null;
}

export interface ArtifactInspection extends JsonObject {
  entry: ArtifactEntry;
  content: unknown;
}

export interface LineageGraph extends JsonObject {
  catalog_id: string;
  source_scan_sha256: string;
  node_keys: string[];
  edges: Array<{ child_key: string; parent_key: string | null; relationship: string; validation_status: string; digest_kind: "content" | "payload" | "source"; expected_sha256: string }>;
  issues: Array<{ code: string; message: string; artifact_key: string | null; related_artifact_key: string | null }>;
  valid: boolean;
}

export interface LineageTraversal extends JsonObject {
  start_key: string;
  direction: "ancestors" | "descendants";
  node_keys: string[];
}
