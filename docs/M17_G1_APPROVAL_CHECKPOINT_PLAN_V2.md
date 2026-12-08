# M17 Plan V2 G1 approval checkpoint

Prepared: 2026-11-19  
Status: **PREPARED FOR REVIEW; not approved or executable yet**  
Plan ID: `m17-real-service-acceptance-20261119-v2`  
Plan file SHA-256:
`58134428bac8a17b11cf189ab61d9944377ca178902b12372cb2c7fb38557a57`

This checkpoint grants no authority. Preparation used local files and process
and socket inspection only. No service was started, no HTTP or Kubernetes call
was made, no acceptance gate was invoked, and the V2 contained root remains
absent.

The current real-service runner remains intentionally bound to terminated V1.
V2 execution is blocked until a separately reviewed, offline-tested change
binds it to the exact V2 plan and implements P1. Approval text may be reviewed
now, but it must not be converted to an approval artifact or executed before
that implementation checkpoint passes.

## Minimal revision from V1

V2 changes only the missing FastAPI startup precondition:

- G1 approval includes P1, a separately recorded local process precondition.
- P1 runs exactly `.venv/bin/kri-api` from the repository root and requires the
  owned process to bind `127.0.0.1:8000`.
- P1 performs no HTTP request; the first HTTP request remains the fixed G1
  `api_health` action.
- P1 has no retry or repair path and fails closed on an occupied port, ambiguous
  process, startup failure, or nonterminal/invalid default operation state.
- The exact P1 process is stopped after G1 passes or stops. G1 approval does not
  authorize cleanup of any other process or file.

The G1 action order, dependency identities, evidence rules, mandatory stops,
mutation prohibitions, G2/G3 approval boundaries, and final-report policy remain
unchanged.

## Preserved V1 failure evidence

These identities were revalidated locally and are immutable inputs to V2:

| V1 item | Verified identity |
| --- | --- |
| Plan | file SHA-256 `8bf6ffedd5374a4ccbf1daaac4459a7c95f1f4d658ca9738fe2dd8a7873edd8d` |
| G1 approval | file SHA-256 `6a28b6354bc9ebaf4278f40b4cde842601492a4add10c2988f61948d333f53f4` |
| G1 STOP evidence | canonical SHA-256 `955a798261e23b16e9481586f32550ea61eecc00b88aeeed48fcecfb8265b137`; file SHA-256 `9965a141901b73f41b65c23a998bee60ba01e7630065d0e8886af0819b61f48b`; status `stopped` |
| Result record | file SHA-256 `41d07f2fa1b1ab7ef953dee21b069fbf0303c556b31806a2d8f491e6369553ee` |

V2 cannot overwrite, repair, retry, reinterpret, or use V1 as passing evidence.
Any V1 drift is a mandatory stop before P1.

## Frozen evidence required before P1

The V2 runner must revalidate all of the following before starting FastAPI. A
mismatch stops before process creation and does not authorize regeneration.

| Purpose | Exact retained identity |
| --- | --- |
| Offline acceptance | report `m17-offline-20261119-02`; canonical SHA-256 `8fff872bdd0ca3f1d65bfa3c845b6ce31e801917924b16cfa751d2bcc8bcc091`; all ten offline checks passed |
| API compatibility | manifest `m17-backend-compatibility-v1-1` 1.1.0; canonical SHA-256 `c1f760c47e34edb459426205f4719b4a8e0f70dcf24df55298a5bb282bfb9a62` |
| M12 Qwen/validator evidence | run `m12-qwen3-4b-rag-off-20261103h`; file SHA-256 `d6da769e360dc4bde18a6c60fb8fee0d6e006d056a465810ab76315816d235ef` |
| M13 paired evaluation | `m13-final-20261105`; file SHA-256 `640235f42e11da4ed781d1fe00054370d8a1a5037e91e5e086164f708a665c7f` |
| M14 final effectiveness | `m14-v6-cpu-limit-effectiveness-policy-1-1`; file SHA-256 `fe256b953da80905530f44e702309356cb8e0dc65114824d58ed1f632de7136c` |
| Recovery target | `m14-kri-workload-cpu-limit-20261109-v4-audited`; file SHA-256 `6645be759284aecfcaa1ffd4fbff27d473c11be435a4fb46440a277af6065dd3` |
| Retained model identity | `qwen3:4b`; digest `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7` |

## Exact P1 authority after future approval

P1 authorizes this ordered local-only scope once:

1. Validate the exact V2 plan/approval, frozen artifacts, V1 preservation
   identities, executable/shebang, required repository directories, default
   operation store, and absence of a process/listener on port 8000.
2. Create only the V2 contained approval/runtime paths needed to record P1.
3. From
   `/home/kheilikdzmitry/VSCodeFolder/kubernetes-resource-intelligence`, start
   one process whose executable command is exactly:

   ```text
   .venv/bin/kri-api
   ```

4. Record its PID and process-start identity, and require that exact process to
   own `127.0.0.1:8000`. Do not call any endpoint during P1.
5. Run the fixed G1 action sequence exactly once.
6. On G1 PASS or STOP, terminate only the recorded process, verify its exit and
   listener removal, and seal bounded redacted startup metadata. Do not retry.

The following are explicitly outside P1: `make dev-api`, `dev-check`, direct
Uvicorn commands, reload/multiple workers, another host or port, dependency
probes, HTTP requests, Kubernetes commands, operation submission/recovery,
artifact generation, and service repair.

The current local inspection found no port-8000 listener, no matching API
process, and no `.kri-state/operations/` directory. Those are observations at
checkpoint preparation, not frozen claims; they must be checked again after
approval and before startup.

## Exact configured dependency identities

These are locally validated configuration values, not claims of live readiness.

| Dependency | Required identity/state captured by G1 |
| --- | --- |
| FastAPI | P1-owned loopback API `http://127.0.0.1:8000`; API version `v1` |
| Kubernetes | context `kind-kube-optimizer`; namespace `payments`; Deployment and Service `kri-workload` |
| Deployment | nonempty UID matching collector identity; ownership labels; exactly one `application` container; image `kri-workload:local` |
| Service | nonempty UID and non-headless cluster IP; ownership labels; selector `app.kubernetes.io/name=kri-workload`; one `http` port `8080` targeting `http` |
| Pods | application selector; unique nonempty names/UIDs; every Pod Ready; every restart count a present nonnegative integer |
| Prometheus | `http://localhost:9090/` |
| Qdrant | `http://localhost:6333/`; collection `kubernetes_knowledge`; vector size `384`; distance `Cosine`; point count at least one and captured exactly |
| Ollama | `http://localhost:11434/`; model/digest pinned above |
| Artifact roots | repository `results/` and `evaluation/`, validated against frozen identities |

## Exact G1 authority after P1

The fixed ordered actions remain exactly:

1. `frozen_evidence`: local digest/schema validation and read-only retained-file
   inventory; sanitized configuration, Python, Git, and UTC metadata.
2. `api_health`: one `GET http://127.0.0.1:8000/healthz`.
3. `api_readiness`: one `GET http://127.0.0.1:8000/readyz`, requiring exactly
   six Ready checks: Kubernetes, Prometheus, Qdrant, Ollama model, artifact
   stores, and knowledge index.
4. `kubernetes_baseline`: fixed namespaced GETs for the Deployment, Service,
   selected Pods/Events, and Jobs; capture exact image, Service, Pod, readiness,
   restart, and active-load-Job identities.
5. `prometheus_readiness`: one `GET http://localhost:9090/-/ready`.
6. `qdrant_readiness`: one `GET http://localhost:6333/readyz`.
7. `qdrant_collection`: one
   `GET http://localhost:6333/collections/kubernetes_knowledge`.
8. `ollama_model`: one `GET http://localhost:11434/api/tags`.

The approved workflow may write only below:

```text
.kri-state/acceptance-real/m17-real-service-acceptance-20261119-v2/
├── approvals/g1.json
├── runtime/          # bounded P1 PID/start/log metadata
├── startup/p1.json   # create-only P1 outcome/digest record
└── evidence/g1.json  # create-only G1 evidence
```

It must stop after sealing and validating P1/G1 records, shutting down the
P1-owned process, and presenting their digests and exact Kubernetes baseline.
It does not authorize G2, G3, recovery seeding, metrics/RAG requests, final
report creation, or cleanup beyond the exact P1-owned process.

## Mandatory stops and prohibitions

P1 must stop on any plan/approval/V1/frozen identity drift, occupied port,
ambiguous process ownership, invalid executable/shebang, missing required root,
invalid or nonterminal default operation record, startup write outside the V2
root, early exit, wrong listener, secret-bearing output, or need to retry.

G1 retains every V1 mandatory stop: missing, extra, failed, timed-out,
malformed, secret-bearing, or truncated evidence; dependency not Ready;
absent/unready or ambiguously identified workload; context, namespace, image,
Deployment, Service, selector, or port mismatch; empty/duplicate Pod identity;
missing, Boolean, string, negative, or invalid restart count; active
`kri-load-*` Job; Qdrant drift; model-digest mismatch; or any need for mutation
or repair.

Explicitly prohibited throughout:

- Kubernetes apply, patch, create, delete, rollout, port-forward, exec, load
  Job, experiment, or application traffic;
- `X-KRI-Mutation-Approval` or any mutation route;
- Prometheus, Qdrant, or Ollama writes, synchronization, or inference;
- new observation, inference, validation, quality, or effectiveness artifacts;
- repair, retry, selective rerun, fallback, or modification/deletion of any
  retained or V1 evidence;
- any host, endpoint, resource, write path, process, or action not listed above.

A P1 or G1 STOP record is retained and cannot authorize G2.

## Exact approval contract

No V2 approval artifact exists. After the runner-binding prerequisite and an
explicit user approval, the contained G1 approval must use:

- `approval_id`: `m17-g1-approval-20261119-v2`;
- `gate`: `g1`;
- exact V2 plan ID and SHA-256 above;
- scope explicitly including P1 and one G1 execution;
- approving actor and timezone-aware receipt time; and
- no prior evidence, G1 evidence, or report binding.

The exact future approval sentence is:

```text
I approve P1 and G1 for plan m17-real-service-acceptance-20261119-v2,
SHA-256 58134428bac8a17b11cf189ab61d9944377ca178902b12372cb2c7fb38557a57;
start exactly one local FastAPI process with .venv/bin/kri-api under the P1
scope, execute G1 once, stop the owned process, and stop before G2 or G3.
```

Any changed digest, command, process/port, expanded operation, endpoint,
mutation, traffic, or later gate requires a new checkpoint/plan or separate
gate-specific approval. Approval of P1/G1 never implies approval of G2 or G3.
