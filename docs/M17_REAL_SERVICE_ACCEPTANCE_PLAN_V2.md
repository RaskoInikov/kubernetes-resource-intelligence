# M17 Real-Service Acceptance Plan V2

Status: prepared, not approved, not executed  
Plan ID: `m17-real-service-acceptance-20261119-v2`  
Prepared: 2026-11-19  
Supersedes for future execution: `m17-real-service-acceptance-20261119-v1`  
Compatibility manifest: `m17-backend-compatibility-v1-1` 1.1.0,
canonical SHA-256
`c1f760c47e34edb459426205f4719b4a8e0f70dcf24df55298a5bb282bfb9a62`

## Objective and minimal V2 change

Close only the two remaining M17 acceptance checks, `real_service_suite` and
`real_cleanup`, with the smallest fresh-real scope. Reuse retained M12–M15
evidence, run no load experiment, perform no Kubernetes or Qdrant mutation, and
do not invoke Qwen when the configured model identity still matches retained
successful evidence.

V2 makes one execution-policy correction: G1 approval also authorizes a
separate, controlled local precondition that starts exactly one FastAPI process
from the repository root with `.venv/bin/kri-api`. The precondition is not an
acceptance check and cannot make G1 pass. It exists only to make the already
approved loopback GET checks reachable. All G1–G3 evidence, stop conditions,
mutation prohibitions, approval chaining, and cleanup boundaries from V1 remain
in force.

This document grants no authority. Every gate requires a separate approval
quoting this plan ID and the exact SHA-256 of this file. Approval of one gate
does not approve a later gate.

## Immutable V1 failure preservation

V1 is terminated and cannot be retried, repaired, or used as passing G1
evidence. V2 must revalidate and preserve these exact byte identities before
creating any V2 approval or runtime file:

| V1 item | Required identity |
| --- | --- |
| Plan | `docs/M17_REAL_SERVICE_ACCEPTANCE_PLAN_V1.md`; SHA-256 `8bf6ffedd5374a4ccbf1daaac4459a7c95f1f4d658ca9738fe2dd8a7873edd8d` |
| G1 approval | `.kri-state/acceptance-real/m17-real-service-acceptance-20261119-v1/approvals/g1.json`; file SHA-256 `6a28b6354bc9ebaf4278f40b4cde842601492a4add10c2988f61948d333f53f4` |
| G1 STOP evidence | `.kri-state/acceptance-real/m17-real-service-acceptance-20261119-v1/evidence/g1.json`; canonical evidence SHA-256 `955a798261e23b16e9481586f32550ea61eecc00b88aeeed48fcecfb8265b137`; file SHA-256 `9965a141901b73f41b65c23a998bee60ba01e7630065d0e8886af0819b61f48b` |
| Result record | `docs/M17_G1_READ_ONLY_RESULT_V1.md`; SHA-256 `41d07f2fa1b1ab7ef953dee21b069fbf0303c556b31806a2d8f491e6369553ee` |

Any mismatch or attempted V1 write is a mandatory stop. V2 uses a distinct
contained root and fresh approval/evidence identities.

## Frozen evidence

Before the startup precondition or any live call, the runner must verify the V1
identities above and the following retained identities. A mismatch is a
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
observations collected under V2 are `fresh-real`.

## Pre-execution implementation prerequisite

The existing real-service runner is bound to V1 and must not be invoked for V2.
Before V2 G1 execution, a separately reviewed offline change must bind the
runner to this exact plan identity and implement the startup precondition below
without weakening its fixed action order, allowlists, create-only storage,
redaction, or approval/evidence chaining. Recorded/fake tests must cover startup
success, occupied port, early exit, nonterminal operation state, PID ownership,
G1 STOP cleanup, and prohibited retry. Implementing or testing that change is
not approval to start a service or contact a dependency.

## Contained scope

Allowed live endpoints remain loopback FastAPI, the configured existing kind
cluster, project Prometheus, the configured isolated Qdrant knowledge
collection, and the configured local Ollama model endpoint. No other host is in
scope.

Allowed local writes are limited to a new create-only root:

```text
.kri-state/acceptance-real/m17-real-service-acceptance-20261119-v2/
```

It may contain approvals, evidence, bounded startup metadata/logs, an isolated
G2 operation-state directory, process metadata, and the final immutable report.
The repository `results/`, `evaluation/`, and `.kri-state/` roots must already
exist before startup; the G1 process may read them but must not create, replace,
or delete any artifact or operation envelope.

Explicitly prohibited:

- Kubernetes apply, patch, create, delete, rollout, port-forward, load Job, or
  experiment traffic;
- any request carrying the mutation-approval header;
- Prometheus, Qdrant, or Ollama writes; knowledge synchronization;
- new observation, inference, quality, or effectiveness artifacts;
- a new Qwen generation merely to prove availability;
- editing or deleting retained evidence, including every V1 file;
- accepting partial, skipped, mismatched, or truncated evidence.

## G0 — runner, plan, and startup-control validation

Present the V2 runner diff, focused offline tests, this plan ID/file SHA-256,
exact contained root, exact endpoint allowlist, expected dependency identities,
and the startup-control implementation. Stop until the user explicitly approves
G1 plus its local startup precondition.

G0 authorizes no service start, live call, acceptance action, or filesystem
write outside normal code/test outputs.

## P1 — controlled local FastAPI startup precondition

P1 is authorized only by explicit V2 G1 approval and occurs before the fixed G1
action sequence. It is not G1 evidence and does not authorize G2 or G3.

1. Revalidate the V2 plan digest, all frozen evidence, all V1 preservation
   identities, and the V2 approval before starting a process.
2. Using local filesystem/process/socket inspection only, require:
   - no listener on TCP `127.0.0.1:8000` and no existing matching API process;
   - repository-root `results/`, `evaluation/`, and `.kri-state/` directories;
   - an absent default `.kri-state/operations/` directory or a valid store
     containing terminal operations only; and
   - executable `.venv/bin/kri-api` with its shebang resolving inside the same
     repository `.venv`.
3. From the repository root, start exactly one process with the executable
   command `.venv/bin/kri-api`. Do not use `make dev-api`, `dev-check`, shell
   activation, Uvicorn directly, a second worker, reload mode, or another port.
4. Record the exact executable, working directory, PID, process start identity,
   and bounded redacted stdout/stderr below the V2 contained root. Confirm only
   that the owned PID remains alive and owns `127.0.0.1:8000`; do not issue an
   HTTP request until the G1 `api_health` action.
5. Invoke G1 exactly once. Whether G1 passes or stops, terminate only that
   recorded PID, require it to exit, and verify that its owned listener is gone.
   This ownership-bound shutdown is part of P1 safety cleanup and is authorized
   by G1; it does not authorize G3 cleanup or deletion of any retained file.

Mandatory P1 stop conditions include any identity mismatch, preexisting port
owner, ambiguous PID, invalid or nonterminal default operation state, startup
write outside the contained root, early exit, missing/wrong listener, secret in
captured output, or need to retry, repair, or use a different command. There is
no startup retry. If the owned process exists at a stop, perform only the
ownership-bound shutdown above and retain the failure metadata.

## G1 — GET-only dependency readiness

After P1 succeeds under explicit G1 approval:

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

Mandatory G1 stop conditions remain:

- any frozen identity, schema, digest, or compatibility mismatch;
- any dependency not ready, missing check, HTTP error, timeout, or secret in
  evidence;
- configured model digest differs from retained M12 evidence;
- an active project-owned load Job exists;
- the workload is absent, not fully ready, or its Pod identities/restarts cannot
  be captured unambiguously;
- any live call would require mutation or repair.

Persist one immutable G1 evidence bundle, complete P1 ownership-bound shutdown,
present both digests and the exact baseline snapshot, and stop for G2 approval.
Do not repair readiness and do not fall back to new inference. A P1 failure or
G1 STOP is immutable failure evidence and cannot authorize G2.

## G2 — bounded API integration and durable recovery

After explicit approval bound to the passing V2 G1 evidence digest:

### Read-only API path

- Start one loopback API process using production construction and the isolated
  V2 operation-state directory.
- Repeat `/healthz` and `/readyz`; identities must match G1.
- GET the current workload.
- Make exactly one metrics range query covering at most the preceding 60 seconds
  with a step of at least five seconds. This is an idle observation only; no
  traffic is generated.
- Make exactly one Qdrant-backed RAG evidence request using retained analysis
  `analysis-m9-pipeline-20261101`. It may read the existing isolated collection
  but cannot synchronize or upsert it.
- Inspect, through artifact catalog/content/lineage APIs, the pinned M12, M13,
  M14, and compatibility artifacts and verify exact digests and parent edges.
- Confirm inference/validation/history/evaluation routes expose no Kubernetes
  mutation and that no mutation route was called.

### Filesystem-only recovery path

- In the isolated V2 operation-state directory, use `OperationStore` and the
  versioned contracts—not raw JSON editing—to create one synthetic interrupted
  `running` effectiveness operation: `m17-real-recovery-20261119-v2`.
- Bind it to the retained V4 plan, approval, audited trials, verified
  rollback/cleanup states, and immutable report
  `m14-kri-workload-cpu-limit-20261109-v4-audited`.
- Start a fresh API process against that state root. Startup must reconcile the
  exact existing report to `succeeded`, increment recovery/revision once, and
  retain the exact result reference without evaluating, rerunning, or contacting
  Kubernetes, Prometheus, Qdrant, or Ollama.
- Restart once more and require terminal stability: identical result reference,
  no additional recovery increment, duplicate artifact, or rerun.

Mandatory G2 stop conditions remain:

- any unexpected write outside the contained root;
- any new inference/evaluation/observation artifact or service mutation;
- metrics/RAG response is invalid, unbounded, identity-mismatched, or incomplete;
- recovery invokes a component instead of reconciling the pinned result;
- operation identity, request digest, revision, recovery count, or result
  reference differs from the approved expectation;
- Pod membership or restart count increases from G1;
- Qdrant collection configuration/point count or Ollama model digest changes;
- any evidence is missing, invalid, secret-bearing, or truncated.

Persist G2 evidence and stop for G3 approval. A failed G2 remains a mandatory
failure; it cannot be repaired in place or selectively rerun.

## G3 — cleanup verification and report

After explicit G3 approval bound to passing G1 and G2 evidence digests:

1. Stop only loopback API processes started by G2 and remove only transient
   PID/socket files below the V2 contained root. P1 must already have stopped
   its G1 process. Retain immutable evidence and reconciled operation state.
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

Cleanup failure is mandatory even when every functional check passed. No
Kubernetes deletion is authorized because V2 creates no Kubernetes resource.

## Approval text

Each approval must quote:

```text
I approve <GATE> for plan m17-real-service-acceptance-20261119-v2,
SHA-256 <EXACT_PLAN_FILE_SHA256>, bound to evidence SHA-256 <PRIOR_GATE_SHA256>.
```

For G1, omit the prior-gate clause. G1 approval explicitly includes P1 exactly
as written and nothing else. Any different plan digest, startup command,
process/port, expanded endpoint, new artifact, inference request, Kubernetes
mutation, or cleanup target requires a new versioned plan and fresh approval.
