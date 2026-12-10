# Data Contracts

All persisted contracts must be versioned.

## WorkloadConfiguration
- Schema version
- CPU request and limit
- Memory request and limit
- Replica count

CPU and memory requests must not exceed their corresponding limits. Quantities
use Kubernetes CPU (`m` or cores) and binary memory (`Ki`, `Mi`, `Gi`) units.

## LoadConfiguration
- Schema version
- Workload mode: `cpu`, `memory`, or `mixed`
- Positive integer concurrency
- Positive request rate in requests per second
- Positive duration in seconds

The generator keeps at most `concurrency` requests in flight. Scheduled arrivals
are skipped while all workers are occupied rather than accumulated in an
unbounded queue. It stops scheduling at the configured duration, and each
request timeout is capped by the remaining experiment time.

Every normally configured run writes one final JSON execution summary to stdout
and to its explicit Kubernetes termination log. Schema `1.1` contains
`execution_status`, optional `execution_failure_reason`, `exit_code`,
`requests_started`, `requests_completed`, `requests_succeeded`,
`request_failures`, `request_timeouts`, and `stuck_workers`. Timeouts are not
included in request failures, and a worker that has not returned after the
bounded shutdown grace is not counted as a completed request.

Request failures and timeouts are measured client outcomes rather than
load-generator execution failures. A run with no stuck worker has
`execution_status: completed` and exits 0 even when those measured counts are
nonzero. A stuck worker has `execution_status: failed`, reason `stuck_worker`,
and exit 4. Configuration/termination-log errors remain ordinary process
errors. Every nonzero exit remains a failed Kubernetes Job and an invalid M14
trial. Retained schema-1.0 summaries preserve the former diagnostic exit
semantics and remain historical evidence; they are not valid schema-1.1 client
outcome evidence for a new completed trial.

## ExperimentRecord
- Schema version (`1.2` adds load execution summary evidence; retained `1.0`
  and `1.1` artifacts remain readable)
- Experiment ID
- Workload configuration
- Load configuration
- Controller submission timestamp, Kubernetes Job start timestamp, and terminal
  timestamp
- Lifecycle state: `running`, `stopped`, `succeeded`, or `failed`
- Kubernetes Job UID
- Terminal reason, optional terminal message, and termination source
- Schema-1.1 load execution summary for new terminal Jobs

Experiment IDs are lowercase DNS-label-safe identifiers. A running record has no
end timestamp or termination fields. Version 1.1 terminal records have a UTC end
timestamp, non-empty reason, and source (`kubernetes` or `controller`). Successful
and failed Job timestamps and reasons come from Job status conditions, with
`completionTime` preferred for success. Explicit stop and submission failure use
the controller clock and stable reasons `UserStopped` and `SubmissionFailed`.
The submission timestamp is immutable; `job_start_timestamp` records Kubernetes
`status.startTime` when it becomes available.

For a schema-1.2 succeeded record, the controller also requires exactly one
Job-owned Pod and a schema-valid termination-log summary. Its exit code must be
zero, its execution status must be `completed`, and its counts must be
internally consistent. Missing or contradictory client evidence prevents a new
successful experiment artifact. Failed/stopped records may lack a summary when
the generator never reached its final emission; their lifecycle remains
invalid for M14.

## WorkloadSnapshot
- Schema version and UTC observation timestamp
- Cluster, namespace, Deployment name, and Deployment UID identity
- Deployment UID and resourceVersion
- Pod identities
- Container resources
- Readiness and restarts
- Kubernetes events
- Explicit missing-data entries for absent optional observations

## RawMetricsSnapshot
- Schema version, Prometheus source, and workload identity
- UTC collection timestamp and observation interval
- Metric name, labels, units
- Timestamped samples
- Explicit missing-data entries for expected source families with no series

M2 source series and units are:

- `container_cpu_usage_seconds_total`: cumulative CPU seconds per container.
- `container_cpu_cfs_periods_total`: cumulative CFS periods per container.
- `container_cpu_cfs_throttled_periods_total`: cumulative throttled CFS periods.
- `container_cpu_cfs_throttled_seconds_total`: cumulative throttled seconds.
- `container_memory_working_set_bytes`: working-set bytes per container.
- `kri_http_requests_total`: cumulative requests by method, route, and status.
- `kri_http_request_errors_total`: cumulative HTTP 4xx/5xx requests.
- `kri_http_request_duration_seconds`: request-duration histogram in seconds.

Prometheus-derived rates remain derived values, not raw observations. M2 stores
the source series in Prometheus; M3 will retrieve them into this snapshot contract.

M3 collectors never manufacture samples. A missing-data entry identifies the
source, field or metric family, and reason. Collector transport/protocol errors
fail the collection; a successful empty Prometheus result is recorded as
missing data. Raw metric values are finite numbers and sample timestamps are UTC.
Prometheus range evaluation timestamps and stored interval boundaries use the
service's millisecond precision so legitimate boundary samples remain inside
their declared interval.

## ObservationSnapshot
- Schema version, safe observation ID, and UTC creation timestamp
- Embedded raw `WorkloadSnapshot` and `RawMetricsSnapshot`
- Deterministically ordered normalized time series with canonical signal name,
  source metric, metric kind, unit, aggregation scope, stable labels, and the
  unchanged source samples
- Versioned data quality report with `complete`, `degraded`, or `insufficient`
  status and structured severity/code/source/field/message issues
- Versioned provenance with source schema versions/timestamps, builder version,
  and a SHA-256 digest of the canonical raw inputs

Normalization is structural. It removes incidental scrape/runtime labels from
the normalized view but preserves them in the embedded raw snapshot. It does
not calculate rates, aggregate Pods or containers, repair counters, interpolate
gaps, or replace missing values. Replay rebuilds the normalized series, quality
report, and provenance from the embedded raw inputs and requires an exact match.

## AnalysisReport
- Schema version, safe analysis ID, observation ID, workload identity, and UTC
  creation timestamp
- Analyzer version, policy version, and source observation digest
- Data sufficiency: `sufficient`, `partial`, or `insufficient`
- Deterministic statistics with value, unit, aggregation scope, labels, and
  evidence IDs
- Detected resource conditions with severity, explicit threshold/comparison,
  statistic IDs, and evidence IDs
- Evidence records identifying normalized signal labels/sample intervals or
  Kubernetes resource fields
- Increase-only bounded recommendations with current/recommended/lower/upper
  Kubernetes quantities, condition/statistic/evidence IDs, rationale, and an
  explicit-approval requirement
- Risks and uncertainties, including M4 quality issues and unavailable required
  calculations

M5 uses policy version `1.1`: CPU throttling is detected at a throttled-period
ratio of 0.20, CPU limit saturation at peak/limit 0.90, memory limit pressure at
max/limit 0.90, and request mismatch at CPU-average/request or
memory-p95/request 1.20. Critical severity begins at throttling 0.50, limit
utilization 1.0, and request utilization 1.50; lower detected values are
warnings. CPU counter peaks coalesce repeated range evaluations and exclude the
first potentially partial update when later update intervals are available.
Recommendations never decrease a resource and never exceed twice its current
value. CPU recommendations round upward to 10m and memory recommendations to
1Mi. Resource statistics remain per Pod/container; only HTTP statistics
aggregate across Pods. Risks identify finite observation windows, limited
scrape resolution, findings within 5% of a decision boundary, and headroom
targets constrained by current limits. Recommendations also state that their
effects remain unvalidated until an approved post-change experiment.

## KnowledgeDocument
- Schema version, DNS-safe document ID, type, title, and semantic version
- Type: `kubernetes_documentation`, `diagnostic_runbook`, or
  `historical_incident`
- Verification status: `verified`, `needs_review`, or `deprecated`
- Verifier identity and UTC verification timestamp for verified documents
- Stable unique tags, concise summary, and complete Markdown content
- One or more explicit provenance records containing source ID/type, title,
  publisher, URI, source version, UTC access time, and verification notes

## KnowledgeRepositoryManifest
- Schema version, semantic repository version, and UTC release timestamp
- Deterministically ordered document entries containing all KnowledgeDocument
  metadata plus a repository-relative Markdown path and SHA-256 content digest
- Unique document IDs, paths, source IDs, and tags
- At least one registered document of every required M6 type

The M6 repository accepts only paths contained beneath its configured root,
requires `.md` files with a matching top-level title, validates exact content
digests, rejects unregistered Markdown, and never edits source documents while
loading or inspecting them. A `verified` entry must name its verifier and UTC
verification time. `needs_review` material cannot claim verification metadata.

## KnowledgeChunk
- Schema version, deterministic chunk ID and Qdrant point UUID
- Repository version, document ID/type/title/version, verification status, tags,
  and source provenance
- Section heading, zero-based ordinal, exact non-empty text, and SHA-256 digest
- Chunker version, embedder version, exact pretrained model name, and fixed
  vector dimension

## KnowledgeIndexSummary
- Collection name, repository version, index schema/chunker/embedder versions,
  and exact pretrained model name
- Vector dimension and distance metric
- Canonical document count, generated chunk count, upserted point count, and
  stale project-owned point deletion count

## KnowledgeIndexStatus
- Configured collection name and existence
- Existing collection vector dimension, distance metric, and point count
- No synthetic schema metadata when the collection is absent

## KnowledgeRetrievalResult
- Non-empty query and bounded result limit
- Repository, collection, index schema, and embedder versions
- Ordered hits with score, exact chunk identity/text/digest, document metadata,
  verification status, tags, section, and source provenance
- M8-reranked hits additionally retain the original semantic score and lexical
  match ratio; either both component scores are present or neither is

M7 retrieval returns only `verified` documents unless a future explicit
contract broadens that policy. Scores must be finite and non-increasing. Qdrant
payloads are validated back into KnowledgeChunk contracts; malformed or foreign
payloads never become retrieval evidence.

## OperationalEvidenceBundle
- Stable query ID and query kind (`recommendation` or `condition`)
- Source recommendation or condition-type identity
- Originating analysis/observation, condition, statistic, and analysis-evidence
  IDs
- Exact validated M7 retrieval result, including query, scores, chunks, source
  provenance, repository version, index schema, and embedding model

## OperationalEvidencePackage
- Retrieval schema/retriever version and UTC creation timestamp
- Analysis identity, observation identity, analysis source digest, and
  sufficiency
- Deterministically ordered evidence bundles; analyses without findings produce
  an explicit empty package rather than invented evidence

## RetrievalEvaluationDataset
- Semantic dataset version, repository version, index schema, embedding model,
  UTC review time, author, independent reviewer, and review notes
- Fixed, uniquely identified queries with bounded `k` and one or more graded
  relevant chunk judgments
- Author and reviewer identities must differ; duplicate cases or judgments are
  invalid

## RetrievalEvaluationReport
- Dataset version and canonical SHA-256 digest plus repository/index/model
  identity and UTC evaluation timestamp
- Per-case returned chunk IDs/scores, relevant retrieved IDs, Recall@k, MRR@k,
  and nDCG@k; each hit retains final, semantic, and lexical scores
- Aggregate mean metrics, explicit minimum thresholds, and pass/fail status

## LLMInputPackage
- Schema/builder version, safe package ID, and UTC creation timestamp
- Exact workload, analysis, and observation identity plus analyzer/policy and
  retrieval versions
- Canonical SHA-256 digests of the complete M5 analysis and M8 evidence inputs
- Exact M5 sufficiency, conditions, recommendations, risks, and uncertainties
- Minimal referenced statistics and analysis evidence with original numerical
  values, units, labels, intervals, and evidence IDs
- Explicit retrieval status: `retrieved`, `no_hits`, or `no_findings`
- Deterministic M8 query references with originating finding IDs and retrieved
  versus included hit counts
- Bounded ranked hit references with final/semantic/lexical scores and selected
  excerpt status
- Deduplicated bounded knowledge excerpts with chunk/point/document identity,
  exact text digest, source provenance, query IDs, and explicit truncation
- Fixed machine-readable instructions forbidding numerical invention,
  autonomous remediation, and presentation of uncertainty as confirmed fact

## LLMInputArtifact
- Exact `LLMInputPackage`
- Canonical SHA-256 digest of the complete package

Loading rejects any package-content change, including altered numbers,
references, risks, uncertainty, or evidence text. Persistence refuses overwrite
and inspection returns counts and identities rather than the full LLM payload.

## M12 Inference Contracts

### InferenceRunArtifact

- Safe run ID, schema/prompt/adapter versions, UTC requested/start/end times,
  and terminal status
- Exact M9 package ID and digest plus canonical digest of the complete input
- Ollama endpoint identity, exact Qwen3 model name and locally reported digest,
  context limit, and complete bounded inference options
- Exact rendered-message digest, raw response, response digest, token/timing
  metadata when reported, and explicit transport/model failure
- Parsed candidate as a distinct optional value; parse failure never changes
  the raw response or becomes an accepted explanation
- Explicit RAG mode (`on` or `off`) and a canonical prompt digest. RAG-off keeps
  the complete M9 deterministic analysis but excludes knowledge excerpts from
  the rendered prompt.

### LLMOutputCandidate and ValidationReport

- Candidate schema version and source run/package identities
- Candidate schema 1.1 general `workload_explanation`, independent of problem
  and recommendation arrays, plus optional verified knowledge citations
- Explanation sections tied to exact M5 condition/recommendation IDs
- Structured numerical claims with value, unit, and statistic/evidence ID
- Structured citations to supplied analysis evidence or M8 knowledge chunks
- Explicit uncertainty references and a statement that resource changes require
  approval
- Validator version, validated source digests, UTC validation time, pass/fail
  status, and deterministically ordered issues
- Issues identify unsupported IDs, values, units, recommendations, citations,
  missing uncertainty, schema violations, and source mismatch without rewriting
  the candidate
- Accepted output exists only when the complete report passes and retains the
  candidate and validation-report digests

M12 records Ollama's exact lowercase 64-character model digest from
`/api/tags`. Generated prose cannot contain undeclared digits or number words:
every numerical
claim must be structured and exactly match its referenced M5 statistic value
and unit. Condition and recommendation citations must exactly cover their M5
analysis evidence. Schema 1.1 workload citations exactly cover the analysis
evidence supplied for the explanation; optional knowledge citations are allowed
only for supplied M9 chunks in RAG-on mode. Finding-free prose cannot introduce
an incident or resource recommendation, and missing monitoring families must be
acknowledged. Every M9 uncertainty ID and source text must be preserved.

Accepted, rejected, malformed, interrupted, and dependency-failed attempts are
stored as immutable digest envelopes. Rejected candidates remain inspectable;
only an accepted status can carry an `AcceptedLLMOutput` digest binding.

## M13 Quality-Evaluation Contracts

Prompt 1.7 raw output is a compact positional response. Exact schema array
bounds prevent merged or omitted findings, and printable digit-free regular
expressions bound all prose. When the M9 package contains a missing metric
family, the prompt requires an explicit semantic request-telemetry disclosure.
Validator 1.0 requires both the affected request/HTTP telemetry or metric scope
and an unavailable-coverage statement such as missing, limited, or returned no
series; unrelated limitations do not satisfy the check. The prompt carries the deterministic finding state
and the available CPU, throttling, memory, Kubernetes configuration, and
monitoring coverage explicitly while leaving numerical values in immutable M9
data and deterministic candidate claims. Candidate schema 1.1 requires a general
workload explanation even when problem and recommendation arrays are empty; it
may select up to three supplied knowledge chunks while the adapter attaches the
complete analysis-evidence closure. RAG-off permits no knowledge chunk IDs;
RAG-on IDs are limited to chunks in the source M9 package. Adapter 1.1 preserves
the exact raw response and digest, generalizes standalone number words without
adding quantitative claims, and copies deterministic M9 fields into the
candidate. Complete JSON returned at Ollama's token
boundary remains eligible for ordinary parsing and validation; truncated JSON
still fails as `ollama_incomplete`. The exact prompt digest distinguishes this
corrected rendering from earlier prompt artifacts. Historical prompt
versions and M13 dataset 1.0.0 replay remain parseable; the dataset is pinned
to prompt 1.4.

`LLMQualityDataset` records a semantic version, canonical digest, distinct
author/reviewer identities, review timestamps, leakage notes, source package
identities, fixed model/prompt/options/trial count, and reviewed labels for
facts, findings, uncertainties, recommendations, citations, exclusions, and
provenance.

`LLMQualityEvaluationReport` retains every planned trial, source and inference
artifact digest, status/failure, UTC interval, latency, validation issues, and
available deterministic scores. Failed output remains in the trial and pair
counts while unavailable candidate metrics stay explicitly missing. Aggregate
comparisons record RAG-on/off means, paired differences, standard deviation,
comparable/missing pair counts, direction, and improved, regressed, or
inconclusive outcome.

## M14–M15 and Planned M16–M17 Contracts

M14 plan/approval/trial contracts remain at schema 1.0. Effectiveness report
schema/evaluator 1.1 adds preserved application/client error components while
retaining schema-1.0 report readability. M15 catalog/lineage contracts are
schema 1.0 and read authoritative artifacts without changing them. M16–M17
contracts remain planned and will be introduced without changing historical
artifacts.

### LLMQualityDataset and EvaluationReport

- Semantic dataset version, canonical digest, author, independent reviewer,
  review timestamp, case provenance, exclusion rules, and leakage notes
- Cases identify source M5 analysis, paired RAG-on/RAG-off M9 inputs, expected
  facts/uncertainties/recommendations, allowed citations, trial count, and fixed
  model/prompt settings
- Trial records retain pair/configuration IDs, M9/M12 artifact digests, UTC
  times, status/failure, latency, and every scoring denominator
- Per-trial and aggregate validation success, supported numerical claims,
  unsupported-claim rate, citation precision/recall, finding/uncertainty
  coverage, recommendation consistency, and generation latency
- Paired absolute/relative differences, variability, sample and failure counts,
  thresholds, and improved/regressed/inconclusive outcomes per dimension

### RecommendationEffectivenessPlan and Report

M14 schema 1.0 records plan/policy version, safe plan ID, source
analysis/recommendation/evidence identities and digests, creator, and UTC time.
It fixes cluster/context, namespace, workload and image identity, exact baseline
and candidate configurations, their sole intended differences, repeated load
plan, observation windows, stop conditions, rollback, cleanup, artifact roots,
and explicit metric objectives and guardrails. Exact proposed Kubernetes
mutations are data only. A separate approval record may authorize a bounded
experiment; neither plan construction nor evaluation performs the mutation.
Every plan requires at least one performance objective and one efficiency
objective; guardrails remain separate from those success conditions.
Artifact evaluation requires a positive approval record bound to the exact plan
ID and digest; missing, denied, or mismatched approval is inconclusive.

Trial references bind lifecycle-reconciled `ExperimentRecord` and immutable
`ObservationSnapshot` artifacts by role, repetition, identity, timestamp, and
SHA-256 digest. Per-trial measurements distinguish unavailable values from zero
and retain evidence IDs and limitations. The report records integrity and
comparability issues, declared confounders, throughput, p95 latency, throttling,
CPU, memory, application error rate, client failure rate, their conservative
maximum error rate, readiness/restarts, target attainment, CPU efficiency,
absolute and relative effects, and population variation.

The M14 error guardrail uses `max(application_error_ratio,
client_failure_ratio)`, where the client ratio is
`(request_failures + request_timeouts) / requests_started`. This avoids
double-counting an HTTP error visible to both sources while ensuring client-only
transport failures and timeouts cannot disappear behind a successful Job.
Either source missing makes the measurement incomplete and therefore
inconclusive; it is never replaced with zero.

Policy 1.1 yields `effective`, `ineffective`, `harmful`, or `inconclusive`.
Every required objective must pass for `effective`; a regression guardrail makes
a sufficient result `harmful`; otherwise a sufficient result is `ineffective`.
Missing/incomparable evidence, nonterminal lifecycle, insufficient repetitions,
or digest/identity/configuration mismatch forces `inconclusive`. Rollback and
cleanup verification remain separate fields and cannot improve the outcome.

Policy 1.1 distinguishes a successfully collected empty Kubernetes event set
from missing event evidence. New M3 snapshots retain `events: []` without a
missing-data entry when the Events GET succeeds and no related Deployment/Pod
event exists. For immutable legacy observations whose event set is empty, the
exact warning
`source_missing_data/kubernetes/events/no related events were reported` is the
equivalent nonblocking empty-set representation. Event transport failure,
malformed or timestampless related events, and every other quality issue remain
limitations; missing or invalid required metric, lifecycle, identity,
configuration, or interval evidence remains blocking. Policy-1.0 reports remain
valid immutable contracts and are never reclassified in place.

### M14ExecutionGateEvidence and Decision

Execution-gate evidence/decision schemas 1.1 and 1.2 bind one prospective trial
to the exact M14 plan and record a fresh UTC evidence interval, observed workload
identity and configuration, Pod readiness/restarts, target image identity, node
pressure, resolved load-image identity, rendered load-Job digest and plan-match
results, monitoring/target health, usable counts for every required metric
family, co-tenant identity, Kubernetes events, and digest references for all
prior trials. An event cursor is established by the post-approval preflight.
Optional rollout and prior measurement intervals must be ordered and contained
between that cursor and the gate check.

Schema 1.2 adds optional `rollout_stabilization` evidence with ordered start and
end checkpoints. Each checkpoint records its UTC observation time, unique Pod
names/UIDs with readiness and cumulative restart counts, node readiness and
pressures, Prometheus readiness, healthy application-target count, and cAdvisor
health. Checkpoints must follow rollout completion, precede gate collection,
not overlap the recorded prior measurement window, and span at least 60 seconds
to recover a warning. A completed baseline measurement may therefore precede
the candidate rollout and stabilization period. Schema 1.1 rejects this field
and preserves its original semantics for immutable V5 evidence.

The exact digest-approved plan must include `m14-gate-schema-1.2` as one of its
`stop_conditions` before schema-1.2 recovery can apply. A schema-1.2 evidence
artifact evaluated against a plan without that marker stops with
`execution_policy_not_approved`; the gate cannot weaken an older approval by
changing only the evidence schema.

Baseline-role evidence requires a separate positive restart snapshot approval
bound to the exact plan ID/digest. The snapshot records capture/approval times,
approver, approval scope, and a unique nonempty set of Pod names, UIDs, and
cumulative restart counts. It must be captured and approved after plan approval
and no later than the gate's event cursor. A baseline gate requires the observed
Pod set and counts to equal that snapshot: an increase is a restart stop, while
a decrease or identity change is evidence of replacement/reset and also stops.
Candidate-role evidence does not reuse the baseline snapshot; every candidate
Pod must report a known restart count of zero at every pre-trial gate.

The deterministic decision is `pass` only when approval matches, the expected
trial sequence is complete, all evidence is fresh and complete, the workload
matches the role's exact configuration, and no declared stop condition is
present. Every event after the cursor is retained and classified as `rollout`,
`measurement_window`, or `inter_trial`. Under schema 1.2, only a current
candidate Pod's rollout-phase `Warning/Unhealthy` event whose message starts
with `Readiness probe failed:` may appear in `recovered_rollout_warnings`, and
only when both stabilization checkpoints contain the exact current Pod set,
all Pods remain Ready with unchanged zero restart counts, all targets are
healthy, and the node remains Ready without pressure for at least 60 seconds.
All liveness or other warning reasons, unknown Pods, insufficient stabilization,
and every measurement-window or inter-trial warning stop. Schema 1.1 continues
to stop on every warning. Missing or unclassifiable timestamps stop rather than
being treated as no event. The decision records the source-evidence digest,
recovered rollout warnings, and issues and does not authorize or perform a
Kubernetes mutation.

### ArtifactCatalog and LineageGraph

- `ArtifactCatalog` schema/build version 1.0 contains a safe catalog ID, UTC
  build time, configured root IDs, source scan digest, deterministically ordered
  entries, and structured issues. It stores no authoritative payload and is
  rebuilt in memory or as an optional replaceable JSON index.
- `ArtifactEntry` exposes a stable catalog key, explicit artifact type and ID,
  schema, UTC creation time when available, lifecycle/validation status,
  content-file digest, canonical payload digest, source digest when the owning
  contract provides one, workload/experiment/observation/analysis/plan
  identities, and a validated root-relative locator. Invalid or unsupported
  JSON remains an entry with its original content digest and validation status.
- `ArtifactParentReference` is extracted only from owning contract fields. It
  contains the relationship, parent type and optional ID, expected SHA-256,
  and whether that digest identifies file bytes, canonical payload, or raw
  source evidence. Filenames and timestamps never create parent references.
- `LineageGraph` contains catalog entry keys and deterministic child-to-parent
  edges. Each edge records the expected and resolved digest plus `valid`,
  `missing`, `digest_mismatch`, or `ambiguous`; graph issues additionally retain
  duplicate identities and cycles. A broken graph remains inspectable and is
  never reported as valid.
- `ArtifactPage` uses a nonnegative decimal continuation offset, page sizes from
  1 through 100, stable artifact-key ordering, exact total counts, and optional
  artifact-type/status filters. Exact lookup, bounded payload inspection, and
  bounded ancestor/descendant traversal operate only inside configured roots.

### BackendOperation and AcceptanceReport

- Operation schema/version, safe operation and idempotency IDs, operation type,
  queued/running/succeeded/failed/cancelled status, UTC lifecycle timestamps,
  progress, input digests, result artifact references, and structured failure
- Bounded-concurrency, timeout, cancellation, retry, and restart-reconciliation
  metadata; terminal state and immutable result references cannot be rewritten
- Acceptance report schema/suite version, environment and dependency identities,
  UTC interval, exact commands/checks, offline/real/retained evidence class,
  artifact digests, pass/fail/skip result, limitations, cleanup status, and
  overall backend-acceptance decision
- A skipped, failed, or inconclusive mandatory M12–M17 check cannot produce an
  accepted backend decision

`AcceptanceReport` schema 1.0 records each check as mandatory or optional with
an explicit `passed`, `failed`, `skipped`, `inconclusive`, or `unverified`
result. Evidence is classified as fresh real, retained real, recorded, or
mocked and artifact references retain safe root-relative paths and SHA-256
digests. Known historical limitations are separate from unresolved risks and
from check results; neither can silently repair a failed check. The decision is
`accepted` only when every mandatory check passed, cleanup is verified, and no
limitation is blocking. `AcceptanceReportEnvelope` binds the canonical report
digest, and the create-only filesystem store rejects duplicate IDs, unsafe
paths, symlinks, oversized files, invalid contracts, and digest drift.

`RealAcceptanceApproval` schema 1.0 binds one invocation to the exact immutable
M17 real-service plan ID and file SHA-256, approver, and timezone-aware approval
time. V2 G1 carries no evidence digest and must carry the literal bounded P1
scope; alternate or expanded startup scope is rejected. G2 carries the exact
G1 digest as `prior_evidence_sha256`. G3 carries the exact G2 digest in that
field, the exact G1 digest as `g1_evidence_sha256`, and a fresh safe final
report ID. Extra fields and missing, equal, or malformed gate bindings are
rejected before live calls.

`AcceptanceSessionApproval` schema 1.0 is the sole user authorization for a
bounded V5 D1→G1→G2→G3 session. It binds the immutable plan, D1 procedure and
runner, acceptance runner, final report ID, timestamped approver, and literal
prohibited-operation scope. The coordinator creates separate internal
`RealAcceptanceApproval` records only after each prior PASS exists, labels them
with the session-authorization digest, and fills G2/G3 evidence hashes from the
validated create-only envelopes. These derived records are not user approvals.
Any STOP prevents later records and requires ownership-bound API and dependency
cleanup without retry.

`P1StartupRecord` schema 1.0 separately binds the G1 approval-file digest,
exact V2 plan, command `.venv/bin/kri-api`, repository working directory,
timezone-aware interval, PID/start identity, listener ownership, cleanup
result, and explicit stop reasons. `passed` requires both exact listener
ownership and verified owned-process cleanup. Its digest envelope and store are
bounded, create-only, and symlink-rejecting. P1 is not a G1 action and cannot
make a failed G1 pass.

`RealAcceptanceGateEvidence` schema 1.0 records the approval-file digest, plan
identity, gate chain, UTC interval, ordered approved actions, complete mandatory
Boolean checks, redacted observations, and explicit stop reasons. A gate is
`passed` only when every expected action appears exactly once, every required
check is present and true, and no stop reason exists. Its digest-validating
envelope and store are bounded, create-only, symlink-rejecting, and contained
under the active plan-specific `.kri-state/acceptance-real/` root.
Stopped G2 evidence may authorize only G3 cleanup; it can never yield an
accepted final report.

M17 real-service STOP diagnostic policy 1.1 applies only to newly produced
evidence; retained policy-1.0 evidence remains byte-for-byte immutable. When a
fixed transport action raises, the backend carries the successfully completed
action prefix, its already collected observations and checks, and one typed
failed-action diagnostic to the runner. The runner stores these below the
reserved `_action_diagnostics` observation key with literal policy version
`1.1`. Records are ordered, contain only the action, `completed` or `failed`
outcome, bounded redacted exception type/message, and optional HTTP status, and
never contain an HTTP response body. The failed action is diagnostic evidence,
not a completed action. A STOP remains fail-closed: absent checks remain false,
the approved sequence remains incomplete, and diagnostics cannot make a gate
pass. Failures before action dispatch retain empty action diagnostics.

`ReadinessDiagnosticApproval` schema 1.0 binds one safe diagnostic ID, approver,
timezone-aware approval time, the exact readiness-procedure SHA-256, and the
literal D1 scope. It authorizes exactly one owned `.venv/bin/kri-api` process,
one `GET /healthz`, one `GET /readyz`, bounded create-only diagnostic evidence,
and cleanup of only that process. It grants no acceptance, retry, repair,
mutation, or D2 authority.

`ReadinessDiagnosticEvidence` schema 1.0 binds the approval-file SHA-256 and
procedure SHA-256 to a sanitized configuration snapshot and one bounded process
execution. The execution records PID/start identity, listener and cleanup
verification, request counts, HTTP statuses, response byte counts, aggregate
readiness, exactly six unique allowlisted dependency checks, and bounded
redacted stop reasons. Raw response bodies and headers are never persisted. A
diagnostic is `completed` only after exactly one successful schema-valid health
capture, exactly one schema-valid readiness capture with HTTP 200 or 503, all
six checks, and verified owned-process cleanup. HTTP 503 is a completed
diagnostic only when at least one check is `not_ready`; it is not acceptance
success. Every other outcome is `stopped`. The digest envelope is bounded,
create-only, symlink-rejecting, and isolated below
`.kri-state/diagnostics/<diagnostic-id>/evidence.json`.

`FastEmbedR1Approval` schema 1.0 binds the single M17 R1 execution ID,
approver, timezone-aware approval time, exact frozen acquisition-plan ID and
SHA-256, gate `R1`, repository `Qdrant/all-MiniLM-L6-v2-onnx`, and the literal
metadata-only scope. Extra fields, alternate IDs/repositories, expanded scope,
or a different gate are rejected before upstream access.

`FastEmbedR1Evidence` schema 1.0 binds the approval-file digest and frozen plan
to one bounded metadata execution. It records one immutable 40-hex commit,
logical request counts, exactly six unique permitted path results, the total
bounded tree-entry count, external-data-candidate count, UTC interval, and
bounded redacted stop reasons. Passing evidence requires exactly one default
revision resolution, exactly one tree listing pinned to that returned commit,
all three mandatory paths, explicit presence/absence for the three optional
paths, no external-data candidate, and no stop reason. File contents and
unapproved repository paths are never persisted. Its canonical-digest envelope
is bounded, create-only, symlink-rejecting, and isolated at the exact R1
evidence path below `.kri-state/model-acquisition/evidence/`.

`FastEmbedA1Approval` schema 1.0 binds one acquisition to the passing immutable
R1 envelope/file digests, pinned upstream commit, exact runner SHA-256, exact
five-file manifest, 91,102,036-byte total, isolated staging root, frozen
acquisition plan, and literal A1-only scope. `FastEmbedA1Evidence` schema 1.0 records one logical
acquisition, at most five ordered file requests, exact byte counts, upstream
integrity results, SHA-256 for every completed file, UTC interval, staging
identity, and bounded redacted stop reasons. Passing evidence requires all five
files exactly once: the ONNX bytes must match the R1 LFS SHA-256, and the four
small files must match their R1 Git blob SHA-1 identities before their new
content SHA-256 values are accepted. The R1-absent
`preprocessor_config.json` is explicitly optional for the selected FastEmbed
text-tokenizer path and is not requested or fabricated. A1 evidence is
independently rescanned for contained regular files, exact paths, sizes, and
SHA-256 values; it also records the runner/runtime and staging-retention
identity. A1 evidence is canonical-digest bound, bounded, create-only, and
cannot authorize cache admission, `refs/main`, model loading, A2, or
reconstruction.

`FastEmbedA1RedirectPolicy` 1.1 accepts redirects only from an exact
commit-pinned, five-file Hub source chain. It permits at most three redirects
and at most one HTTPS external signed-content hostname selected by the first
off-Hub transition in that chain. Targets reject credentials, fragments, IP
literals, nonstandard ports, invalid DNS names, and transitions to a second
external host. Final response URLs must resolve to an exact trusted host or that one
selected external host. Failures expose only bounded categorical reason codes;
signed URLs and hostnames are not evidence fields. This policy does not alter
or authorize replay of schema-1.0 A1 evidence.

`FastEmbedA1V2Approval` schema 1.0 binds the V2 plan and runner, redirect policy
1.1 source digest, R1 canonical/file digests, retained A1 V1 STOP
canonical/file digests, pinned commit, exact five-file/byte manifest, new V2
paths, and literal A1-V2-only scope. `FastEmbedA1V2Evidence` records the same
lineage plus FastEmbed version, redirect-policy version, ordered file results,
all accepted content SHA-256 values, categorical redacted stops, and explicit
V2 staging retention. PASS requires the unchanged LFS/Git/size/SHA-256 and
snapshot-rescan gates. Its canonical envelope is bounded and create-only; it
cannot rewrite V1, admit cache content, or authorize A2.

`FastEmbedA2Approval` schema 1.0 binds the passing A1 V2 canonical/file
digests, exact five-file SHA-256/size tuple, pinned commit, acquisition plan,
core and CLI identities, absent final cache, and literal A2-only scope.
`FastEmbedA2Evidence` records the approval digest, atomic-rename result, exact
admitted files, static FastEmbed 0.9.1 compatibility mode, UTC interval, and
bounded stop reasons. PASS requires a single complete cache root with only the
pinned snapshot and local `refs/main`; it does not prove ONNX execution or
authorize model initialization, embedding, Qdrant access, cleanup, or Q1.

`QdrantReconstructionApproval` schema 1.0 binds a future passing A2
canonical/file digest pair, reconstruction plan and runner identities, exact
container/image/volume, source and 26-point manifests, and literal Q1-only
scope. `QdrantReconstructionEvidence` records at most one synchronization,
pre/post canonical M6 inventories, verified target digest and summary, owned
process cleanup, UTC interval, and bounded stop reasons. PASS requires exact
384/Cosine target schema, 26 deterministic point IDs, contract-equal payloads,
finite normalized vectors, all M8 judgment references, unchanged M6 state, and
verified container/port cleanup. Evidence is bounded and create-only. Q1 never
authorizes retry, target overwrite, M6 mutation, volume deletion, service
restoration, acceptance, or Kubernetes access.

`QdrantReconstructionV2Approval` schema 2.0 additionally binds the consumed V1
STOP and read-only diagnostic identities plus readiness policy 2.0.
`QdrantReconstructionV2Evidence` records bounded readiness-attempt count and a
redacted last transient failure alongside the unchanged synchronization, M6,
target, and cleanup fields. PASS requires at least one successful readiness
attempt and all original Q1 success conditions. Transport failures and HTTP
503 may stabilize only inside the frozen 30-second/60-attempt window; other
HTTP statuses, exhaustion, or ownership drift remain mandatory STOPs.

`CompatibilityManifest` schema 1.0 contains a semantic manifest version, UTC
creation time, canonical full-document OpenAPI SHA-256, API version, and sorted
path/method/operation-ID entries. It declares the accepted schema versions for
each supported artifact type plus exact required artifacts and lineage edges
with content or owning-reference digests. `HistoricalCompatibilityException`
contains an exact issue code, artifact key, issue-message digest, rationale,
and literal nonblocking marker. Exceptions cannot match by prefix or artifact
type. The digest envelope covers the entire manifest. Compatibility validation
returns structured issues and fails closed on any undeclared drift or unmatched
historical exception; it is read-only and performs no service calls.

`AcceptanceCheckEvidence` schema 1.0 records one offline command or in-process
compatibility check: exact argument vector, UTC interval, result, exit code,
stdout/stderr byte counts and SHA-256 digests, bounded captured text, and
explicit truncation. Unexecuted checks have no fabricated evidence. The
offline harness continues after failures and emits one `AcceptanceCheck` for
every fixed criterion. A command that cannot start is `unverified`; nonzero
exit is `failed`; truncated evidence is `inconclusive`. Recognized secret
assignments are redacted before immutable evidence is written; for complete
streams, byte counts and digests describe that exact persisted redacted text.
For truncated streams, byte counts retain the larger pre-truncation size while
digests describe the bounded persisted text.
The recorded `backend_safety` command covers bounded HTTP bodies, restrictive
CORS defaults, redaction, explicit mutation approval, and owned-resource cleanup
with local doubles. Real-service and real cleanup checks stay mandatory and
`unverified` until their separately approved suites run.

## M10 HTTP Requests
- Every route is under `/api/v1`; `/healthz` is the unversioned process-health
  exception.
- Request bodies are limited to 1 MiB before route validation. An invalid
  `Content-Length` fails with 400 and a body exceeding the limit fails with 413;
  neither reaches component logic.
- The service is same-origin by default and emits no cross-origin permission
  headers. The M11 development proxy preserves that default.
- `PUT /api/v1/workload`, `DELETE /api/v1/workload`,
  `POST /api/v1/load-experiments`, and
  `POST /api/v1/load-experiments/{experiment_id}/stop` require
  `X-KRI-Mutation-Approval: approved`. Missing or different values fail route
  validation before a Kubernetes controller method is called. This explicit
  approval is a local mutation safety gate, not production authentication.
- Workload deployment accepts `WorkloadConfiguration`; starting load accepts
  exact workload/load contracts plus an optional safe experiment ID.
- Live-metrics and observation requests contain a schema version, ordered UTC
  interval spanning at least Prometheus's one-millisecond precision, and a step
  from 1 through 60 seconds. Observation creation additionally accepts an
  optional safe observation ID.
- Analysis creation references one stored observation and an optional safe
  analysis ID.
- RAG creation carries one complete validated `AnalysisReport` and a result
  limit from 1 through 20; no server-side implicit analysis lookup occurs.
- LLM-input creation carries the complete M5 report, matching M8 evidence, and
  an optional safe package ID.

Successful API bodies reuse the existing M1-M9 contracts. Mutation
acknowledgements and errors are structured, versioned objects. Validation
failures use HTTP 422, missing immutable artifacts use 404, artifact/lifecycle
conflicts use 409, and external Kubernetes/Prometheus/Qdrant failures use 502.
No endpoint converts absent samples to zero or a recommendation into an applied
resource change.

## M16 Workflow HTTP Requests

- `POST /api/v1/inference-runs` accepts an exact stored M9 package ID, a fresh
  run ID, explicit RAG mode, and complete inference options. The M12 runner
  performs generation and independent validation; the API persists and returns
  its accepted, rejected, or failed artifact without repairing model output.
- `GET /api/v1/inference-runs/{id}`, `/summary`, and `/validation` expose the
  immutable run, its bounded summary, and its validation report. A failed run
  with no validation result returns a structured 422 instead of implying that
  validation passed.
- `POST /api/v1/quality-evaluations` accepts one integrity-checked M13 dataset
  envelope, evidence class, and environment. The API derives the fixed paired
  run IDs, loads every M9/M12 input from its owning store, invokes the M13
  evaluator, and immutably persists the report. `GET` retrieves it by ID.
- `POST /api/v1/effectiveness-reports` accepts matching M14 plan, approval, and
  trial-manifest contracts plus explicit rollback/cleanup verification states.
  The existing read-only evaluator verifies retained paths and digests; the API
  persists its report immutably. It does not execute a trial or mutate a
  workload. `GET` retrieves the report by ID.
- `GET /api/v1/artifacts/catalog`, `/api/v1/artifacts`, `/entry`, and `/content`
  expose the M15 catalog, bounded stable filters/pagination, exact entries, and
  digest-checked JSON inspection. `GET /api/v1/lineage` and
  `/api/v1/lineage/traverse` expose the validated graph and a bounded ancestor
  or descendant closure.

M16 writes only component-owned local artifacts. It adds no Kubernetes client
or mutation route. Missing immutable artifacts return 404, duplicate immutable
IDs return 409, invalid source linkage or evaluation input returns 422, and
catalog drift returns 409.

### M16 Durable Operations and Readiness

- `POST /api/v1/operations/inference`, `/quality-evaluation`, and
  `/effectiveness-evaluation` accept a safe operation ID, idempotency key,
  bounded timeout, and the unchanged owning workflow request. They return HTTP
  202 with a schema-1.0 `BackendOperation`.
- `GET /api/v1/operations/{id}` and the bounded paginated operation list expose
  queued/running/terminal state. `POST /api/v1/operations/{id}/cancel` records a
  cancellation request; queued work cancels immediately and running work stops
  only at a safe cooperative boundary.
- An operation records type, status, UTC lifecycle timestamps, progress,
  request SHA-256, timeout/deadline, optional cancellation timestamp, and
  exactly one terminal result reference or structured failure. Result
  references identify the owning artifact type, ID, and canonical digest.
- Operation files retain the validated request payload for recovery inside a
  digest-validating envelope. The public operation contract does not make that
  payload an alternative source of truth for produced artifacts.
- Reusing an idempotency key with the same operation type and request digest
  returns the original operation. Reuse with different input is HTTP 409.
  Capacity exhaustion is HTTP 429. Missing operations are HTTP 404.
- On restart, queued work is resubmitted. Running work is never blindly rerun:
  the manager verifies the expected immutable result and marks success only if
  it exists and validates; otherwise it records interruption failure or a
  previously requested cancellation.
- `GET /readyz` returns dependency checks for Kubernetes, Prometheus, Qdrant,
  the configured Ollama/Qwen3 model, artifact stores, and knowledge index. Each
  check is read-only and independently actionable. Any mandatory failure makes
  the response HTTP 503; `/healthz` remains process liveness.

## Invariants

- Store timestamps in UTC.
- Preserve explicit metric units and aggregation scope.
- Never substitute missing values with zero.
- Keep raw observations separate from derived statistics.
- Never mix aggregate usage with per-container limits.
- Preserve historical workload identities.
- Never promote unverified LLM results to confirmed knowledge.
- Never treat an unregistered, checksum-invalid, or `needs_review` knowledge
  document as canonical verified evidence.
- Never treat Qdrant state as canonical, delete foreign points during sync, or
  return unverified/malformed payloads as retrieved evidence.
- Never detach retrieved operational evidence from the deterministic finding
  that requested it or tune evaluation judgments from the system's own results.
- Never let the LLM input builder recalculate deterministic values, suppress a
  reported uncertainty, invent missing retrieval evidence, or hide bounded
  evidence omissions.
- Never treat raw or merely parseable LLM output as validated, repair a failed
  candidate silently, or allow an LLM value to become a Kubernetes mutation.
- Never compare RAG configurations with different deterministic inputs or hide
  invalid trials from evaluation denominators.
- Never report a recommendation as effective from incomparable, missing, or
  unstable experiment evidence.
- Never infer lineage from filenames, let a derived catalog replace an owning
  artifact, or expose a path outside configured artifact roots.
