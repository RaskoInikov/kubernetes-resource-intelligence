# M17 Real-Service Acceptance Plan V1

Status: prepared, not approved, not executed  
Plan ID: `m17-real-service-acceptance-20261119-v1`  
Prepared: 2026-11-19  
Compatibility manifest: `m17-backend-compatibility-v1-1` 1.1.0,
canonical SHA-256
`c1f760c47e34edb459426205f4719b4a8e0f70dcf24df55298a5bb282bfb9a62`

## Objective

Close only the two remaining M17 acceptance checks, `real_service_suite` and
`real_cleanup`, with the smallest fresh-real scope. Reuse retained M12–M15
evidence, run no load experiment, perform no Kubernetes or Qdrant mutation, and
do not invoke Qwen when the configured model identity still matches retained
successful evidence.

This document grants no authority. Every gate requires a separate approval
quoting this plan ID and the exact SHA-256 of this file. Approval of one gate
does not approve a later gate.

## Frozen evidence

The runner must verify these identities before any live call. A mismatch is a
mandatory stop, not permission to regenerate evidence.

| Purpose | Artifact | Required identity |
| --- | --- | --- |
| Passing offline baseline | `.kri-state/acceptance/reports/m17-offline-20261119-02.json` | report SHA-256 `8fff872bdd0ca3f1d65bfa3c845b6ce31e801917924b16cfa751d2bcc8bcc091`; all ten offline checks passed |
| API compatibility | `evaluation/m17-backend-compatibility-v1-1.json` | manifest SHA-256 `c1f760c47e34edb459426205f4719b4a8e0f70dcf24df55298a5bb282bfb9a62` |
| Successful Qwen/validator evidence | `results/m12-verification/m12-qwen3-4b-rag-off-20261103h.json` | file SHA-256 `d6da769e360dc4bde18a6c60fb8fee0d6e006d056a465810ab76315816d235ef`; run `m12-qwen3-4b-rag-off-20261103h` |
| Paired quality evidence | `results/m13-evaluation/m13-final-20261105.json` | file SHA-256 `640235f42e11da4ed781d1fe00054370d8a1a5037e91e5e086164f708a665c7f`; evaluation `m13-final-20261105` |
| Final effectiveness evidence | `evaluation/m14-local-cpu-limit-report-v6-policy-1-1.json` | file SHA-256 `fe256b953da80905530f44e702309356cb8e0dc65114824d58ed1f632de7136c`; report `m14-v6-cpu-limit-effectiveness-policy-1-1` |
| Recovery reconciliation target | `results/effectiveness/m14-kri-workload-cpu-limit-20261109-v4-audited.json` | file SHA-256 `6645be759284aecfcaa1ffd4fbff27d473c11be435a4fb46440a277af6065dd3`; report `m14-kri-workload-cpu-limit-20261109-v4-audited` |

Retained evidence remains labeled `retained-real`; it cannot be relabeled as a
fresh run. Only readiness, API responses, restart/recovery state, and cleanup
observations collected under this plan are `fresh-real`.

## Pre-execution prerequisite

The repository currently has no real-service acceptance runner. Before G1, a
separate code-change approval must authorize a minimal runner that:

- implements only this plan's calls and contained paths;
- has offline tests with recorded/fake responses for every pass and stop path;
- never sends `X-KRI-Mutation-Approval` and rejects any configured mutation
  route;
- writes bounded, redacted, create-only evidence and a schema-1.0
  `AcceptanceReport` through the existing store;
- preserves the passing checks from `m17-offline-20261119-02` by verified
  reference rather than rerunning them;
- fails closed unless both fresh-real checks pass and cleanup is verified.

Implementing or testing that runner is not approval to contact a service.
Ad hoc shell execution is prohibited.

## Contained scope

Allowed live endpoints are loopback FastAPI, the configured existing kind
cluster, project Prometheus, the configured isolated Qdrant knowledge
collection, and the configured local Ollama model endpoint. No other host is in
scope.

Allowed local writes are limited to a new create-only root:

```text
.kri-state/acceptance-real/m17-real-service-acceptance-20261119-v1/
```

It may contain evidence, an isolated operation-state directory, process metadata,
and the final immutable report. It must not overwrite any retained artifact.

Explicitly prohibited:

- Kubernetes apply, patch, create, delete, rollout, port-forward, load Job, or
  experiment traffic;
- any request carrying the mutation-approval header;
- Prometheus, Qdrant, or Ollama writes; knowledge synchronization;
- new observation, inference, quality, or effectiveness artifacts;
- a new Qwen generation merely to prove availability;
- editing or deleting retained evidence;
- accepting partial, skipped, mismatched, or truncated evidence.

## G0 — runner and plan approval

Present the runner diff, offline test results, this plan ID/file SHA-256, exact
contained root, exact endpoint allowlist, and expected dependency identities.
Stop until the user explicitly approves G1 GET/read-only collection.

G0 approval authorizes no live call and no filesystem write outside normal
code/test outputs.

## G1 — GET-only dependency readiness

After explicit G1 approval:

1. Revalidate every frozen digest and the complete immutable offline report.
2. Record non-secret configuration identities: cluster context, namespace,
   workload image, dependency URLs without credentials, Qdrant collection,
   model name/digest, Python version, Git commit/worktree state, and UTC time.
3. Capture a read-only Kubernetes baseline for the configured Deployment,
   Service, Pods, restart counts, and existing project-owned load Jobs.
4. Call `/healthz` and `/readyz` once. Require all six readiness checks:
   Kubernetes, Prometheus, Qdrant, Ollama model, artifact stores, and knowledge
   index.
5. Independently record Prometheus readiness, Qdrant collection vector size,
   distance and point count, and the configured Ollama model digest using only
   read operations.

Mandatory G1 stop conditions:

- any frozen identity, schema, digest, or compatibility mismatch;
- any dependency not ready, missing check, HTTP error, timeout, or secret in
  evidence;
- configured model digest differs from retained M12 evidence;
- an active project-owned load Job exists;
- the workload is absent, not fully ready, or its Pod identities/restarts cannot
  be captured unambiguously;
- any live call would require mutation or repair.

Persist one immutable G1 evidence bundle, present its SHA-256 and exact baseline
snapshot, and stop for G2 approval. Do not repair readiness and do not fall back
to new inference.

## G2 — bounded API integration and durable recovery

After explicit approval bound to the G1 evidence digest:

### Read-only API path

- Start one loopback API process using production construction and the isolated
  operation-state directory.
- Repeat `/healthz` and `/readyz`; identities must match G1.
- GET the current workload.
- Make exactly one metrics range query covering at most the preceding 60 seconds
  with a step of at least five seconds. This is an idle observation only; no
  traffic is generated.
- Make exactly one Qdrant-backed RAG evidence request using retained analysis
  `analysis-m9-pipeline-20261101`. It may read the existing isolated collection
  but cannot synchronize or upsert it.
- Inspect, through the artifact catalog/content/lineage APIs, the pinned M12,
  M13, M14, and compatibility artifacts and verify their exact digests and
  parent edges.
- Confirm that inference/validation/history/evaluation routes expose no
  Kubernetes mutation and that no mutation route was called.

### Filesystem-only recovery path

- In the isolated operation-state directory, use `OperationStore` and the
  versioned contracts—not raw JSON editing—to create one synthetic interrupted
  `running` effectiveness operation:
  `m17-real-recovery-20261119-v1`.
- Bind its request to the retained V4 plan, approval, audited trials, verified
  rollback/cleanup states, and existing immutable report
  `m14-kri-workload-cpu-limit-20261109-v4-audited`.
- Start a fresh API process against that state root. Startup must reconcile the
  exact existing report to `succeeded`, increment recovery/revision once, and
  retain the exact result reference without evaluating, rerunning, or contacting
  Kubernetes, Prometheus, Qdrant, or Ollama.
- Restart once more and require terminal stability: identical result reference,
  no additional recovery increment, no duplicate artifact, and no rerun.

Mandatory G2 stop conditions:

- any unexpected write outside the contained root;
- any new inference/evaluation/observation artifact or service mutation;
- metrics/RAG response is invalid, unbounded, identity-mismatched, or incomplete;
- recovery invokes a component instead of reconciling the pinned result;
- operation identity, request digest, revision, recovery count, or result
  reference differs from the approved expectation;
- Pod membership or restart count increases from G1;
- Qdrant collection configuration/point count or Ollama model digest changes;
- any evidence is missing, invalid, secret-bearing, or truncated.

Persist the G2 evidence and stop for G3 cleanup approval. A failed G2 remains a
mandatory failure; it cannot be repaired in place or selectively rerun.

## G3 — cleanup verification and report

After explicit G3 approval bound to G1 and G2 evidence digests:

1. Stop only the loopback API processes started by this plan and remove only
   transient PID/socket files below the contained root. Retain immutable evidence
   and the reconciled operation state.
2. Repeat the G1 read-only Kubernetes snapshot. Require no acceptance-owned Job
   or Pod, unchanged workload configuration and Pod UIDs, and no restart-count
   increase.
3. Require unchanged Qdrant collection configuration and point count, unchanged
   Ollama model digest, no new inference/evaluation/observation artifact, and no
   live acceptance process.
4. Validate every evidence schema/digest and create a new immutable M17 report.
   `real_service_suite` may pass only when G1/G2 passed; `real_cleanup` and
   `cleanup_status=verified` require every G3 assertion.
5. Compute the report decision using the existing contract. Never force
   `accepted` and never overwrite an earlier report.

Cleanup failure is a mandatory failure, even when every functional check passed.
No Kubernetes deletion is authorized because this plan creates no Kubernetes
resource.

## Approval text

Each approval must quote:

```text
I approve <GATE> for plan m17-real-service-acceptance-20261119-v1,
SHA-256 <EXACT_PLAN_FILE_SHA256>, bound to evidence SHA-256 <PRIOR_GATE_SHA256>.
```

For G1, omit the prior-gate clause. Any different plan digest, expanded endpoint,
new artifact, inference request, Kubernetes mutation, or cleanup target requires
a new versioned plan and fresh approval.
