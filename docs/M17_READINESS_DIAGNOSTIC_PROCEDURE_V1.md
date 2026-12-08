# M17 readiness diagnostic procedure V1

Prepared: 2026-11-24  
Status: **PREPARED — not approved or executed**  
Purpose: isolate the dependency responsible for an M17 `/readyz` HTTP 503
before preparing another acceptance plan

This procedure grants no authority. Preparation used source, retained evidence,
sanitized effective configuration, and local filesystem reads only. No process
or service was started, no socket or external dependency was contacted, no
Kubernetes command ran, and no acceptance gate or workload executed.

## HTTP 503 rule

`GET /readyz` runs six independent read-only probes concurrently. Each probe
exception becomes one `not_ready` check with a bounded message. If any check is
`not_ready`, the aggregate response is `not_ready` and FastAPI returns HTTP 503.
Only an all-`ready` result returns HTTP 200.

An error outside an individual probe—for example, an invalid readiness clock or
response-contract construction failure—is not the documented 503 path and may
instead be an HTTP 500. `/healthz` does not run these probes and cannot report
dependency readiness.

## Current non-secret configuration

| Setting | Effective local value |
| --- | --- |
| Kubernetes | context `kind-kube-optimizer`; namespace `payments` |
| Workload image | `kri-workload:local` |
| Prometheus | `http://localhost:9090/` |
| Qdrant | `http://localhost:6333/` |
| Qdrant collection | `kubernetes_knowledge` |
| Ollama | `http://localhost:11434/` |
| Ollama model | `qwen3:4b` |
| Configured model digest | absent (`KRI_OLLAMA_MODEL_DIGEST` is not set) |
| Artifact roots | `results/`, `evaluation/`, `.kri-state/` |
| Operation store | valid; zero records |

URLs are shown without credentials. The missing configured model digest means
the `/readyz` model check currently requires an installed `qwen3:4b` with a
well-formed digest, but does not compare it with the retained M12 digest
`359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`.
The acceptance runner's later independent model-identity action still requires
that exact retained digest.

The three artifact roots are currently nonsymlink directories with read/write
access, and the operation-store envelopes currently validate. This makes an
`artifact_stores` failure less likely in the current state, but it does not
retroactively establish their state during V2.

## Every documented 503-producing check

### `kubernetes`

The probe runs the production `KubernetesCollector` with a five-second reader
timeout. It issues namespaced, read-only `kubectl get` calls for:

- `deployment/kri-workload`;
- Pods selected by
  `app.kubernetes.io/name=kri-workload,app.kubernetes.io/component=application`;
  and
- Events in namespace `payments`.

The check becomes `not_ready` if any command cannot start, times out, exits
nonzero, returns invalid/non-object JSON, or if collector/contract validation
raises. Validation failures include malformed Deployment identity or required
metadata, invalid container/resource structures, malformed Pod lists or
container statuses, invalid restart counts, malformed Event objects or
timestamps, and an invalid final `WorkloadSnapshot`.

An important boundary: a successfully constructed snapshot may contain
`MissingData`, zero Pods, or non-ready Pods and still make this dependency probe
`ready`. Those states remain mandatory failures in the separate G1 workload
baseline; `/readyz` is reachability/parse readiness, not workload acceptance.

### `prometheus`

The probe performs one GET of `http://localhost:9090/-/ready` with a
three-second timeout and reads one response byte. An HTTP error, connection or
name-resolution failure, timeout, or other request exception makes the check
`not_ready`. No PromQL query or write occurs.

### `qdrant`

The probe performs one GET of `http://localhost:6333/readyz` with a three-second
timeout and reads one response byte. An HTTP error, connection or
name-resolution failure, timeout, or other request exception makes the check
`not_ready`. This check does not validate collection contents.

### `ollama_model`

The probe performs one GET of `http://localhost:11434/api/tags` with a
five-second timeout. It becomes `not_ready` for an HTTP/network/timeout error,
invalid JSON, a non-object response, a missing/non-list `models` field, an
absent `qwen3:4b` entry, or a missing/malformed 64-character lowercase-hex
digest on that entry. If `KRI_OLLAMA_MODEL_DIGEST` is configured, a mismatch
also fails. That mismatch branch is inactive in the current configuration
because the setting is absent.

### `artifact_stores`

The check becomes `not_ready` if `results/`, `evaluation/`, or `.kri-state/` is
not a directory or lacks process read/write access. It also fails if
`.kri-state/operations/` has too many JSON files, a symlinked or oversized
record, unreadable/invalid JSON, an invalid operation contract, or an envelope
digest mismatch. An absent operation directory is valid and no write is made by
the probe.

### `knowledge_index`

The probe performs one GET of the configured Qdrant collection metadata using a
five-second timeout. It becomes `not_ready` for any Qdrant HTTP/network/JSON
failure, a missing collection, malformed collection metadata, vector size other
than `384`, distance other than `Cosine`, or `points_count < 1`. This is
independent of the basic `qdrant` health check, so Qdrant can be ready while the
knowledge index is not.

## Minimal approval-gated diagnostic

The diagnostic must be a new operation with its own create-only evidence root;
it must not reuse or write below either V1 or V2 acceptance root.

### D0 — local preflight

Before requesting approval:

1. Bind this procedure's file SHA-256 and the immutable V1/V2 evidence hashes.
2. Capture only sanitized effective settings listed above.
3. Require no existing matching `.venv/bin/kri-api` process or port-8000
   listener and a valid terminal/empty operation store.
4. Predeclare a create-only diagnostic record path below a new
   `.kri-state/diagnostics/<diagnostic-id>/` root.

D0 is local-only and grants no live authority.

### D1 — one readiness capture, only after explicit approval

1. Revalidate D0 and start exactly one repository-root `.venv/bin/kri-api`
   process on `127.0.0.1:8000`, using the existing PID/start-time/listener
   ownership controls.
2. Issue exactly one `GET /healthz`. Require HTTP 200 and the exact schema-1.0
   process-health response.
3. Issue exactly one `GET /readyz`. Accept only HTTP 200 or 503 for diagnostic
   capture; read at most 64 KiB and require schema-1.0 `ApiReadinessResponse`
   with exactly the six unique names above.
4. In memory, redact every check message before persistence. Retain only the
   aggregate status, each check name/status/time, bounded redacted message,
   response size, and HTTP status. Do not retain headers, credentials, or an
   unredacted response body.
5. Stop only the owned FastAPI process and verify its PID and listener are gone.
6. Persist one bounded create-only diagnostic envelope with the procedure hash,
   sanitized configuration, process-cleanup result, and captured check results.
   Stop without repair, retry, acceptance execution, or dependency mutation.

One `/readyz` call is sufficient because the implementation waits for and
reports all six probes even when several fail. The failing dependency set is
exactly the set of returned `not_ready` checks. If all six return `ready`, record
the V2 failure as non-reproduced/currently transient or configuration-dependent;
do not infer that acceptance will pass.

### Optional D2 — targeted clarification

D2 is not pre-approved by D1. Request separate approval only if one D1 message
does not distinguish a safe corrective action. Permit only the single failing
check's existing read path:

- the three fixed Kubernetes GETs for `kubernetes`;
- `GET /-/ready` for `prometheus`;
- `GET /readyz` for `qdrant`;
- `GET /api/tags` for `ollama_model`;
- local path/envelope validation for `artifact_stores`; or
- GET of collection metadata for `knowledge_index`.

Do not execute healthy probes again. D2 must use a fresh diagnostic ID and must
stop after bounded redacted evidence is captured.

## Prohibited operations

- No acceptance G1/G2/G3 execution or reuse of a terminated plan.
- No workload request, load Job, experiment, inference, or model generation.
- No Kubernetes, Prometheus, Qdrant, Ollama, artifact, or operation mutation.
- No mutation-approval header, knowledge synchronization, container start, port
  forward, repair, retry, or cleanup beyond the exact owned FastAPI process.
- No modification, relabeling, or enrichment of V1/V2 approvals, startup
  records, evidence, or result documents.

After D1, any remediation and any new acceptance attempt require separate,
explicitly scoped approval and a new versioned acceptance plan.
