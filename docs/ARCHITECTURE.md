# Architecture

## Pipeline

1. Kubernetes workload and load generator.
2. Prometheus metrics collection.
3. Kubernetes API configuration and events.
4. Data normalization and quality validation.
5. Versioned observation snapshot.
6. Deterministic Python analyzer.
7. Qdrant knowledge retrieval.
8. LLM input package.
9. Local Qwen3 inference and independent output validation.
10. Paired LLM-quality and recommendation-effectiveness evaluation.
11. Artifact catalog and lineage graph.
12. FastAPI orchestration and React presentation.

## Responsibilities

### Workload Controller
Creates and controls disposable Kubernetes experiments.

In M1 it renders a fixed-name application Deployment and Service and a unique
load Job. It invokes `kubectl` with an explicit context and namespace, persists
versioned experiment records as JSON artifacts, and never creates namespaces.
Stopping a load experiment deletes only its Job; application removal is a
separate operation. The target application and load generator share a small,
buildable test image but run as separate Kubernetes workloads.

Lifecycle reads reconcile the persisted record with the Job UID, start time,
terminal condition, completion/transition time, reason, and message. Explicit
stop first reconciles the Job so a completed or failed run cannot be relabeled
as stopped. M11 polls only running experiments and renders the reconciled start,
end, reason, and provenance; terminal records are immutable and polling stops.
Finished Jobs are retained until an explicit stop/cleanup request so their
terminal status cannot disappear before reconciliation.

The load generator is rate-controlled but never queues beyond its configured
concurrency. When the target is throttled or slow, excess scheduled arrivals are
skipped and in-flight request timeouts are limited by the remaining configured
duration. Request workers are daemon threads rather than executor-owned threads:
completed work receives a bounded one-second drain, after which any still-active
request makes the process exit nonzero without blocking interpreter shutdown.
The Kubernetes Job therefore receives a terminal container exit even if a
network operation fails to honor its nominal socket timeout.

The generator emits one final structured JSON summary. Successful requests,
non-timeout request failures, timeouts, and workers still active after shutdown
are counted independently. Request failures and timeouts are measured client
outcomes: a run with no stuck worker exits zero and may complete as a Job while
retaining those counts. A worker still active after the bounded drain is an
execution failure and exits nonzero, so it still fails the Job and blocks M14.

The summary is written both to stdout and the explicit Kubernetes termination
log, including on exit zero. Terminal reconciliation accepts a successful Job
only when its one owned Pod supplies a schema-valid summary whose execution
status and exit code agree with Kubernetes. The versioned experiment record
therefore preserves client-side request failures/timeouts rather than inferring
success from Job state or application metrics alone.

Load Jobs use `imagePullPolicy: Never`: their image tag must already resolve in
the selected cluster node's runtime. This keeps local kind verification from
turning a missing or synthetic import reference into an unreviewed registry
pull. Application Deployments retain `IfNotPresent`; the policies are separate
because load generation is an explicitly prepared experiment operation.

### Prometheus Collector
Retrieves real workload time series.

M2 establishes collection infrastructure but not the M3 Python collector. A
project-owned Prometheus discovers annotated `kri-workload` Pods and scrapes
kubelet cAdvisor through the API-server node proxy. It retains only the required
container CPU/throttling/working-set series and the application's HTTP counters
and latency histogram. Storage is an ephemeral six-hour TSDB; no missing value
is generated or replaced with zero.

In M3 the Python collector calls only Prometheus's read-only range-query API.
Queries are scoped to the explicit workload namespace/job, application
container, and Pod identities obtained from Kubernetes. It preserves raw sample
timestamps, values, labels, and units and reports empty expected families as
missing instead of synthesizing samples.

### Kubernetes Collector
Reads Deployment configuration, Pods, resources, and events.

In M3 it invokes only namespaced `kubectl get` operations with an explicit
context. The Deployment UID is the durable workload identity carried into both
collector snapshots; resourceVersion identifies the observed live revision.
Command or schema failures are explicit, while absent optional resource values,
Pod observations, or event timestamps are represented as missing data.

### Observation Builder
Normalizes and validates collected information.

In M4 it combines identity-matched Kubernetes and Prometheus snapshots into an
immutable versioned observation. Raw inputs remain embedded; a separate
deterministic normalized view maps source metrics to canonical signals and
stable workload scopes without calculating derived values. Structured quality
issues distinguish missing, insufficient, reset, malformed, and collision
conditions. Provenance hashes the canonical raw inputs.

The observation store writes one JSON artifact per safe observation ID using
atomic replacement of a temporary file, refuses overwrites, validates source
digests on load, exposes a bounded inspection summary, and deterministically
replays embedded inputs to detect artifact tampering or builder drift.

### Python Analyzer
Calculates statistics, findings, and bounded recommendations.

In M5 it first replay-validates a stored M4 observation, then calculates
per-Pod/container CPU, throttling, and memory statistics plus workload-level
HTTP context. Counter resets and insufficient samples suppress dependent values;
they are never repaired. Repeated range evaluations are coalesced for CPU peak
rates so a query step finer than scrape cadence does not inflate peaks. A
versioned policy applies explicit detection and severity thresholds and emits
only detected conditions, never negative findings from absent data.

Recommendations are deterministic, increase-only, rounded to Kubernetes units,
capped at twice the current resource, and always marked as requiring approval.
Every statistic, condition, and recommendation references exact series/resource
evidence. M5 does not mutate Kubernetes or use an LLM.
Reports explicitly retain finite-window, scrape-resolution, near-threshold, and
recommendation-constraint uncertainty.

### Knowledge Repository
Maintains readable documentation, runbooks, and incidents.

In M6 canonical knowledge is authored as Markdown under `knowledge/documents`
and registered by a versioned JSON manifest. Manifest entries identify the
document type, semantic version, verification status, verifier and UTC time,
tags, explicit source provenance, repository-relative path, and SHA-256 content
digest. The read-only Python repository validates the complete manifest,
path containment, checksums, headings, type coverage, and absence of unregistered
Markdown before returning deterministic document records.

M6 does not crawl sources, generate embeddings, index Qdrant, rank passages, or
silently promote unverified material. Those are later retrieval responsibilities.

### Qdrant Retriever
Retrieves relevant knowledge with source references.

In M7 a deterministic Markdown chunker and a versioned local pretrained
semantic embedder transform repository-validated M6 documents into derived
Qdrant points. Production indexing and queries share FastEmbed's
`sentence-transformers/all-MiniLM-L6-v2` model and its 384-dimensional vectors;
offline tests inject a deterministic model double and never download weights.
Point IDs are deterministic, and payloads retain repository/document versions,
verification status, tags, source provenance, section heading, chunk ordinal,
and content digest. Synchronization creates only the configured project
collection, validates an existing collection's vector schema, upserts current
points, and deletes only stale points carrying the project ownership marker. It
never replaces canonical Markdown or silently recreates an incompatible
collection.

A separate read-only Python inspection API lists canonical documents, scrolls
indexed chunks and metadata, reports collection state, and performs bounded
cosine retrieval. Retrieval filters to `verified` knowledge by default and
returns exact chunk text and provenance. M7 does not build an LLM prompt or
expose FastAPI routes.

In M8 the analysis evidence retriever accepts a validated M5 `AnalysisReport`,
constructs deterministic queries for each recommendation, and adds grouped
queries for condition types not already represented by a recommendation. Each
returned bundle retains the analysis, observation, condition, statistic, and
measurement-evidence IDs that caused the query. It does not reinterpret M5
measurements or create new recommendations.

M8 first classifies query intent as Kubernetes reference, diagnostic runbook, or
historical incident. It retrieves up to 20 semantic candidates in that scope and
reranks them deterministically using 85% MiniLM cosine score and 15% exact query
term coverage across chunk metadata and text. Both component scores and the
final score remain in the result trace.

Retrieval quality is measured against a fixed, versioned JSON dataset with
graded chunk judgments, explicit author/reviewer separation, repository and
model identity, and a UTC review timestamp. Evaluation records the exact
dataset digest and returned point IDs/scores, then calculates Recall@k, MRR@k,
and nDCG@k per case and in aggregate. Evaluation failure is reported, not hidden
or converted into a successful empty result.

### LLM Input Builder
Constructs concise, traceable input for downstream local inference.

In M9 it accepts only a fully validated M5 analysis and its matching M8
operational-evidence package. It copies every condition, recommendation, and
risk verbatim, includes only the statistic and measurement-evidence closure
needed by those findings, and never recalculates or formats numerical values.
The package retains deterministic query references, component scores, chunk
identities, content digests, and source provenance while bounding included
knowledge text to the top three hits per query, twelve deduplicated excerpts,
and 600 characters per excerpt. Counts make every omission explicit.

Canonical SHA-256 digests bind the complete M5 and M8 inputs. An immutable JSON
store wraps the package in a second digest, uses atomic writes, refuses
overwrites, validates content on load, and exposes a bounded inspection
summary. Empty evidence and absent findings are represented explicitly. M9 does
not construct free-form prompt text, invoke an LLM, or mutate any source.

### Local Inference and Output Validator

M12 uses an Ollama adapter dedicated to a configured local Qwen3 model. It
accepts only an integrity-validated M9 artifact and records the exact prompt
contract, model name and locally reported digest, inference options, UTC timing,
input digest, and unmodified response. Inference transport and prompt assembly
do not decide whether an answer is trustworthy.

A separate deterministic validator compares the parsed candidate with the full
M9 source. It checks schema, identities, citations, numerical values and units,
recommendation values, retrieved-evidence membership, and uncertainty coverage.
It emits explicit issues and never edits a candidate into compliance. Raw
response, parsed candidate, validation report, and accepted explanation are
separate, immutable, digest-linked artifacts; only a passing report can identify
an accepted explanation. Explicit RAG-on/off rendering holds the complete M9
analysis fixed and records the exact prompt digest, model digest, and options so
M13 can construct paired trials. Offline tests replace Ollama at the adapter
boundary.

Prompt 1.5 projects only ordered semantic condition, recommendation, uncertainty,
and optional knowledge-excerpt inputs. It asks Ollama for compact positional prose
and optional knowledge-chunk IDs under a dynamically bounded JSON schema. Exact
array counts and printable, digit-free regex bounds constrain explanations during
decoding. The adapter checks array lengths and allowed chunk IDs, then attaches
only immutable M9 identities, numerical claims, analysis citations,
recommendation values, and uncertainty source text. A length-ended Ollama
response proceeds only when it is already complete JSON. The unmodified compact
response remains the raw response; this deterministic assembly is not prose
repair. The independent validator still decides whether the expanded candidate
is accepted. Prompt 1.4 remains supported for replay of the M13 dataset 1.0.0
report.

### LLM Quality Evaluator

M13 owns a fixed, independently authored and reviewed evaluation dataset and a
paired RAG-on/RAG-off trial runner. A pair shares deterministic analysis,
Qwen3 identity and options, prompt version, and trial plan. Its RAG-off M9 input
explicitly contains no retrieved excerpts; it is not a post-processed RAG-on
answer.

The evaluator consumes M12 artifacts and deterministically scores validation
success, factual/numerical support, unsupported claims, citations, finding and
uncertainty coverage, recommendation consistency, and latency. Invalid or
interrupted trials remain observable. Reports retain every dataset/input/output
digest, trial identity, timestamp, metric denominator, paired difference, and
variability. An optional model judge cannot replace fixed labels or deterministic
acceptance metrics.

### Recommendation Effectiveness Evaluator

M14 turns an existing deterministic, approval-required M5 recommendation into
a controlled experiment plan. The plan owns exact baseline/candidate
configurations, the sole intended resource differences, load controls,
identities, observation windows, stopping rules, rollback, cleanup, and the
Kubernetes mutations that require explicit approval. Qwen3 output is never an
input to applied resource values.

After repeated bounded runs, a read-only evaluator integrity-checks lifecycle
records and observations before comparing throughput, latency, throttling,
resource consumption, errors, readiness, restarts, and target attainment.
Versioned rules classify the result as effective, ineffective, harmful, or
inconclusive and retain trial variation, quality limitations, confounders, and
exact source evidence. Experiment execution, cleanup, and effect calculation
remain distinguishable.

Effectiveness policy 1.1 treats a successful empty Kubernetes event query as
complete negative evidence. The M3 collector therefore stores an empty event
tuple without `MissingData`; it still fails collection on transport/protocol
errors and records missing timestamps on related events. The offline evaluator
also recognizes the exact legacy empty-event warning only with an empty retained
event set for immutable observations
without suppressing any other quality issue. Reports created under policy 1.0
remain readable and immutable.

The M14 error guardrail remains strict when a Job completes with measured
request failures. Each trial retains the application-observed HTTP error ratio
and the client failure ratio `(request_failures + request_timeouts) /
requests_started`; the policy-facing error ratio is their maximum. Missing
either source is not replaced with zero and makes the measurement incomplete.

The M14 evaluator is an offline artifact consumer. A digest-bound plan may copy
one approval-required M5 recommendation into an exact candidate configuration,
but it cannot submit, patch, stop, roll back, or clean up Kubernetes resources.
Resolved trial inputs bind terminal experiment records to immutable observations
by identity, timestamps, configuration, and SHA-256 digest. Metric values remain
optional: missing signals and incomparable windows are report issues and force an
inconclusive outcome rather than becoming zero.

Policy 1.0 evaluates explicit objectives separately from regression guardrails.
It aggregates repeated baseline and candidate trials, retaining per-trial values,
means, population variation, absolute and relative effects, target attainment,
confounders, and evidence references. A comparable result is effective only when
all required objectives pass and no guardrail regresses; unmet objectives are
ineffective, guardrail violations are harmful, and any integrity or sufficiency
failure is inconclusive. Rollback and cleanup verification are reported but do
not alter the measured outcome classification.

M14 execution uses a deterministic, read-only gate immediately before every
trial. The gate consumes the exact digest-bound plan and approval, a fresh
workload/monitoring evidence snapshot, and immutable evidence for every earlier
trial in the sequence. Baseline gates compare exact Pod name/UID restart counts
with a separately approved, plan-bound post-approval snapshot; historical
nonzero counts are allowed, but an increase, decrease, or Pod replacement
stops. Candidate gates require every newly rolled Pod to start and remain at
zero restarts. The gate otherwise fails closed on missing timestamps, missing
event or metric evidence, readiness/configuration drift, an invalid earlier
trial, or an unrecovered warning event. Warning events are classified by their
source interval as candidate-rollout, prior measurement-window, or inter-trial
evidence. Schema 1.2 is active only when the digest-approved plan's stop
conditions contain the exact `m14-gate-schema-1.2` marker; otherwise the gate
stops. With that binding, it may classify only a candidate Pod `Unhealthy`
event whose message is a readiness-probe failure inside the rollout interval as
recovered.
Recovery requires two immutable post-rollout checkpoints at least 60 seconds
apart, outside every recorded measurement interval, and before the prospective
trial: both must contain the exact current Pod name/UID set, Ready state,
unchanged known zero restart counts, all application targets, healthy Prometheus
and cAdvisor, and a Ready pressure-free node. A missing,
short, unhealthy, identity-drifted, or restart-drifted stabilization remains a
stop. Liveness warnings and every measurement-window or inter-trial warning
always stop. Schema-1.1 evidence keeps its original all-warnings-stop semantics,
so retained V5 evidence and decisions are not rewritten or reinterpreted. Gate
decisions are evidence artifacts only; they cannot create a Job, roll out a
candidate, repair monitoring, or rewrite retained experiments.

### Artifact Catalog and Lineage

M15 discovers authoritative artifacts from their configured, contained stores
and presents a bounded catalog. Entries expose version, identity, timestamps,
status, safe relative location, and content/source digests. Explicit parent
references and digests—not filename similarity—form the lineage graph from an
experiment and observation through analysis, retrieval, LLM input, inference,
validation, and evaluation.

Corrupt, duplicate, unsupported, orphaned, cyclic, or drifted artifacts remain
visible as quality issues. Filtering, stable pagination, exact inspection, and
lineage traversal are read-only. A persisted catalog index, if used, is atomic,
idempotent, and completely rebuildable; authoritative artifacts remain the
source of truth.

The initial M15 implementation builds the catalog and graph in memory from
explicitly configured filesystem roots; it adds no database or background
writer. Contract-specific adapters validate owning schemas and integrity
envelopes, expose file/canonical/source digests separately, and extract parent
references only from persisted identity and digest fields. Reads reject symlink
escapes and enforce file-count, file-size, page-size, inspection-size, and graph
traversal bounds. An invalid artifact is represented by an entry and issue,
never silently discarded or used as a verified lineage parent.

### FastAPI
Exposes workload, monitoring, analysis, and knowledge APIs.

In M10 one versioned local-development HTTP API composes the existing M1-M9
components without changing their ownership boundaries. Explicit `PUT`,
`POST`, and `DELETE` workload routes are the only Kubernetes mutation paths.
Read routes collect the current workload, query raw Prometheus source series,
load immutable observations, or inspect stored M9 packages. Observation
creation collects one identity-matched Kubernetes/Prometheus pair and persists
it through the M4 store.

Analysis accepts a stored observation ID and returns an M5 report. RAG accepts
that complete report and returns its M8 evidence package. M9 accepts both exact
contracts, validates their linkage, persists the package, and returns it. The
API does not hide Qdrant synchronization inside retrieval, persist transient M5
or M8 results, recalculate metrics, invoke an LLM, apply recommendations, or
create namespaces. Production construction validates all settings before
creating external clients; tests inject service doubles and remain offline.

The M16 workflow integration extends the same versioned boundary to M12–M15.
The API loads exact M9 and M12 artifacts from their owning stores, delegates
generation/validation to the M12 runner, delegates paired scoring to the M13
evaluator, delegates retained-trial classification to the M14 evaluator, and
persists each returned artifact through its owning immutable store. A
refreshable M15 facade supplies catalog filtering, digest-checked inspection,
and bounded lineage traversal without becoming another source of truth.

The original synchronous workflow routes remain compatible. M16 additionally
provides a filesystem-backed operation manager for long-running inference,
paired quality evaluation, and effectiveness evaluation. Each mutable operation
record contains the validated request payload needed for queued-work recovery,
its canonical digest, lifecycle timestamps, progress, cancellation/deadline
state, and at most one terminal artifact reference. A bounded thread pool is
the only executor; no broker, database, or new service is introduced. Mutable
operation files live in a separate state root and are not scanned into the M15
immutable artifact catalog.

Operation transitions are atomically replaced under an in-process lock.
Idempotency keys bind to operation type and request digest. Queued operations
resume after restart; an interrupted running operation is reconciled against
its owning immutable result store and succeeds only when that exact artifact is
present and valid. Otherwise it becomes explicitly failed (or cancelled when a
prior cancellation was recorded) and is never silently rerun. Queued work and
cooperative stage boundaries can be cancelled or timed out; once a component
has produced evidence, the artifact is persisted and referenced rather than
discarded. Operation state never substitutes for an immutable component-owned
artifact.

Process health remains separate from dependency readiness. Read-only readiness
probes report Kubernetes, Prometheus, Qdrant, configured Qwen3 model, artifact
roots, and knowledge-index availability independently. One failed mandatory
probe makes readiness fail without mutating or repairing the dependency.

Artifact discovery and lineage APIs are bounded and paginated. Kubernetes
mutation remains limited to the pre-existing explicit workload/experiment
routes; inference, retrieval, validation, history, quality evaluation, and
effectiveness evaluation routes cannot apply a resource change.

M17 supplies the acceptance harness rather than another production component.
It verifies the complete backend against offline fixtures and, separately,
approved real kind, Prometheus, isolated Qdrant, and Qwen3 services. The harness
produces a versioned acceptance report and freezes supported contracts for M18.

### React
Provides workload controls, live graphs, and analysis views.

In M11 a small Vite-built React and TypeScript client calls only the versioned
M10 HTTP routes. The left panel owns editable workload and load configuration,
explicit deploy/delete/start/stop actions, current workload inspection, and
bounded raw-metric queries rendered as lightweight SVG traces. The right panel
owns one UTC observation interval and the explicit M4→M5→M8→M9 sequence. It
passes the complete returned M5 and M8 contracts to the next API stage rather
than reconstructing or caching hidden server state.

The browser keeps only disposable in-memory workflow state. It presents
structured API errors, missing-data records, stage prerequisites, timestamps,
counts, findings, recommendations, retrieval scores/provenance, package
digests, and expandable raw JSON for debugging. A development proxy keeps the
default client same-origin with FastAPI; an optional build-time API base URL
supports other local arrangements. M11 does not calculate metrics, infer a
diagnosis, synchronize Qdrant, invoke an LLM, apply recommendations, or add a
production deployment boundary.

Local startup resolves `.env` from the repository root rather than process
working directory. A read-only development preflight probes Prometheus and
Qdrant readiness plus the configured derived collection before the recommended
API command starts. Knowledge synchronization remains a separate explicit
mutation. The React header independently checks FastAPI liveness so a missing
API is visible before the first workflow action.

M18 replaces this disposable console with the final production-oriented client
only after M17 accepts and freezes the backend. It keeps the two-column mental
model while adding durable operation recovery, inference and validation,
paired-quality evaluation, recommendation-effectiveness workflows, artifact
history, and lineage navigation. The browser uses backend operation IDs across
refreshes, clearly separates measured, deterministic, retrieved, generated,
and validated data, and performs no domain calculation or direct service
access.

The optimized client is deployable as static assets behind a same-origin
reverse proxy, with runtime API configuration, accessibility, security headers,
cache/version behavior, and external TLS/authentication integration documented.
Kubernetes, Prometheus, Qdrant, and Ollama remain reachable only through
FastAPI, never directly from the browser.

## Storage

- Prometheus: time series.
- Kubernetes API: live configuration and state.
- JSON artifacts: reproducible experiments, observations, analyses, LLM
  inputs/outputs, validations, evaluations, operations, lineage, and acceptance
  reports.
- Markdown/JSON: canonical knowledge.
- Qdrant: embeddings and searchable knowledge payloads.

Qdrant and any artifact-catalog index are derived and rebuildable;
`knowledge/manifest.json`, registered Markdown, and immutable owning-component
artifacts remain authoritative.

No ClickHouse, crawler, or additional database.

## Project Foundation

- Python code is an installable `src/kri` package targeting Python 3.12+.
- Process configuration comes from `KRI_` environment variables, with `.env`
  supported only as a local-development convenience.
- Configuration validation happens before a component contacts an external
  service.
- Blocking external clients remain behind injectable component boundaries so
  offline verification does not require Kubernetes, Prometheus, Qdrant, Ollama,
  model downloads, or a browser.
- M12–M17 backend contracts and verification must be accepted before M18 adds
  the final frontend; M18 cannot become an alternate backend implementation.
