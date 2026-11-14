# Architectural Decisions

## D001 — Storage
Use Prometheus for metrics, Qdrant for vector retrieval,
and versioned JSON/Markdown for reproducible evidence.

## D002 — Model
Use one local LLM in a later development phase.

## D003 — Analysis
Numerical recommendations are deterministic Python calculations.

## D004 — RAG
Use one Qdrant collection with document-type metadata.

## D005 — User Experience
Two-panel interface: workload control and incident analysis.

## D006 — Safety
No autonomous Kubernetes remediation.

## D007 — Scope
The first implementation phase ends at the LLM input package.

## D008 — Workloads
Configure workload behavior independently of incident labels.

## D009 — M1 Kubernetes Boundary
Use a fixed-name Deployment and Service for the disposable application and one
DNS-label-safe Job per load experiment. Target only a configured, pre-existing
namespace, pass context and namespace to every `kubectl` call, and keep
application and load lifecycles independent.

## D010 — M2 Metrics Sources
Use kubelet/cAdvisor for container CPU usage, CPU throttling, and memory working
set. Instrument the disposable application directly for HTTP throughput, errors,
and latency. Prometheus scrapes both sources and keeps raw series distinct; M2
does not calculate observations or substitute absent metrics.

## D011 — Disposable Prometheus
Run project-owned Prometheus resources in `kri-monitoring` with emptyDir storage,
six-hour retention, a pinned image, non-root security, and least-scope RBAC for
node proxy metrics and annotated Pod discovery. Do not alter unrelated monitoring
installations.

## D012 — Deterministic Analysis Policy
Analyze resource signals per Pod/container and aggregate only HTTP context.
Policy version 1.1 detects CPU throttling at 20%, CPU peak/limit saturation at
90%, memory max/limit pressure at 90%, and request mismatch at 120%. Do not
repair counter resets or infer negative findings from missing inputs. Emit only
increase recommendations, round them to Kubernetes units, cap them at twice the
current setting, and require explicit approval for every resource change.
Coalesce repeated counter evaluations before calculating CPU peaks. Treat
throttling at 50%, limit utilization at 100%, and request utilization at 150%
as critical; lower detected values are warnings. Report finite-window,
scrape-resolution, near-threshold, and recommendation-cap uncertainty.

## D013 — Canonical Knowledge Format
Store canonical M6 knowledge as human-readable Markdown registered by one
versioned JSON manifest. The manifest, not a vector database, owns document
identity, semantic version, verification status, provenance, relative path, and
content digest. Reject checksum drift, unsafe or duplicate paths, unregistered
Markdown, incomplete document-type coverage, and invalid verification metadata.
Keep loading and inspection local and read-only; Qdrant indexing begins in M7.

## D014 — Derived Qdrant Knowledge Index
Use one configured project collection with cosine vectors from a deterministic,
versioned local feature-hashing embedder. Chunk canonical Markdown by section
with stable bounded chunks and deterministic UUID point IDs. Store complete
document, verification, source, chunk, repository, and implementation metadata
in every payload. Synchronize only project-owned points and fail on incompatible
collection schema instead of recreating it. Default retrieval to verified
documents. Treat Qdrant as rebuildable derived state; M6 files remain canonical.

## D015 — Pretrained Semantic Embeddings
Supersede D014's local feature hashing with the Apache-2.0
`sentence-transformers/all-MiniLM-L6-v2` model executed locally through
FastEmbed. Use its 384-dimensional normalized dense vectors for both indexing
and queries, record the exact model name and embedder version in derived
payloads, and bump the incompatible Qdrant index schema to 2.0. Keep offline
tests deterministic and network-free by injecting a model double through the
same validated embedding boundary.

## D016 — Analysis-Grounded Retrieval Evaluation
Construct M8 retrieval queries only from validated M5 condition and
recommendation fields, and retain every originating analysis reference in the
retrieved evidence package. Query once per recommendation and group remaining
conditions by type to avoid replica-count-dependent duplicate retrieval. Measure
quality against a fixed, separately authored and reviewed graded-judgment
dataset using Recall@k, MRR@k, and nDCG@k. Record the dataset digest and exact
results; report threshold failure without changing judgments or hiding misses.
Classify query intent into reference, runbook, or incident scope, retrieve 20
semantic candidates, and apply a fixed 85% semantic/15% exact-term rerank. Keep
both component scores so the final ordering remains inspectable.

## D017 — Validated LLM Handoff
Represent M9 as structured, versioned data rather than free-form prompt text.
Preserve every M5 finding and uncertainty exactly, include only its transitive
statistic/evidence closure, and bind the complete M5 and M8 sources with
canonical digests. Bound retrieved text to three ranked hits per query, twelve
deduplicated excerpts, and 600 characters per excerpt while recording retrieved
and included counts. Persist immutable JSON inside a package-digest envelope.
Reject mismatched or dangling inputs; do not recalculate numbers, invoke an LLM,
or infer Kubernetes changes.

## D018 — Thin Versioned HTTP Orchestration
Expose M1-M9 through one `/api/v1` FastAPI boundary whose successful bodies are
the existing contracts. Keep Kubernetes mutation explicit and separate from all
collection/analysis routes. Persist only artifacts whose owning milestones
already define immutable stores (M4 observations and M9 packages); return M5
analysis and M8 evidence directly and require clients to pass those exact
contracts forward. Query only an already synchronized Qdrant index. Use typed
422/404/409/502 failures, dependency-injected services for offline testing, and
no implicit LLM inference or remediation.

## D019 — Local Inference Trust Boundary

Fulfill D002 with a configured Qwen3 model run locally through Ollama, using
only a validated M9 artifact. Persist exact model identity, options, prompt
contract, timings, and raw output. Keep inference separate from a deterministic
validator that checks all identities, citations, numerical claims,
recommendation values, and uncertainty coverage. Preserve rejected output;
never repair or promote it.

## D020 — Paired RAG Evaluation

Measure LLM benefit with fixed, independently reviewed, paired RAG-on/RAG-off
cases. Hold analysis, model identity/settings, prompt, and trial plan constant;
retain invalid trials in denominators and report supported claims, citations,
coverage, recommendation consistency, latency, and variability. A model judge
may supplement but cannot replace deterministic metrics and reviewed labels.

## D021 — Recommendation Effectiveness

Apply only deterministic M5 resource values in explicitly approved, bounded
baseline/candidate experiments. Require a mutation preflight, comparable
repeated trials, lifecycle and observation integrity, regression guardrails,
and verified rollback/cleanup. Classify missing or incomparable evidence as
inconclusive; LLM prose cannot supply an applied value.

## D022 — Artifact Lineage

Keep owning-component artifacts authoritative and build discovery from their
explicit IDs, parent references, and canonical digests. Treat any catalog index
as rebuildable derived state. Report corruption, orphaning, cycles, and source
drift rather than inferring lineage from filenames or hiding invalid artifacts.

## D023 — Durable Backend Operations

Represent long inference, evaluation, and experiment workflows as versioned
FastAPI operation resources with bounded concurrency, idempotency, timestamps,
progress, cancellation semantics, restart reconciliation, and immutable result
references. Operation state coordinates work but does not replace result
artifacts or weaken Kubernetes mutation approval.

## D024 — Backend Acceptance Gate

Preserve D007 as the completed first-phase boundary and extend final product
scope through M18. Complete and verify M12–M17 before M18 begins. Backend
acceptance requires both offline checks and the explicitly required real kind,
Prometheus, isolated Qdrant, and local Qwen3 evidence. Freeze accepted API and
artifact contracts for the final UI; a skipped or inconclusive mandatory check
blocks acceptance.

## D025 — Final UI Boundary

Build M18 as a production-oriented static React client over the accepted
FastAPI contracts. The browser owns presentation and interaction state only;
it never contacts Kubernetes, Prometheus, Qdrant, or Ollama directly and never
calculates analysis, validation, or experiment effects. TLS and identity policy
remain deployment-platform boundaries unless later scope explicitly changes.

## D026 — Evidence-Bound Rollout Warning Recovery

Supersede M14's unconditional rollout-warning stop only when the digest-approved
plan contains the exact `m14-gate-schema-1.2` stop-condition marker and the gate
evidence uses schema 1.2. A current candidate Pod's rollout-phase `Unhealthy`
readiness-probe
warning is recoverable after two explicit post-rollout health checkpoints at
least 60 seconds apart prove the exact Pod set remained Ready at zero restarts,
all required targets stayed healthy, and the node stayed Ready without pressure.
The stabilization interval must not intersect a recorded measurement interval;
a completed baseline measurement may precede candidate rollout and
stabilization.
Do not recover liveness warnings, unknown-Pod warnings, warning types or reasons
outside that narrow form, or any measurement-window/inter-trial warning. Missing
or inconsistent stabilization evidence fails closed. Preserve schema-1.1
behavior and all retained V5 artifacts unchanged; policy changes apply only to
newly approved plans and evidence.

## D027 — Empty Event Sets Are Evidence

Treat a successful Kubernetes Events GET with no events related to the observed
Deployment/current Pods as a valid empty observation, not missing data. M3 must
continue to fail on transport/protocol errors and retain malformed or missing
timestamps as explicit quality evidence. M14 effectiveness policy 1.1 recognizes
both the new empty representation and the exact legacy marker `no related events
were reported` when the retained event set is empty; it does not suppress other
quality issues or unavailable required
measurements. Preserve policy-1.0 reports and all retained V6 bytes unchanged;
any new interpretation is emitted only in a new policy-1.1 report.
