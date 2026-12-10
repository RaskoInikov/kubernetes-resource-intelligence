# Product Definition

## Objective

Build a local, evidence-grounded Kubernetes resource intelligence system that:

- runs a disposable workload and collects real Kubernetes and Prometheus data;
- detects resource-related conditions with deterministic, traceable analysis;
- retrieves verified operational knowledge from Qdrant;
- explains the analysis with a local Qwen3 model without allowing model output
  to replace measured facts or deterministic recommendations;
- evaluates retrieval and recommendation effectiveness reproducibly; and
- exposes the complete workflow through FastAPI and a production-oriented
  React operator interface.

The intended user is an operator or developer investigating a bounded,
explicitly selected Kubernetes workload. The product supports diagnosis and
experimentation; it is not an autonomous remediation controller.

## Final User Experience

The final interface preserves the established two-column layout.

### Left: Workload and Experiment Control

- Configure CPU and memory requests and limits.
- Configure replica count.
- Configure load mode, concurrency, rate, and duration independently.
- Start, inspect, stop, and clean up disposable load experiments.
- Inspect lifecycle provenance and compare controlled experiment runs.
- View real CPU, throttling, memory, throughput, errors, and latency.

### Right: Evidence and Explanation

- Discover or collect immutable observation snapshots.
- Run deterministic analysis and inspect supporting measurements.
- Retrieve verified documentation, runbooks, and historical incidents.
- Build and inspect the validated LLM input package.
- Run local Qwen3 inference and inspect raw output, validation results,
  accepted claims, citations, and explicit rejection reasons.
- Compare reproducible RAG-on and RAG-off evaluations.
- Inspect recommendation-effectiveness reports, artifact history, and complete
  data lineage.

Long-running inference, evaluation, and experiment operations expose progress,
terminal status, cancellation where safe, and actionable dependency failures.
The browser presents backend-owned contracts and never performs analysis,
validation, retrieval, or Kubernetes calculations itself.

## Product Principles

- Monitoring values come from real systems, not generated examples.
- Missing data remains missing and is never silently replaced with zero.
- Raw observations, normalized signals, calculated statistics, retrieved
  evidence, model output, validation results, and human conclusions remain
  distinguishable.
- Deterministic Python logic owns numerical findings and resource values.
- Qdrant contains a rebuildable index; canonical knowledge remains versioned
  Markdown and JSON.
- Every explanation and evaluation remains traceable to timestamped source
  artifacts, exact model/index versions, settings, and content digests.
- Local LLM output is untrusted until an independent deterministic validator
  accepts its schema, references, numerical claims, and uncertainty coverage.
- Retrieval benefit is measured with paired, fixed-dataset RAG-on/off runs;
  unsupported claims and failed validations remain visible.
- Resource recommendations are evaluated only through bounded, approved,
  controlled experiments with explicit mutations and cleanup.
- Experiment gates distinguish transient rollout readiness recovery from
  measurement instability only through explicit, timestamped stabilization
  evidence; missing or contradictory evidence remains a mandatory stop.
- Kubernetes resource changes always require explicit approval. No
  LLM-generated patch is applied directly and no recommendation is applied
  autonomously.
- Offline tests use recorded responses or deterministic doubles. Real-service
  verification is identified separately.

## Delivery Phases

M0–M11 are the completed foundation: disposable workload control, monitoring,
collectors, replayable observations, deterministic analysis, canonical
knowledge, Qdrant retrieval, validated LLM input, FastAPI, and a disposable
testing interface.

M12–M17 completed all backend, ML, retrieval, validation, controlled
experimentation, lineage, API, and reliability work. Their acceptance evidence
is recorded in `docs/PROGRESS.md`.

M18 replaced the disposable testing interface with a production-oriented React
experience over the accepted backend contracts and passed real-browser
acceptance. The current single-page Kubernetes LLM Experiment Playground uses
an aligned two-column Experiments and Analysis dashboard with paired resource/
pipeline, load/answer, and graphs/evidence rows. It offers independent, bounded
resource and load presets plus inline Custom values validated against the
backend contracts. Pressing the single Start Experiment & Analysis button explicitly authorizes
the selected Deployment change and one bounded disposable load Job before the
UI sends the existing mutation-approval header. An authorized run verifies
rollout and restart stability, records the load result, collects a fresh
observation, runs deterministic analysis and Qdrant retrieval, builds the
validated input, invokes durable local Qwen3 inference, and independently
validates its output. A separately confirmed Apply Configuration action merges
only deterministic analyzer recommendations into the analyzed workload,
rejects stale identity or configuration, and synchronizes the UI only after a
verified rollout; generated prose cannot supply mutation values.
Generated prose, retrieved guidance, and immutable
identities are shown as distinct data, while complete measurements and
deterministic analysis remain in the inspectable artifacts. The LLM Answer adds compact scenario badges sourced
only from deterministic condition codes and shows root-cause text only when an
accepted Qwen3 artifact contains an explanation bound to a detected condition.
It shows a recommendation only when the accepted artifact exactly matches a
deterministic recommendation identity, resource, and current/recommended values;
the displayed quantities always come from the Python analysis.
Retrieved Qdrant guidance remains in the separate Evidence & Sources view;
relevance scores are ranking signals rather than confidence or proof.

## Final Scope Boundary

The completed product ends at operator-reviewed, locally generated and
independently validated explanations plus reproducible retrieval and resource
effectiveness evaluations. It includes deployment-oriented frontend assets and
documented service boundaries.

Autonomous remediation, direct application of model-generated changes,
multi-cluster fleet management, model training or fine-tuning, managed-cloud
LLM dependencies, a web crawler, and a general-purpose observability platform
remain outside M18. Authentication, authorization, TLS termination, durable
multi-user scheduling, and backup policy belong to the external deployment
platform unless a later milestone explicitly brings them into scope.
