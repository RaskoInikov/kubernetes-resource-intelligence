# M17 G1 approval checkpoint V2

Prepared: 2026-11-19T11:26:56Z  
Status: **READY FOR EXPLICIT G1 APPROVAL; not approved or executed**  
Plan ID: `m17-real-service-acceptance-20261119-v1`  
Plan file SHA-256:
`8bf6ffedd5374a4ccbf1daaac4459a7c95f1f4d658ca9738fe2dd8a7873edd8d`

This checkpoint grants no authority. Its validation used local files and
offline tests only. The M17 runner was not invoked, Kubernetes and HTTP
dependencies were not contacted, and
`.kri-state/acceptance-real/m17-real-service-acceptance-20261119-v1/`
remains absent.

## Local validation result

- The plan file has the exact SHA-256 above and is unchanged from V1.
- The runner's local frozen-evidence validator passed without dispatching a
  backend action.
- All 57 focused real-acceptance orchestrator/adapter tests passed, including
  exact action order, approval/evidence chaining, create-only storage,
  loopback/GET allowlists, Deployment/image/Service drift, missing and invalid
  restart counts, duplicate Pod identities, cleanup ownership, and PASS/STOP
  report behavior.
- The corrected G1 implementation derives `identities_match`; it no longer
  assigns it unconditionally. Every Pod restart count must be present and be an
  actual nonnegative integer before `workload_ready` can pass.
- Local source identity at checkpoint preparation was Git commit
  `309e94a67e2d144e90eb69bf48658cc756e97d27` with a dirty worktree. G1 must
  record the then-current commit and dirty/clean state again; this checkpoint
  does not freeze unrelated worktree content.

## Frozen evidence required before the first live call

The runner must revalidate all of the following after approval and before
dispatching any live action. Any mismatch is a mandatory STOP and does not
authorize regeneration.

| Purpose | Exact retained identity |
| --- | --- |
| Offline acceptance | report `m17-offline-20261119-02`; canonical SHA-256 `8fff872bdd0ca3f1d65bfa3c845b6ce31e801917924b16cfa751d2bcc8bcc091`; all ten offline checks passed |
| API compatibility | manifest `m17-backend-compatibility-v1-1` 1.1.0; canonical SHA-256 `c1f760c47e34edb459426205f4719b4a8e0f70dcf24df55298a5bb282bfb9a62` |
| M12 Qwen/validator evidence | run `m12-qwen3-4b-rag-off-20261103h`; file SHA-256 `d6da769e360dc4bde18a6c60fb8fee0d6e006d056a465810ab76315816d235ef` |
| M13 paired evaluation | `m13-final-20261105`; file SHA-256 `640235f42e11da4ed781d1fe00054370d8a1a5037e91e5e086164f708a665c7f` |
| M14 final effectiveness | `m14-v6-cpu-limit-effectiveness-policy-1-1`; file SHA-256 `fe256b953da80905530f44e702309356cb8e0dc65114824d58ed1f632de7136c` |
| Recovery target | `m14-kri-workload-cpu-limit-20261109-v4-audited`; file SHA-256 `6645be759284aecfcaa1ffd4fbff27d473c11be435a4fb46440a277af6065dd3` |
| Retained model identity | `qwen3:4b`; digest `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7` |

Retained artifacts remain `retained-real`. They cannot be relabeled as G1
fresh-real evidence.

## Exact configured dependency identities

These are locally validated configuration values, not claims of current live
readiness.

| Dependency | Required identity/state captured by G1 |
| --- | --- |
| FastAPI | existing loopback API `http://127.0.0.1:8000`; schema/API version `v1` |
| Kubernetes | context `kind-kube-optimizer`; namespace `payments`; Deployment and Service `kri-workload` |
| Deployment | nonempty UID matching the collector identity; ownership labels; exactly one `application` container; exact configured image `kri-workload:local` |
| Service | namespace/name above; nonempty UID and non-headless cluster IP; ownership labels; exact selector `app.kubernetes.io/name=kri-workload`; one `http` port `8080` targeting `http` |
| Pods | selector `app.kubernetes.io/name=kri-workload,app.kubernetes.io/component=application`; unique nonempty names/UIDs; every Pod Ready; every restart count a present nonnegative integer |
| Prometheus | `http://localhost:9090/` |
| Qdrant | `http://localhost:6333/`; collection `kubernetes_knowledge`; vector size `384`; distance `Cosine`; point count at least one and recorded exactly |
| Ollama | `http://localhost:11434/`; model/digest pinned above |
| Artifact roots | repository `results/` and `evaluation/`, validated against the frozen identities above |

Deployment resource version and resources, Service UID/cluster IP, exact Pod
names/UIDs/restart counts, Qdrant point count, dependency readiness, Python
version, Git state, and UTC time must be captured from G1. They are not guessed
or copied from historical evidence.

## Exact G1 authority after approval

Approval authorizes exactly one invocation of gate `g1` and the following fixed
ordered actions:

1. `frozen_evidence`: local digest/schema validation and a read-only inventory
   of retained files; record sanitized configuration, Python, Git, and UTC.
2. `api_health`: one `GET http://127.0.0.1:8000/healthz`.
3. `api_readiness`: one `GET http://127.0.0.1:8000/readyz`, requiring exactly
   six Ready results: `kubernetes`, `prometheus`, `qdrant`, `ollama_model`,
   `artifact_stores`, and `knowledge_index`. The production readiness fan-out
   is limited to:
   - namespaced Kubernetes GETs for Deployment `kri-workload`, selected Pods,
     and Events;
   - `GET http://localhost:9090/-/ready`;
   - `GET http://localhost:6333/readyz`;
   - `GET http://localhost:6333/collections/kubernetes_knowledge`;
   - `GET http://localhost:11434/api/tags`; and
   - local artifact-root and operation-envelope reads.
4. `kubernetes_baseline`: repeat the namespaced Deployment/selected-Pod/Event
   GETs, then fixed JSON GETs for `deployment/kri-workload`,
   `service/kri-workload`, and all Jobs in namespace `payments`. Record and
   validate the exact Deployment/image/Service/Pod/restart identities and list
   active `kri-load-*` Jobs.
5. `prometheus_readiness`: one independent
   `GET http://localhost:9090/-/ready`.
6. `qdrant_readiness`: one independent
   `GET http://localhost:6333/readyz`.
7. `qdrant_collection`: one independent
   `GET http://localhost:6333/collections/kubernetes_knowledge`.
8. `ollama_model`: one independent `GET http://localhost:11434/api/tags`.

The approved workflow may create only a contained approval file and the runner's
immutable G1 evidence bundle below:

```text
.kri-state/acceptance-real/m17-real-service-acceptance-20261119-v1/
├── approvals/g1.json
└── evidence/g1.json
```

It must stop after persisting and validating G1 evidence and presenting its
digest and exact Kubernetes baseline. This approval does not authorize G2, G3,
an API process start/restart, recovery seeding, metrics range/RAG queries,
cleanup, or a final report.

## Explicitly prohibited

- Any Kubernetes apply, patch, create, delete, rollout, port-forward, exec,
  load Job, experiment, or application traffic.
- Any request with `X-KRI-Mutation-Approval`.
- Prometheus, Qdrant, or Ollama writes; Qdrant synchronization/upsert/delete;
  Ollama `/api/chat` or any inference generation.
- New observation, inference, validation, quality, or effectiveness artifacts.
- Repair, retry, selective rerun, fallback inference, or modification/deletion
  of retained evidence.
- Any endpoint, resource, host, write path, or action not enumerated above.

## Required immutable G1 evidence

`evidence/g1.json` must be a create-only, nonsymlink, at-most-two-MiB
schema-1.0 digest envelope containing:

- exact plan and approval-file SHA-256 identities;
- gate `g1`, no prior evidence digest, timezone-aware start/end timestamps;
- the eight actions above exactly once and in that order;
- exactly six true checks: `frozen_evidence_valid`, `dependencies_ready`,
  `workload_ready`, `no_active_load_jobs`, `identities_match`, and
  `secret_free`;
- bounded redacted observations for every action, including exact live
  identities and restart counts; and
- no stop reason.

Mandatory STOP conditions include any frozen/schema/digest mismatch; missing,
extra, failed, timed-out, malformed, secret-bearing, or truncated evidence; any
dependency not Ready; absent/unready or ambiguously identified workload; image,
Deployment, Service, selector, port, namespace, or context mismatch; empty or
duplicate Pod identity; any missing, Boolean, string, negative, or otherwise
invalid restart count; active `kri-load-*` Job; incompatible/empty/drifted
Qdrant metadata; model digest mismatch; or any need for mutation or repair.

A STOP bundle is retained as failure evidence and cannot authorize G2.

## Exact approval contract

No approval artifact exists yet. After an explicit approval, its contained JSON
must validate as `RealAcceptanceApproval` schema 1.0 with:

- `approval_id`: `m17-g1-approval-20261119-v1`;
- `gate`: `g1`;
- exact plan ID and SHA-256 above;
- the approving actor and timezone-aware receipt time; and
- no `prior_evidence_sha256`, `g1_evidence_sha256`, or `report_id`.

The exact approval sentence is:

```text
I approve G1 for plan m17-real-service-acceptance-20261119-v1,
SHA-256 8bf6ffedd5374a4ccbf1daaac4459a7c95f1f4d658ca9738fe2dd8a7873edd8d.
```

Any changed digest, expanded operation, additional endpoint, mutation, traffic,
or later gate requires a new checkpoint/plan or a separate gate-specific
approval. Approval of G1 never implies approval of G2 or G3.
